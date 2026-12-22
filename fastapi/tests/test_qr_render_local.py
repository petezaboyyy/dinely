"""C2: a table's QR token must not be handed to a third party to render.

Every QR preview built an api.qrserver.com URL with the printed qr_token in
the query string, so each token sat in that service's access logs beside the
store's own origin. Anyone reading such a log holds a token, and a token opens
a session on a free table.

The replacement renders the code from the backend, using the qrcode and Pillow
packages already in requirements.txt. Two properties matter as much as moving
the rendering: the caller names the table by id so the token never appears in a
URL the browser or a proxy can log, and the route is staff-only and
store-scoped, because the rendered image is the token in another encoding.
"""

TABLE_ROW = [{"qr_token": "printed-token-value"}]


def test_the_image_is_a_png(as_staff, fake_sb):
    fake_sb.queue("tables", "select", TABLE_ROW)

    resp = as_staff("GET", "/api/table/4/qr.png", role="admin", sub=1)

    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert resp.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_the_token_is_not_in_the_request_or_the_headers(as_staff, fake_sb):
    """The whole point of the change: nothing outside the response body sees
    the token, and the response body is a bitmap rather than text."""
    fake_sb.queue("tables", "select", TABLE_ROW)

    resp = as_staff("GET", "/api/table/4/qr.png", role="admin", sub=1)

    assert "printed-token-value" not in str(resp.request.url)
    assert all("printed-token-value" not in value for value in resp.headers.values())


def test_the_lookup_is_store_scoped(as_staff, fake_sb):
    fake_sb.queue("tables", "select", TABLE_ROW)

    as_staff("GET", "/api/table/4/qr.png", role="admin", store_id=1, sub=1)

    call = fake_sb.last_call("tables", "select")
    assert call.filter_value("id") == 4
    assert call.filter_value("store_id") == 1


def test_a_table_in_another_store_is_not_found(as_staff, fake_sb):
    fake_sb.queue("tables", "select", [])

    resp = as_staff("GET", "/api/table/4/qr.png", role="admin", sub=1)

    assert resp.status_code == 404


def test_an_anonymous_caller_gets_nothing(client, fake_sb):
    resp = client.get("/api/table/4/qr.png")

    assert resp.status_code == 401
    assert fake_sb.calls_for("tables", "select") == []


def test_a_customer_session_gets_nothing(as_customer, fake_sb):
    resp = as_customer("GET", "/api/table/4/qr.png")

    assert resp.status_code == 403
    assert fake_sb.calls_for("tables", "select") == []


def test_the_image_is_not_cached_by_a_shared_cache(as_staff, fake_sb):
    fake_sb.queue("tables", "select", TABLE_ROW)

    resp = as_staff("GET", "/api/table/4/qr.png", role="admin", sub=1)

    assert "no-store" in resp.headers["cache-control"]


def test_the_encoded_origin_comes_from_the_allowed_list(as_staff, fake_sb):
    """A client-supplied base would turn this route into a service for minting
    a QR that carries a real table token to somebody else's site."""
    from app.config import settings
    from app.routers.tables import _customer_entry_base

    class _Request:
        def __init__(self, referer):
            self.headers = {"referer": referer} if referer else {}

    allowed = settings.allowed_origins[0]

    assert _customer_entry_base(_Request("https://evil.test/anything")) == allowed
    assert _customer_entry_base(_Request(None)) == allowed
    assert _customer_entry_base(_Request(f"{allowed}/staff/tables")) == allowed
