"""G: request bodies must be typed and bounded before they are stored.

PATCH /api/menu_item/{item_id}/addon_availability took a bare dict, so
addon_name and enabled arrived with no type, length or shape check, and
addon_name was then used as a JSONB key. Separately, several free-text fields
had no max_length at all: OrderItemCreate.notes, CartItemCreate.notes and its
update counterpart, MenuItemCreate.description and its update counterpart, and
CustomerQRLogin.name, which a diner types and which is copied onto the order.

The invariant: every field a caller can write is bounded at the schema, and
the add-on body is a model rather than a dict.
"""

import pytest

MENU_ITEM = {
    "id": 12, "name": "Burger", "price": "150.00", "description": None,
    "image_url": None, "category_id": 1, "available": True, "store_id": 1,
    "add_ons": {"cheese": "20.00"}, "disabled_add_ons": {},
    "stock_enabled": False, "stock_quantity": 0, "deleted_at": None,
}


@pytest.mark.parametrize("body", [
    {"addon_name": "cheese"},
    {"enabled": True},
    {"addon_name": "cheese", "enabled": "yes please"},
    {"addon_name": 12, "enabled": True},
    {"addon_name": "x" * 101, "enabled": True},
    {"addon_name": "cheese", "enabled": True, "store_id": 2},
])
def test_a_malformed_addon_body_is_refused(as_staff, fake_sb, body):
    resp = as_staff("PATCH", "/api/menu_item/12/addon_availability",
                    role="kitchen", json=body)

    assert resp.status_code == 422
    assert fake_sb.calls_for("menu_items", "update") == []


def test_a_valid_addon_body_still_works(as_staff, fake_sb):
    fake_sb.queue("menu_items", "select", [{
        "add_ons": {"cheese": "20.00"}, "disabled_add_ons": {},
    }])
    fake_sb.queue("menu_items", "update", [{
        "add_ons": {}, "disabled_add_ons": {"cheese": "20.00"},
    }])

    resp = as_staff("PATCH", "/api/menu_item/12/addon_availability",
                    role="kitchen", json={"addon_name": "cheese", "enabled": False})

    assert resp.status_code == 200
    assert resp.json()["disabled_add_ons"] == {"cheese": "20.00"}


@pytest.mark.parametrize("model_path, field, limit", [
    ("app.schemas.schemas:MenuItemCreate", "description", 1000),
    ("app.schemas.schemas:MenuItemUpdate", "description", 1000),
    ("app.schemas.schemas:CartItemCreate", "notes", 500),
    ("app.schemas.schemas:CartItemUpdate", "notes", 500),
    ("app.schemas.schemas:OrderItemCreate", "notes", 500),
    ("app.schemas.schemas:OrderItemUpdate", "notes", 500),
    ("app.schemas.auth:CustomerQRLogin", "name", 100),
])
def test_the_free_text_fields_are_bounded(model_path, field, limit):
    import importlib

    module_name, class_name = model_path.split(":")
    model = getattr(importlib.import_module(module_name), class_name)

    limits = [
        meta.max_length
        for meta in model.model_fields[field].metadata
        if getattr(meta, "max_length", None) is not None
    ]
    assert limits == [limit]


def test_an_over_long_note_is_refused_at_the_boundary(as_customer, fake_sb):
    resp = as_customer("POST", "/api/order_item/create", json={
        "order_id": 3, "menu_item_id": 12, "quantity": 1,
        "notes": "x" * 501,
    })

    assert resp.status_code == 422
    assert fake_sb.calls_for("order_items", "insert") == []


def test_an_over_long_diner_name_is_refused(client, fake_sb):
    resp = client.post("/api/qr", json={"qr_token": "some-printed-token", "name": "x" * 101})

    assert resp.status_code == 422
    assert fake_sb.calls_for("customers", "insert") == []


def test_the_login_body_is_bounded(client, fake_sb):
    """The login route is unauthenticated, so every field on it is attacker
    supplied. Unbounded, the password alone lets a caller make the server spend
    bcrypt time on megabytes of input."""
    fake_sb.queue("rpc:consume_rate_limit", "rpc", {"allowed": True, "retry_after": 0})

    resp = client.post("/api/login/local", json={
        "username": "admin", "password": "x" * 129,
    })

    assert resp.status_code == 422
    assert fake_sb.calls_for("staff", "select") == []


def test_the_login_role_is_an_enum(client, fake_sb):
    """It was a free-form string. It could never escalate, being checked only
    against the account's own role, but an enum exists and it should use it."""
    fake_sb.queue("rpc:consume_rate_limit", "rpc", {"allowed": True, "retry_after": 0})

    resp = client.post("/api/login/local", json={
        "username": "admin", "password": "a-password", "role": "superuser",
    })

    assert resp.status_code == 422
