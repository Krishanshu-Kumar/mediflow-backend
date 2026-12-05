import logging
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.exceptions import get_unique_violation_message
from app.api import tenant_api
from app.api import role_api
from app.api import permission_api
from app.api.Settings import master_codes as master_code_api
from app.api.Settings import financial_years as financial_year_api
from app.api import auth_api
from app.api import user_api
from app.api import tender_api
from app.api import tender_item_api
from app.api import vendor_api
from app.api import vendor_auth_api

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("mediflow")

app = FastAPI(
    title="MediFlow API",
    description="Clinical Workflow Intelligence Platform",
    version="1.0.0"
)

# Lets the browser frontend call this API (see CORS_ORIGINS in config.py)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Standard error response builder
# ---------------------------------------------------------------------------
def build_error_response(request: Request, status_code: int, message, log_level: str = "error"):
    """
    Builds a standardized error JSON body:
    { id, message, status_code, token, success }
    Also logs the error server-side with the same id/token so you can
    correlate a client-visible error with what's in your logs.
    """
    error_id = str(uuid.uuid4())
    token = request.headers.get("X-Request-ID", str(uuid.uuid4()))

    log_fn = getattr(logger, log_level, logger.error)
    log_fn(
        f"error_id={error_id} token={token} path={request.method} {request.url.path} "
        f"status={status_code} message={message}"
    )

    return JSONResponse(
        status_code=status_code,
        content={
            "id": error_id,
            "message": message,
            "status_code": status_code,
            "token": token,
            "success": False,
        }
    )


# ---------------------------------------------------------------------------
# Exception Handlers
# ---------------------------------------------------------------------------

@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    # Known unique violations (e.g. a race past an API pre-check) -> 409 with a clear message
    conflict_message = get_unique_violation_message(exc)
    if conflict_message:
        return build_error_response(
            request,
            status_code=409,
            message=conflict_message,
            log_level="warning",
        )

    # Log the real DB error internally (with traceback), but don't leak it to the client
    logger.exception(f"IntegrityError on {request.method} {request.url.path}")
    return build_error_response(
        request,
        status_code=400,
        message="A database integrity error occurred. Please check your input and try again.",
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return build_error_response(
        request,
        status_code=exc.status_code,
        message=exc.detail,
        log_level="warning",  # expected errors (404, 401, etc.) — don't need full "error" noise
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return build_error_response(
        request,
        status_code=422,
        # Custom validators put the raw ValueError in each error's ctx, which
        # JSON can't serialize; convert exceptions to their message text
        message=jsonable_encoder(exc.errors(), custom_encoder={Exception: str}),
        log_level="warning",
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    # Full traceback goes to logs; client only sees a generic message
    logger.exception(f"Unhandled exception on {request.method} {request.url.path}")
    return build_error_response(
        request,
        status_code=500,
        message="Internal server error. Please try again later.",
    )


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
app.include_router(tenant_api.router)
app.include_router(role_api.router)
app.include_router(permission_api.router)
app.include_router(master_code_api.router)
app.include_router(financial_year_api.router)
app.include_router(auth_api.router)
app.include_router(user_api.router)
app.include_router(tender_api.router)
app.include_router(tender_item_api.router)
app.include_router(vendor_api.router)
app.include_router(vendor_auth_api.router)