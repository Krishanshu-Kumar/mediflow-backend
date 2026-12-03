from datetime import date, datetime
from typing import Annotated, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.schemas.base import NonNullableUpdateSchema
from app.schemas.Settings.master_codes import MasterCodeResponse


def _text(max_length: int, **kwargs):
    """A trimmed, non-blank string."""
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length, **kwargs),
    ]


Name = _text(255)
Email = _text(255, to_lower=True, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
Phone = _text(20, pattern=r"^\+?[0-9 ()-]{6,}$")
Address = _text(1000)
Place = _text(100)
PostalCode = _text(20)
# Two letters; uppercased before storing
Country = _text(2, to_upper=True, pattern=r"^[A-Za-z]{2}$")
# Uppercased so the same number can't be registered twice
TaxId = _text(50, to_upper=True)
LicenseNo = _text(100)


class VendorCreate(BaseModel):
    name: Name
    contact_person: Name
    email: Email
    phone: Phone
    address: Address
    city: Place
    state: Optional[Place] = None
    postal_code: Optional[PostalCode] = None
    country: Country
    tax_id: Optional[TaxId] = None
    drug_license_no: Optional[LicenseNo] = None
    drug_license_expiry: Optional[date] = None
    supplies_medicine: bool = False
    supplies_equipment: bool = False


class VendorUpdate(NonNullableUpdateSchema):
    """
    All fields optional for partial updates. Status and activation have their
    own endpoints.
    """
    non_nullable_fields = (
        "name", "contact_person", "email", "phone", "address", "city", "country",
        "supplies_medicine", "supplies_equipment",
    )

    name: Optional[Name] = None
    contact_person: Optional[Name] = None
    email: Optional[Email] = None
    phone: Optional[Phone] = None
    address: Optional[Address] = None
    city: Optional[Place] = None
    state: Optional[Place] = None
    postal_code: Optional[PostalCode] = None
    country: Optional[Country] = None
    tax_id: Optional[TaxId] = None
    drug_license_no: Optional[LicenseNo] = None
    drug_license_expiry: Optional[date] = None
    supplies_medicine: Optional[bool] = None
    supplies_equipment: Optional[bool] = None


class VendorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    vendor_code: str
    name: str
    contact_person: str
    email: str
    phone: str
    address: str
    city: str
    state: Optional[str] = None
    postal_code: Optional[str] = None
    country: str
    tax_id: Optional[str] = None
    drug_license_no: Optional[str] = None
    drug_license_expiry: Optional[date] = None
    supplies_medicine: bool
    supplies_equipment: bool
    status_code: int
    status: MasterCodeResponse
    status_reason: Optional[str] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime
