"""Shared-state rate limiting for the unauthenticated credential routes.

The counter lives in the project's own Postgres, reached through the
consume_rate_limit function added in migration 0012. It has to be shared state:
the API runs on Vercel, where a request may land on any instance and instances
come and go, so an in-process counter would reset constantly and be outrun by
opening parallel connections. That looks like a control without being one.
"""

import hashlib
import logging

from fastapi import HTTPException, Request, status

logger = logging.getLogger(__name__)

# A staff member gets these attempts against one username per window. Well
# above any honest typo rate and far below what makes password guessing useful.
LOGIN_LIMIT = 10
LOGIN_WINDOW_SECONDS = 15 * 60

# The join code is 30**8, about 6.6e11. At this rate exhausting a meaningful
# fraction of that space takes longer than a table is ever seated for.
QR_LIMIT = 10
QR_WINDOW_SECONDS = 10 * 60


def bucket(kind: str, *parts: str) -> str:
    """A stable key for one limiter bucket.

    The identifying parts are hashed, so the table never stores a username, an
    IP address or a printed QR token in the clear. Reading the table tells you
    that some bucket is being hit, not whose.
    """
    digest = hashlib.sha256("\x00".join(parts).encode("utf-8")).hexdigest()
    return f"{kind}:{digest}"


def client_ip(request: Request) -> str:
    """Best-effort caller address.

    On Vercel the platform sets x-forwarded-for, so the leftmost entry is the
    caller. A caller who is not behind that proxy can put anything there, which
    is why an IP bucket is never the only bucket: the username or the QR token
    bucket is the one that actually binds an attacker who rotates addresses.
    """
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def enforce_rate_limit(sb, key: str, limit: int, window_seconds: int) -> None:
    """Count one attempt against `key` and raise 429 once it is over `limit`.

    A failure to reach the limiter is logged and allowed through. The same
    database serves the route's own query, so an error here almost always means
    the request was going to fail anyway, and refusing every login because the
    counter is unreachable turns a blip into an outage.
    """
    try:
        result = await sb.rpc("consume_rate_limit", {
            "p_bucket": key,
            "p_limit": limit,
            "p_window_seconds": window_seconds,
        }).execute()
        verdict = result.data or {}
    except Exception as exc:
        logger.error(f"Rate limiter unavailable for bucket kind {key.split(':')[0]}: {exc}")
        return

    if verdict.get("allowed", True):
        return

    retry_after = int(verdict.get("retry_after") or window_seconds)
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many attempts. Please wait and try again.",
        headers={"Retry-After": str(retry_after)},
    )


async def clear_rate_limit(sb, key: str) -> None:
    """Forget a bucket after the caller proved they are who they claimed.

    Attempts are counted before any credential is checked, which has to happen
    or the count could be skipped by failing early. The cost is that an honest
    sign-in spends budget too, and an attacker could then hold a named account
    at the cap with roughly one request every ninety seconds. Clearing on
    success removes that: only failures accumulate.

    A targeted lockout is still possible while an attacker keeps failing. That
    is inherent to any per-account throttle and is the accepted trade.
    """
    try:
        await sb.rpc("clear_rate_limit", {"p_bucket": key}).execute()
    except Exception as exc:
        logger.error(f"Could not clear rate limit bucket kind {key.split(':')[0]}: {exc}")
