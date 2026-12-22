"""A2: a diner must not be able to add lines to an order they already paid.

POST /api/order_item/create matched the order on id, store_id and customer_id
with no status predicate. A diner who had paid could replay the call with their
now-paid order_id. The row is inserted with a server-side unit_price and no
kitchen_status, so it never appears on the kitchen display, which filters
kitchen_status='preparing', but it does appear in GET /api/order/history and in
any receipt or dispute reprint, which then no longer reconciles against
daily_business_stats.

The invariant: the order the line is appended to must still be pending.
"""


def test_a_paid_order_takes_no_new_lines(as_customer, fake_sb):
    """PostgREST applies the status filter, so a paid order simply does not
    come back and the route answers 400."""
    fake_sb.queue("orders", "select", [])

    resp = as_customer("POST", "/api/order_item/create", json={
        "order_id": 3, "menu_item_id": 12, "quantity": 1,
    })

    assert resp.status_code == 400
    assert fake_sb.calls_for("order_items", "insert") == []


def test_the_order_lookup_asks_for_a_pending_order(as_customer, fake_sb):
    """The filter has to be on the query itself. Reading the status back and
    comparing in Python would still let a race through."""
    fake_sb.queue("orders", "select", [{"id": 3}])
    fake_sb.queue("menu_items", "select", [{
        "id": 12, "name": "Burger", "price": "150.00",
        "add_ons": {}, "disabled_add_ons": {},
    }])
    fake_sb.queue("order_items", "insert", [{
        "id": 5, "order_id": 3, "menu_item_id": 12, "name": "Burger",
        "quantity": 1, "unit_price": "150.00", "add_ons": {}, "notes": None,
        "kitchen_status": "preparing", "created_at": "2026-08-31T10:00:00+00:00",
    }])

    resp = as_customer("POST", "/api/order_item/create", json={
        "order_id": 3, "menu_item_id": 12, "quantity": 1,
    })

    assert resp.status_code == 201
    lookup = fake_sb.calls_for("orders", "select")[0]
    assert lookup.filter_value("status") == "pending"
    assert lookup.filter_value("customer_id") == 8
    assert lookup.filter_value("store_id") == 1
