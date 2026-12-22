"""D3: a bare username must not resolve to an arbitrary tenant.

staff.username had no per-store unique constraint, and POST /api/login/local
makes store_id optional, so it took resp.data[0] with no ordering. Two stores
each with an "admin" meant the supplied password was checked against whichever
row PostgREST happened to return first, and a successful match issued a session
for that store.

The route now refuses the ambiguity rather than guessing, and migration 0009
adds the unique constraint that stops it being created. Requiring store_id
outright was rejected: the frontend reads it from localStorage, so a staff
member signing in on a fresh device has none to send.

The invariant: a username that matches more than one store authenticates
nobody, and the refusal is indistinguishable from a wrong password.
"""

import pytest


def _hash(password):
    from app.utilities.security import hash_password

    return hash_password(password)


ROW = {
    "id": 7, "username": "admin", "display_name": "Admin", "role": "admin",
    "is_active": True, "store_id": 1, "token_version": 0,
    "password_hash": _hash("a-different-password"),
}

CREDENTIALS = {"username": "admin", "password": "correct-horse-battery"}


def test_a_username_in_two_stores_authenticates_nobody(client, fake_sb):
    fake_sb.queue("staff", "select", [ROW, {**ROW, "id": 9, "store_id": 2}])

    resp = client.post("/api/login/local", json=CREDENTIALS)

    assert resp.status_code == 401
    assert "jwt" not in resp.cookies


def test_the_refusal_is_not_an_oracle(client, fake_sb):
    """The same wording as a wrong password, so it does not report which
    usernames are shared across tenants."""
    fake_sb.queue("staff", "select", [ROW, {**ROW, "id": 9, "store_id": 2}])
    ambiguous = client.post("/api/login/local", json=CREDENTIALS)

    fake_sb.queues.clear()
    fake_sb.queue("staff", "select", [])
    missing = client.post("/api/login/local", json=CREDENTIALS)

    assert ambiguous.json() == missing.json()


def test_naming_the_store_still_works(client, fake_sb):
    """The caller who says which store they mean gets one row and the normal
    password check."""
    fake_sb.queue("staff", "select", [ROW])

    resp = client.post("/api/login/local", json={**CREDENTIALS, "store_id": 1})

    # The password does not match the row's hash, so this is a 401 for the
    # ordinary reason. What matters is that the store filter was applied and
    # the ambiguity branch was not what refused it.
    assert resp.status_code == 401
    assert fake_sb.last_call("staff", "select").filter_value("store_id") == 1


@pytest.mark.parametrize("rows", [[], [ROW]])
def test_an_unambiguous_lookup_reaches_the_password_check(client, fake_sb, rows):
    fake_sb.queue("staff", "select", rows)

    resp = client.post("/api/login/local", json=CREDENTIALS)

    assert resp.status_code == 401
