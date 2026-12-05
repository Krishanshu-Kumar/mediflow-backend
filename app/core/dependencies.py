from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials


from jose import JWTError, jwt
from sqlalchemy.orm import Session
from uuid import UUID
from pydantic import ValidationError

from app.core.config import settings
from app.core.constants import SUPER_ADMIN_ROLE_ID, SYSTEM_TENANT_ID
from app.core.database import get_db
from app.core import status_codes, messages
from app.core.security import VENDOR_TOKEN_AUDIENCE
from app.crud import auth_users_crud, permission_crud, tenant_crud, vendor_user_crud
from app.models.Users.auth_users_model import AuthUser
from app.models.Vendors.vendor_user_model import VendorUser
from app.schemas.Users.auth_users_schema import TokenPayload


# Extracts the Bearer token from the Authorization header
reusable_oauth2 = HTTPBearer()


def get_current_user(
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials = Depends(reusable_oauth2),
) -> AuthUser:
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        token_data = TokenPayload(**payload)
    except (JWTError, ValidationError):
        raise HTTPException(
            status_code=status_codes.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )

    if not token_data.sub:
        raise HTTPException(
            status_code=status_codes.HTTP_401_UNAUTHORIZED,
            detail="Token payload is missing subject claim",
        )

    try:
        user_uuid = UUID(token_data.sub)
    except ValueError:
        raise HTTPException(
            status_code=status_codes.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID format in token subject",
        )

    user = auth_users_crud.get_user_by_id(db, user_id=user_uuid)
    if not user:
        raise HTTPException(
            status_code=status_codes.HTTP_404_NOT_FOUND,
            detail=messages.USER_NOT_FOUND,
        )

    return user

def get_current_active_user(
    current_user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthUser:
    """
    Validate that the current user is active and belongs to an active tenant.
    The tenant is re-checked on every request, so deactivating a tenant cuts
    off its users immediately instead of when their token expires.
    """
    tenant = tenant_crud.get_tenant_by_id(db, current_user.tenant_id)
    if not tenant or not tenant.is_active:
        raise HTTPException(
            status_code=status_codes.HTTP_403_FORBIDDEN,
            detail=messages.INACTIVE_TENANT,
        )
    if not current_user.is_active:
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.INACTIVE_USER,
        )
    return current_user


def is_super_admin(user: AuthUser) -> bool:
    return user.tenant_id == SYSTEM_TENANT_ID and user.role_id == SUPER_ADMIN_ROLE_ID


def get_current_super_admin(
    current_user: AuthUser = Depends(get_current_active_user),
) -> AuthUser:
    """
    Validate that the current active user is a platform Super Admin:
    a member of the MediFlow tenant holding the Super Admin role.
    """
    if not is_super_admin(current_user):
        raise HTTPException(
            status_code=status_codes.HTTP_403_FORBIDDEN,
            detail=messages.SUPER_ADMIN_REQUIRED,
        )
    return current_user


def require_permission(code: str):
    """
    Build a dependency that passes for a Super Admin, or for an active user
    whose role holds the permission `code`. Returns the current user.

    Create it once at module level and reuse that object, so FastAPI can cache
    it within a request.
    """
    def checker(
        current_user: AuthUser = Depends(get_current_active_user),
        db: Session = Depends(get_db),
    ) -> AuthUser:
        if is_super_admin(current_user):
            return current_user
        held = permission_crud.get_permissions_for_role(db, current_user.role_id)
        if code not in {p.code for p in held}:
            raise HTTPException(
                status_code=status_codes.HTTP_403_FORBIDDEN,
                detail=messages.PERMISSION_REQUIRED,
            )
        return current_user

    return checker


def get_current_vendor_user(
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials = Depends(reusable_oauth2),
) -> VendorUser:
    """
    Validate a vendor token. The vendor is re-checked on every request, so
    deactivating it cuts off access immediately.
    """
    invalid_token = HTTPException(
        status_code=status_codes.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
    )
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            audience=VENDOR_TOKEN_AUDIENCE,
            # Without this, a token with no audience (a staff token) would pass
            options={"require_aud": True},
        )
        vendor_user_id = UUID(str(payload.get("sub")))
    except (JWTError, ValueError):
        raise invalid_token

    vendor_user = vendor_user_crud.get_vendor_user_by_id(db, vendor_user_id)
    if not vendor_user:
        raise invalid_token
    if not vendor_user.vendor.is_active:
        raise HTTPException(
            status_code=status_codes.HTTP_403_FORBIDDEN,
            detail=messages.INACTIVE_VENDOR,
        )
    return vendor_user
