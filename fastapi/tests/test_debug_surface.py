"""The debug surface is gone.

POST /api/debug/init created a whole debug tenant (store, admin staff row,
table, auth user) in whatever database the backend pointed at, and the
/api/setcookie_* routes minted admin and customer cookies for anonymous
callers. Local development reads and writes the live project, so one click on
the login page's Debugger button wrote into production and, by adding a second
"admin" username, broke bare-username admin login. All of it was removed,
DEBUG_MODE with it; these tests keep it from coming back.
"""

import pytest


@pytest.mark.parametrize("method, url", [
    ("GET", "/api/debug/config"),
    ("POST", "/api/debug/init"),
    ("GET", "/api/debug/table"),
    ("GET", "/api/setcookie_token"),
    ("GET", "/api/setcookie_customer_token"),
])
def test_no_debug_route_answers(client, fake_sb, method, url):
    resp = client.request(method, url)

    # A POST without a session is stopped by the CSRF middleware (401) now
    # that /api/debug is no longer exempt; everything else is simply unrouted.
    assert resp.status_code in (401, 404, 405)
    assert fake_sb.calls == []
    assert "jwt" not in resp.cookies
    assert "jwt_customer" not in resp.cookies


def test_no_debug_setting_or_gate_is_left():
    import app.config as config

    assert "debug_mode" not in config.Settings.model_fields
    assert not hasattr(config, "debug_enabled")
