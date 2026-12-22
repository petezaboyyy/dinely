#!/usr/bin/env python3
# fastapi/app/routers/auth.py

import logging
import secrets
from hmac import compare_digest
from fastapi import APIRouter, Request, Depends, HTTPException, status
from fastapi.responses import RedirectResponse, JSONResponse
from app.schemas.auth import UserResponse, Message, StandardLogin, CustomerQRLogin

from app.supabase_client import SB, eq_store_id
from app.utilities.timezone import BANGKOK_TZ
from app.config import settings
from app.utilities.auth import create_access_token, get_jwt_payload, _decode_token
from app.utilities.security import hash_password, verify_password
from app.utilities.qr_code import generate_qr_token, generate_join_code
from app.utilities.rate_limit import (
    LOGIN_LIMIT,
    LOGIN_WINDOW_SECONDS,
    QR_LIMIT,
    QR_WINDOW_SECONDS,
    bucket,
    clear_rate_limit,
    client_ip,
    enforce_rate_limit,
)
from jose import jwt, JWTError
from datetime import datetime
from httpx import AsyncClient
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)

router = APIRouter()

SECRET_KEY = settings.jwt_secret_key
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 1440
OAUTH_STATE_EXPIRE_SECONDS = 600

GOOGLE_CLIENT_ID = settings.google_client_id or "your-google-client-id"
GOOGLE_CLIENT_SECRET = settings.google_client_secret or "your-google-client-secret"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v1/userinfo"

LINE_APP_ID = settings.line_app_id or "your-line-app-id"
LINE_APP_SECRET = settings.line_app_secret or "your-line-app-secret"
LINE_AUTH_URL = "https://access.line.me/oauth2/v2.1/authorize"
LINE_TOKEN_URL = "https://api.line.me/oauth2/v2.1/token"
LINE_USERINFO_URL = "https://api.line.me/v2/profile"


async def get_current_user(request: Request, sb: SB):
    token = request.cookies.get("jwt")
    if not token:
        raise HTTPException(status_code=401, detail="Missing JWT cookie")
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    # Never look auth_users up by "sub". On a staff session sub is a staff.id,
    # and staff and auth_users are independent identity sequences with no
    # foreign key between them, so row <staff id> belonged to whichever
    # unrelated store owner happened to occupy it. Ids are small sequential
    # integers, so a handful of accounts harvested owner emails across tenants.
    # auth_user_id is the only claim that names a row in this table, and it is
    # absent from local-login and debug sessions, which genuinely have no
    # account profile to return.
    auth_user_id = payload.get("auth_user_id")
    if auth_user_id is None:
        raise HTTPException(status_code=401, detail="This session has no linked account profile")

    store_id = payload.get("store_id")
    if store_id is None:
        raise HTTPException(status_code=401, detail="Token is missing store scope")

    resp = await sb.table("auth_users").select("*") \
        .eq("id", int(auth_user_id)).eq("store_id", store_id).execute()
    if not resp.data:
        raise HTTPException(status_code=401, detail="User not found")
    return resp.data[0]


async def _resolve_oauth_account(sb, email: str, provider: str) -> dict | None:
    """Find the local account for an OAuth identity, refusing a provider swap.

    Both callbacks used to resolve the account by email alone, and auth_users
    records no provider, so an address that signed up through one provider
    could be signed in through the other. If is_registered is true the backend
    then copies the store's first admin staff row into the token, which hands
    that session admin over the store.

    An account whose provider column is still null is adopted by whichever
    provider signs in next, because rows created before the column existed do
    not say who owns them. Once set, a login from the other provider is
    refused. Returns None when no account exists yet, so the caller creates
    one.
    """
    resp = await sb.table("auth_users").select("*").eq("email", email).execute()
    if not resp.data:
        return None

    user = resp.data[0]
    owner = user.get("provider")
    if owner and owner != provider:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This email already signs in with a different provider",
        )
    if not owner:
        await sb.table("auth_users").update({"provider": provider}).eq("id", user["id"]).execute()
        user["provider"] = provider
    return user


@router.get("/", response_model=Message)
async def hello():
    logger.info("Auth hello endpoint accessed")
    return {"message": "From auth.py: Hello World!"}


@router.get("/login", response_description="Redirects to Google OAuth")
async def login(request: Request):
    redirect_uri = settings.google_oauth_redirect_uri
    if not redirect_uri:
        referer = request.headers.get("referer", "")
        if referer:
            from urllib.parse import urlparse
            parsed = urlparse(referer)
            origin = f"{parsed.scheme}://{parsed.hostname}"
            if parsed.port and parsed.port not in (80, 443):
                origin += f":{parsed.port}"
            redirect_uri = f"{origin}/api/google/auth"
        else:
            redirect_uri = f"{request.url.scheme}://{request.url.hostname}"
            if request.url.port and request.url.port not in (80, 443):
                redirect_uri += f":{request.url.port}"
            redirect_uri += "/api/google/auth"
    state = secrets.token_urlsafe(32)
    auth_url = (
        f"{GOOGLE_AUTH_URL}?response_type=code&client_id={GOOGLE_CLIENT_ID}"
        f"&redirect_uri={redirect_uri}&scope=openid%20email%20profile&state={state}"
    )
    response = RedirectResponse(url=auth_url)
    response.set_cookie(
        key="google_oauth_state",
        value=state,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=OAUTH_STATE_EXPIRE_SECONDS,
    )
    return response


@router.get("/google/auth", name="google_auth", response_description="Redirects to Frontend with JWT")
async def google_auth(request: Request, sb: SB):
    try:
        state = request.query_params.get("state")
        expected_state = request.cookies.get("google_oauth_state")
        if not expected_state or not state or not compare_digest(state, expected_state):
            raise ValueError("Invalid OAuth state")

        code = request.query_params.get("code")
        if not code:
            raise ValueError("No authorization code provided")

        callback_redirect_uri = settings.google_oauth_redirect_uri
        if not callback_redirect_uri:
            callback_redirect_uri = f"{request.url.scheme}://{request.url.hostname}"
            if request.url.port and request.url.port not in (80, 443):
                callback_redirect_uri += f":{request.url.port}"
            callback_redirect_uri += "/api/google/auth"

        async with AsyncClient() as client:
            token_response = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": GOOGLE_CLIENT_ID,
                    "client_secret": GOOGLE_CLIENT_SECRET,
                    "redirect_uri": callback_redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            token_data = token_response.json()
            if "error" in token_data:
                raise ValueError(f"Google OAuth error: {token_data['error']} - {token_data.get('error_description', '')}")
            access_token = token_data.get("access_token")

            user_info_response = await client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            user_info = user_info_response.json()

        # Google says whether it has actually verified the address. Without this
        # check an unverified Google account claiming somebody else's email
        # resolves to their local account.
        if user_info.get("verified_email") is False:
            logger.error("Google account's email is not verified")
            return RedirectResponse(url=settings.frontend_login_failure_uri)

        email = user_info["email"]
        user = await _resolve_oauth_account(sb, email, "google")

        if user is None:
            user = (await sb.rpc("create_store_with_owner", {
                "p_email": email,
                "p_name": user_info.get("name", "My Store"),
                "p_avatar_url": user_info.get("picture"),
                "p_provider": "google",
            }).execute()).data
        else:
            await sb.table("auth_users").update({
                "name": user_info["name"],
                "avatar_url": user_info.get("picture"),
            }).eq("id", user["id"]).execute()
            user["name"] = user_info["name"]
            user["avatar_url"] = user_info.get("picture")

        token_data = {
            "sub": str(user["id"]),
            "auth_user_id": user["id"],
            "store_id": user["store_id"],
            "is_registered": user["is_registered"],
            "name": user["name"],
            "email": user["email"],
            "avatar_url": user["avatar_url"],
        }

        if user["is_registered"]:
            staff_resp = await sb.table("staff").select("*") \
                .eq("store_id", user["store_id"]).eq("role", "admin").execute()
            if staff_resp.data:
                staff = staff_resp.data[0]
                token_data["sub"] = str(staff["id"])
                token_data["username"] = staff["username"]
                token_data["role"] = "admin"
                token_data["token_version"] = int(staff.get("token_version") or 0)

        jwt_token, csrf_token = create_access_token(data=token_data)

        # The session cookie below is the credential. Never put the JWT in the
        # redirect URL: it would be recorded in browser history and in the
        # platform's request logs, and it carries the CSRF token in its payload,
        # so a copy in the URL defeats both HttpOnly and the CSRF design. The
        # SPA reads what it needs from GET /api/session instead.
        frontend_url = settings.frontend_login_success_uri
        response = RedirectResponse(url=frontend_url)
        response.set_cookie(key="jwt", value=jwt_token, httponly=True, secure=True, samesite="lax",
                             max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60)
        response.set_cookie(key="csrf_token", value=csrf_token, httponly=False, secure=True, samesite="lax",
                             max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60)
        response.delete_cookie(key="google_oauth_state")
        return response

    except Exception as e:
        logger.error(f"Error processing Google auth callback: {e}")
        response = RedirectResponse(url=settings.frontend_login_failure_uri)
        response.delete_cookie(key="google_oauth_state")
        return response


@router.get("/login/line", response_description="Redirects to Line OAuth")
async def login_line(request: Request):
    redirect_uri = settings.line_oauth_redirect_uri
    if not redirect_uri:
        referer = request.headers.get("referer", "")
        if referer:
            from urllib.parse import urlparse
            parsed = urlparse(referer)
            origin = f"{parsed.scheme}://{parsed.hostname}"
            if parsed.port and parsed.port not in (80, 443):
                origin += f":{parsed.port}"
            redirect_uri = f"{origin}/api/line/auth"
        else:
            redirect_uri = f"{request.url.scheme}://{request.url.hostname}"
            if request.url.port and request.url.port not in (80, 443):
                redirect_uri += f":{request.url.port}"
            redirect_uri += "/api/line/auth"
    state = secrets.token_urlsafe(32)
    auth_url = (
        f"{LINE_AUTH_URL}?response_type=code&client_id={LINE_APP_ID}"
        f"&redirect_uri={redirect_uri}&scope=profile%20openid%20email"
        f"&state={state}"
    )
    response = RedirectResponse(url=auth_url)
    response.set_cookie(
        key="line_oauth_state",
        value=state,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=OAUTH_STATE_EXPIRE_SECONDS,
    )
    return response


@router.get("/line/auth", name="line_auth", response_description="Redirects to Frontend with JWT")
async def line_auth(request: Request, sb: SB):
    try:
        state = request.query_params.get("state")
        expected_state = request.cookies.get("line_oauth_state")
        if not expected_state or not state or not compare_digest(state, expected_state):
            raise ValueError("Invalid OAuth state")

        code = request.query_params.get("code")
        if not code:
            error = request.query_params.get("error")
            error_description = request.query_params.get("error_description", "")
            logger.error(f"Line auth denied: {error} - {error_description}")
            response = RedirectResponse(url=settings.frontend_login_failure_uri)
            response.delete_cookie(key="line_oauth_state")
            return response

        callback_redirect_uri = settings.line_oauth_redirect_uri
        if not callback_redirect_uri:
            callback_redirect_uri = f"{request.url.scheme}://{request.url.hostname}"
            if request.url.port and request.url.port not in (80, 443):
                callback_redirect_uri += f":{request.url.port}"
            callback_redirect_uri += "/api/line/auth"

        async with AsyncClient() as client:
            token_response = await client.post(
                LINE_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": callback_redirect_uri,
                    "client_id": LINE_APP_ID,
                    "client_secret": LINE_APP_SECRET,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            token_data = token_response.json()
            if "error" in token_data:
                raise ValueError(f"Line OAuth error: {token_data.get('error')} - {token_data.get('error_description', '')}")
            access_token = token_data.get("access_token")
            id_token_raw = token_data.get("id_token")

            email = None
            if id_token_raw:
                id_payload = jwt.decode(
                    id_token_raw, LINE_APP_SECRET, algorithms=["HS256"],
                    options={"verify_aud": False},
                )
                email = id_payload.get("email")

            user_info_response = await client.get(
                LINE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            user_info = user_info_response.json()

        if not email:
            logger.error("Line account has no email (user may not have granted email permission)")
            return RedirectResponse(url=settings.frontend_login_failure_uri)

        name = user_info.get("displayName", "")
        picture_url = user_info.get("pictureUrl")

        user = await _resolve_oauth_account(sb, email, "line")

        if user is None:
            user = (await sb.rpc("create_store_with_owner", {
                "p_email": email,
                "p_name": name or "My Store",
                "p_avatar_url": picture_url,
                "p_provider": "line",
            }).execute()).data
        else:
            await sb.table("auth_users").update({
                "name": name,
                "avatar_url": picture_url,
            }).eq("id", user["id"]).execute()
            user["name"] = name
            user["avatar_url"] = picture_url

        token_data = {
            "sub": str(user["id"]),
            "auth_user_id": user["id"],
            "store_id": user["store_id"],
            "is_registered": user["is_registered"],
            "name": user["name"],
            "email": user["email"],
            "avatar_url": user["avatar_url"],
        }

        if user["is_registered"]:
            staff_resp = await sb.table("staff").select("*") \
                .eq("store_id", user["store_id"]).eq("role", "admin").execute()
            if staff_resp.data:
                staff = staff_resp.data[0]
                token_data["sub"] = str(staff["id"])
                token_data["username"] = staff["username"]
                token_data["role"] = "admin"
                token_data["token_version"] = int(staff.get("token_version") or 0)

        jwt_token, csrf_token = create_access_token(data=token_data)

        # See the note in google_auth: the token must not travel in the URL.
        frontend_url = settings.frontend_login_success_uri
        response = RedirectResponse(url=frontend_url)
        response.set_cookie(key="jwt", value=jwt_token, httponly=True, secure=True, samesite="lax",
                             max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60)
        response.set_cookie(key="csrf_token", value=csrf_token, httponly=False, secure=True, samesite="lax",
                             max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60)
        response.delete_cookie(key="line_oauth_state")
        return response

    except Exception as e:
        import traceback
        logger.error(f"Error processing Line auth callback: {e}\n{traceback.format_exc()}")
        response = RedirectResponse(url=settings.frontend_login_failure_uri)
        response.delete_cookie(key="line_oauth_state")
        return response


class RegisterRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8)
    display_name: str = Field(min_length=1, max_length=100)


@router.post("/auth/register")
async def register_merchant(body: RegisterRequest,
                            sb: SB,
                            payload: dict = Depends(get_jwt_payload)
                            ):
    if payload.get("is_registered", False):
        raise HTTPException(status_code=400, detail="Already registered")

    auth_user_id = payload.get("auth_user_id")
    store_id = payload.get("store_id")
    if not auth_user_id or not store_id:
        raise HTTPException(status_code=400, detail="Invalid token for registration")

    result = await sb.rpc("register_merchant", {
        "p_store_id": store_id,
        "p_auth_user_id": auth_user_id,
        "p_username": body.username,
        "p_password_hash": hash_password(body.password),
        "p_display_name": body.display_name,
    }).execute()
    new_staff = result.data

    jwt_token, csrf_token = create_access_token(
        data={
            "sub": str(new_staff["id"]),
            "auth_user_id": auth_user_id,
            "store_id": store_id,
            "is_registered": True,
            "username": new_staff["username"],
            "role": "admin",
            "token_version": int(new_staff.get("token_version") or 0),
        }
    )

    response = JSONResponse(content={
        "message": "Registration successful",
        "username": new_staff["username"],
        "role": "admin"
    })
    response.set_cookie(key="jwt", value=jwt_token, httponly=True, secure=True, samesite="lax",
                         max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    response.set_cookie(key="csrf_token", value=csrf_token, httponly=False, secure=True, samesite="lax",
                         max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    return response


@router.post("/login/local")
async def login_local(credentials: StandardLogin, sb: SB, request: Request):
    # Two buckets on purpose. The username bucket is the one that binds: an
    # attacker rotating source addresses still spends the same allowance
    # against the account they are guessing. The address bucket catches the
    # opposite shape, one caller spraying one password across many usernames.
    caller = client_ip(request)
    username_bucket = bucket("login", str(credentials.username), str(credentials.store_id or ""))
    await enforce_rate_limit(sb, username_bucket, LOGIN_LIMIT, LOGIN_WINDOW_SECONDS)
    await enforce_rate_limit(sb, bucket("login-ip", caller), LOGIN_LIMIT * 5, LOGIN_WINDOW_SECONDS)

    query = sb.table("staff").select("*").eq("username", credentials.username)
    if credentials.store_id is not None:
        query = query.eq("store_id", credentials.store_id)
    resp = await query.execute()

    # staff.username is unique only per store, and store_id is optional here,
    # so a bare username can match a row in more than one tenant. Taking
    # resp.data[0] checked the password against whichever row PostgREST
    # happened to return first. Refuse the ambiguity instead: the caller has to
    # say which store they mean. The message is the same one a wrong password
    # gets, so this does not become an oracle for which usernames are shared.
    if len(resp.data or []) > 1:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")

    if not resp.data or not verify_password(credentials.password, resp.data[0]["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")

    staff = resp.data[0]

    if credentials.role and staff["role"] != credentials.role.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid username or password or role")

    if not staff["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been disabled. Please contact a restaurant owner."
        )

    # The account proved itself, so its budget goes back. Attempts are counted
    # before any credential is examined, which is what stops a caller skipping
    # the count by failing early, but it also means an honest sign-in would
    # otherwise spend budget and leave the account holdable at the cap.
    await clear_rate_limit(sb, username_bucket)

    jwt_token, csrf_token = create_access_token(
        data={
            "sub": str(staff["id"]),
            "username": staff["username"],
            "role": staff["role"].upper(),
            "store_id": staff["store_id"],
            "is_registered": True,
            "token_version": int(staff.get("token_version") or 0),
        }
    )

    response = JSONResponse(
        content={
            "message": "Login successful",
            "username": staff["username"],
            "role": staff["role"].upper(),
            "csrf_token": csrf_token
        }
    )
    response.set_cookie(key="jwt", value=jwt_token, httponly=True, secure=True, samesite="lax",
                         max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    response.set_cookie(key="csrf_token", value=csrf_token, httponly=False, secure=True, samesite="lax",
                         max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    return response


async def _live_session_member(request: Request, sb, table: dict) -> dict | None:
    """Return the caller's customers row if they are already in this session.

    Returns the row rather than a bool so the caller can reuse that identity.

    A diner who re-scans the sticker mid-meal is taking the same action that let
    them in the first time, and the join code is deliberately not persisted on
    their device. Their own session cookie is proof of membership, so it stands
    in for the code. This cannot be abused from another origin: jwt_customer is
    SameSite=lax, which excludes it from cross-site POST requests.
    """
    payload = _decode_token(request.cookies.get("jwt_customer"))
    if not payload or payload.get("role") != "customer":
        return None
    try:
        customer_id = int(payload.get("sub", 0))
    except (TypeError, ValueError):
        return None
    if customer_id <= 0:
        return None

    resp = await eq_store_id(
        sb.table("customers").select("id, name, session_token, table_id, is_active").eq("id", customer_id),
        table["store_id"],
    ).execute()
    if not resp.data:
        return None

    caller = resp.data[0]
    caller_session = caller.get("session_token")
    table_session = table.get("session_token")
    # is_active is deliberately not the only guard. A manual staff close clears
    # the table's session_token without deactivating the old party's customer
    # rows, so the session token comparison is what keeps them out of the next
    # party. Do not reduce this to is_active plus table_id.
    if (
        caller.get("is_active")
        and caller.get("table_id") == table["id"]
        and caller_session is not None
        and table_session is not None
        and str(caller_session) == str(table_session)
    ):
        return caller
    return None


@router.post("/qr")
async def login_via_qr(body: CustomerQRLogin, sb: SB, request: Request):
    # The token used to be a path segment, /api/qr/{qr_token}, which put it in
    # every request log line Vercel keeps for this function. It is in the body
    # now, where no access log looks.
    qr_token = body.qr_token
    # The join code is the credential here and the qr_token is printed, so the
    # token itself is the bucket an attacker cannot rotate away from: guessing
    # a code means hammering one table. generate_join_code's comment rested
    # that code's security on the absence of this limit.
    await enforce_rate_limit(sb, bucket("qr", qr_token), QR_LIMIT, QR_WINDOW_SECONDS)
    await enforce_rate_limit(sb, bucket("qr-ip", client_ip(request)),
                             QR_LIMIT * 5, QR_WINDOW_SECONDS)

    table_resp = await sb.table("tables").select("*").eq("qr_token", qr_token).execute()
    if not table_resp.data:
        raise HTTPException(status_code=404, detail="Invalid QR code")
    table = table_resp.data[0]

    now = datetime.now(BANGKOK_TZ)
    member = None

    if table["status"] == "free":
        # Self-seating by design: the printed token alone opens a free table.
        # Requiring a staff-initiated open or a code here was considered and
        # declined as a product decision, since scanning the sticker to sit
        # down is the flow the customer SPA is built around. The exposure is
        # bounded by the limits above and by the token never leaving the
        # backend to be rendered.
        session_token = secrets.token_urlsafe(32)
        join_code = generate_join_code()
        await sb.table("tables").update({
            "status": "pending",
            "session_token": session_token,
            "join_code": join_code,
            "session_started_at": now.isoformat(),
            "updated_at": now.isoformat(),
        }).eq("id", table["id"]).execute()
    else:
        # The QR token is printed and public, so it identifies the table but
        # cannot authorise joining a party that is already seated. The join code
        # is the per-session secret, held by the people actually at the table.
        session_token = table["session_token"]
        join_code = table.get("join_code")
        supplied = (body.join_code or "").strip().upper()
        code_matches = bool(
            join_code
            and supplied
            and supplied.isascii()
            and secrets.compare_digest(supplied, join_code)
        )
        member = await _live_session_member(request, sb, table)
        if not session_token or not (code_matches or member):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This table is already in use. Ask someone at the table for the join code.",
            )

    if member is not None:
        # Re-entry, so reuse the existing identity. Minting a second customers
        # row would hand the diner a new customer_id and silently orphan their
        # cart, which is keyed on customer_id alone, and would leave a spare
        # active row behind on every scan.
        customer = member
    else:
        customer = (await sb.table("customers").insert({
            "table_id": table["id"],
            "store_id": table["store_id"],
            "session_token": session_token,
            "name": body.name,
            "token": secrets.token_urlsafe(32),
            "is_active": True,
            "updated_at": now.isoformat(),
        }).execute()).data[0]

    jwt_token, csrf_token = create_access_token(
        data={
            "sub": str(customer["id"]),
            "role": "customer",
            "store_id": table["store_id"],
            "table_id": table["id"],
            "customer_name": customer["name"],
        }
    )

    response = JSONResponse(content={
        "message": "Login successful",
        "customer_id": customer["id"],
        "table_id": table["id"],
        "table_number": table["number"],
        "join_code": join_code,
        "csrf_token": csrf_token,
    })
    response.set_cookie(key="jwt_customer", value=jwt_token, httponly=True, secure=True, samesite="lax",
                         max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    response.set_cookie(key="csrf_token_customer", value=csrf_token, httponly=False, secure=True, samesite="lax",
                         max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    return response


@router.get("/logout", response_model=Message)
async def logout():
    logger.info("User logged out")
    response = JSONResponse(content={"message": "Logout successful. Remove JWT token on frontend."})
    response.delete_cookie(key="jwt")
    response.delete_cookie(key="csrf_token")
    response.delete_cookie(key="jwt_customer")
    response.delete_cookie(key="csrf_token_customer")
    return response


@router.get("/session")
async def read_session(payload: dict = Depends(get_jwt_payload)):
    """Non-secret session state for the SPA, authenticated by the session cookie.

    Replaces the old pattern of handing the raw JWT to the frontend so it could
    decode these claims itself. Returns display state only: no csrf_token, no
    token, nothing that authorizes a request.
    """
    return {
        "is_registered": bool(payload.get("is_registered", False)),
        "store_id": payload.get("store_id"),
        "role": (payload.get("role") or "").lower() or None,
        "username": payload.get("username"),
        "name": payload.get("name"),
    }


@router.get("/me", response_model=UserResponse)
async def read_users_me(current_user: dict = Depends(get_current_user)):
    return {"email": current_user["email"], "name": current_user["name"], "avatar_url": current_user["avatar_url"]}


def register_routes(router_instance: APIRouter):
    router_instance.include_router(router)
