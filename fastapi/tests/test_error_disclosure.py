"""A10: a 500 must not describe the database to the caller.

The PostgREST exception handler returned the driver's own message, which
carries column names, constraint names and query hints. Separately, `debug`
defaulted to True and is passed to the FastAPI constructor, so with DEBUG unset
any unhandled exception answered with a full HTML traceback.
"""

import pytest
from postgrest.exceptions import APIError


def test_debug_is_off_unless_the_environment_asks_for_it():
    from app.config import Settings

    assert Settings.model_fields["debug"].default is False


def test_a_database_error_is_not_echoed_to_the_caller(app, client, fake_sb, staff_session):
    leak = "null value in column \"store_id\" of relation \"orders\" violates not-null constraint"

    @app.get("/api/test-only-boom")
    async def boom():
        raise APIError({"code": "42501", "message": leak})

    resp = client.get("/api/test-only-boom")

    assert resp.status_code == 500
    body = resp.text
    assert leak not in body
    assert "store_id" not in body
    assert "constraint" not in body
    assert resp.json() == {"detail": "Internal Server Error"}


@pytest.mark.parametrize("code, expected", [("P0400", 400), ("P0404", 404)])
def test_our_own_error_codes_keep_their_message(app, client, code, expected):
    """P0400 and P0404 are raised by our own plpgsql bodies with text written
    for the caller, and the frontend shows them. They are the only codes whose
    message may pass through."""

    @app.get(f"/api/test-only-mapped-{code}")
    async def mapped():
        raise APIError({"code": code, "message": "Table is already occupied"})

    resp = client.get(f"/api/test-only-mapped-{code}")

    assert resp.status_code == expected
    assert resp.json()["detail"] == "Table is already occupied"


@pytest.mark.parametrize("code", ["23502", "23503", "23505", "23514"])
def test_constraint_violations_are_generic(app, client, code):
    """Postgres words the 23xxx messages itself, naming the table, the column
    and the constraint. They stay a 400 so the frontend still tells the user
    the request was bad, but the wording is ours."""

    leak = "null value in column \"store_id\" of relation \"orders\" violates not-null constraint"

    @app.get(f"/api/test-only-constraint-{code}")
    async def constraint():
        raise APIError({"code": code, "message": leak})

    resp = client.get(f"/api/test-only-constraint-{code}")

    assert resp.status_code == 400
    body = resp.text
    assert leak not in body
    assert "store_id" not in body
    assert "constraint" not in body
    assert "relation" not in body
    assert resp.json() == {"detail": "Invalid request"}
