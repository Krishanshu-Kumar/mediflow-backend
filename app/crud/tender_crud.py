from typing import List, Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.crud.base import apply_updates, commit_refresh, get_by_id, schema_to_dict
from app.models.Settings.financial_year_model import FinancialYear
from app.models.Tenders.tender_model import Tender
from app.schemas.Tenders.tender_schema import TenderCreate, TenderUpdate

REFERENCE_UNIQUE_CONSTRAINT = "uq_tb_tn_tenders_tenant_id_reference_no"
# Two requests creating a tender at the same moment can pick the same number;
# the unique constraint rejects one of them and it simply tries again.
MAX_REFERENCE_ATTEMPTS = 5


def _next_reference_no(db: Session, tenant_id: UUID, financial_year: FinancialYear) -> str:
    # Numbered per tenant and financial year. Soft-deleted tenders stay in the
    # table, so their numbers are never reused.
    count = db.scalar(
        select(func.count())
        .select_from(Tender)
        .where(
            Tender.tenant_id == tenant_id,
            Tender.financial_year_id == financial_year.id,
        )
    )
    return f"TND-{financial_year.label}-{count + 1:04d}"


def _is_reference_conflict(exc: IntegrityError) -> bool:
    diag = getattr(getattr(exc, "orig", None), "diag", None)
    return getattr(diag, "constraint_name", None) == REFERENCE_UNIQUE_CONSTRAINT


def create_tender(
    db: Session,
    tender_in: TenderCreate,
    financial_year: FinancialYear,
    created_by: Optional[UUID] = None,
    pdf_file: Optional[bytes] = None,
    pdf_filename: Optional[str] = None,
) -> Tender:
    data = schema_to_dict(tender_in)

    for attempt in range(1, MAX_REFERENCE_ATTEMPTS + 1):
        tender = Tender(
            **data,
            financial_year_id=financial_year.id,
            reference_no=_next_reference_no(db, tender_in.tenant_id, financial_year),
            created_by=created_by,
            pdf_file=pdf_file,
            pdf_filename=pdf_filename,
        )
        db.add(tender)
        try:
            return commit_refresh(db, tender)
        except IntegrityError as exc:
            # commit_refresh has already rolled back
            if attempt == MAX_REFERENCE_ATTEMPTS or not _is_reference_conflict(exc):
                raise


def get_tender_by_id(db: Session, tender_id: UUID) -> Optional[Tender]:
    return get_by_id(db, Tender, tender_id)


def get_tenders(
    db: Session,
    tenant_id: Optional[UUID] = None,
    skip: int = 0,
    limit: int = 100,
    active_only: bool = True,
) -> List[Tender]:
    query = select(Tender)
    if tenant_id is not None:
        query = query.where(Tender.tenant_id == tenant_id)
    if active_only:
        query = query.where(Tender.is_active)
    query = query.order_by(Tender.created_at.desc(), Tender.reference_no).offset(skip).limit(limit)
    return list(db.scalars(query).all())


def update_tender(
    db: Session,
    tender: Tender,
    tender_update: TenderUpdate,
    updated_by: Optional[UUID] = None,
    pdf_file: Optional[bytes] = None,
    pdf_filename: Optional[str] = None,
) -> Tender:
    apply_updates(tender, schema_to_dict(tender_update, exclude_unset=True))
    if pdf_file is not None:
        tender.pdf_file = pdf_file
        tender.pdf_filename = pdf_filename
    tender.updated_by = updated_by
    return commit_refresh(db, tender)


def set_tender_active_status(
    db: Session,
    tender: Tender,
    is_active: bool,
    updated_by: Optional[UUID] = None,
) -> Tender:
    tender.is_active = is_active
    tender.updated_by = updated_by
    return commit_refresh(db, tender)


def set_tender_pdf(
    db: Session,
    tender: Tender,
    content: bytes,
    filename: str,
    updated_by: Optional[UUID] = None,
) -> Tender:
    tender.pdf_file = content
    tender.pdf_filename = filename
    tender.updated_by = updated_by
    return commit_refresh(db, tender)
