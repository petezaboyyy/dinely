from fastapi import APIRouter, status, HTTPException, Response, Depends, Query

from decimal import Decimal
from typing import List

from app.supabase_client import SB, eq_store_id
from app.utilities.auth import require_customer_read_only, require_staff, require_admin, require_staff_read_only, get_jwt_payload
from app.schemas import schemas as schemas
from app.enums import PaymentMethod
from app.utilities.timezone import BANGKOK_TZ
from datetime import datetime

router = APIRouter(prefix="/api/order",
                   tags=["Orders"])


@router.post("/make/{customer_id}")
async def make_order_by_customer_id(
    customer_id: int,
    sb: SB,
    payload: dict = Depends(require_customer_read_only)
):
    customer_id = int(payload["sub"])
    store_id = payload.get("store_id")
    if store_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token is missing store scope")
    result = await sb.rpc("make_order", {
        "p_customer_id": customer_id,
        "p_store_id": store_id,
    }).execute()
    return result.data


@router.post("/checkout/{table_id}")
async def order_checkout(
    table_id: int,
    sb: SB,
    # Bounded because checkout_table accumulates this straight into
    # daily_business_stats.total_customers. Unbounded, it is a write into the
    # financial record from a query string.
    num_of_customer: int = Query(ge=1, le=1000),
    # Stored on the paid order. The enum refuses anything but the three
    # methods the cashier can pick before the RPC is called.
    payment_method: PaymentMethod = Query(),
    payload: dict = Depends(require_staff)
):
    store_id = payload.get("store_id")
    result = await sb.rpc("checkout_table", {
        "p_table_id": table_id,
        "p_num_customers": num_of_customer,
        "p_store_id": store_id,
        "p_payment_method": payment_method.value,
    }).execute()
    return result.data


@router.get("/history",
            response_model=List[schemas.OrderResponseWithOrderItem])
async def get_order_history(
    sb: SB,
    payload: dict = Depends(require_staff_read_only)
):
    store_id = payload.get("store_id")

    # The kitchen's history: orders whose items it has finished, paid or not.
    # PostgREST cannot express "every live item is finished", so a window of
    # recent non-cancelled orders is read and filtered here. The window is
    # wider than the 10 returned so orders still cooking do not crowd them out.
    resp = await sb.table("orders").select("*, order_items(*)") \
        .eq("store_id", store_id).neq("status", "cancelled") \
        .order("updated_at", desc=True).limit(50).execute()

    finished = []
    for order in resp.data or []:
        live = [
            item for item in order.get("order_items") or []
            if item.get("kitchen_status") != "cancelled"
        ]
        if live and all(item.get("kitchen_status") == "finished" for item in live):
            finished.append(order)
        if len(finished) == 10:
            break

    return finished


@router.get("/get_table_price/{table_id}")
async def get_order_price_by_table_id(
    table_id: int,
    sb: SB,
    payload: dict = Depends(require_staff_read_only)
):
    store_id = payload.get("store_id")

    table = await sb.table("tables").select("id").eq("id", table_id).eq("store_id", store_id).execute()
    if not table.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Table not found")

    order = await sb.table("orders").select("id, order_items(*)") \
        .eq("table_id", table_id).eq("store_id", store_id).eq("status", "pending").execute()
    if not order.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No pending order for this table")

    order_row = order.data[0]

    settings_resp = await sb.table("restaurant_settings").select("service_charge_pct, tax_pct").eq("store_id", store_id).execute()
    if settings_resp.data:
        service_charge_pct = Decimal(str(settings_resp.data[0]["service_charge_pct"] or "0"))
        tax_pct = Decimal(str(settings_resp.data[0]["tax_pct"] or "0"))
    else:
        service_charge_pct = Decimal("0")
        tax_pct = Decimal("0")

    sub_total = Decimal("0")
    for item in order_row["order_items"]:
        item_price = Decimal(str(item["unit_price"] or "0"))

        if item["add_ons"]:
            for name, price in item["add_ons"].items():
                try:
                    item_price += Decimal(str(price))
                except (ValueError, TypeError):
                    continue

        sub_total += (item_price * item["quantity"])

    service_charge = (sub_total * service_charge_pct) / Decimal("100")
    tax = ((sub_total + service_charge) * tax_pct) / Decimal("100")
    grand_total = sub_total + service_charge + tax

    return {
        "order_id": order_row["id"],
        "total_table_price": str(grand_total)
    }


@router.get("/get_table/{table_id}",
            response_model=List[schemas.OrderResponseWithOrderItem])
async def get_order_by_table_id(
    table_id: int,
    sb: SB,
    payload: dict = Depends(get_jwt_payload)
):
    store_id = payload.get("store_id")
    if str(payload.get("role") or "").lower() == "customer":
        token_table_id = payload.get("table_id")
        if token_table_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token is missing table scope")
        if str(table_id) != str(token_table_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No pending order for this table")
        token_sub = payload.get("sub")
        if token_sub is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token is missing customer scope")
        customer = await eq_store_id(
            sb.table("customers").select("session_token").eq("id", token_sub),
            store_id
        ).execute()
        if not customer.data:
            return []

    query = sb.table("orders").select("*, order_items(*)") \
        .eq("table_id", table_id).eq("status", "pending")
    resp = await eq_store_id(query, store_id).execute()

    if str(payload.get("role") or "").lower() == "customer":
        return [
            order for order in resp.data
            if str(order.get("session_token")) == str(customer.data[0].get("session_token"))
        ]

    return resp.data


@router.get("/get_customer/{customer_id}",
            response_model=List[schemas.OrderResponseWithOrderItem])
async def get_order_by_customer_id(
    customer_id: int,
    sb: SB,
    payload: dict = Depends(get_jwt_payload)
):
    store_id = payload.get("store_id")
    if str(payload.get("role") or "").lower() == "customer":
        token_sub = payload.get("sub")
        if token_sub is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token is missing customer scope")
        if str(customer_id) != str(token_sub):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no customer with id of {customer_id}")

    query = sb.table("orders").select("*, order_items(*)").eq("customer_id", customer_id)
    resp = await eq_store_id(query, store_id).execute()
    return resp.data


@router.get("/all",
            response_model=List[schemas.OrderResponse])
async def get_all_order(
    sb: SB,
    payload: dict = Depends(require_staff_read_only)
):
    store_id = payload.get("store_id")
    resp = await sb.table("orders").select("*").eq("store_id", store_id).execute()
    return resp.data


@router.get("/{order_id}",
            response_model=schemas.OrderResponse)
async def get_order_by_id(
    order_id: int,
    sb: SB,
    payload: dict = Depends(get_jwt_payload)
):
    store_id = payload.get("store_id")
    resp = await eq_store_id(sb.table("orders").select("*").eq("id", order_id), store_id).execute()
    if not resp.data:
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
            or str(resp.data[0].get("table_id")) != str(token_table_id)
            or str(resp.data[0].get("session_token")) != str(customer.data[0].get("session_token"))
        ):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no order with id {order_id}")

    return resp.data[0]


@router.patch("/cancel/{order_id}")
async def cancel_order_by_id(
    order_id: int,
    sb: SB,
    payload: dict = Depends(require_staff)
):
    store_id = payload.get("store_id")
    result = await sb.rpc("cancel_order", {"p_order_id": order_id, "p_store_id": store_id}).execute()
    return result.data


@router.patch("/{order_id}",
              response_model=schemas.OrderResponse)
async def update_order_by_id(
    order_id: int,
    update_data: schemas.OrderUpdate,
    sb: SB,
    payload: dict = Depends(require_staff)
):
    store_id = payload.get("store_id")
    update_dict = update_data.model_dump(mode="json", exclude_unset=True)

    if not update_dict:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="There is nothing to update")

    if update_data.table_id is not None:
        table = await sb.table("tables").select("id").eq("id", update_data.table_id) \
            .eq("store_id", store_id).execute()
        if not table.data:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no table with id {update_data.table_id}")

    if update_data.customer_id is not None:
        customer = await sb.table("customers").select("id").eq("id", update_data.customer_id) \
            .eq("store_id", store_id).execute()
        if not customer.data:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no customer with id {update_data.customer_id}")

    update_dict["updated_at"] = datetime.now(BANGKOK_TZ).isoformat()

    resp = await sb.table("orders").update(update_dict).eq("id", order_id).eq("store_id", store_id).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no order with id {order_id}")
    return resp.data[0]


@router.delete("/{order_id}",
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_order_by_id(
    order_id: int,
    sb: SB,
    payload: dict = Depends(require_admin)
):
    store_id = payload.get("store_id")
    resp = await sb.table("orders").delete().eq("id", order_id).eq("store_id", store_id).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no order with id {order_id}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
