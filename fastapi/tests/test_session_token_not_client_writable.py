"""C3: no staff role may rewrite a session token from a request body.

OrderUpdate.session_token, TableUpdate.session_token and
CustomerUpdate.session_token/token were all client-writable through
require_staff and require_admin routes, and session_token is the value every
customer-scoping check compares against. Rewriting it detaches a diner from
their own order, or attaches another party's order to a live session.

The tokens are minted at QR login and cleared at checkout or by the FREE
transition. Nothing legitimate sets them from a body, so the fields are gone
from the update schemas and the schemas forbid extras, which turns an attempt
into a 422 rather than a silently dropped field.

The invariant: an update body that names a session token is refused, and no
write reaches the database.
"""

import pytest

TABLE = {
    "id": 4, "number": 4, "status": "preparing", "session_token": "the-live-party",
    "session_started_at": None, "number_of_seats": 4, "location": "Zone A",
    "store_id": 1, "qr_token": "printed-token", "join_code": "ABCDEFGH",
    "updated_at": "2026-08-31T10:00:00+00:00",
}

ORDER = {
    "id": 3, "table_id": 4, "session_token": "the-live-party", "customer_id": 8,
    "customer_name": "Diner", "status": "pending", "is_paid": False,
    "store_id": 1, "created_at": "2026-08-31T10:00:00+00:00",
    "updated_at": "2026-08-31T10:00:00+00:00",
}


@pytest.mark.parametrize("url, role, body", [
    ("/api/table/4", "admin", {"session_token": "stolen"}),
    ("/api/order/3", "admin", {"session_token": "stolen"}),
    ("/api/customer/8", "admin", {"session_token": "stolen"}),
    ("/api/customer/8", "admin", {"token": "stolen"}),
    ("/api/table/4", "cashier", {"session_token": "stolen"}),
])
def test_a_session_token_in_the_body_is_refused(as_staff, fake_sb, url, role, body):
    resp = as_staff("PATCH", url, role=role, sub=1, json=body)

    assert resp.status_code == 422
    assert fake_sb.calls_for("tables", "update") == []
    assert fake_sb.calls_for("orders", "update") == []
    assert fake_sb.calls_for("customers", "update") == []


def test_a_normal_table_update_still_works(as_staff, fake_sb):
    fake_sb.queue("tables", "select", [{"status": "preparing"}])
    fake_sb.queue("tables", "update", [{**TABLE, "location": "Zone B"}])

    resp = as_staff("PATCH", "/api/table/4", role="admin", sub=1,
                    json={"location": "Zone B"})

    assert resp.status_code == 200
    assert "session_token" not in fake_sb.last_call("tables", "update").payload


def test_the_free_transition_still_clears_the_session_server_side(as_staff, fake_sb):
    """Dropping the field from the schema must not disturb the one place that
    legitimately writes it, which the route does itself."""
    fake_sb.queue("tables", "select", [{"status": "preparing"}])
    fake_sb.queue("tables", "update", [{**TABLE, "status": "free", "session_token": None}])

    resp = as_staff("PATCH", "/api/table/4", role="admin", sub=1,
                    json={"status": "free"})

    assert resp.status_code == 200
    written = fake_sb.last_call("tables", "update").payload
    assert written["session_token"] is None
    assert written["join_code"] is None
    assert written["session_started_at"] is None
