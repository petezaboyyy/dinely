# fastapi/app/__init__.py
from fastapi import FastAPI, APIRouter, Request
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.routers import auth
from postgrest.exceptions import APIError
import logging
import os
from hmac import compare_digest
from contextlib import asynccontextmanager
from fastapi.responses import JSONResponse
from jose import JWTError
from jose.exceptions import ExpiredSignatureError
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request as StarletteRequest
from jose import jwt

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger("app")

# Outbound PostgREST request lines carry filter values in the URL, including
# the printed table qr_token. Redact those before any handler sees them.
from app.utilities import log_redaction
log_redaction.install()

api_prefix = "/api"
logger.info(f"Running with api_prefix: '{api_prefix}' (VERCEL={os.getenv('VERCEL')})")


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


fastapi_app = FastAPI(
    title="FastAPI Backend",
    debug=settings.debug,
    docs_url=f"{api_prefix}/docs",
    redoc_url=f"{api_prefix}/redoc",
    openapi_url=f"{api_prefix}/openapi.json",
    lifespan=lifespan
)
fastapi_app.logger = logger

fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class JWTAndCSRFMiddleware(BaseHTTPMiddleware):
    # change when testing post api and data base [25 Feb 2026, 23:32]
    async def dispatch(self, request: StarletteRequest, call_next):
        # Neither /api/staff/setup nor /api/auth/register is here any more. Both
        # authenticate by cookie alone, through get_jwt_payload, which reads
        # cookies and verifies no CSRF header of its own, and both create an
        # admin staff row. A cookie-authenticated mutating route that skips the
        # CSRF check is a cross-site request forgery waiting to happen.
        # /api/staff/has_admin stays, being a GET the middleware ignores anyway.
        excluded_paths = ["/api", "/api/login", "/api/google/auth", "/api/logout", "/api/docs", "/api/login/local", "/api/staff/has_admin"]
        excluded_prefixes = ["/api/qr"]
        logger.debug(f"Request method: {request.method}, path: {request.url.path}")
        if (request.method not in ["POST", "PUT", "PATCH", "DELETE"]
                or request.url.path in excluded_paths
                or any(request.url.path.startswith(p) for p in excluded_prefixes)):
            logger.debug("Skipping JWT/CSRF validation for this request")
            return await call_next(request)

        session_type = request.headers.get("X-Dinely-Session", "").lower()
        if session_type == "customer":
            session_cookie = "jwt_customer"
        elif session_type == "staff":
            session_cookie = "jwt"
        elif request.headers.get("X-Customer-Token"):
            session_cookie = "jwt_customer"
        elif request.cookies.get("jwt"):
            session_cookie = "jwt"
        else:
            session_cookie = "jwt_customer"

        token = request.cookies.get(session_cookie)
        # Never interpolate the token, its decoded payload, or the CSRF header
        # into a log record. The payload carries csrf_token, so a single line
        # would hand over both halves of the credential. These currently sit
        # below the effective log level, but that is incidental: config.py
        # installs the root handler at INFO first, which makes the basicConfig
        # call above a no-op. Log the facts, not the values.
        logger.debug(f"Session cookie {session_cookie} present: {bool(token)}")
        if not token:
            logger.error(f"Missing {session_cookie} cookie in middleware")
            return JSONResponse(status_code=401, content={"detail": "Missing JWT cookie"})

        try:
            payload = jwt.decode(
                token, settings.jwt_secret_key, algorithms=["HS256"])
            logger.debug(f"Token accepted for sub={payload.get('sub')} "
                         f"role={payload.get('role')} store_id={payload.get('store_id')}")
        except JWTError as e:
            logger.error(f"JWT decoding failed in middleware: {e}")
            return JSONResponse(
                status_code=401, content={"detail": "Invalid or expired token"})

        client_csrf = request.headers.get("X-CSRF-Token")
        logger.debug(f"CSRF header present: {bool(client_csrf)}")
        # Constant time, matching utilities/auth.py and the OAuth state check.
        expected_csrf = payload.get("csrf_token")
        if not client_csrf or not expected_csrf or not compare_digest(str(expected_csrf), str(client_csrf)):
            logger.error("CSRF token mismatch in middleware")
            return JSONResponse(status_code=403, content={"detail":"CSRF token mismatch"})

        response = await call_next(request)
        return response


fastapi_app.add_middleware(JWTAndCSRFMiddleware)
fastapi_app.state.settings = settings

auth_router = APIRouter()
auth.register_routes(auth_router)
fastapi_app.include_router(auth_router, prefix=api_prefix, tags=["Auth"])


@fastapi_app.exception_handler(JWTError)
async def jwt_error_handler(request: Request, exc: JWTError):
    fastapi_app.logger.error(f"JWT Error: {exc}")
    return JSONResponse(status_code=401, content={"error": "Invalid token"})


@fastapi_app.exception_handler(ExpiredSignatureError)
async def jwt_expired_error_handler(request: Request, exc: ExpiredSignatureError):
    fastapi_app.logger.error(f"JWT Expired Token Error: {exc}")
    return JSONResponse(status_code=401, content={"error": "Token expired"})


@fastapi_app.exception_handler(APIError)
async def postgrest_error_handler(request: Request, exc: APIError):
    code = getattr(exc, "code", "") or ""
    detail = getattr(exc, "message", None) or str(exc)
    if code == "P0400":
        return JSONResponse(status_code=400, content={"detail": detail})
    if code == "P0404":
        return JSONResponse(status_code=404, content={"detail": detail})
    # A 23xxx is an integrity violation Postgres itself worded, so its message
    # names the table, the column and the constraint. Only P0400 and P0404 are
    # ours: the plpgsql bodies raise those with text meant for the caller.
    if code in ("23502", "23503", "23505", "23514"):
        fastapi_app.logger.error(f"PostgREST constraint error {code}: {detail}")
        return JSONResponse(status_code=400, content={"detail": "Invalid request"})
    # The detail is a raw PostgREST error: column names, constraint names and
    # query hints. It belongs in the server log, not in the response body.
    fastapi_app.logger.error(f"PostgREST error {code}: {detail}")
    return JSONResponse(status_code=500, content={"detail": "Internal Server Error"})

fastapi_app.logger.debug(f"Allowed origins: {settings.allowed_origins}")
