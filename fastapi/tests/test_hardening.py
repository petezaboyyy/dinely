"""H: the smaller hardening items from the 2026-09-01 scan.

Four separate defects share this file because each is a line or two and none
carries an exploit of its own:

  * Both OAuth callbacks resolved the local account by email alone and ignored
    Google's verified_email, and auth_users recorded no provider, so an address
    that signed up through one provider could be signed in through the other
    and, once is_registered was true, arrive as admin of that store.
  * The final UPDATE on several routes carried no store predicate, resting the
    tenant isolation entirely on a preceding SELECT.
  * The CSRF comparison used a plain !=, which short-circuits on the first
    differing byte, unlike the compare_digest already used for the OAuth state
    and the join code.
  * vercel.json set no security response headers.
"""

import json

import pytest


# --- provider binding ------------------------------------------------------

class _Sb:
    """Just enough of the client for _resolve_oauth_account."""

    def __init__(self, rows):
        self.rows = rows
        self.updates = []

    def table(self, name):
        return self

    def select(self, *args, **kwargs):
        return self

    def update(self, payload, **kwargs):
        self.updates.append(payload)
        return self

    def eq(self, *args, **kwargs):
        return self

    async def execute(self):
        from types import SimpleNamespace

        return SimpleNamespace(data=self.rows, count=len(self.rows))


@pytest.mark.asyncio
async def test_an_unknown_email_has_no_account_yet():
    from app.routers.auth import _resolve_oauth_account

    assert await _resolve_oauth_account(_Sb([]), "nobody@example.test", "google") is None


@pytest.mark.asyncio
async def test_the_other_provider_is_refused():
    from fastapi import HTTPException

    from app.routers.auth import _resolve_oauth_account

    sb = _Sb([{"id": 1, "email": "owner@example.test", "provider": "google"}])

    with pytest.raises(HTTPException) as raised:
        await _resolve_oauth_account(sb, "owner@example.test", "line")

    assert raised.value.status_code == 403


@pytest.mark.asyncio
async def test_the_owning_provider_still_signs_in():
    from app.routers.auth import _resolve_oauth_account

    sb = _Sb([{"id": 1, "email": "owner@example.test", "provider": "google"}])

    user = await _resolve_oauth_account(sb, "owner@example.test", "google")

    assert user["id"] == 1
    assert sb.updates == []


@pytest.mark.asyncio
async def test_a_legacy_row_is_adopted_once():
    """Rows created before the column existed cannot say who owns them, so the
    next sign-in claims them and the other provider is refused from then on."""
    from app.routers.auth import _resolve_oauth_account

    sb = _Sb([{"id": 1, "email": "owner@example.test", "provider": None}])

    user = await _resolve_oauth_account(sb, "owner@example.test", "line")

    assert user["provider"] == "line"
    assert sb.updates == [{"provider": "line"}]


# --- store predicate on the write ------------------------------------------

def test_a_table_update_carries_the_store_predicate(as_staff, fake_sb):
    fake_sb.queue("tables", "select", [{"status": "preparing"}])
    fake_sb.queue("tables", "update", [{
        "id": 4, "number": 4, "status": "preparing", "session_token": "s",
        "session_started_at": None, "number_of_seats": 4, "location": "Zone B",
        "store_id": 1, "qr_token": "t", "join_code": "ABCDEFGH",
        "updated_at": "2026-08-31T10:00:00+00:00",
    }])

    as_staff("PATCH", "/api/table/4", role="admin", sub=1, json={"location": "Zone B"})

    assert fake_sb.last_call("tables", "update").filter_value("store_id") == 1


def test_a_staff_update_carries_the_store_predicate(as_staff, fake_sb):
    target = {
        "id": 12, "username": "bob", "display_name": "Bob", "role": "cashier",
        "is_active": True, "store_id": 1, "token_version": 3,
    }
    fake_sb.queue("staff", "select", [{"id": 1, "role": "admin", "store_id": 1,
                                       "is_active": True, "token_version": 0}])
    fake_sb.queue("staff", "select", [target])
    fake_sb.queue("stores", "select", [{"owner_email": "owner@example.test"}])
    fake_sb.queue("auth_users", "select", [{"id": 1}])
    fake_sb.queue("staff", "select", [{"id": 1}])
    fake_sb.queue("staff", "update", [target])

    as_staff("PATCH", "/api/staff/12", role="admin", sub=1, json={"display_name": "Robert"})

    assert fake_sb.last_call("staff", "update").filter_value("store_id") == 1


def test_a_menu_item_availability_toggle_carries_the_store_predicate(as_staff, fake_sb):
    fake_sb.queue("menu_items", "select", [{"available": True}])
    fake_sb.queue("menu_items", "update", [{
        "id": 12, "name": "Burger", "price": "150.00", "description": None,
        "image_url": None, "category_id": 1, "available": False, "store_id": 1,
        "add_ons": {}, "disabled_add_ons": {}, "stock_enabled": False,
        "stock_quantity": 0,
    }])

    as_staff("PATCH", "/api/menu_item/12/availability", role="kitchen")

    assert fake_sb.last_call("menu_items", "update").filter_value("store_id") == 1


def test_an_addon_toggle_carries_the_store_predicate(as_staff, fake_sb):
    fake_sb.queue("menu_items", "select", [{"add_ons": {"cheese": "20.00"},
                                            "disabled_add_ons": {}}])
    fake_sb.queue("menu_items", "update", [{"add_ons": {},
                                            "disabled_add_ons": {"cheese": "20.00"}}])

    as_staff("PATCH", "/api/menu_item/12/addon_availability", role="kitchen",
             json={"addon_name": "cheese", "enabled": False})

    assert fake_sb.last_call("menu_items", "update").filter_value("store_id") == 1


# --- constant-time CSRF ----------------------------------------------------

def test_the_csrf_comparison_is_constant_time():
    """A plain != stops at the first differing byte, which reports how much of
    a guess was right. The OAuth state and the join code already use
    compare_digest; this brings the CSRF check in line."""
    import inspect

    import app as app_package
    from app.utilities import auth

    middleware = inspect.getsource(app_package.JWTAndCSRFMiddleware)
    dependency = inspect.getsource(auth._verify_csrf_for_roles)

    for source in (middleware, dependency):
        assert "compare_digest" in source
        assert 'csrf_token") != ' not in source


def test_a_wrong_csrf_header_is_still_refused(client, staff_session, fake_sb):
    session = staff_session(role="admin", sub=1)
    client.cookies.update(session["cookies"])

    resp = client.patch("/api/table/4",
                        headers={"X-CSRF-Token": "not-the-right-token",
                                 "X-Dinely-Session": "staff"},
                        json={"location": "Zone B"})

    assert resp.status_code == 403
    assert fake_sb.calls_for("tables", "update") == []


# --- response headers ------------------------------------------------------

@pytest.mark.parametrize("header", [
    "Strict-Transport-Security",
    "X-Content-Type-Options",
    "X-Frame-Options",
    "Referrer-Policy",
    "Content-Security-Policy",
])
def test_vercel_sets_the_security_headers(header):
    import pathlib

    config = json.loads(
        (pathlib.Path(__file__).resolve().parents[2] / "vercel.json").read_text()
    )

    catch_all = [
        route for route in config["routes"]
        if route.get("continue") and route.get("headers")
    ]
    assert catch_all, "no continue route carrying headers"
    assert header in catch_all[0]["headers"]
