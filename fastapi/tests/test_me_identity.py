"""A8: GET /api/me must not read auth_users by a staff.id.

staff.id and auth_users.id are independent identity sequences with no foreign
key between them, so keying on the token's `sub` returned whichever unrelated
store owner occupied that row. It is a GET, so the CSRF middleware never runs
and get_current_user performed no role or tenancy check at all.
"""

OWNER = {
    "id": 7,
    "email": "owner@storeA.example",
    "name": "Store A Owner",
    "avatar_url": None,
    "store_id": 1,
    "is_registered": True,
}


def test_a_staff_session_without_a_profile_claim_is_refused(client, staff_session, fake_sb):
    """A cashier of store A logging in locally has no auth_users identity.
    Previously this returned auth_users row <their staff id>."""
    session = staff_session(role="cashier", store_id=1, sub=7)
    client.cookies.update(session["cookies"])

    resp = client.get("/api/me")

    assert resp.status_code == 401
    assert fake_sb.calls_for("auth_users") == []


def test_the_profile_is_read_by_auth_user_id_not_sub(client, staff_session, fake_sb):
    fake_sb.queue("auth_users", "select", [OWNER])
    session = staff_session(role="admin", store_id=1, sub=99, auth_user_id=7)
    client.cookies.update(session["cookies"])

    resp = client.get("/api/me")

    assert resp.status_code == 200
    call = fake_sb.last_call("auth_users", "select")
    assert call.filter_value("id") == 7
    assert call.filter_value("id") != 99


def test_the_profile_lookup_is_scoped_to_the_token_store(client, staff_session, fake_sb):
    """Cross-tenant read: the row must match the caller's own store."""
    fake_sb.queue("auth_users", "select", [OWNER])
    session = staff_session(role="admin", store_id=42, sub=1, auth_user_id=7)
    client.cookies.update(session["cookies"])

    resp = client.get("/api/me")

    assert resp.status_code == 200
    assert fake_sb.last_call("auth_users", "select").filter_value("store_id") == 42


def test_a_session_without_store_scope_is_refused(client, fake_sb):
    from app.utilities.auth import create_access_token

    token, _ = create_access_token({"sub": "1", "role": "admin", "auth_user_id": 7})
    client.cookies.update({"jwt": token})

    resp = client.get("/api/me")

    assert resp.status_code == 401
    assert fake_sb.calls_for("auth_users") == []


def test_no_matching_row_is_401_not_another_tenants_row(client, staff_session, fake_sb):
    fake_sb.queue("auth_users", "select", [])
    session = staff_session(role="admin", store_id=1, sub=1, auth_user_id=7)
    client.cookies.update(session["cookies"])

    resp = client.get("/api/me")

    assert resp.status_code == 401


def test_a_missing_cookie_is_refused(client, fake_sb):
    client.cookies.clear()

    resp = client.get("/api/me")

    assert resp.status_code == 401
    assert fake_sb.calls == []
