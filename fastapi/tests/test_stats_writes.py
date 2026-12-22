"""A6: the financial record must not be writable from a request body.

Both /make routes accepted client-supplied totals under require_staff, which
admits kitchen and cashier, and upsert_business_stats *adds* what it is given.
The frontend never called either route. The only legitimate writer is
checkout_table, which computes revenue server-side.
"""

import pytest


@pytest.mark.parametrize(
    "url, body",
    [
        ("/api/daily_business_stats/make", {"total_revenue": "-50000.00", "total_orders": 0}),
        ("/api/daily_item_performance/make", {"menu_item_id": 1, "quantity_sold": 5}),
    ],
)
def test_make_routes_are_gone(as_staff, fake_sb, url, body):
    resp = as_staff("POST", url, role="kitchen", json=body)

    assert resp.status_code == 404
    assert fake_sb.calls == []


def test_no_route_writes_business_stats_from_a_body(app):
    """Nothing may reach upsert_business_stats from a client payload again."""
    posts = {
        route.path
        for route in app.routes
        if "POST" in getattr(route, "methods", set())
        and route.path.startswith("/api/daily_")
    }
    assert posts == set()


def test_checkout_rejects_an_unbounded_customer_count(as_staff, fake_sb):
    """num_of_customer accumulates into daily_business_stats.total_customers."""
    resp = as_staff("POST", "/api/order/checkout/4?num_of_customer=999999999")

    assert resp.status_code == 422
    assert fake_sb.calls == []


def test_checkout_rejects_a_negative_customer_count(as_staff, fake_sb):
    resp = as_staff("POST", "/api/order/checkout/4?num_of_customer=-500")

    assert resp.status_code == 422
    assert fake_sb.calls == []


def test_checkout_accepts_a_real_party_size(as_staff, fake_sb):
    fake_sb.queue("rpc:checkout_table", "rpc", {"ok": True})

    resp = as_staff("POST", "/api/order/checkout/4?num_of_customer=1&payment_method=cash")

    assert resp.status_code == 200
    assert fake_sb.last_call("rpc:checkout_table").payload["p_num_customers"] == 1
