from fastapi import APIRouter, status, HTTPException, Response, Depends

from typing import List

from app.supabase_client import SB, eq_store_id
from app.utilities.auth import require_customer_read_only, require_staff_read_only, get_jwt_payload
from app.schemas import schemas as schemas

router = APIRouter(prefix="/api/cart_item",
                   tags=["Cart Items"])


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
             response_model=schemas.CartItemResponse,
             status_code=status.HTTP_201_CREATED)
async def create_cart_item(
    cart_item: schemas.CartItemCreate,
    sb: SB,
    payload: dict = Depends(require_customer_read_only)
):
    customer_id = int(payload["sub"])
    store_id = payload.get("store_id")

    customer = await eq_store_id(sb.table("customers").select("id").eq("id", customer_id), store_id).execute()
    if not customer.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no customer with id of {customer_id}")

    menu_item = await eq_store_id(
        sb.table("menu_items").select("id, add_ons, disabled_add_ons").eq("id", cart_item.menu_item_id).is_("deleted_at", None),
        store_id
    ).execute()
    if not menu_item.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no menu item with id of {cart_item.menu_item_id}")

    new_cart_item = cart_item.model_dump(mode="json")
    new_cart_item["customer_id"] = customer_id
    new_cart_item["store_id"] = store_id
    new_cart_item["add_ons"] = _resolve_add_on_prices(cart_item.add_ons, menu_item.data[0])

    resp = await sb.table("cart_items").insert(new_cart_item).execute()
    return resp.data[0]


#stand for quick add!
@router.post("/qadd")
async def quick_add_cart_item(
    add_item: schemas.CartItemQuickUpdate,
    sb: SB,
    payload: dict = Depends(require_customer_read_only)
):
    customer_id = int(payload["sub"])
    store_id = payload.get("store_id")

    menu_item = await eq_store_id(
        sb.table("menu_items").select("id").eq("id", add_item.menu_item_id).is_("deleted_at", None),
        store_id
    ).execute()
    if not menu_item.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no menu item with id of {add_item.menu_item_id}")

    existing = await eq_store_id(
        sb.table("cart_items").select("*")
        .eq("menu_item_id", add_item.menu_item_id)
        .eq("customer_id", customer_id),
        store_id
    ).execute()

    if existing.data:
        row = existing.data[0]
        new_qty = (row["quantity"] or 0) + 1
        await eq_store_id(
            sb.table("cart_items").update({"quantity": new_qty}).eq("id", row["id"]),
            store_id
        ).execute()
        return Response(status_code=status.HTTP_200_OK, content="Successfully add item to cart")

    new_cart_item = add_item.model_dump(mode="json")
    new_cart_item["customer_id"] = customer_id
    new_cart_item["store_id"] = store_id
    new_cart_item["quantity"] = 1

    await sb.table("cart_items").insert(new_cart_item).execute()
    return Response(status_code=status.HTTP_200_OK, content="Successfully create item to cart")


#stands for quick minus
@router.post("/qminus")
async def quick_minus_cart_item(
    minus_item: schemas.CartItemQuickUpdate,
    sb: SB,
    payload: dict = Depends(require_customer_read_only)
):
    customer_id = int(payload["sub"])
    store_id = payload.get("store_id")

    existing = await eq_store_id(
        sb.table("cart_items").select("*")
        .eq("customer_id", customer_id)
        .eq("menu_item_id", minus_item.menu_item_id),
        store_id
    ).execute()

    if not existing.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="There is no item to be minus in quantity")

    row = existing.data[0]
    if row["quantity"] is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Row existed but there is no item to be minus in quantity")

    current_quantity = row["quantity"] - 1
    if current_quantity <= 0:
        await eq_store_id(
            sb.table("cart_items").delete().eq("id", row["id"]),
            store_id
        ).execute()
        return Response(status_code=status.HTTP_204_NO_CONTENT, content="Successfully deleted cart item")

    await eq_store_id(
        sb.table("cart_items").update({"quantity": current_quantity}).eq("id", row["id"]),
        store_id
    ).execute()
    return Response(status_code=status.HTTP_200_OK, content="Successfully minus cart item in quantity")


@router.get("/get_customer/{customer_id}")
async def get_cart_item_by_customer_id(
    customer_id: int,
    sb: SB,
    payload: dict = Depends(require_customer_read_only)
):
    caller_id = int(payload["sub"])
    if customer_id != caller_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no customer with id of {customer_id}")

    store_id = payload.get("store_id")
    resp = await eq_store_id(
        sb.table("cart_items").select("*, menu_item:menu_items(name, price, image_url)")
        .eq("customer_id", caller_id),
        store_id
    ).execute()

    enriched = []
    for cart_item in resp.data:
        menu = cart_item.get("menu_item")
        enriched.append({
            "id": cart_item["id"],
            "menu_item_id": cart_item["menu_item_id"],
            "customer_id": cart_item["customer_id"],
            "quantity": cart_item["quantity"],
            "note": cart_item["notes"] or "",
            "addons": cart_item["add_ons"] or {},
            "name": menu["name"] if menu else "",
            "price": float(menu["price"]) if menu else 0,
            "image": menu["image_url"] if menu else "",
        })

    return enriched


@router.get("/all",
            response_model=List[schemas.CartItemResponse])
async def get_all_cart_item(
    sb: SB,
    payload: dict = Depends(require_staff_read_only)
):
    store_id = payload.get("store_id")
    resp = await sb.table("cart_items").select("*").eq("store_id", store_id).execute()
    return resp.data


@router.get("/{cart_item_id}",
            response_model=schemas.CartItemResponse)
async def get_cart_item_by_id(
    cart_item_id: int,
    sb: SB,
    payload: dict = Depends(get_jwt_payload)
):
    store_id = payload.get("store_id")
    resp = await eq_store_id(sb.table("cart_items").select("*").eq("id", cart_item_id), store_id).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no cart item with id of {cart_item_id}")

    if str(payload.get("role") or "").lower() == "customer":
        token_sub = payload.get("sub")
        if token_sub is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token is missing customer scope")
        if str(resp.data[0].get("customer_id")) != str(token_sub):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no cart item with id of {cart_item_id}")

    return resp.data[0]


@router.patch("/{cart_item_id}",
              response_model=schemas.CartItemResponse)
async def update_cart_item_by_id(
    cart_item_id: int,
    update_data: schemas.CartItemUpdate,
    sb: SB,
    payload: dict = Depends(require_customer_read_only)
):
    customer_id = int(payload["sub"])
    store_id = payload.get("store_id")

    update_dict = update_data.model_dump(mode="json", exclude_unset=True)
    update_dict.pop("customer_id", None)
    update_dict.pop("store_id", None)
    if not update_dict:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="There is nothing to update")

    current = await eq_store_id(
        sb.table("cart_items").select("*").eq("id", cart_item_id).eq("customer_id", customer_id),
        store_id
    ).execute()
    if not current.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no cart item with id of {cart_item_id}")

    target_menu_item_id = update_data.menu_item_id or current.data[0]["menu_item_id"]
    menu_item = await eq_store_id(
        sb.table("menu_items").select("id, add_ons, disabled_add_ons").eq("id", target_menu_item_id).is_("deleted_at", None),
        store_id
    ).execute()
    if not menu_item.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no menu item with id of {target_menu_item_id}")

    requested_add_ons = update_dict.get("add_ons", current.data[0].get("add_ons"))
    update_dict["add_ons"] = _resolve_add_on_prices(requested_add_ons, menu_item.data[0])

    resp = await eq_store_id(
        sb.table("cart_items").update(update_dict).eq("id", cart_item_id).eq("customer_id", customer_id),
        store_id
    ).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no cart item with id of {cart_item_id}")
    return resp.data[0]


@router.delete("/{cart_item_id}",
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_cart_item_by_id(
    cart_item_id: int,
    sb: SB,
    payload: dict = Depends(require_customer_read_only)
):
    customer_id = int(payload["sub"])
    store_id = payload.get("store_id")

    resp = await eq_store_id(
        sb.table("cart_items").delete().eq("id", cart_item_id).eq("customer_id", customer_id),
        store_id
    ).execute()
    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no cart item with id {cart_item_id}")
    return Response(status_code=status.HTTP_204_NO_CONTENT, content=f"Cart item with id of {cart_item_id} is deleted")
