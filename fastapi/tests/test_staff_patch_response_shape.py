"""B1: updating an employee must not hand the caller their password hash.

PATCH /api/staff/{staff_id} was the only staff route declared without a
response_model, so it returned the raw PostgREST row. That row carries
password_hash and token_version, so any admin could enumerate ids through
GET /api/staff/all and harvest every colleague's bcrypt hash for offline
cracking, along with the counter the session revocation check compares
against. The invariant: no staff route may answer with a field that is not
on StaffResponse.
"""

SECRET_FIELDS = ("password_hash", "token_version", "store_id")

TARGET = {
    "id": 12,
    "username": "bob",
    "display_name": "Bob",
    "role": "cashier",
    "is_active": True,
    "store_id": 1,
    "token_version": 3,
    "password_hash": "$2b$12$notarealhashbutshapedlikeoneaaaaaaaaaaaaaaaaaaaaaaaaaaa",
}


def _queue_patch_reads(fake_sb, written):
    caller = {"id": 1, "role": "admin", "store_id": 1, "is_active": True, "token_version": 0}
    fake_sb.queue("staff", "select", [caller])    # the caller's liveness pre-flight
    fake_sb.queue("staff", "select", [TARGET])    # the route reads its target
    fake_sb.queue("stores", "select", [{"owner_email": "owner@example.test"}])
    fake_sb.queue("auth_users", "select", [{"id": 1}])
    fake_sb.queue("staff", "select", [{"id": 1}])  # get_owner_staff_id
    fake_sb.queue("staff", "update", [written])


def test_the_patch_response_carries_no_password_hash(as_staff, fake_sb):
    _queue_patch_reads(fake_sb, {**TARGET, "display_name": "Robert"})

    resp = as_staff("PATCH", "/api/staff/12", role="admin", sub=1,
                    json={"display_name": "Robert"})

    assert resp.status_code == 200
    body = resp.json()
    for field in SECRET_FIELDS:
        assert field not in body
    assert TARGET["password_hash"] not in resp.text


def test_the_patch_response_matches_the_staff_schema(as_staff, fake_sb):
    _queue_patch_reads(fake_sb, {**TARGET, "display_name": "Robert"})

    resp = as_staff("PATCH", "/api/staff/12", role="admin", sub=1,
                    json={"display_name": "Robert"})

    assert resp.status_code == 200
    assert set(resp.json()) == {"id", "username", "display_name", "role", "is_active"}


def test_a_password_change_does_not_return_the_new_hash(as_staff, fake_sb):
    """The worst case: the route hashes the new password itself, so the fresh
    hash is in the row it writes and would come straight back."""
    _queue_patch_reads(fake_sb, {**TARGET, "token_version": 4})

    resp = as_staff("PATCH", "/api/staff/12", role="admin", sub=1,
                    json={"password": "a-new-password"})

    assert resp.status_code == 200
    assert "password" not in resp.text
    assert "$2b$" not in resp.text
