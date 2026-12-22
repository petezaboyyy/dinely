"""A7: payment state must not be settable by mass assignment.

PATCH /api/order/{id} exposed status and is_paid under require_staff, so a
cashier could flip an order to paid without calling checkout. The order left
every pending view, upsert_business_stats never ran, and the sale still
appeared in /api/order/history as a normal paid order.
"""

ORDER = {
    "id": 3,
    "table_id": 4,
    "customer_id": 8,
    "customer_name": "Walk-in",
    "status": "pending",
    "is_paid": False,
    "session_token": "abc",
    "created_at": "2026-08-31T10:00:00+00:00",
    "updated_at": "2026-08-31T10:00:00+00:00",
}


def test_status_cannot_be_set_by_mass_assignment(as_staff, fake_sb):
    resp = as_staff("PATCH", "/api/order/3", json={"status": "paid"})

    assert resp.status_code == 422
    assert fake_sb.calls == []


def test_is_paid_cannot_be_set_by_mass_assignment(as_staff, fake_sb):
    resp = as_staff("PATCH", "/api/order/3", json={"is_paid": True})

    assert resp.status_code == 422
    assert fake_sb.calls == []


def test_the_full_unbooked_payment_payload_is_rejected(as_staff, fake_sb):
    """The exact bypass: paid and out of the pending views, never booked."""
    resp = as_staff("PATCH", "/api/order/3", role="cashier",
                    json={"status": "paid", "is_paid": True})

    assert resp.status_code == 422
    assert fake_sb.calls_for("orders", "update") == []


def test_a_legitimate_field_still_updates(as_staff, fake_sb):
    fake_sb.queue("customers", "select", [{"id": 8}])
    fake_sb.queue("orders", "update", [{**ORDER, "customer_name": "Table 4"}])

    resp = as_staff("PATCH", "/api/order/3",
                    json={"customer_name": "Table 4", "customer_id": 8})

    assert resp.status_code == 200
    written = fake_sb.last_call("orders", "update").payload
    assert written["customer_name"] == "Table 4"
    assert "status" not in written
    assert "is_paid" not in written
