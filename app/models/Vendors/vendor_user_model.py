import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base_model import TimestampMixin
from app.models.Vendors.vendor_model import Vendor


class VendorUser(Base, TimestampMixin):
    """
    The login of a self-registered vendor, separate from staff accounts
    (tb_auth_users). One per vendor; the login email is the vendor's email.
    """
    __tablename__ = "tb_vn_vendor_users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )

    vendor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tb_vn_vendors.id"),
        unique=True,
    )

    hashed_password: Mapped[str] = mapped_column(Text)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    vendor: Mapped[Vendor] = relationship(lazy="joined")
