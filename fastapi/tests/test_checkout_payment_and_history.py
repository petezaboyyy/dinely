"""Checkout records the payment method, and the kitchen history shows what the
kitchen finished.

POST /api/order/checkout/{table_id} took only num_of_customer. The cashier's
cash/card/QR choice never left the browser, and the page hard-coded the guest
count to 1. The method is now a validated query parameter passed to
checkout_table next to the guest count.

GET /api/order/history listed only paid orders, so an order the kitchen had
just finished stayed off the kitchen's own history until the table paid. It now
lists recent orders whose live items are all finished, paid or not, and never a
cancelled one.
"""

import pytest


@pytest.mark.parametrize("method", ["bitcoin", "CASH", "", "cash;drop"])
def test_checkout_refuses_an_unknown_payment_method(as_staff, fake_sb, method):
    resp = as_staff("POST", f"/api/order/checkout/4?num_of_customer=2&payment_method={method}")

    assert resp.status_code == 422
    assert fake_sb.calls == []


def test_checkout_requires_a_payment_method(as_staff, fake_sb):
    resp = as_staff("POST", "/api/order/checkout/4?num_of_customer=2")

    assert resp.status_code == 422
    assert fake_sb.calls == []


@pytest.mark.parametrize("method", ["cash", "card", "qr"])
def test_checkout_passes_method_and_guest_count_to_the_rpc(as_staff, fake_sb, method):
    fake_sb.queue("rpc:checkout_table", "rpc",
                  {"message": "Checkout successfully", "order_number": 3, "payment_method": method})

    resp = as_staff("POST", f"/api/order/checkout/4?num_of_customer=3&payment_method={method}")

    assert resp.status_code == 200
    assert resp.json()["payment_method"] == method
    params = fake_sb.last_call("rpc:checkout_table").payload
    assert params == {
        "p_table_id": 4,
        "p_num_customers": 3,
        "p_store_id": 1,
        "p_payment_method": method,
    }


def _order(order_id, status, *kitchen_statuses, **extra):
    return {
        "id": order_id,
        "table_id": 4,
        "session_token": "abc",
        "customer_id": 8,
        "customer_name": "Diner",
        "status": status,
        "created_at": "2026-10-04T10:00:00+00:00",
        "updated_at": "2026-10-04T10:00:00+00:00",
        "is_paid": status == "paid",
        "order_number": 3 if status == "paid" else None,
        "order_items": [
            {
                "id": order_id * 100 + n,
                "menu_item_id": 12,
                "name": "Burger",
                "quantity": 1,
                "unit_price": "150.00",
                "add_ons": {},
                "notes": None,
                "kitchen_status": kitchen_status,
                "created_at": "2026-10-04T10:00:00+00:00",
            }
            for n, kitchen_status in enumerate(kitchen_statuses)
        ],
        **extra,
    }


def test_history_lists_finished_orders_paid_or_not(as_staff, fake_sb):
    fake_sb.queue("orders", "select", [
        _order(1, "pending", "finished", "finished"),
        _order(2, "pending", "finished", "preparing"),
        _order(3, "paid", "finished", "cancelled", payment_method="card"),
        _order(4, "pending", "cancelled"),
        _order(5, "pending"),
        _order(6, "paid", "finished"),
    ])

    resp = as_staff("GET", "/api/order/history", role="kitchen")

    assert resp.status_code == 200
    body = resp.json()
    # Newest first is the query's order; the route keeps it.
    assert [o["id"] for o in body] == [1, 3, 6]
    assert body[0]["status"] == "pending" and body[0]["order_number"] is None
    assert body[1]["payment_method"] == "card"
    # Orders paid before 0016 carry no method at all.
    assert body[2]["payment_method"] is None


def test_history_query_is_store_scoped_and_not_paid_only(as_staff, fake_sb):
    fake_sb.queue("orders", "select", [])

    resp = as_staff("GET", "/api/order/history", role="kitchen", store_id=1)

    assert resp.status_code == 200
    query = fake_sb.last_call("orders", "select")
    assert query.filter_value("store_id") == 1
    assert ("neq", "status", "cancelled") in query.filters
    assert ("eq", "status", "paid") not in query.filters


def test_history_returns_at_most_ten(as_staff, fake_sb):
    fake_sb.queue("orders", "select", [
        _order(n, "paid", "finished") for n in range(1, 16)
    ])

    resp = as_staff("GET", "/api/order/history", role="kitchen")

    assert resp.status_code == 200
    assert [o["id"] for o in resp.json()] == list(range(1, 11))
