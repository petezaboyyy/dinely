from fastapi import APIRouter, status, HTTPException, Response, Depends, Query
from pydantic import BaseModel

from typing import List

from app.supabase_client import SB, eq_store_id
from app.utilities.auth import get_jwt_payload, require_customer_read_only, require_staff, require_staff_read_only
from app.schemas import schemas as schemas
from app.enums import KitchenStatus


class KitchenDoneRequest(BaseModel):
    item_ids: List[int]

router = APIRouter(prefix="/api/order_item",
                   tags=["Order Items"])


def _resolve_add_on_prices(requested_add_ons: dict[str, str] | None, menu_item: dict) -> dict[str, str]:
    requested = requested_add_ons or {}
    available = dict(menu_item.get("add_ons") or {})
    disabled = dict(menu_item.get("disabled_add_ons") or {})
    invalid = [name for name in requested if name not in available or name in disabled]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid add-on selection: {', '.join(invalid)}",
        )
    return {name: available[name] for name in requested}


@router.post("/create",
             response_model=schemas.OrderItemResponse,
             status_code=status.HTTP_201_CREATED)
async def create_order_item(
    order_item: schemas.OrderItemCreate,
    sb: SB,
    payload: dict = Depends(require_customer_read_only)
):
    store_id = payload.get("store_id")
    if store_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token is missing store scope")
    customer_id = int(payload["sub"])

    # The pending predicate is what stops a diner replaying this call with an
    # order they have already paid for. Such a line is inserted at a real
    # unit_price and with no kitchen_status, so it never reaches the kitchen
    # display but does reach the history and any receipt reprint, which then
    # stops reconciling against daily_business_stats.
    order = await sb.table("orders").select("id").eq("id", order_item.order_id) \
        .eq("store_id", store_id).eq("customer_id", customer_id) \
        .eq("status", "pending").execute()
    if not order.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no order with id {order_item.order_id}")

    menu_item = await sb.table("menu_items").select("id, name, price, add_ons, disabled_add_ons").eq("id", order_item.menu_item_id) \
        .eq("store_id", store_id).is_("deleted_at", None).execute()
    if not menu_item.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no menu item with id {order_item.menu_item_id}")

    new_order_item = order_item.model_dump(mode="json")
    new_order_item["name"] = menu_item.data[0]["name"]
    new_order_item["unit_price"] = menu_item.data[0]["price"]
    new_order_item["add_ons"] = _resolve_add_on_prices(order_item.add_ons, menu_item.data[0])
    new_order_item["store_id"] = store_id

    resp = await sb.table("order_items").insert(new_order_item).execute()
    return resp.data[0]


@router.get("/get_order/{order_id}")
async def get_order_item_by_order_id(
    order_id: int,
    sb: SB,
    payload: dict = Depends(get_jwt_payload)
):
    store_id = payload.get("store_id")
    order = await eq_store_id(sb.table("orders").select("id, table_id, session_token").eq("id", order_id), store_id).execute()
    if not order.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no order with id {order_id}")

    if str(payload.get("role") or "").lower() == "customer":
        token_sub = payload.get("sub")
        token_table_id = payload.get("table_id")
        if token_sub is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token is missing customer scope")
        if token_table_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token is missing table scope")
        customer = await eq_store_id(
            sb.table("customers").select("session_token").eq("id", token_sub),
            store_id
        ).execute()
        if (
            not customer.data
            or str(order.data[0].get("table_id")) != str(token_table_id)
            or str(order.data[0].get("session_token")) != str(customer.data[0].get("session_token"))
        ):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no order with id {order_id}")

    resp = await sb.table("order_items").select("*, menu_item:menu_items(image_url)") \
        .eq("order_id", order_id).eq("store_id", store_id).execute()

    result = []
    for item in resp.data:
        menu_item = item.get("menu_item")
        result.append({
            "id": item["id"],
            "order_id": item["order_id"],
            "menu_item_id": item["menu_item_id"],
            "name": item["name"],
            "quantity": item["quantity"],
            "unit_price": str(item["unit_price"]),
            "add_ons": item["add_ons"],
            "notes": item["notes"],
            "kitchen_status": item["kitchen_status"],
            "created_at": item["created_at"],
            "image_url": menu_item["image_url"] if menu_item else None
        })

    return result


@router.get("/kitchen_order")
async def get_all_kitchen_order_item(
    sb: SB,
    payload: dict = Depends(require_staff_read_only)
):
    store_id = payload.get("store_id")

    resp = await sb.table("order_items").select("*, order:orders(table_id)") \
        .eq("kitchen_status", "preparing").eq("store_id", store_id).execute()

    table_ids = {item["order"]["table_id"] for item in resp.data if item.get("order") and item["order"]["table_id"]}
    table_map = {}
    if table_ids:
        tables_resp = await sb.table("tables").select("id, number").in_("id", list(table_ids)).execute()
        table_map = {t["id"]: t["number"] for t in tables_resp.data}

    result = []
    for item in resp.data:
        table_id = item["order"]["table_id"] if item.get("order") else None
        result.append({
            "id": item["id"],
            "order_id": item["order_id"],
            "menu_item_id": item["menu_item_id"],
            "name": item["name"],
            "quantity": item["quantity"],
            "unit_price": str(item["unit_price"]),
            "add_ons": item["add_ons"],
            "notes": item["notes"],
            "kitchen_status": item["kitchen_status"],
            "created_at": item["created_at"],
            "table_id": table_id,
            "table_number": table_map.get(table_id) if table_id else None
        })

    return result


@router.patch("/kitchen_done")
async def kitchen_done(
    body: KitchenDoneRequest,
    sb: SB,
    payload: dict = Depends(require_staff)
):
    """
    Mark specified kitchen items as FINISHED.
    If ALL items for the table are now FINISHED, auto-update table to WAITING_FOR_PAYMENT.
    """
    store_id = payload.get("store_id")

    if not body.item_ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No item IDs provided")

    result = await sb.rpc("kitchen_done", {
        "p_item_ids": body.item_ids,
        "p_store_id": store_id,
    }).execute()

    return result.data


@router.get("/all",
            response_model=List[schemas.OrderItemResponse])
async def get_all_order_item(
    sb: SB,
    payload: dict = Depends(require_staff_read_only)
):
    store_id = payload.get("store_id")
    resp = await sb.table("order_items").select("*").eq("store_id", store_id).execute()
    return resp.data


@router.get("/{order_item_id}",
            response_model=schemas.OrderItemResponse)
async def get_order_item_by_id(
    order_item_id: int,
    sb: SB,
    payload: dict = Depends(get_jwt_payload)
):
    store_id = payload.get("store_id")
    resp = await eq_store_id(sb.table("order_items").select("*").eq("id", order_item_id), store_id).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no order item with id {order_item_id}")

    if str(payload.get("role") or "").lower() == "customer":
        token_sub = payload.get("sub")
        token_table_id = payload.get("table_id")
        if token_sub is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token is missing customer scope")
        if token_table_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token is missing table scope")
        order = await eq_store_id(
            sb.table("orders").select("table_id, session_token").eq("id", resp.data[0]["order_id"]),
            store_id
        ).execute()
        customer = await eq_store_id(
            sb.table("customers").select("session_token").eq("id", token_sub),
            store_id
        ).execute()
        if (
            not order.data
            or not customer.data
            or str(order.data[0].get("table_id")) != str(token_table_id)
            or str(order.data[0].get("session_token")) != str(customer.data[0].get("session_token"))
        ):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no order item with id {order_item_id}")

    return resp.data[0]


@router.patch("/status/{order_item_id}",
              response_model=schemas.OrderItemResponse)
async def update_order_item_status_by_id(
    order_item_id: int,
    sb: SB,
    # Validated at the boundary rather than left to the check constraint on
    # order_items.kitchen_status, which turns a typo into a database error.
    updated_status: KitchenStatus = Query(...),
    payload: dict = Depends(require_staff)
):
    store_id = payload.get("store_id")
    resp = await sb.table("order_items").update({"kitchen_status": updated_status.value}) \
        .eq("id", order_item_id).eq("store_id", store_id).execute()

    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"order item with id {order_item_id} not found")

    return resp.data[0]


@router.patch("/{order_item_id}",
              response_model=schemas.OrderItemResponse)
async def update_order_item_by_id(
    order_item_id: int,
    update_data: schemas.OrderItemUpdate,
    sb: SB,
    payload: dict = Depends(require_staff)
):
    store_id = payload.get("store_id")
    update_dict = update_data.model_dump(mode="json", exclude_unset=True)

    if not update_dict:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="There is nothing to update")

    if update_data.order_id is not None:
        order = await sb.table("orders").select("id").eq("id", update_data.order_id) \
            .eq("store_id", store_id).execute()
        if not order.data:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no order id with id {update_data.order_id}")

    menu_item_row = None
    if update_data.menu_item_id is not None:
        menu_item = await sb.table("menu_items").select("id, name, price, add_ons, disabled_add_ons").eq("id", update_data.menu_item_id) \
            .eq("store_id", store_id).execute()
        if not menu_item.data:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no menu item with id {update_data.menu_item_id}")
        menu_item_row = menu_item.data[0]
        # Repointed lines are repriced the way create_order_item prices a new
        # one. Keeping the old name and unit_price billed the old item while
        # checkout_table booked item performance against the new id.
        update_dict["name"] = menu_item_row["name"]
        update_dict["unit_price"] = menu_item_row["price"]

    if "add_ons" in update_dict:
        if menu_item_row is None:
            existing = await sb.table("order_items").select("menu_item_id").eq("id", order_item_id) \
                .eq("store_id", store_id).execute()
            if not existing.data:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no order item with id {order_item_id}")

            menu_item = await sb.table("menu_items").select("id, add_ons, disabled_add_ons") \
                .eq("id", existing.data[0]["menu_item_id"]).eq("store_id", store_id).execute()
            if not menu_item.data:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no menu item with id {existing.data[0]['menu_item_id']}")
            menu_item_row = menu_item.data[0]

        update_dict["add_ons"] = _resolve_add_on_prices(update_data.add_ons, menu_item_row)

    resp = await sb.table("order_items").update(update_dict).eq("id", order_item_id).eq("store_id", store_id).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no order item with id {order_item_id}")
    return resp.data[0]


@router.delete("/{order_item_id}",
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_order_item_by_id(
    order_item_id: int,
    sb: SB,
    payload: dict = Depends(require_staff)
):
    store_id = payload.get("store_id")
    resp = await sb.table("order_items").delete().eq("id", order_item_id).eq("store_id", store_id).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no order item with id {order_item_id}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
