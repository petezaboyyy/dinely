"""Shared fixtures.

Environment is pinned before the app is imported so the suite never depends on
the developer's own .env: config.py requires JWT_SECRET_KEY and ALLOWED_ORIGINS
and refuses to boot without them, and load_dotenv does not override values that
are already in os.environ.
"""

import os

os.environ.setdefault("JWT_SECRET_KEY", "test-only-signing-key-not-a-real-secret-0123456789")
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:8080")
os.environ.setdefault("SUPABASE_PROJECT_URL", "http://supabase.invalid")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
os.environ.setdefault("DEBUG", "0")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from tests.fake_supabase import FakeSupabase  # noqa: E402


@pytest.fixture
def fake_sb():
    return FakeSupabase()


@pytest.fixture
def app(fake_sb):
    from app.supabase_client import get_supabase
    from main import app as fastapi_app

    async def _get_fake():
        return fake_sb

    fastapi_app.dependency_overrides[get_supabase] = _get_fake
    yield fastapi_app
    fastapi_app.dependency_overrides.clear()


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def staff_session():
    """Mint a real signed session.

    The CSRF middleware is Starlette middleware, not a dependency, so it cannot
    be overridden. Tests have to present a genuinely signed cookie whose
    csrf_token matches the header, exactly as a browser would.
    """
    from app.utilities.auth import create_access_token

    def _make(role="cashier", store_id=1, sub=7, **extra):
        token, csrf = create_access_token(
            {"sub": str(sub), "role": role, "store_id": store_id, **extra}
        )
        return {
            "cookies": {"jwt": token},
            "headers": {"X-CSRF-Token": csrf, "X-Dinely-Session": "staff"},
        }

    return _make


@pytest.fixture
def as_staff(client, staff_session, fake_sb):
    """Issue a request already carrying a valid staff session.

    The matching staff row is registered too, so the per-request liveness
    check added for A9 sees a live account. Tests about revocation queue
    their own ("staff", "select") and take over.
    """

    def _request(method, url, role="cashier", store_id=1, sub=7, **kwargs):
        session = staff_session(role=role, store_id=store_id, sub=sub)
        fake_sb.auth_staff = {
            "id": sub,
            "role": role,
            "store_id": store_id,
            "is_active": True,
            "token_version": 0,
        }
        client.cookies.update(session["cookies"])
        headers = {**session["headers"], **kwargs.pop("headers", {})}
        return client.request(method, url, headers=headers, **kwargs)

    return _request


@pytest.fixture
def customer_session():
    """Mint a real signed customer session, same shape as staff_session."""
    from app.utilities.auth import create_access_token

    def _make(store_id=1, table_id=4, sub=8, **extra):
        token, csrf = create_access_token(
            {"sub": str(sub), "role": "customer", "store_id": store_id,
             "table_id": table_id, "customer_name": "Diner", **extra}
        )
        return {
            "cookies": {"jwt_customer": token},
            "headers": {"X-CSRF-Token": csrf, "X-Dinely-Session": "customer"},
        }

    return _make


@pytest.fixture
def as_customer(client, customer_session, fake_sb):
    """Issue a request already carrying a live customer session.

    The matching customers row is registered too, seated at a table whose
    session_token still matches, so the per-request liveness check added for
    group A sees a live party. Tests about a checked-out session queue their
    own ("customers", "select") and take over.
    """

    def _request(method, url, store_id=1, table_id=4, sub=8, **kwargs):
        session = customer_session(store_id=store_id, table_id=table_id, sub=sub)
        fake_sb.auth_customer = {
            "id": sub,
            "table_id": table_id,
            "is_active": True,
            "session_token": "live-session-token",
            "table": {"session_token": "live-session-token"},
        }
        client.cookies.update(session["cookies"])
        headers = {**session["headers"], **kwargs.pop("headers", {})}
        return client.request(method, url, headers=headers, **kwargs)

    return _request
