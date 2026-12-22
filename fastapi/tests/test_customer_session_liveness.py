"""A1: a customer session must not outlive the party that opened it.

Staff sessions have been re-validated against the staff row on every request
since v3.0.2, but _assert_staff_session_live returns early for any non-staff
role, so a customer session was authorized from the JWT alone for its full
1440 minute life. Checkout sets customers.is_active false and clears
tables.session_token, and nothing looked at either again.

The exploit that motivated this: a diner eats, the cashier checks the table
out, a new party is seated and opens a pending order, and the original diner
replays their own cookie and CSRF token to stage cart items and push them into
the new party's order at real prices. The kitchen cooks them and the new party
is billed.

The invariant: every customer-authenticated request re-reads the customers row
and refuses unless the row is still active, still belongs to the table the
token names, and still carries the session token the table is currently
seating.
"""

import pytest

LIVE = {
    "id": 8,
    "table_id": 4,
    "is_active": True,
    "session_token": "live-session-token",
    "table": {"session_token": "live-session-token"},
}


def _customer_row(**overrides):
    return [{**LIVE, **overrides}]


def _menu_and_order(fake_sb):
    """The reads a successful order_item create makes after the auth gate."""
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


def test_a_checked_out_diner_cannot_order_again(as_customer, fake_sb):
    """checkout_table sets is_active false on the party's customer rows."""
    fake_sb.queue("customers", "select", _customer_row(is_active=False))

    resp = as_customer("POST", "/api/order_item/create", json={
        "order_id": 3, "menu_item_id": 12, "quantity": 1,
    })

    assert resp.status_code == 401
    assert fake_sb.calls_for("order_items", "insert") == []


def test_a_stale_session_token_cannot_join_the_next_party(as_customer, fake_sb):
    """The heart of the exploit. A manual staff close clears the table's token
    without deactivating the old rows, so is_active alone would let the old
    diner in once a new party reseats the table."""
    fake_sb.queue("customers", "select", _customer_row(
        session_token="the-old-party", table={"session_token": "the-new-party"}))

    resp = as_customer("POST", "/api/order_item/create", json={
        "order_id": 3, "menu_item_id": 12, "quantity": 1,
    })

    assert resp.status_code == 401
    assert fake_sb.calls_for("order_items", "insert") == []


def test_a_freed_table_does_not_match_a_stale_cookie(as_customer, fake_sb):
    """checkout clears tables.session_token to null. Two absent tokens must
    never compare equal."""
    fake_sb.queue("customers", "select", _customer_row(
        session_token=None, table={"session_token": None}))

    resp = as_customer("POST", "/api/order_item/create", json={
        "order_id": 3, "menu_item_id": 12, "quantity": 1,
    })

    assert resp.status_code == 401


def test_a_deleted_customer_row_is_locked_out(as_customer, fake_sb):
    fake_sb.queue("customers", "select", [])

    resp = as_customer("POST", "/api/order_item/create", json={
        "order_id": 3, "menu_item_id": 12, "quantity": 1,
    })

    assert resp.status_code == 401


def test_a_token_naming_another_table_is_refused(as_customer, fake_sb):
    """table_id is a token claim, so it has to be checked against the row."""
    fake_sb.queue("customers", "select", _customer_row(table_id=99))

    resp = as_customer("POST", "/api/order_item/create", table_id=4, json={
        "order_id": 3, "menu_item_id": 12, "quantity": 1,
    })

    assert resp.status_code == 401


def test_the_liveness_read_is_store_scoped(as_customer, fake_sb):
    """A cross-tenant id must not resolve. The read carries the token's store."""
    fake_sb.queue("customers", "select", _customer_row())
    _menu_and_order(fake_sb)

    as_customer("POST", "/api/order_item/create", store_id=1, sub=8, json={
        "order_id": 3, "menu_item_id": 12, "quantity": 1,
    })

    first = fake_sb.calls_for("customers", "select")[0]
    assert first.filter_value("id") == 8
    assert first.filter_value("store_id") == 1


def test_a_live_diner_is_still_served(as_customer, fake_sb):
    fake_sb.queue("customers", "select", _customer_row())
    _menu_and_order(fake_sb)

    resp = as_customer("POST", "/api/order_item/create", json={
        "order_id": 3, "menu_item_id": 12, "quantity": 1,
    })

    assert resp.status_code == 201


@pytest.mark.parametrize("method, url, body", [
    ("POST", "/api/cart_item/qadd", {"menu_item_id": 12, "quantity": 1}),
    ("POST", "/api/order/make/0", None),
    ("GET", "/api/customer/me", None),
])
def test_every_customer_route_shares_the_gate(as_customer, fake_sb, method, url, body):
    """The cart staging call, the order placement call and the identity read
    all hang off the same dependency, so one gate covers the whole exploit
    chain rather than one route of it."""
    fake_sb.queue("customers", "select", _customer_row(is_active=False))

    kwargs = {"json": body} if body is not None else {}
    resp = as_customer(method, url, **kwargs)

    assert resp.status_code == 401
    assert fake_sb.calls_for("cart_items", "insert") == []
    assert fake_sb.calls_for("rpc:make_order", "rpc") == []
