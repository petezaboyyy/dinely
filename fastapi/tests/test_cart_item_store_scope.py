"""Re-scan finding: the quick add and quick minus cart writes carried no store_id.

The row id came from a store-scoped read, so nothing was reachable across
tenants, but the write itself was scoped by id alone: the pattern tables.py
warns about. Each write now carries the caller's store as well.
"""

CART_ROW = {"id": 31, "customer_id": 8, "menu_item_id": 12, "quantity": 2, "store_id": 5}


def test_quick_add_increment_is_scoped_to_the_store(as_customer, fake_sb):
    fake_sb.queue("menu_items", "select", [{"id": 12}])
    fake_sb.queue("cart_items", "select", [CART_ROW])
    fake_sb.queue("cart_items", "update", [{**CART_ROW, "quantity": 3}])

    resp = as_customer("POST", "/api/cart_item/qadd", store_id=5,
                       json={"customer_id": 8, "menu_item_id": 12})

    assert resp.status_code == 200
    assert fake_sb.last_call("cart_items", "update").filter_value("store_id") == 5


def test_quick_minus_decrement_is_scoped_to_the_store(as_customer, fake_sb):
    fake_sb.queue("cart_items", "select", [CART_ROW])
    fake_sb.queue("cart_items", "update", [{**CART_ROW, "quantity": 1}])

    resp = as_customer("POST", "/api/cart_item/qminus", store_id=5,
                       json={"customer_id": 8, "menu_item_id": 12})

    assert resp.status_code == 200
    assert fake_sb.last_call("cart_items", "update").filter_value("store_id") == 5


def test_quick_minus_delete_is_scoped_to_the_store(as_customer, fake_sb):
    fake_sb.queue("cart_items", "select", [{**CART_ROW, "quantity": 1}])
    fake_sb.queue("cart_items", "delete", [CART_ROW])

    resp = as_customer("POST", "/api/cart_item/qminus", store_id=5,
                       json={"customer_id": 8, "menu_item_id": 12})

    assert resp.status_code == 204
    assert fake_sb.last_call("cart_items", "delete").filter_value("store_id") == 5
