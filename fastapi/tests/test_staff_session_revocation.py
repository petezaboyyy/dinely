"""A9: firing someone must actually end their session.

Authorization used to read only the decoded token: role and store_id off the
claims, never a look at the staff row. is_active was checked once, at login.
Tokens live 1440 minutes with no deny-list, so PATCH is_active:false and
DELETE /api/staff/{id} both left the cookie working for up to a day, and a
leaked token could not be revoked by any action the operator had.
"""

import pytest

LIVE = {"id": 7, "role": "cashier", "store_id": 1, "is_active": True, "token_version": 0}


def _staff_row(**overrides):
    return [{**LIVE, **overrides}]


def test_a_deactivated_employee_is_locked_out(as_staff, fake_sb):
    fake_sb.queue("staff", "select", _staff_row(is_active=False))

    resp = as_staff("PATCH", "/api/order_item/5", json={"quantity": 2})

    assert resp.status_code == 401
    assert fake_sb.calls_for("order_items", "update") == []


def test_a_deleted_employee_is_locked_out(as_staff, fake_sb):
    fake_sb.queue("staff", "select", [])

    resp = as_staff("PATCH", "/api/order_item/5", json={"quantity": 2})

    assert resp.status_code == 401
    assert fake_sb.calls_for("order_items", "update") == []


def test_a_demoted_employee_cannot_use_the_old_role(as_staff, fake_sb):
    """The token still claims cashier; the account says kitchen."""
    fake_sb.queue("staff", "select", _staff_row(role="kitchen"))

    resp = as_staff("PATCH", "/api/order_item/5", role="cashier", json={"quantity": 2})

    assert resp.status_code == 401


def test_a_bumped_token_version_revokes_an_outstanding_token(as_staff, fake_sb):
    """The leaked-token case: nothing about the account changed except the
    counter, and every cookie minted before it stops working."""
    fake_sb.queue("staff", "select", _staff_row(token_version=1))

    resp = as_staff("PATCH", "/api/order_item/5", json={"quantity": 2})

    assert resp.status_code == 401


def test_a_token_claiming_another_store_is_refused(as_staff, fake_sb):
    fake_sb.queue("staff", "select", _staff_row(store_id=99))

    resp = as_staff("PATCH", "/api/order_item/5", store_id=1, json={"quantity": 2})

    assert resp.status_code == 401


def test_a_live_employee_still_works(as_staff, fake_sb):
    fake_sb.queue("staff", "select", _staff_row())
    fake_sb.queue("order_items", "update", [{
        "id": 5, "order_id": 3, "menu_item_id": 12, "name": "Burger",
        "quantity": 2, "unit_price": "150.00", "add_ons": {}, "notes": None,
        "kitchen_status": "preparing", "created_at": "2026-08-31T10:00:00+00:00",
    }])

    resp = as_staff("PATCH", "/api/order_item/5", json={"quantity": 2})

    assert resp.status_code == 200


def test_read_only_routes_are_checked_too(as_staff, fake_sb):
    """A fired employee must not keep reading the order history either."""
    fake_sb.queue("staff", "select", _staff_row(is_active=False))

    resp = as_staff("GET", "/api/order/history")

    assert resp.status_code == 401


def test_the_liveness_check_reads_the_account_named_by_sub(as_staff, fake_sb):
    fake_sb.queue("staff", "select", _staff_row(id=42))
    fake_sb.queue("order_items", "update", [{
        "id": 5, "order_id": 3, "menu_item_id": 12, "name": "Burger",
        "quantity": 2, "unit_price": "150.00", "add_ons": {}, "notes": None,
        "kitchen_status": "preparing", "created_at": "2026-08-31T10:00:00+00:00",
    }])

    as_staff("PATCH", "/api/order_item/5", sub=42, json={"quantity": 2})

    assert fake_sb.calls_for("staff", "select")[0].filter_value("id") == 42


@pytest.mark.parametrize(
    "update, expect_bump",
    [
        ({"is_active": False}, True),
        ({"role": "kitchen"}, True),
        ({"password": "a-new-password"}, True),
        ({"display_name": "Renamed"}, False),
        ({"is_active": True}, False),
    ],
)
def test_revoking_changes_bump_the_counter(as_staff, fake_sb, update, expect_bump):
    target = {
        "id": 12, "username": "bob", "display_name": "Bob", "role": "cashier",
        "is_active": True, "store_id": 1, "token_version": 3,
    }
    caller = {"id": 1, "role": "admin", "store_id": 1, "is_active": True, "token_version": 0}
    fake_sb.queue("staff", "select", [caller])       # the caller's liveness pre-flight
    fake_sb.queue("staff", "select", [target])       # the route reads its target
    fake_sb.queue("stores", "select", [{"owner_email": "owner@example.test"}])
    fake_sb.queue("auth_users", "select", [{"id": 1}])
    fake_sb.queue("staff", "select", [{"id": 1}])    # get_owner_staff_id
    fake_sb.queue("staff", "update", [{**target, "token_version": 4}])

    resp = as_staff("PATCH", "/api/staff/12", role="admin", sub=1, json=update)

    assert resp.status_code == 200
    written = fake_sb.last_call("staff", "update").payload
    if expect_bump:
        assert written["token_version"] == 4
    else:
        assert "token_version" not in written


def test_a_store_less_staff_token_is_refused(as_staff, fake_sb):
    """Re-scan finding: a staff row with a null store_id passed the store
    comparison as None == None, and bare .eq("store_id", None) filters then
    sent PostgREST the string "None". Refused before the staff lookup."""
    fake_sb.queue("staff", "select", _staff_row(store_id=None))

    resp = as_staff("PATCH", "/api/order_item/5", store_id=None,
                    json={"quantity": 2})

    assert resp.status_code == 401
    assert resp.json()["detail"] == "Token is missing store scope"
    assert fake_sb.calls_for("order_items", "update") == []
