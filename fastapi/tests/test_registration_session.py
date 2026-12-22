"""The token shape the A9 liveness check must leave alone.

The OAuth callback mints a session before registration whose `sub` is an
auth_users id and which carries no role at all. If the per-request staff check
applied to it, it would look that id up in `staff` and refuse, breaking the
only route that turns an OAuth user into a merchant. This is the one issuance
path with no coverage elsewhere in the suite.
"""


def _pre_registration_session(client):
    from app.utilities.auth import create_access_token

    token, csrf = create_access_token({
        "sub": "3", "auth_user_id": 3, "store_id": 1,
        "is_registered": False, "email": "owner@example.test",
    })
    client.cookies.update({"jwt": token})
    return {"X-CSRF-Token": csrf, "X-Dinely-Session": "staff"}


def test_a_role_less_oauth_token_still_reaches_registration(client, fake_sb):
    headers = _pre_registration_session(client)
    fake_sb.queue("auth_users", "select", [{"id": 3, "store_id": 1, "is_registered": False}])
    fake_sb.queue("rpc:register_merchant", "rpc", {
        "id": 11, "username": "owner", "token_version": 0,
    })

    resp = client.post("/api/auth/register", headers=headers, json={
        "username": "owner", "password": "a-long-password", "display_name": "Owner",
    })

    assert resp.status_code == 200
    # The staff table must not be consulted for a token that has no staff row.
    assert fake_sb.calls_for("staff") == []
    assert fake_sb.auth_calls == []


def test_the_new_merchant_session_carries_the_revocation_counter(client, fake_sb):
    headers = _pre_registration_session(client)
    fake_sb.queue("auth_users", "select", [{"id": 3, "store_id": 1, "is_registered": False}])
    fake_sb.queue("rpc:register_merchant", "rpc", {
        "id": 11, "username": "owner", "token_version": 0,
    })

    resp = client.post("/api/auth/register", headers=headers, json={
        "username": "owner", "password": "a-long-password", "display_name": "Owner",
    })

    assert resp.status_code == 200

    import jwt as pyjwt
    from app.utilities.auth import SECRET_KEY, ALGORITHM

    # Read the cookie off the response: the jar still holds the pre-registration
    # one too, and asking it for "jwt" is ambiguous.
    issued = resp.cookies["jwt"]
    claims = pyjwt.decode(issued, SECRET_KEY, algorithms=[ALGORITHM])
    assert claims["role"] == "admin"
    assert claims["token_version"] == 0
    assert claims["sub"] == "11"


def test_the_session_route_accepts_a_role_less_token(client, fake_sb):
    """GET /api/session reads the same pre-registration token."""
    headers = _pre_registration_session(client)

    resp = client.get("/api/session", headers=headers)

    assert resp.status_code == 200
    assert fake_sb.calls_for("staff") == []
