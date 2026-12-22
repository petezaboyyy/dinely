"""F: guessing a password or a join code must cost the attacker time.

Neither POST /api/login/local nor POST /api/qr/{qr_token} had any rate
limiting, lockout or backoff. Staff passwords could be guessed at full request
rate, and the 8 character join code could be attacked in parallel against a
printed, public qr_token to join a seated party's session. The comment on
generate_join_code() rested that code's security on its size "because there is
no rate limiting in front of the login route".

The counter has to be shared state. The API runs on Vercel, where a request may
land on any instance and instances come and go, so an in-process counter would
reset constantly and be outrun by opening parallel connections: a control that
looks like one without being one. It lives in the project's own Postgres,
through consume_rate_limit from migration 0012, which adds no service and no
dependency.

The invariant: every attempt on either route is counted before any credential
is examined, the identifiers are hashed rather than stored, and a limiter that
cannot be reached does not take the site down with it.
"""

import pytest

from app.utilities.rate_limit import bucket, client_ip

CREDENTIALS = {"username": "admin", "password": "guess-number-one"}


def _limiter(fake_sb, allowed, retry_after=42):
    fake_sb.queue("rpc:consume_rate_limit", "rpc",
                  {"allowed": allowed, "attempts": 1, "retry_after": retry_after})


def test_a_throttled_login_never_reaches_the_password_check(client, fake_sb):
    _limiter(fake_sb, allowed=False)

    resp = client.post("/api/login/local", json=CREDENTIALS)

    assert resp.status_code == 429
    assert resp.headers["retry-after"] == "42"
    assert fake_sb.calls_for("staff", "select") == []


def test_a_throttled_qr_join_never_reaches_the_code_check(client, fake_sb):
    _limiter(fake_sb, allowed=False)

    resp = client.post("/api/qr", json={"qr_token": "printed-token", "name": "Diner", "join_code": "ABCDEFGH"})

    assert resp.status_code == 429
    assert fake_sb.calls_for("tables", "select") == []


def test_an_allowed_login_proceeds(client, fake_sb):
    _limiter(fake_sb, allowed=True)
    fake_sb.queue("staff", "select", [])

    resp = client.post("/api/login/local", json=CREDENTIALS)

    assert resp.status_code == 401


def test_the_login_is_counted_against_the_username_and_the_address(client, fake_sb):
    _limiter(fake_sb, allowed=True)
    fake_sb.queue("staff", "select", [])

    client.post("/api/login/local", json=CREDENTIALS,
                headers={"X-Forwarded-For": "203.0.113.9, 70.41.3.18"})

    buckets = [call.payload["p_bucket"] for call in fake_sb.calls_for("rpc:consume_rate_limit")]
    assert buckets == [bucket("login", "admin", ""), bucket("login-ip", "203.0.113.9")]


def test_the_qr_join_is_counted_against_the_token_and_the_address(client, fake_sb):
    _limiter(fake_sb, allowed=True)
    fake_sb.queue("tables", "select", [])

    client.post("/api/qr", json={"qr_token": "printed-token", "name": "Diner"},
                headers={"X-Forwarded-For": "203.0.113.9"})

    buckets = [call.payload["p_bucket"] for call in fake_sb.calls_for("rpc:consume_rate_limit")]
    assert buckets == [bucket("qr", "printed-token"), bucket("qr-ip", "203.0.113.9")]


@pytest.mark.parametrize("secret", ["admin", "printed-token", "203.0.113.9"])
def test_the_stored_key_does_not_carry_the_identifier(secret):
    """The table would otherwise become a list of usernames, printed table
    tokens and addresses that anyone with read access could harvest."""
    key = bucket("login", secret)

    assert secret not in key
    assert len(key.split(":")[1]) == 64


def test_two_identifiers_do_not_collide():
    assert bucket("login", "a", "b") != bucket("login", "ab", "")


@pytest.mark.asyncio
async def test_an_unreachable_limiter_does_not_lock_everyone_out(caplog):
    """The same database serves the route's own query, so an error here almost
    always means the request was going to fail anyway. Refusing every login
    because the counter is unreachable turns a blip into an outage."""
    from app.utilities.rate_limit import enforce_rate_limit

    class _Broken:
        def rpc(self, name, params=None):
            raise RuntimeError("connection reset")

    with caplog.at_level("ERROR", logger="app.utilities.rate_limit"):
        await enforce_rate_limit(_Broken(), bucket("login", "admin"), 10, 900)

    assert any("Rate limiter unavailable" in record.getMessage() for record in caplog.records)


@pytest.mark.asyncio
async def test_the_failure_log_does_not_name_the_bucket(caplog):
    """The bucket is a hash of the identifier, but logging the whole key still
    pins a specific account or table to a log line. Only the kind is logged."""
    from app.utilities.rate_limit import enforce_rate_limit

    class _Broken:
        def rpc(self, name, params=None):
            raise RuntimeError("connection reset")

    key = bucket("login", "admin")
    with caplog.at_level("ERROR", logger="app.utilities.rate_limit"):
        await enforce_rate_limit(_Broken(), key, 10, 900)

    assert all(key not in record.getMessage() for record in caplog.records)


def test_the_address_falls_back_when_no_proxy_header_is_present():
    class _Request:
        headers = {}
        client = type("_C", (), {"host": "198.51.100.4"})()

    assert client_ip(_Request()) == "198.51.100.4"
