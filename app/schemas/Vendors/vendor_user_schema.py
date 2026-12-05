from pydantic import BaseModel, Field

from app.schemas.Vendors.vendor_schema import VendorCreate


class VendorRegister(VendorCreate):
    """Self-registration: the vendor's details plus a password for its login."""
    # Length is checked by the endpoint (8 characters to 72 bytes)
    password: str


class VendorLogin(BaseModel):
    email: str = Field(..., max_length=255)
    password: str = Field(..., max_length=255)
