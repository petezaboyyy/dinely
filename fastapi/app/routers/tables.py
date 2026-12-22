from fastapi import APIRouter, status, HTTPException, Response, Depends, Query, Request

from typing import List

from app.supabase_client import SB
from app.utilities.auth import require_admin, require_staff, require_staff_read_only
from app.schemas import schemas as schemas
from app.enums import TableStatus

from app.utilities.timezone import BANGKOK_TZ
from datetime import datetime

from app.config import settings
from app.utilities.qr_code import generate_qr_token, render_qr_png

router = APIRouter(prefix="/api/table",
                   tags=["Tables"])


@router.post("/create",
             response_model=schemas.TableResponse,
             status_code=status.HTTP_201_CREATED)
async def create_table(
    table: schemas.TableCreate,
    sb: SB,
    payload: dict = Depends(require_admin)
):
    store_id = payload.get("store_id")

    exist = await sb.table("tables").select("id").eq("number", table.number).eq("store_id", store_id).limit(1).execute()
    if exist.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Table with number of {table.number} is already existed")

    new_table = table.model_dump(mode="json")
    new_table["store_id"] = store_id
    new_table["updated_at"] = datetime.now(BANGKOK_TZ).isoformat()
    new_table["qr_token"] = generate_qr_token()

    resp = await sb.table("tables").insert(new_table).execute()
    return resp.data[0]


@router.get("/all_occupied",
            response_model=List[schemas.TableResponse])
async def get_occupied_table(
    sb: SB,
    payload: dict = Depends(require_staff_read_only)
):
    store_id = payload.get("store_id")
    resp = await sb.table("tables").select("*").eq("status", TableStatus.OCCUPIED.value).eq("store_id", store_id).execute()
    return resp.data


@router.get("/all",
            response_model=List[schemas.TableResponse])
async def get_all_table(
    sb: SB,
    payload: dict = Depends(require_staff_read_only)
):
    store_id = payload.get("store_id")
    resp = await sb.table("tables").select("*").eq("store_id", store_id).execute()
    return resp.data


def _customer_entry_base(request: Request) -> str:
    """The origin the QR should point a diner at.

    Never taken from a client-supplied parameter: that would turn this route
    into a service for minting QR codes that carry a real table token to an
    attacker's site. The Referer is honoured only when it is one of the exact
    origins config.py already validated, and otherwise the first configured
    origin wins.
    """
    allowed = list(settings.allowed_origins)
    referer = request.headers.get("referer") or ""
    for origin in allowed:
        if referer.startswith(origin + "/") or referer == origin:
            return origin
    return allowed[0] if allowed else ""


@router.get("/{table_id}/qr.png")
async def get_table_qr_png(
    table_id: int,
    sb: SB,
    request: Request,
    size: int = Query(default=300, ge=100, le=1000),
    payload: dict = Depends(require_staff_read_only)
):
    """Render the table's QR locally instead of at api.qrserver.com.

    The token is the thing being protected, so it must not travel in the URL
    of this route either: the caller names the table by id and the token is
    read server-side. Staff only, and store-scoped, because the rendered image
    is the token in another encoding.
    """
    store_id = payload.get("store_id")

    resp = await sb.table("tables").select("qr_token").eq("id", table_id) \
        .eq("store_id", store_id).execute()
    if not resp.data or not resp.data[0].get("qr_token"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no table with id of {table_id}")

    # A fragment, not a query string: the browser never sends what follows the
    # #, so the page load a scan triggers does not write the token into the
    # host's request log. homePage.vue reads only this form; the tokens once
    # printed as ?token= were all replaced by migration 0018.
    target = f"{_customer_entry_base(request)}/customer#token={resp.data[0]['qr_token']}"
    return Response(
        content=render_qr_png(target, size),
        media_type="image/png",
        # The image carries a table credential, so no shared cache may keep it.
        headers={"Cache-Control": "private, no-store"},
    )


@router.get("/{table_id}",
            response_model=schemas.TableResponse)
async def get_table_by_id(
    table_id: int,
    sb: SB,
    payload: dict = Depends(require_staff_read_only)
):
    store_id = payload.get("store_id")
    resp = await sb.table("tables").select("*").eq("id", table_id).eq("store_id", store_id).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no table with id of {table_id}")
    return resp.data[0]


@router.patch("/{table_id}",
              response_model=schemas.TableResponse)
async def update_table_by_id(
    table_id: int,
    update_data: schemas.TableUpdate,
    sb: SB,
    payload: dict = Depends(require_staff)
):
    store_id = payload.get("store_id")

    current = await sb.table("tables").select("status").eq("id", table_id).eq("store_id", store_id).execute()
    if not current.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no table with id of {table_id}")

    update_dict = update_data.model_dump(mode="json", exclude_unset=True)
    if not update_dict:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="There is nothing to update")

    # Clear session when transitioning to FREE
    if update_data.status is not None and update_data.status == TableStatus.FREE:
        if current.data[0]["status"] != TableStatus.FREE.value:
            update_dict["session_started_at"] = None
            update_dict["session_token"] = None
            update_dict["join_code"] = None

    update_dict["updated_at"] = datetime.now(BANGKOK_TZ).isoformat()

    # The store predicate is on the write itself, not only on the select
    # above. Isolation that rests entirely on a preceding read is one refactor
    # away from being no isolation at all.
    resp = await sb.table("tables").update(update_dict).eq("id", table_id) \
        .eq("store_id", store_id).execute()
    return resp.data[0]


@router.delete("/{table_id}",
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_table_by_id(
    table_id: int,
    sb: SB,
    payload: dict = Depends(require_admin)
):
    store_id = payload.get("store_id")

    exist = await sb.table("tables").select("id").eq("id", table_id).eq("store_id", store_id).limit(1).execute()
    if not exist.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no table with id of {table_id}")

    await sb.table("customers").update({"table_id": None}).eq("table_id", table_id) \
        .eq("store_id", store_id).execute()
    await sb.table("orders").update({"table_id": None}).eq("table_id", table_id) \
        .eq("store_id", store_id).execute()
    await sb.table("tables").delete().eq("id", table_id).eq("store_id", store_id).execute()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
