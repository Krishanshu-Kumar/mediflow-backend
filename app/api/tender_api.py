import re
import unicodedata
from datetime import date, datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core import messages, status_codes
from app.core.database import get_db
from app.core.dependencies import get_current_super_admin
from app.core.pdf_validation import MalformedPdfError, UnsafePdfError, check_pdf
from app.crud import tender_crud, tenant_crud
from app.crud.Settings import financial_years as financial_years_crud
from app.crud.Settings import master_codes as master_codes_crud
from app.models.Settings.master_codes import MasterCodeCategory
from app.models.Tenders.tender_model import Tender
from app.models.Users.auth_users_model import AuthUser
from app.schemas.Tenders.tender_schema import (
    TenderCreate,
    TenderResponse,
    TenderUpdate,
)

MAX_PDF_BYTES = 5 * 1024 * 1024


def _sanitize_pdf_filename(raw: str) -> str | None:
    """
    Return a safe '<name>.pdf' filename, or None if the upload is not named .pdf.
    Drops any path, keeps only letters, digits, '.', '_' and '-'.
    """
    base = re.split(r"[\\/]", raw or "")[-1]
    base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    if not base.lower().endswith(".pdf"):
        return None
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", base[:-4])
    stem = re.sub(r"\.{2,}", ".", stem).strip("._-")[:100]
    return f"{stem or 'document'}.pdf"


# All routes in this router require Super Admin privileges.
router = APIRouter(
    prefix="/tenders",
    tags=["Tenders"],
    dependencies=[Depends(get_current_super_admin)],
)


async def _read_valid_pdf(file: UploadFile) -> tuple[bytes, str]:
    """
    Validate an uploaded PDF and return (bytes, sanitized filename).
    Only real .pdf files up to 5 MB are accepted.
    """
    filename = _sanitize_pdf_filename(file.filename or "")
    if filename is None or file.content_type != "application/pdf":
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.INVALID_PDF_FILE,
        )
    content = await file.read(MAX_PDF_BYTES + 1)
    if len(content) > MAX_PDF_BYTES:
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.PDF_SIZE_INVALID,
        )
    if not content.startswith(b"%PDF-") or b"%%EOF" not in content[-1024:]:
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.INVALID_PDF_FILE,
        )
    try:
        # Parsing is CPU-bound; keep it off the event loop
        await run_in_threadpool(check_pdf, content)
    except UnsafePdfError:
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.UNSAFE_PDF_FILE,
        )
    except MalformedPdfError:
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.INVALID_PDF_FILE,
        )
    return content, filename


def _build_schema(schema_cls: type[BaseModel], data: dict):
    """Validate form data with the schema; report problems as a normal 422."""
    try:
        return schema_cls(**data)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status_codes.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=[
                {"loc": ["body", *e["loc"]], "msg": e["msg"], "type": e["type"]}
                for e in exc.errors()
            ],
        )


def _get_tender_or_404(db: Session, tender_id: UUID) -> Tender:
    """Deleted (inactive) tenders are treated as not found."""
    tender = tender_crud.get_tender_by_id(db, tender_id)
    if not tender or not tender.is_active:
        raise HTTPException(
            status_code=status_codes.HTTP_404_NOT_FOUND,
            detail=messages.TENDER_NOT_FOUND,
        )
    return tender


def _ensure_usable_tenant(db: Session, tenant_id: UUID) -> None:
    tenant = tenant_crud.get_tenant_by_id(db, tenant_id)
    if not tenant:
        raise HTTPException(
            status_code=status_codes.HTTP_404_NOT_FOUND,
            detail=messages.TENANT_NOT_FOUND,
        )
    if not tenant.is_active:
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.INACTIVE_TENANT,
        )


def _ensure_valid_status(db: Session, status_code: int) -> None:
    status = master_codes_crud.get_master_code(db, status_code)
    if (
        not status
        or status.category_code != MasterCodeCategory.TENDER_STATUS
        or not status.is_active
    ):
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.INVALID_TENDER_STATUS,
        )


def _ensure_valid_dates(
    pre_bid_meeting_at: Optional[datetime], deadline: Optional[datetime]
) -> None:
    """Both dates are optional; when both are set the deadline must come later."""
    if pre_bid_meeting_at is not None and deadline is not None and deadline <= pre_bid_meeting_at:
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.TENDER_INVALID_DATES,
        )


@router.post("/", response_model=TenderResponse, status_code=status_codes.HTTP_201_CREATED)
async def create_tender(
    tenant_id: UUID = Form(...),
    title: str = Form(...),
    description: Optional[str] = Form(None),
    pre_bid_meeting_at: Optional[datetime] = Form(None, description="Include a time zone offset, e.g. 2026-12-01T17:00:00+05:30"),
    deadline: Optional[datetime] = Form(None, description="Include a time zone offset"),
    pdf_file: Optional[UploadFile] = File(None, description="Optional PDF, .pdf only, up to 5 MB"),
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_super_admin),
):
    """
    Create a tender for a tenant (multipart form, optional PDF). The financial
    year is the active one that covers today's date, and the reference number
    is generated.
    """
    tender_in = _build_schema(TenderCreate, {
        "tenant_id": tenant_id,
        "title": title,
        "description": description,
        "pre_bid_meeting_at": pre_bid_meeting_at,
        "deadline": deadline,
    })
    _ensure_usable_tenant(db, tender_in.tenant_id)
    _ensure_valid_dates(tender_in.pre_bid_meeting_at, tender_in.deadline)
    pdf = await _read_valid_pdf(pdf_file) if pdf_file else None
    financial_year = financial_years_crud.get_financial_year_for_date(db, date.today())
    if not financial_year:
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.NO_ACTIVE_FINANCIAL_YEAR,
        )
    return tender_crud.create_tender(
        db,
        tender_in,
        financial_year,
        created_by=current_user.id,
        pdf_file=pdf[0] if pdf else None,
        pdf_filename=pdf[1] if pdf else None,
    )


@router.get("/", response_model=List[TenderResponse])
def get_tenders(
    tenant_id: Optional[UUID] = Query(None, description="Only this tenant's tenders"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    active_only: bool = True,
    db: Session = Depends(get_db),
):
    if tenant_id is not None and not tenant_crud.get_tenant_by_id(db, tenant_id):
        raise HTTPException(
            status_code=status_codes.HTTP_404_NOT_FOUND,
            detail=messages.TENANT_NOT_FOUND,
        )
    return tender_crud.get_tenders(
        db,
        tenant_id=tenant_id,
        skip=skip,
        limit=limit,
        active_only=active_only,
    )


@router.get("/{tender_id}", response_model=TenderResponse)
def get_tender(
    tender_id: UUID,
    db: Session = Depends(get_db),
):
    return _get_tender_or_404(db, tender_id)


@router.get(
    "/{tender_id}/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def open_tender_pdf(
    tender_id: UUID,
    db: Session = Depends(get_db),
):
    """Return the tender's PDF so the browser displays it."""
    tender = _get_tender_or_404(db, tender_id)
    if not tender.pdf_filename:
        raise HTTPException(
            status_code=status_codes.HTTP_404_NOT_FOUND,
            detail=messages.TENDER_PDF_NOT_FOUND,
        )
    return Response(
        content=tender.pdf_file,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{tender.pdf_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.put("/{tender_id}", response_model=TenderResponse)
async def update_tender(
    tender_id: UUID,
    title: Optional[str] = Form(None),
    status_code: Optional[int] = Form(None, description="4001 draft, 4002 published, 4003 closed, 4004 cancelled"),
    description: Optional[str] = Form(None),
    pre_bid_meeting_at: Optional[datetime] = Form(None),
    deadline: Optional[datetime] = Form(None),
    pdf_file: Optional[UploadFile] = File(None, description="Optional PDF to attach or replace, .pdf only, up to 5 MB"),
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_super_admin),
):
    """
    Partially update a tender (multipart form): only the fields you send change.
    Optionally attach or replace the PDF.
    """
    tender = _get_tender_or_404(db, tender_id)
    sent_fields = {
        "title": title,
        "status_code": status_code,
        "description": description,
        "pre_bid_meeting_at": pre_bid_meeting_at,
        "deadline": deadline,
    }
    tender_update = _build_schema(
        TenderUpdate, {k: v for k, v in sent_fields.items() if v is not None}
    )
    if tender_update.status_code is not None:
        _ensure_valid_status(db, tender_update.status_code)
    # A partial update may send only one date; check the result
    sent = tender_update.model_fields_set
    _ensure_valid_dates(
        tender_update.pre_bid_meeting_at if "pre_bid_meeting_at" in sent else tender.pre_bid_meeting_at,
        tender_update.deadline if "deadline" in sent else tender.deadline,
    )
    pdf = await _read_valid_pdf(pdf_file) if pdf_file else None
    return tender_crud.update_tender(
        db,
        tender,
        tender_update,
        updated_by=current_user.id,
        pdf_file=pdf[0] if pdf else None,
        pdf_filename=pdf[1] if pdf else None,
    )


@router.patch("/{tender_id}/status", response_model=TenderResponse)
def set_tender_status(
    tender_id: UUID,
    status_code: int = Query(
        ...,
        description="Tender status code: 4001 draft, 4002 published, 4003 closed, 4004 cancelled",
    ),
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_super_admin),
):
    """Change only the status of a tender."""
    tender = _get_tender_or_404(db, tender_id)
    _ensure_valid_status(db, status_code)
    return tender_crud.update_tender(
        db, tender, TenderUpdate(status_code=status_code), updated_by=current_user.id
    )


@router.patch("/{tender_id}/activation", response_model=TenderResponse)
def set_tender_activation(
    tender_id: UUID,
    is_active: bool = Query(..., description="Set active (true) or inactive (false)"),
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_super_admin),
):
    """Activate or deactivate a tender. Inactive tenders are hidden from the list by default."""
    tender = tender_crud.get_tender_by_id(db, tender_id)
    if not tender:
        raise HTTPException(
            status_code=status_codes.HTTP_404_NOT_FOUND,
            detail=messages.TENDER_NOT_FOUND,
        )
    return tender_crud.set_tender_active_status(db, tender, is_active, updated_by=current_user.id)
