"""Statistics keep the name an item was sold under.

daily_item_performance.item_name (migration 0017) is filled at checkout from
order_items.name, so renaming a menu item does not relabel past days. The
API has to pass that column (and menu_item_id, which the statistics page
groups by) through its response model, or the page falls back to the live
menu name again.
"""


def test_item_performance_returns_the_sold_name_and_item_id(as_staff, fake_sb):
    fake_sb.queue("daily_item_performance", "select", [{
        "date": "2026-10-04",
        "store_id": 1,
        "menu_item_id": 5,
        "quantity_sold": 2,
        "gross_revenue": "1860.00",
        "item_name": "Ribeye Steak",
        "menu_item": {"id": 5, "name": "Ribeye Steak 300g", "price": "990.00",
                      "store_id": 1, "available": True},
    }])

    resp = as_staff("GET", "/api/daily_item_performance/all", role="admin")

    assert resp.status_code == 200
    row = resp.json()[0]
    assert row["item_name"] == "Ribeye Steak"
    assert row["menu_item_id"] == 5
    # The live menu row is still there for anything that wants it; the page
    # reads item_name first.
    assert row["menu_item"]["name"] == "Ribeye Steak 300g"
