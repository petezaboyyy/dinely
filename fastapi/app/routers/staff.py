from fastapi import APIRouter, status, HTTPException, Response, Depends, Cookie

from typing import List

from app.supabase_client import SB
from app.schemas import schemas as schemas
from app.utilities.security import hash_password
from app.utilities.auth import _decode_token, get_jwt_payload, require_admin, require_admin_read_only

router = APIRouter(prefix="/api/staff",
                   tags=["Staff"])


async def get_owner_staff_id(sb, store_id: int) -> int | None:
    """Find the owner's staff ID by tracing Store → AuthUser → first Staff."""
    store = await sb.table("stores").select("owner_email").eq("id", store_id).execute()
    if not store.data or not store.data[0]["owner_email"]:
        return None

    auth_user = await sb.table("auth_users").select("id") \
        .eq("email", store.data[0]["owner_email"]).eq("is_registered", True).execute()
    if not auth_user.data:
        return None

    owner_staff = await sb.table("staff").select("id").eq("store_id", store_id).order("id").limit(1).execute()
    return owner_staff.data[0]["id"] if owner_staff.data else None


@router.post("/create",
             response_model=schemas.StaffResponse,
             status_code=status.HTTP_201_CREATED)
async def create_staff(staff: schemas.StaffCreate,
                 sb: SB,
                 payload: dict = Depends(require_admin)):
    store_id = payload.get("store_id")

    exist = await sb.table("staff").select("id").eq("username", staff.username).eq("store_id", store_id).execute()
    if exist.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Staff with the username of {staff.username} is already existed")

    staff_data = staff.model_dump(mode="json", exclude={"password"})
    staff_data["password_hash"] = hash_password(staff.password)
    staff_data["store_id"] = store_id

    resp = await sb.table("staff").insert(staff_data).execute()
    return resp.data[0]


@router.get("/all")
async def get_all_staff(sb: SB,
                        payload: dict = Depends(require_admin_read_only)):
    store_id = payload.get("store_id")

    resp = await sb.table("staff").select("*").eq("store_id", store_id).execute()

    owner_id = await get_owner_staff_id(sb, store_id)
    caller_id = int(payload.get("sub"))
    is_caller_owner = caller_id == owner_id

    result = []
    for s in resp.data:
        data = schemas.StaffResponse.model_validate(s).model_dump()
        data["is_owner"] = s["id"] == owner_id
        if is_caller_owner:
            data["can_edit"] = True
        elif s["id"] == caller_id:
            data["can_edit"] = True
        elif s["role"] == "admin":
            data["can_edit"] = False
        else:
            data["can_edit"] = True
        result.append(data)

    return result


@router.get("/has_admin")
async def has_admin(sb: SB, jwt_cookie: str | None = Cookie(alias="jwt", default=None)):
    """Whether the setup screen still has work to do.

    Scoped to the caller's store when a session cookie decodes, which is the
    case for the OAuth session that reaches the setup screen. It stays callable
    anonymously so the first-run page can render before sign-in; without a
    session it answers the same tenant-wide boolean it always did, which says
    only whether the deployment has been set up at all.
    """
    payload = _decode_token(jwt_cookie) or {}
    query = sb.table("staff").select("id").eq("role", "admin")
    store_id = payload.get("store_id")
    if store_id is not None:
        query = query.eq("store_id", store_id)
    resp = await query.limit(1).execute()
    return {"has_admin": bool(resp.data)}


@router.post("/setup",
             response_model=schemas.StaffResponse,
             status_code=status.HTTP_201_CREATED)
async def setup_first_admin(staff: schemas.StaffCreate,
                            sb: SB,
                            payload: dict = Depends(get_jwt_payload)):
    """Create a store's first admin from an already authenticated OAuth session.

    This had no auth and no CSRF, and its only gate was a tenant-wide "does any
    admin exist" check with no store filter, so on a fresh deploy an anonymous
    caller could poll has_admin and then post setup before the operator
    finished signing up. The created row also got store_id NULL, which is a
    tenant nobody owns.

    The store now comes from the caller's own session, which an anonymous
    caller cannot supply: the OAuth callback mints that token with auth_user_id
    and store_id before is_registered, which is the same token
    register_merchant consumes. The existence check and the insert are both
    scoped to it, so this is once per store rather than once per deployment.
    """
    # A customer session also carries a store_id, the one belonging to the table
    # the diner scanned, and get_jwt_payload hands any role through. Without
    # this the store_id check alone would let a seated diner create an admin for
    # the restaurant they are sitting in, the moment that store had no admin
    # row. Only a session with no staff role, which is what the OAuth callback
    # mints before registration, may bootstrap.
    role = str(payload.get("role") or "").lower()
    if role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sign in before creating the first admin account"
        )

    store_id = payload.get("store_id")
    if store_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sign in before creating the first admin account"
        )

    existing = await sb.table("staff").select("id").eq("role", "admin") \
        .eq("store_id", store_id).limit(1).execute()
    if existing.data:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin already exists"
        )

    staff_data = staff.model_dump(mode="json", exclude={"password", "role"})
    staff_data["password_hash"] = hash_password(staff.password)
    staff_data["role"] = "admin"
    staff_data["store_id"] = store_id

    resp = await sb.table("staff").insert(staff_data).execute()

    # register_merchant marks the auth user registered; this route is the other
    # bootstrap and has to do the same. get_owner_staff_id resolves the owner
    # only through an auth_users row with is_registered true, so without this a
    # store set up here has no owner at all, and every owner guard in this file
    # silently stops firing: the last admin could demote themselves and no admin
    # could manage another.
    auth_user_id = payload.get("auth_user_id")
    if auth_user_id:
        await sb.table("auth_users").update({"is_registered": True}) \
            .eq("id", auth_user_id).eq("store_id", store_id).execute()

    return resp.data[0]


@router.get("/{staff_id}")
async def get_staff_by_id(staff_id: int,
                    sb: SB,
                    payload: dict = Depends(require_admin_read_only)):
    store_id = payload.get("store_id")

    resp = await sb.table("staff").select("*").eq("id", staff_id).eq("store_id", store_id).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no staff with the id of {staff_id}")

    owner_id = await get_owner_staff_id(sb, store_id)
    return {**schemas.StaffResponse.model_validate(resp.data[0]).model_dump(), "is_owner": resp.data[0]["id"] == owner_id}


@router.patch("/{staff_id}",
              response_model=schemas.StaffResponse)
async def update_staff_by_id(staff_id: int,
                       update_data: schemas.StaffUpdate,
                       sb: SB,
                       payload: dict = Depends(require_admin)):
    store_id = payload.get("store_id")

    current = await sb.table("staff").select("*").eq("id", staff_id).eq("store_id", store_id).execute()
    if not current.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no staff with the id of {staff_id}")

    query_staff = current.data[0]

    update_dict = update_data.model_dump(mode="json", exclude_unset=True)
    if not update_dict:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="There is nothing to update")

    owner_id = await get_owner_staff_id(sb, store_id)
    caller_id = int(payload.get("sub"))
    is_caller_owner = caller_id == owner_id

    if staff_id == owner_id:
        if "role" in update_dict:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot change the role of the store owner")
        if "is_active" in update_dict and not update_dict["is_active"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot deactivate the store owner")

    if not is_caller_owner and staff_id != caller_id and query_staff["role"] == "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the store owner can edit other admins")

    if "password" in update_dict:
        update_dict["password_hash"] = hash_password(update_dict.pop("password"))

    # Any of these three makes the target's existing cookies wrong, and a JWT
    # cannot be recalled. Bumping the counter is what actually ends the
    # session: the auth dependencies compare it against the token's claim on
    # every request. Deletion needs no bump, since a missing row already fails.
    revokes_sessions = (
        ("is_active" in update_dict and not update_dict["is_active"])
        or ("role" in update_dict and update_dict["role"] != query_staff["role"])
        or "password_hash" in update_dict
    )
    if revokes_sessions:
        update_dict["token_version"] = int(query_staff.get("token_version") or 0) + 1

    resp = await sb.table("staff").update(update_dict).eq("id", staff_id) \
        .eq("store_id", store_id).execute()
    return resp.data[0]


@router.delete("/{staff_id}",
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_staff_by_id(staff_id: int,
                       sb: SB,
                       payload: dict = Depends(require_admin)):
    store_id = payload.get("store_id")

    current = await sb.table("staff").select("id, role").eq("id", staff_id).eq("store_id", store_id).execute()
    if not current.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no staff with the id of {staff_id}")

    owner_id = await get_owner_staff_id(sb, store_id)
    if staff_id == owner_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete the store owner")

    caller_id = int(payload.get("sub"))
    is_caller_owner = caller_id == owner_id
    if not is_caller_owner and current.data[0]["role"] == "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the store owner can delete other admins")

    await sb.table("staff").delete().eq("id", staff_id).eq("store_id", store_id).execute()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
