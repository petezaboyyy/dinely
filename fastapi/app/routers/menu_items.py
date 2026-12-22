from fastapi import APIRouter, UploadFile, File, status, HTTPException, Response, Depends
from app.utilities.upload import upload_image_to_supabase

from datetime import datetime
from typing import List

from app.supabase_client import SB, eq_store_id
from app.utilities.auth import get_jwt_payload, require_admin, require_kitchen
from app.schemas import schemas as schemas
from app.utilities.timezone import BANGKOK_TZ

router = APIRouter(prefix="/api/menu_item",
                   tags=["Menu Items"])


@router.post("/create",
             response_model=schemas.MenuItemResponse,
             status_code=status.HTTP_201_CREATED)
async def create_menu_item(item: schemas.MenuItemCreate,
                     sb: SB,
                     payload: dict = Depends(require_admin)):
    store_id = payload.get("store_id")
    exist = await sb.table("menu_items").select("id").eq("name", item.name) \
        .is_("deleted_at", None).eq("store_id", store_id).limit(1).execute()

    if exist.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"The menu {item.name} is already existed")

    if item.category_id is not None:
        check_cat = await sb.table("categories").select("id").eq("id", item.category_id).eq("store_id", store_id).limit(1).execute()
        if not check_cat.data:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no category with id of {item.category_id}")

    new_item = item.model_dump(mode="json")
    new_item["store_id"] = store_id

    resp = await sb.table("menu_items").insert(new_item).execute()
    return resp.data[0]


@router.post("/upload_image")
async def upload_menu_image(file: UploadFile = File(...),
                            payload: dict = Depends(require_admin)):
    url = await upload_image_to_supabase(file)
    return {"image_url": url}


@router.get("/all",
            response_model=List[schemas.MenuItemResponse])
async def get_all_menu_item(sb: SB,
                            payload: dict = Depends(get_jwt_payload)):
    store_id = payload.get("store_id")
    resp = await eq_store_id(sb.table("menu_items").select("*").is_("deleted_at", None), store_id).execute()
    return resp.data


@router.get("/{item_id}",
            response_model=schemas.MenuItemResponse)
async def get_menu_item_by_id(item_id: int,
                              sb: SB,
                              payload: dict = Depends(get_jwt_payload)):
    store_id = payload.get("store_id")
    resp = await eq_store_id(sb.table("menu_items").select("*").eq("id", item_id).is_("deleted_at", None), store_id).execute()

    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"there is no item with the id of {item_id}")

    return resp.data[0]


@router.patch("/{item_id}",
              response_model=schemas.MenuItemResponse)
async def update_menu_item_by_id(item_id: int,
                           update_data: schemas.MenuItemUpdate,
                           sb: SB,
                           payload: dict = Depends(require_admin)):
    store_id = payload.get("store_id")
    update_dict = update_data.model_dump(mode="json", exclude_unset=True)

    if not update_dict:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="There is nothing to update")

    if "category_id" in update_dict:
        check_cat = await sb.table("categories").select("id").eq("id", update_dict["category_id"]).eq("store_id", store_id).limit(1).execute()
        if not check_cat.data:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"There is no category with id of {update_dict['category_id']}")

    resp = await sb.table("menu_items").update(update_dict).eq("id", item_id) \
        .is_("deleted_at", None).eq("store_id", store_id).execute()

    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"there is no item with the id of {item_id}")

    return resp.data[0]


@router.patch("/{item_id}/availability",
              response_model=schemas.MenuItemResponse)
async def toggle_menu_item_availability(item_id: int,
                           sb: SB,
                           payload: dict = Depends(require_kitchen)):
    store_id = payload.get("store_id")
    current = await sb.table("menu_items").select("available").eq("id", item_id) \
        .is_("deleted_at", None).eq("store_id", store_id).execute()

    if not current.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"there is no item with the id of {item_id}")

    resp = await sb.table("menu_items").update({"available": not current.data[0]["available"]}) \
        .eq("id", item_id).eq("store_id", store_id).execute()
    return resp.data[0]


@router.patch("/{item_id}/addon_availability")
async def toggle_addon_availability(
    item_id: int,
    body: schemas.AddOnAvailabilityUpdate,
    sb: SB,
    payload: dict = Depends(require_kitchen)
):
    store_id = payload.get("store_id")
    addon_name = body.addon_name
    enabled = body.enabled

    current = await sb.table("menu_items").select("add_ons, disabled_add_ons").eq("id", item_id) \
        .is_("deleted_at", None).eq("store_id", store_id).execute()

    if not current.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"there is no item with the id of {item_id}")

    add_ons = dict(current.data[0]["add_ons"] or {})
    disabled_add_ons = dict(current.data[0]["disabled_add_ons"] or {})

    if enabled:
        if addon_name in disabled_add_ons:
            add_ons[addon_name] = disabled_add_ons.pop(addon_name)
    else:
        if addon_name in add_ons:
            disabled_add_ons[addon_name] = add_ons.pop(addon_name)

    resp = await sb.table("menu_items").update({"add_ons": add_ons, "disabled_add_ons": disabled_add_ons}) \
        .eq("id", item_id).eq("store_id", store_id).execute()

    return {"add_ons": resp.data[0]["add_ons"], "disabled_add_ons": resp.data[0]["disabled_add_ons"]}


@router.delete("/{item_id}",
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_menu_item_by_id(item_id: int,
                           sb: SB,
                           payload: dict = Depends(require_admin)):
    store_id = payload.get("store_id")
    resp = await sb.table("menu_items").update({"deleted_at": datetime.now(BANGKOK_TZ).isoformat()}) \
        .eq("id", item_id).is_("deleted_at", None).eq("store_id", store_id).execute()

    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"there is no item with the id of {item_id}")

    return Response(status_code=status.HTTP_204_NO_CONTENT)
