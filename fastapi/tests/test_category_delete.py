"""Deleting a category whose only items are deleted ones.

Menu items are soft deleted and keep their category_id, so the category's
foreign key used to refuse the delete and the admin saw "Invalid request".
The route now detaches those deleted items first.
"""


def test_deleted_items_are_detached_before_the_category_is_dropped(as_staff, fake_sb):
    fake_sb.queue("categories", "select", [{"id": 2, "name": "Raw Food"}])
    fake_sb.queue("menu_items", "select", [])
    fake_sb.queue("menu_items", "update", [{"id": 1, "category_id": None}])
    fake_sb.queue("categories", "delete", [{"id": 2}])

    resp = as_staff("DELETE", "/api/category/2", role="admin")

    assert resp.status_code == 204
    detach = fake_sb.last_call("menu_items", "update")
    assert detach.payload == {"category_id": None}
    assert detach.filter_value("category_id") == 2
    assert detach.filter_value("store_id") == 1
    assert ("filter", "deleted_at", "not.is", "null") in detach.filters
    # The detach has to come before the delete, or the foreign key still fires.
    ops = [(c.table_name, c.op) for c in fake_sb.calls]
    assert ops.index(("menu_items", "update")) < ops.index(("categories", "delete"))


def test_a_category_with_live_items_is_still_refused(as_staff, fake_sb):
    fake_sb.queue("categories", "select", [{"id": 2, "name": "Raw Food"}])
    fake_sb.queue("menu_items", "select", [{"id": 5}])

    resp = as_staff("DELETE", "/api/category/2", role="admin")

    assert resp.status_code == 400
    assert fake_sb.calls_for("menu_items", "update") == []
    assert fake_sb.calls_for("categories", "delete") == []
