"""The printed table qr_token must not land in a log.

It reached three logs. supabase-py's httpx client printed every PostgREST URL
at INFO, and the table lookup filters on qr_token in that URL. The customer
join route carried the token as a path segment, /api/qr/{qr_token}, which the
host keeps in its request log for every call. And the QR itself pointed at
/customer?token=..., so the page load a scan triggers logged it again.

Now httpx lines are redacted, the token travels in the join body, and new QR
codes carry it in the fragment, which a browser never sends.
"""

import logging

import httpx
import pytest

from app.utilities import log_redaction


def _limiter(fake_sb, allowed=True):
    fake_sb.queue("rpc:consume_rate_limit", "rpc",
                  {"allowed": allowed, "attempts": 1, "retry_after": 0})


# --- the join route ---------------------------------------------------------

def test_the_old_path_route_is_gone(client, fake_sb):
    resp = client.post("/api/qr/printed-token", json={"name": "Diner"})

    assert resp.status_code == 404
    assert fake_sb.calls_for("tables", "select") == []


def test_a_join_without_a_token_is_refused_before_any_lookup(client, fake_sb):
    resp = client.post("/api/qr", json={"name": "Diner"})

    assert resp.status_code == 422
    assert fake_sb.calls_for("rpc:consume_rate_limit") == []
    assert fake_sb.calls_for("tables", "select") == []


def test_the_table_is_looked_up_by_the_token_in_the_body(client, fake_sb):
    _limiter(fake_sb)
    fake_sb.queue("tables", "select", [])

    resp = client.post("/api/qr", json={"qr_token": "printed-token", "name": "Diner"})

    assert resp.status_code == 404
    lookup = fake_sb.last_call("tables", "select")
    assert lookup.filter_value("qr_token") == "printed-token"


# --- the httpx log line -----------------------------------------------------

def _httpx_record(url):
    """A record shaped exactly like the one httpx emits after each request."""
    return logging.LogRecord(
        "httpx", logging.INFO, __file__, 0,
        'HTTP Request: %s %s "%s %d %s"',
        ("GET", httpx.URL(url), "HTTP/2", 200, "OK"),
        None,
    )


def test_the_filter_is_installed_on_the_httpx_logger(app):
    filters = logging.getLogger("httpx").filters

    assert sum(isinstance(f, log_redaction.RedactSensitiveQueryFilter) for f in filters) == 1


@pytest.mark.parametrize("param", ["qr_token", "session_token", "join_code", "token"])
def test_a_sensitive_filter_value_is_redacted(param):
    record = _httpx_record(
        f"https://x.supabase.co/rest/v1/tables?select=%2A&{param}=eq.SECRET-VALUE&store_id=eq.1"
    )

    log_redaction.RedactSensitiveQueryFilter().filter(record)
    message = record.getMessage()

    assert "SECRET-VALUE" not in message
    assert f"{param}=[REDACTED]" in message
    assert "store_id=eq.1" in message
    assert message.endswith('"HTTP/2 200 OK"')


def test_an_ordinary_line_is_left_alone():
    url = ("https://x.supabase.co/rest/v1/staff?"
           "select=id%2Ctoken_version&id=eq.1&token_version=eq.3")
    record = _httpx_record(url)

    log_redaction.RedactSensitiveQueryFilter().filter(record)

    assert record.getMessage() == f'HTTP Request: GET {url} "HTTP/2 200 OK"'
    assert record.args is not None


def test_installing_twice_adds_one_filter():
    log_redaction.install()
    log_redaction.install()

    filters = logging.getLogger("httpx").filters
    assert sum(isinstance(f, log_redaction.RedactSensitiveQueryFilter) for f in filters) == 1


# --- the printed QR ---------------------------------------------------------

def test_the_qr_carries_the_token_in_the_fragment(as_staff, fake_sb, monkeypatch):
    from app.routers import tables

    rendered = []
    monkeypatch.setattr(tables, "render_qr_png",
                        lambda data, size: rendered.append(data) or b"png")
    fake_sb.queue("tables", "select", [{"qr_token": "printed-token-value"}])

    resp = as_staff("GET", "/api/table/4/qr.png", role="admin", sub=1)

    assert resp.status_code == 200
    assert rendered == ["http://localhost:8080/customer#token=printed-token-value"]


def test_the_unused_verify_route_is_gone(as_staff, fake_sb):
    resp = as_staff("GET", "/api/table/verify?token=printed-token-value", role="admin", sub=1)

    assert resp.status_code in (404, 405, 422)
    assert fake_sb.calls_for("tables", "select") == []
