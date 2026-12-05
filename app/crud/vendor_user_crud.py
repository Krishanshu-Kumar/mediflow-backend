from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.crud.base import commit_refresh, get_by_id
from app.models.Vendors.vendor_model import Vendor
from app.models.Vendors.vendor_user_model import VendorUser


def get_vendor_user_by_id(db: Session, vendor_user_id: UUID) -> Optional[VendorUser]:
    return get_by_id(db, VendorUser, vendor_user_id)


def get_vendor_user_by_email(db: Session, email: str) -> Optional[VendorUser]:
    return db.scalar(
        select(VendorUser).join(VendorUser.vendor).where(Vendor.email == email.lower())
    )


def record_login(db: Session, vendor_user: VendorUser) -> VendorUser:
    vendor_user.last_login_at = datetime.now(timezone.utc)
    return commit_refresh(db, vendor_user)
