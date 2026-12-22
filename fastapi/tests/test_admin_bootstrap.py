"""D2: the first admin must not be creatable by an anonymous caller.

POST /api/staff/setup had no auth and no CSRF, and its only gate was a
tenant-wide "does any admin exist" check with no store filter. On a fresh
deploy, before the operator finished signing up, anyone could poll
GET /api/staff/has_admin and then post setup; role was forced to admin and the
created row got store_id NULL, a tenant nobody owns.

The store now comes from the caller's own session. The OAuth callback mints
that token with auth_user_id and store_id before is_registered, which is the
same token register_merchant consumes, and an anonymous caller cannot supply
one. So the check and the insert are per store rather than per deployment, and
the race on a fresh deploy cannot be won.

The invariant: setup writes an admin only for the store the caller is already
signed in to.
"""

BODY = {
    "username": "owner",
    "password": "a-long-enough-password",
    "display_name": "Owner",
    "role": "admin",
    "is_active": True,
}


def _oauth_session(client, store_id=1, auth_user_id=3):
    """The pre-registration cookie the OAuth callback sets: a store and an
    auth user, but no role and is_registered still false."""
    from app.utilities.auth import create_access_token

    token, csrf = create_access_token({
        "sub": str(auth_user_id), "auth_user_id": auth_user_id,
        "store_id": store_id, "is_registered": False,
    })
    client.cookies.update({"jwt": token})
    return {"X-CSRF-Token": csrf, "X-Dinely-Session": "staff"}


def test_an_anonymous_caller_cannot_create_the_first_admin(client, fake_sb):
    resp = client.post("/api/staff/setup", json=BODY)

    assert resp.status_code in (401, 403)
    assert fake_sb.calls_for("staff", "insert") == []


def test_a_signed_in_operator_creates_their_own_store_admin(client, fake_sb):
    headers = _oauth_session(client, store_id=7)
    fake_sb.queue("staff", "select", [])
    fake_sb.queue("staff", "insert", [{
        "id": 1, "username": "owner", "display_name": "Owner",
        "role": "admin", "is_active": True, "store_id": 7,
    }])
    fake_sb.queue("auth_users", "update", [{"id": 3, "is_registered": True}])

    resp = client.post("/api/staff/setup", headers=headers, json=BODY)

    assert resp.status_code == 201
    written = fake_sb.last_call("staff", "insert").payload
    assert written["store_id"] == 7
    assert written["role"] == "admin"
    assert "password" not in written


def test_the_existence_check_is_scoped_to_the_callers_store(client, fake_sb):
    """Another tenant's admin must not block this tenant's setup, and must not
    be what the route consults."""
    headers = _oauth_session(client, store_id=7)
    fake_sb.queue("staff", "select", [])
    fake_sb.queue("staff", "insert", [{
        "id": 1, "username": "owner", "display_name": "Owner",
        "role": "admin", "is_active": True, "store_id": 7,
    }])
    fake_sb.queue("auth_users", "update", [{"id": 3, "is_registered": True}])

    client.post("/api/staff/setup", headers=headers, json=BODY)

    check = fake_sb.calls_for("staff", "select")[0]
    assert check.filter_value("store_id") == 7
    assert check.filter_value("role") == "admin"


def test_a_second_admin_for_the_same_store_is_refused(client, fake_sb):
    headers = _oauth_session(client, store_id=7)
    fake_sb.queue("staff", "select", [{"id": 1}])

    resp = client.post("/api/staff/setup", headers=headers, json=BODY)

    assert resp.status_code == 403
    assert fake_sb.calls_for("staff", "insert") == []


def test_setup_now_needs_a_csrf_header(client, fake_sb):
    """It authenticates by cookie now, so leaving it in the middleware's
    exclusion list would have made it forgeable from another origin."""
    _oauth_session(client)

    resp = client.post("/api/staff/setup", headers={"X-Dinely-Session": "staff"}, json=BODY)

    assert resp.status_code == 403
    assert fake_sb.calls_for("staff", "insert") == []


def test_has_admin_is_scoped_when_a_session_is_present(client, fake_sb):
    headers = _oauth_session(client, store_id=7)
    fake_sb.queue("staff", "select", [{"id": 1}])

    resp = client.get("/api/staff/has_admin", headers=headers)

    assert resp.status_code == 200
    assert resp.json() == {"has_admin": True}
    assert fake_sb.last_call("staff", "select").filter_value("store_id") == 7


def test_has_admin_still_answers_the_first_run_page(client, fake_sb):
    """The setup screen calls this before anyone has signed in, so it stays
    anonymous. Without a session it is the same deployment-wide boolean it has
    always been, which says only whether the deployment was ever set up."""
    fake_sb.queue("staff", "select", [])

    resp = client.get("/api/staff/has_admin")

    assert resp.status_code == 200
    assert resp.json() == {"has_admin": False}
    assert fake_sb.last_call("staff", "select").filter_value("store_id") is None


def test_the_owner_is_marked_registered(client, fake_sb):
    """get_owner_staff_id resolves the owner only through an auth_users row
    with is_registered true. Without this write a store bootstrapped here has
    no owner at all, and every owner guard in staff.py silently stops firing."""
    headers = _oauth_session(client, store_id=7, auth_user_id=3)
    fake_sb.queue("staff", "select", [])
    fake_sb.queue("staff", "insert", [{
        "id": 1, "username": "owner", "display_name": "Owner",
        "role": "admin", "is_active": True, "store_id": 7,
    }])
    fake_sb.queue("auth_users", "update", [{"id": 3, "is_registered": True}])

    resp = client.post("/api/staff/setup", headers=headers, json=BODY)

    assert resp.status_code == 201
    write = fake_sb.last_call("auth_users", "update")
    assert write.payload == {"is_registered": True}
    assert write.filter_value("id") == 3
    assert write.filter_value("store_id") == 7


def test_a_diner_cannot_bootstrap_the_restaurant_they_are_sitting_in(as_customer, fake_sb):
    """A customer session carries the store_id of the table they scanned, and
    get_jwt_payload hands any role through, so the store_id check alone was not
    enough: the moment a store had no admin row, a seated diner could make
    themselves one."""
    resp = as_customer("POST", "/api/staff/setup", store_id=7, json=BODY)

    assert resp.status_code == 403
    assert fake_sb.calls_for("staff", "insert") == []


def test_register_is_no_longer_exempt_from_csrf(client, fake_sb):
    """Its sibling /api/staff/setup was taken out of the exclusion list; this
    route authenticates by the same cookie through the same dependency and
    creates an admin the same way."""
    _oauth_session(client)

    resp = client.post("/api/auth/register",
                       headers={"X-Dinely-Session": "staff"},
                       json={"username": "owner", "password": "a-long-password",
                             "display_name": "Owner"})

    assert resp.status_code == 403
    assert fake_sb.calls_for("rpc:register_merchant", "rpc") == []
