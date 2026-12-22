"""A5: PATCH /api/order_item/{id} must not let a client price anything.

Before the fix the route wrote `add_ons` straight from the request body, the
one add-on write path that never went through _resolve_add_on_prices, and it
accepted a client-supplied `unit_price`.
"""

MENU_ITEM = {
    "id": 12,
    "add_ons": {"cheese": "20.00", "bacon": "35.00"},
    "disabled_add_ons": {"truffle": "90.00"},
}

ORDER_ITEM = {
    "id": 5,
    "order_id": 3,
    "menu_item_id": 12,
    "name": "Burger",
    "quantity": 1,
    "unit_price": "150.00",
    "add_ons": {"cheese": "20.00"},
    "notes": None,
    "kitchen_status": "preparing",
    "created_at": "2026-08-31T10:00:00+00:00",
}


def _updated(**overrides):
    return [{**ORDER_ITEM, **overrides}]


def test_client_supplied_unit_price_is_rejected(as_staff, fake_sb):
    resp = as_staff("PATCH", "/api/order_item/5", json={"unit_price": "0.01"})

    assert resp.status_code == 422
    assert fake_sb.calls == []


def test_add_on_price_comes_from_the_menu_not_the_client(as_staff, fake_sb):
    fake_sb.queue("order_items", "select", [{"menu_item_id": 12}])
    fake_sb.queue("menu_items", "select", [MENU_ITEM])
    fake_sb.queue("order_items", "update", _updated(add_ons={"cheese": "20.00"}))

    resp = as_staff("PATCH", "/api/order_item/5",
                    json={"add_ons": {"cheese": "0.00"}})

    assert resp.status_code == 200
    written = fake_sb.last_call("order_items", "update").payload
    assert written["add_ons"] == {"cheese": "20.00"}


def test_negative_add_on_price_cannot_be_written(as_staff, fake_sb):
    """The books-versus-receipt split: orders.py sums a negative in Python,
    the SQL addons_total regex scores it zero."""
    fake_sb.queue("order_items", "select", [{"menu_item_id": 12}])
    fake_sb.queue("menu_items", "select", [MENU_ITEM])
    fake_sb.queue("order_items", "update", _updated())

    resp = as_staff("PATCH", "/api/order_item/5",
                    json={"add_ons": {"cheese": "-500.00"}})

    assert resp.status_code == 200
    assert fake_sb.last_call("order_items", "update").payload["add_ons"] == {
        "cheese": "20.00"
    }


def test_unknown_add_on_is_rejected(as_staff, fake_sb):
    fake_sb.queue("order_items", "select", [{"menu_item_id": 12}])
    fake_sb.queue("menu_items", "select", [MENU_ITEM])

    resp = as_staff("PATCH", "/api/order_item/5",
                    json={"add_ons": {"gold_leaf": "1.00"}})

    assert resp.status_code == 400
    assert "gold_leaf" in resp.json()["detail"]
    assert fake_sb.calls_for("order_items", "update") == []


def test_disabled_add_on_is_rejected(as_staff, fake_sb):
    fake_sb.queue("order_items", "select", [{"menu_item_id": 12}])
    fake_sb.queue("menu_items", "select", [MENU_ITEM])

    resp = as_staff("PATCH", "/api/order_item/5",
                    json={"add_ons": {"truffle": "90.00"}})

    assert resp.status_code == 400
    assert "truffle" in resp.json()["detail"]


def test_empty_add_ons_clears_them(as_staff, fake_sb):
    """An explicit {} is a clear, not a no-op. The route tests membership in
    update_dict rather than truthiness."""
    fake_sb.queue("order_items", "select", [{"menu_item_id": 12}])
    fake_sb.queue("menu_items", "select", [MENU_ITEM])
    fake_sb.queue("order_items", "update", _updated(add_ons={}))

    resp = as_staff("PATCH", "/api/order_item/5", json={"add_ons": {}})

    assert resp.status_code == 200
    assert fake_sb.last_call("order_items", "update").payload["add_ons"] == {}


def test_quantity_only_update_passes_through_untouched(as_staff, fake_sb):
    """What the cashier checkout page actually sends."""
    fake_sb.queue("order_items", "update", _updated(quantity=3))

    resp = as_staff("PATCH", "/api/order_item/5", json={"quantity": 3})

    assert resp.status_code == 200
    written = fake_sb.last_call("order_items", "update").payload
    assert written == {"quantity": 3}
    assert fake_sb.calls_for("menu_items") == []


def test_add_ons_resolve_against_a_swapped_menu_item(as_staff, fake_sb):
    """When menu_item_id changes in the same request, add-ons price against
    the incoming item, not the row's current one."""
    other = {"id": 99, "name": "Pancake", "price": "80.00",
             "add_ons": {"syrup": "5.00"}, "disabled_add_ons": {}}
    fake_sb.queue("menu_items", "select", [other])
    fake_sb.queue("order_items", "update", _updated(menu_item_id=99))

    resp = as_staff("PATCH", "/api/order_item/5",
                    json={"menu_item_id": 99, "add_ons": {"syrup": "0.00"}})

    assert resp.status_code == 200
    written = fake_sb.last_call("order_items", "update").payload
    assert written["add_ons"] == {"syrup": "5.00"}
    assert fake_sb.calls_for("order_items", "select") == []


def test_repointed_line_takes_the_new_items_name_and_price(as_staff, fake_sb):
    """Re-scan finding: the line kept billing the old item's price under the
    old name while checkout booked performance against the new id."""
    other = {"id": 99, "name": "Pancake", "price": "80.00",
             "add_ons": {}, "disabled_add_ons": {}}
    fake_sb.queue("menu_items", "select", [other])
    fake_sb.queue("order_items", "update", _updated(menu_item_id=99))

    resp = as_staff("PATCH", "/api/order_item/5", json={"menu_item_id": 99})

    assert resp.status_code == 200
    written = fake_sb.last_call("order_items", "update").payload
    assert written["menu_item_id"] == 99
    assert written["name"] == "Pancake"
    assert written["unit_price"] == "80.00"


def test_missing_order_item_is_404_not_a_silent_write(as_staff, fake_sb):
    fake_sb.queue("order_items", "select", [])

    resp = as_staff("PATCH", "/api/order_item/5",
                    json={"add_ons": {"cheese": "20.00"}})

    assert resp.status_code == 404
    assert fake_sb.calls_for("order_items", "update") == []


def test_update_is_scoped_to_the_callers_store(as_staff, fake_sb):
    fake_sb.queue("order_items", "update", _updated())

    resp = as_staff("PATCH", "/api/order_item/5", store_id=42,
                    json={"quantity": 2})

    assert resp.status_code == 200
    assert fake_sb.last_call("order_items", "update").filter_value("store_id") == 42


def test_cashier_may_still_edit_quantity(as_staff, fake_sb):
    """The route deliberately stays on require_staff: the cashier checkout
    page PATCHes it. Guards the deviation from A5's stated fix."""
    fake_sb.queue("order_items", "update", _updated(quantity=4))

    resp = as_staff("PATCH", "/api/order_item/5", role="cashier",
                    json={"quantity": 4})

    assert resp.status_code == 200


def test_empty_body_is_rejected(as_staff, fake_sb):
    resp = as_staff("PATCH", "/api/order_item/5", json={})

    assert resp.status_code == 400
    assert fake_sb.calls == []
