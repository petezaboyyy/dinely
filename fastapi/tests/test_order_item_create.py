"""A11: a diner must not be able to create an order item pre-marked done.

kitchen_status was on the create schema, so an item could arrive already
`finished` or `cancelled`. It never appeared on the kitchen display and was
still billed in full. The kitchen sets that field through its own route.
"""


def test_kitchen_status_is_rejected_on_create(as_customer, fake_sb):
    resp = as_customer("POST", "/api/order_item/create", json={
        "order_id": 3, "menu_item_id": 12, "quantity": 1,
        "kitchen_status": "finished",
    })

    assert resp.status_code == 422
    assert fake_sb.calls_for("order_items", "insert") == []


def test_a_normal_create_still_works(as_customer, fake_sb):
    fake_sb.queue("orders", "select", [{"id": 3}])
    fake_sb.queue("menu_items", "select", [{
        "id": 12, "name": "Burger", "price": "150.00",
        "add_ons": {"cheese": "20.00"}, "disabled_add_ons": {},
    }])
    fake_sb.queue("order_items", "insert", [{
        "id": 5, "order_id": 3, "menu_item_id": 12, "name": "Burger",
        "quantity": 1, "unit_price": "150.00", "add_ons": {"cheese": "20.00"},
        "notes": None, "kitchen_status": "preparing",
        "created_at": "2026-08-31T10:00:00+00:00",
    }])

    resp = as_customer("POST", "/api/order_item/create", json={
        "order_id": 3, "menu_item_id": 12, "quantity": 1,
        "add_ons": {"cheese": "0.00"},
    })

    assert resp.status_code == 201
    written = fake_sb.last_call("order_items", "insert").payload
    assert "kitchen_status" not in written
    assert written["unit_price"] == "150.00"
    assert written["add_ons"] == {"cheese": "20.00"}


def test_the_dead_csrf_helper_is_gone():
    """A12: the single-cookie check round 1 replaced. Zero call sites, and
    leaving it in the module invites someone to wire it back up."""
    import app.utilities.auth as auth

    assert not hasattr(auth, "verify_csrf")
