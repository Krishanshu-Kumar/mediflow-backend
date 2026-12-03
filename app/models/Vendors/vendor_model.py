import uuid
from datetime import date
from enum import IntEnum
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base_model import AuditMixin
from app.models.Settings.master_codes import MasterCode


class VendorStatus(IntEnum):
    """Codes of the vendor_status category (6000) in tb_gl_master_codes."""
    PENDING = 6001
    APPROVED = 6002
    REJECTED = 6003
    BLACKLISTED = 6004


class Vendor(Base, AuditMixin):
    """
    A supplier of medicine and/or equipment. Vendors are global: they do not
    belong to a tenant. Rows are soft-deleted via is_active.
    """
    __tablename__ = "tb_vn_vendors"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )

    # Generated, e.g. VND-0001
    vendor_code: Mapped[str] = mapped_column(String(20), unique=True)

    name: Mapped[str] = mapped_column(String(255))
    contact_person: Mapped[str] = mapped_column(String(255))
    # Always stored lowercase
    email: Mapped[str] = mapped_column(String(255), unique=True)
    phone: Mapped[str] = mapped_column(String(20))

    address: Mapped[str] = mapped_column(Text)
    city: Mapped[str] = mapped_column(String(100))
    state: Mapped[Optional[str]] = mapped_column(String(100))
    postal_code: Mapped[Optional[str]] = mapped_column(String(20))
    # ISO 3166-1 alpha-2, e.g. "IN", "US"
    country: Mapped[str] = mapped_column(String(2))

    # GSTIN, VAT number, EIN, ... depending on the country
    tax_id: Mapped[Optional[str]] = mapped_column(String(50))

    # Required for vendors that supply medicine
    drug_license_no: Mapped[Optional[str]] = mapped_column(String(100))
    drug_license_expiry: Mapped[Optional[date]] = mapped_column(Date)

    supplies_medicine: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    supplies_equipment: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    status_code: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tb_gl_master_codes.code"),
        default=VendorStatus.PENDING,
        server_default=str(int(VendorStatus.PENDING)),
    )
    # Why the vendor was rejected or blacklisted
    status_reason: Mapped[Optional[str]] = mapped_column(Text)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    status: Mapped[MasterCode] = relationship(lazy="joined")

    __table_args__ = (
        UniqueConstraint("country", "tax_id"),
        CheckConstraint("btrim(name) <> ''", name="name_not_blank"),
        CheckConstraint("btrim(contact_person) <> ''", name="contact_person_not_blank"),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint("country ~ '^[A-Z]{2}$'", name="country_format"),
        CheckConstraint("supplies_medicine OR supplies_equipment", name="supplies_something"),
        CheckConstraint(
            "NOT supplies_medicine OR "
            "(drug_license_no IS NOT NULL AND drug_license_expiry IS NOT NULL)",
            name="medicine_needs_drug_license",
        ),
        # Must be a code from the VENDOR_STATUS category (6000)
        CheckConstraint("status_code BETWEEN 6001 AND 6999", name="status_code_is_vendor_status"),
    )
