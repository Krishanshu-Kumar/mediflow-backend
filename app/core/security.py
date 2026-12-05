from datetime import datetime, timedelta, timezone
from typing import Any, Union
import bcrypt
from jose import jwt

from app.core.config import settings

# Marks vendor tokens. Staff tokens carry no audience, and decoding a token that
# has one without asking for it fails, so neither kind works as the other.
VENDOR_TOKEN_AUDIENCE = "vendor"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a plain password against its bcrypt hashed version.
    """
    if not hashed_password:
        return False
    try:
        # bcrypt expects bytes for both comparison arguments
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8"),
        )
    except Exception:
        return False


def get_password_hash(password: str) -> str:
    """
    Generate a bcrypt hash of the password.
    """
    # bcrypt expects bytes for password hashing
    password_bytes = password.encode("utf-8")
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password_bytes, salt)
    return hashed.decode("utf-8")


def create_access_token(
    subject: Union[str, Any],
    expires_delta: Union[timedelta, None] = None,
    audience: Union[str, None] = None,
) -> str:
    """
    Generate a JSON Web Token (JWT) for user authentication.
    """
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        )

    to_encode = {
        "exp": expire,
        "sub": str(subject),
    }
    if audience:
        to_encode["aud"] = audience

    encoded_jwt = jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    return encoded_jwt
