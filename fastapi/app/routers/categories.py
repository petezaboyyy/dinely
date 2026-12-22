from fastapi import APIRouter, status, HTTPException, Response, Depends

from typing import List

from app.supabase_client import SB, eq_store_id
from app.utilities.auth import get_jwt_payload, require_admin
from app.schemas import schemas as schemas

router = APIRouter(prefix="/api/category",
                   tags=["Categories"])


@router.post("/create",
             response_model=schemas.CategoryResponse,
             status_code=status.HTTP_201_CREATED,)
async def create_category(
    cat: schemas.CategoryCreate,
    sb: SB,
    payload: dict = Depends(require_admin)
):
    store_id = payload.get("store_id")
    exist = await sb.table("categories").select("id").eq("name", cat.name).eq("store_id", store_id).limit(1).execute()

    if exist.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Category {cat.name} is already existed")

    new_cat = cat.model_dump(mode="json")
    new_cat["store_id"] = store_id

    resp = await sb.table("categories").insert(new_cat).execute()
    return resp.data[0]


@router.get("/all",
            response_model=List[schemas.CategoryResponse])
async def get_all_category(sb: SB,
                           payload: dict = Depends(get_jwt_payload)):
    store_id = payload.get("store_id")
    resp = await eq_store_id(sb.table("categories").select("*"), store_id).execute()
    return resp.data


@router.get("/{cat_id}",
            response_model=schemas.CategoryResponse)
async def get_category_by_id(
    cat_id: int,
    sb: SB,
    payload: dict = Depends(get_jwt_payload)
):
    store_id = payload.get("store_id")
    resp = await eq_store_id(sb.table("categories").select("*").eq("id", cat_id), store_id).execute()

    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no category with the id of {cat_id}")

    return resp.data[0]


@router.patch("/{cat_id}",
              response_model=schemas.CategoryResponse)
async def update_category_by_id(
    cat_id: int,
    update_data: schemas.CategoryUpdate,
    sb: SB,
    payload: dict = Depends(require_admin)
):
    store_id = payload.get("store_id")
    update_dict = update_data.model_dump(mode="json", exclude_unset=True)

    if not update_dict:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="There is nothing to update")

    resp = await sb.table("categories").update(update_dict).eq("id", cat_id).eq("store_id", store_id).execute()

    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no category with the id of {cat_id}")

    return resp.data[0]


@router.delete("/{cat_id}",
               status_code=status.HTTP_204_NO_CONTENT,)
async def delete_category_by_id(
    cat_id: int,
    sb: SB,
    payload: dict = Depends(require_admin)
):
    store_id = payload.get("store_id")
    cat = await sb.table("categories").select("id, name").eq("id", cat_id).eq("store_id", store_id).execute()

    if not cat.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no category with the id of {cat_id}")

    active = await sb.table("menu_items").select("id").eq("category_id", cat_id) \
        .eq("store_id", store_id).is_("deleted_at", None).limit(1).execute()
    if active.data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot delete category '{cat.data[0]['name']}' because it still has active menu items. Remove or reassign them first."
        )

    # Deleted menu items are kept (soft delete) and still point at their old
    # category, which the foreign key would refuse to drop. Their bills and
    # stats carry the item name, not the category, so detaching them is safe.
    await sb.table("menu_items").update({"category_id": None}).eq("category_id", cat_id) \
        .eq("store_id", store_id).filter("deleted_at", "not.is", "null").execute()

    await sb.table("categories").delete().eq("id", cat_id).eq("store_id", store_id).execute()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
