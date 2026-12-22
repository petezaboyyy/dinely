from fastapi import APIRouter, status, HTTPException, Response, Depends

from typing import List

from app.supabase_client import SB, eq_store_id
from app.schemas import schemas as schemas

from app.utilities.timezone import BANGKOK_TZ
from app.utilities.auth import require_customer, require_customer_read_only, require_admin, require_admin_read_only
from datetime import datetime

router = APIRouter(prefix="/api/customer",
                   tags=["Customers"])


@router.get("/all",
            response_model=List[schemas.CustomerResponse])
async def get_all_customer(
    sb: SB,
    payload: dict = Depends(require_admin_read_only)
):
    store_id = payload.get("store_id")
    resp = await sb.table("customers").select("*").eq("store_id", store_id).execute()
    return resp.data


@router.get("/me")
async def get_current_customer(
    sb: SB,
    payload: dict = Depends(require_customer_read_only)
):
    customer_id = int(payload.get("sub", 0))
    resp = await eq_store_id(
        sb.table("customers").select("*, table:tables(number, session_token, join_code)").eq("id", customer_id),
        payload.get("store_id"),
    ).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")

    customer = resp.data[0]
    table = customer.get("table") or {}

    # The join code is a secret shared by the people currently at the table, so
    # it is served only to a caller still inside that table's live session. A
    # customer row left over from an earlier party carries a stale session token
    # and gets None, which is also what the client needs in order to stop
    # displaying a code that checkout has already cleared.
    # Written so it does not depend on conjunct order: with both sides checked
    # against None explicitly, the str(None) == str(None) trap cannot fire even
    # if these lines are later reordered.
    customer_session = customer.get("session_token")
    table_session = table.get("session_token")
    join_code = None
    if (
        customer.get("is_active")
        and customer_session is not None
        and table_session is not None
        and str(customer_session) == str(table_session)
    ):
        join_code = table.get("join_code")

    return {
        "customer_id": customer["id"],
        "customer_name": customer["name"],
        "table_id": customer["table_id"],
        "table_number": table.get("number"),
        "join_code": join_code,
    }


@router.get("/{customer_id}",
            response_model=schemas.CustomerResponse)
async def get_customer_by_id(
    customer_id: int,
    sb: SB,
    payload: dict = Depends(require_admin_read_only)
):
    store_id = payload.get("store_id")
    resp = await sb.table("customers").select("*").eq("id", customer_id).eq("store_id", store_id).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no customer with id of {customer_id}")
    return resp.data[0]


@router.patch("/{customer_id}",
              response_model=schemas.CustomerResponse)
async def update_customer_by_id(
    customer_id: int,
    update_data: schemas.CustomerUpdate,
    sb: SB,
    payload: dict = Depends(require_admin)
):
    store_id = payload.get("store_id")
    update_dict = update_data.model_dump(mode="json", exclude_unset=True)

    if not update_dict:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="There is nothing to update")

    if update_data.table_id is not None:
        table = await sb.table("tables").select("id").eq("id", update_data.table_id) \
            .eq("store_id", store_id).limit(1).execute()
        if not table.data:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no table with id of {update_data.table_id}")

    update_dict["updated_at"] = datetime.now(BANGKOK_TZ).isoformat()

    resp = await sb.table("customers").update(update_dict).eq("id", customer_id).eq("store_id", store_id).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no customer with id of {customer_id}")
    return resp.data[0]


@router.delete("/{customer_id}",
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_customer_by_id(
    customer_id: int,
    sb: SB,
    payload: dict = Depends(require_admin)
):
    store_id = payload.get("store_id")
    resp = await sb.table("customers").delete().eq("id", customer_id).eq("store_id", store_id).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no customer with id {customer_id}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
