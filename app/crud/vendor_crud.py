from typing import List, Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.crud.base import apply_updates, commit_refresh, get_by_id, schema_to_dict
from app.models.Vendors.vendor_model import Vendor
from app.models.Vendors.vendor_user_model import VendorUser
from app.schemas.Vendors.vendor_schema import VendorCreate, VendorUpdate

CODE_UNIQUE_CONSTRAINT = "uq_tb_vn_vendors_vendor_code"
# Two requests creating a vendor at the same moment can pick the same code;
# the unique constraint rejects one of them and it simply tries again.
MAX_CODE_ATTEMPTS = 5


def _next_vendor_code(db: Session) -> str:
    # Soft-deleted vendors stay in the table, so codes are never reused
    count = db.scalar(select(func.count()).select_from(Vendor))
    return f"VND-{count + 1:04d}"


def _is_code_conflict(exc: IntegrityError) -> bool:
    diag = getattr(getattr(exc, "orig", None), "diag", None)
    return getattr(diag, "constraint_name", None) == CODE_UNIQUE_CONSTRAINT


def create_vendor(
    db: Session,
    vendor_in: VendorCreate,
    created_by: Optional[UUID] = None,
    hashed_password: Optional[str] = None,
) -> Vendor:
    """With `hashed_password`, the vendor's login is saved in the same transaction."""
    data = schema_to_dict(vendor_in)

    for attempt in range(1, MAX_CODE_ATTEMPTS + 1):
        vendor = Vendor(**data, vendor_code=_next_vendor_code(db), created_by=created_by)
        db.add(vendor)
        if hashed_password:
            db.add(VendorUser(vendor=vendor, hashed_password=hashed_password))
        try:
            return commit_refresh(db, vendor)
        except IntegrityError as exc:
            # commit_refresh has already rolled back
            if attempt == MAX_CODE_ATTEMPTS or not _is_code_conflict(exc):
                raise


def get_vendor_by_id(db: Session, vendor_id: UUID) -> Optional[Vendor]:
    return get_by_id(db, Vendor, vendor_id)


def get_vendor_by_email(db: Session, email: str) -> Optional[Vendor]:
    return db.scalar(select(Vendor).where(Vendor.email == email))


def get_vendor_by_tax_id(db: Session, country: str, tax_id: str) -> Optional[Vendor]:
    return db.scalar(
        select(Vendor).where(Vendor.country == country, Vendor.tax_id == tax_id)
    )


def get_vendors(
    db: Session,
    status_code: Optional[int] = None,
    country: Optional[str] = None,
    supplies_medicine: Optional[bool] = None,
    supplies_equipment: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    active_only: bool = True,
) -> List[Vendor]:
    query = select(Vendor)
    if status_code is not None:
        query = query.where(Vendor.status_code == status_code)
    if country is not None:
        query = query.where(Vendor.country == country.upper())
    if supplies_medicine is not None:
        query = query.where(Vendor.supplies_medicine == supplies_medicine)
    if supplies_equipment is not None:
        query = query.where(Vendor.supplies_equipment == supplies_equipment)
    if active_only:
        query = query.where(Vendor.is_active)
    query = query.order_by(Vendor.name, Vendor.vendor_code).offset(skip).limit(limit)
    return list(db.scalars(query).all())


def update_vendor(
    db: Session,
    vendor: Vendor,
    vendor_update: VendorUpdate,
    updated_by: Optional[UUID] = None,
) -> Vendor:
    apply_updates(vendor, schema_to_dict(vendor_update, exclude_unset=True))
    vendor.updated_by = updated_by
    return commit_refresh(db, vendor)


def set_vendor_status(
    db: Session,
    vendor: Vendor,
    status_code: int,
    reason: Optional[str],
    updated_by: Optional[UUID] = None,
) -> Vendor:
    vendor.status_code = status_code
    vendor.status_reason = reason
    vendor.updated_by = updated_by
    return commit_refresh(db, vendor)


def set_vendor_active_status(
    db: Session,
    vendor: Vendor,
    is_active: bool,
    updated_by: Optional[UUID] = None,
) -> Vendor:
    vendor.is_active = is_active
    vendor.updated_by = updated_by
    return commit_refresh(db, vendor)
