"""Follow-ups from the checklist run over the A5 to A12 work.

Item 9, no enum validation: PATCH /api/order_item/status/{id} took the new
status as a free-form string and wrote it straight to a column whose only
guard was a database check constraint.

Plus one regression the A9 liveness check introduced: a staff cookie that
decodes but names a dead account must not shadow a usable customer session.
"""

import pytest

ITEM = {
    "id": 5, "order_id": 3, "menu_item_id": 12, "name": "Burger",
    "quantity": 1, "unit_price": "150.00", "add_ons": {}, "notes": None,
    "kitchen_status": "finished", "created_at": "2026-08-31T10:00:00+00:00",
}


@pytest.mark.parametrize("bad", ["done", "FINISHED; drop table", "", "0"])
def test_a_free_form_kitchen_status_is_refused(as_staff, fake_sb, bad):
    resp = as_staff("PATCH", f"/api/order_item/status/5?updated_status={bad}")

    assert resp.status_code == 422
    assert fake_sb.calls_for("order_items", "update") == []


def test_a_valid_kitchen_status_still_works(as_staff, fake_sb):
    fake_sb.queue("order_items", "update", [ITEM])

    resp = as_staff("PATCH", "/api/order_item/status/5?updated_status=finished",
                    role="kitchen")

    assert resp.status_code == 200
    assert fake_sb.last_call("order_items", "update").payload == {
        "kitchen_status": "finished"
    }


def test_a_stale_staff_cookie_does_not_block_a_customer_session(client, fake_sb):
    """A diner scanning a QR on a device that still holds a fired employee's
    cookie must still be served."""
    from app.utilities.auth import create_access_token

    dead_staff, _ = create_access_token({"sub": "7", "role": "cashier", "store_id": 1})
    customer, _ = create_access_token({
        "sub": "8", "role": "customer", "store_id": 1, "table_id": 4,
    })
    client.cookies.update({"jwt": dead_staff, "jwt_customer": customer})
    fake_sb.queue("staff", "select", [])          # the staff account is gone
    fake_sb.queue("orders", "select", [{"id": 3, "table_id": 4, "session_token": "s"}])
    fake_sb.queue("customers", "select", [{"session_token": "s"}])
    fake_sb.queue("order_items", "select", [])

    resp = client.get("/api/order_item/get_order/3")

    assert resp.status_code == 200


def test_a_stale_staff_cookie_alone_still_reports_why(client, fake_sb):
    from app.utilities.auth import create_access_token

    dead_staff, _ = create_access_token({"sub": "7", "role": "cashier", "store_id": 1})
    client.cookies.update({"jwt": dead_staff})
    fake_sb.queue("staff", "select", [])

    resp = client.get("/api/order_item/get_order/3")

    assert resp.status_code == 401
    assert "no longer exists" in resp.json()["detail"]
