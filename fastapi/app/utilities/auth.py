import jwt
from datetime import datetime, timedelta
from hmac import compare_digest
from fastapi import Header, HTTPException, Depends, status, Cookie
from app.config import settings
from app.supabase_client import SB, eq_store_id
import secrets

# JWT Configuration
SECRET_KEY = settings.jwt_secret_key
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 1440  # 1 day (1440 minutes)


def create_access_token(data: dict, expires_delta: timedelta = None):
    to_encode = data.copy()
    csrf_token = secrets.token_hex(16)
    to_encode["csrf_token"] = csrf_token
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire, "iat": datetime.utcnow()})

    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

    return encoded_jwt, csrf_token


def _decode_token(token):
    """Try to decode a single JWT token. Returns payload or None."""
    if not token or token in ("undefined", "null"):
        return None
    if token.count('.') != 2:
        return None
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        return None


async def get_jwt_payload(
    sb: SB,
    staff_token: str = Cookie(alias="jwt", default=None),
    customer_token: str = Cookie(alias="jwt_customer", default=None),
):
    # Try staff token first, then customer token. A staff cookie that decodes
    # but no longer names a live account must not shadow a usable customer
    # session: a diner scanning a QR on a device that still holds a stale staff
    # cookie would otherwise be refused. Keep the reason and re-raise it only
    # if no other cookie works.
    rejected = None
    for token in [staff_token, customer_token]:
        payload = _decode_token(token)
        if not payload:
            continue
        try:
            return await _assert_staff_session_live(sb, payload)
        except HTTPException as exc:
            rejected = exc

    if rejected is not None:
        raise rejected

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing or invalid authentication token"
    )


STAFF_ROLES = ("admin", "kitchen", "cashier")


async def _assert_staff_session_live(sb, payload: dict) -> dict:
    """Re-check a staff session against the staff row it claims to be.

    Authorizing from the token alone meant a fired employee kept full access
    for the life of the cookie: nothing in the request path ever read the staff
    table, and is_active was checked exactly once, at login. This closes that
    by confirming, per request, that the account still exists, is still active,
    still holds the role and store the token claims, and has not been revoked
    since the token was minted.

    Only staff roles are checked. A customer session has no staff row, and an
    OAuth token issued before registration carries no role at all and its `sub`
    is an auth_users id, so looking either up in `staff` would be wrong.
    """
    role = str(payload.get("role") or "").lower()
    if role not in STAFF_ROLES:
        return payload

    try:
        staff_id = int(payload.get("sub"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Token is missing staff scope")

    # A staff row with a null store_id would otherwise pass the store
    # comparison below as None == None, and every route that filters with a
    # bare .eq("store_id", store_id) would then send PostgREST the string
    # "None". The customer path already refuses a store-less token.
    if payload.get("store_id") is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Token is missing store scope")

    resp = await sb.table("staff").select("id, role, store_id, is_active, token_version") \
        .eq("id", staff_id).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="This session's account no longer exists")

    staff = resp.data[0]
    if not staff.get("is_active"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="This account has been deactivated")
    if str(staff.get("role") or "").lower() != role:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="This session's role no longer matches the account")
    if staff.get("store_id") != payload.get("store_id"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="This session's store no longer matches the account")
    if int(staff.get("token_version") or 0) != int(payload.get("token_version") or 0):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="This session has been revoked")

    return payload


async def _assert_customer_session_live(sb, payload: dict) -> dict:
    """Re-check a customer session against the party it claims to belong to.

    Staff sessions have been re-validated per request since v3.0.2, but the
    customer half was authorized from the token alone for the full 1440 minute
    life of the cookie. Nothing read the customers row, so a diner whose party
    had already been checked out kept a working session: checkout clears
    tables.session_token and sets customers.is_active false, and neither was
    ever looked at again. The old cookie could then stage cart items and push
    them into the next party's pending order.

    The predicate is the one already written at customers.py and at
    _live_session_member in routers/auth.py: the row must still be active, must
    still belong to the table the token names, and its session token must still
    be the token the table is currently seating. is_active alone is not enough,
    because a manual staff close clears the table's token without deactivating
    the old party's rows. Both sides are compared against None explicitly so
    that two absent tokens never match each other.

    Only customer sessions are checked. A staff session has no customers row.
    """
    if str(payload.get("role") or "").lower() != "customer":
        return payload

    try:
        customer_id = int(payload.get("sub"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Token is missing customer scope")

    store_id = payload.get("store_id")
    if store_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Token is missing store scope")

    resp = await eq_store_id(
        sb.table("customers")
        .select("id, table_id, is_active, session_token, table:tables(session_token)")
        .eq("id", customer_id),
        store_id,
    ).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="This session's account no longer exists")

    customer = resp.data[0]
    if not customer.get("is_active"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="This session has ended")

    token_table_id = payload.get("table_id")
    if token_table_id is None or str(customer.get("table_id")) != str(token_table_id):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="This session's table no longer matches the account")

    customer_session = customer.get("session_token")
    table_session = (customer.get("table") or {}).get("session_token")
    if (
        customer_session is None
        or table_session is None
        or str(customer_session) != str(table_session)
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="This session has ended")

    return payload


def _verify_csrf_for_roles(token, x_csrf_token,
                           allowed_roles: tuple, error_detail: str) -> dict:
    """Authorize a mutating request against one session cookie."""
    if not x_csrf_token:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token missing")

    payload = _decode_token(token)
    # Constant time, like the OAuth state and join code comparisons already in
    # routers/auth.py. A plain != short-circuits on the first differing byte,
    # which leaks how much of a guess was right.
    expected_csrf = (payload or {}).get("csrf_token")
    if not payload or not expected_csrf or not compare_digest(str(expected_csrf), str(x_csrf_token)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token mismatch")

    if payload.get("role", "").lower() in allowed_roles:
        return payload

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=error_detail)


async def require_staff(
    sb: SB,
    x_csrf_token: str = Header(alias="X-CSRF-Token", default=None),
    staff_token: str = Cookie(alias="jwt", default=None),
) -> dict:
    payload = _verify_csrf_for_roles(staff_token, x_csrf_token,
                                     ("admin", "kitchen", "cashier"), "Staff access required")
    return await _assert_staff_session_live(sb, payload)


async def require_admin(
    sb: SB,
    x_csrf_token: str = Header(alias="X-CSRF-Token", default=None),
    staff_token: str = Cookie(alias="jwt", default=None),
) -> dict:
    payload = _verify_csrf_for_roles(staff_token, x_csrf_token,
                                     ("admin",), "Admin access required")
    return await _assert_staff_session_live(sb, payload)


async def require_kitchen(
    sb: SB,
    x_csrf_token: str = Header(alias="X-CSRF-Token", default=None),
    staff_token: str = Cookie(alias="jwt", default=None),
) -> dict:
    payload = _verify_csrf_for_roles(staff_token, x_csrf_token,
                                     ("admin", "kitchen"), "Kitchen staff access required")
    return await _assert_staff_session_live(sb, payload)


async def require_customer(
    sb: SB,
    x_csrf_token: str = Header(alias="X-CSRF-Token", default=None),
    customer_token: str = Cookie(alias="jwt_customer", default=None),
) -> dict:
    # No staff re-check: a customer session has no staff row. The customer row
    # is re-checked instead, so a checked-out party's cookie stops working.
    payload = _verify_csrf_for_roles(customer_token, x_csrf_token,
                                     ("customer",), "Customer access required")
    return await _assert_customer_session_live(sb, payload)


def _resolve_role_payload(primary_token, secondary_token, allowed_roles: tuple, error_detail: str) -> dict:
    """Decode both cookies and return whichever payload's role is allowed.
    Checks the role-appropriate cookie first, then falls back to the other
    cookie for symmetry. Raises 401 if neither cookie decodes at all,
    otherwise 403 if decoded but the role doesn't match.
    """
    payloads = [_decode_token(primary_token), _decode_token(secondary_token)]

    for payload in payloads:
        if payload and payload.get("role", "").lower() in allowed_roles:
            return payload

    if not any(payloads):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authentication token"
        )

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=error_detail)


async def require_customer_read_only(
    sb: SB,
    staff_token: str = Cookie(alias="jwt", default=None),
    customer_token: str = Cookie(alias="jwt_customer", default=None),
) -> dict:
    payload = _resolve_role_payload(customer_token, staff_token, ("customer",), "Customer access required")
    payload = await _assert_staff_session_live(sb, payload)
    return await _assert_customer_session_live(sb, payload)


async def require_staff_read_only(
    sb: SB,
    staff_token: str = Cookie(alias="jwt", default=None),
    customer_token: str = Cookie(alias="jwt_customer", default=None),
) -> dict:
    payload = _resolve_role_payload(staff_token, customer_token, ("admin", "kitchen", "cashier"), "Staff access required")
    return await _assert_staff_session_live(sb, payload)


async def require_admin_read_only(
    sb: SB,
    staff_token: str = Cookie(alias="jwt", default=None),
    customer_token: str = Cookie(alias="jwt_customer", default=None),
) -> dict:
    payload = _resolve_role_payload(staff_token, customer_token, ("admin",), "Admin access required")
    return await _assert_staff_session_live(sb, payload)
