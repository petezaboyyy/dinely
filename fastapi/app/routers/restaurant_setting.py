from fastapi import APIRouter, status, HTTPException, Response, Depends

from typing import List

from app.supabase_client import SB, eq_store_id
from app.utilities.auth import get_jwt_payload, require_admin
from app.schemas import schemas as schemas

router = APIRouter(prefix="/api/restaurant_setting",
                   tags=["Restaurant Settings"])


@router.post("/create",
               response_model=schemas.RestaurantSettingResponse,
               status_code=status.HTTP_201_CREATED)
async def create_restaurant_setting(restaurant: schemas.RestaurantSettingCreate,
                              sb: SB,
                              payload: dict = Depends(require_admin)):
    store_id = payload.get("store_id")
    exist = await sb.table("restaurant_settings").select("id").eq("name", restaurant.name).eq("store_id", store_id).limit(1).execute()

    if exist.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"The restaurant {restaurant.name} is already existed")

    new_restaurant = restaurant.model_dump(mode="json")
    new_restaurant["store_id"] = store_id

    resp = await sb.table("restaurant_settings").insert(new_restaurant).execute()
    return resp.data[0]


@router.get("/all",
            response_model=List[schemas.RestaurantSettingResponse])
async def get_all_restaurant_setting(sb: SB,
                                     payload: dict = Depends(get_jwt_payload)):
    store_id = payload.get("store_id")
    resp = await eq_store_id(sb.table("restaurant_settings").select("*"), store_id).execute()
    return resp.data


@router.get("/{restaurant_id}",
            response_model=schemas.RestaurantSettingResponse)
async def get_restaurant_setting_by_id(restaurant_id: int,
                                       sb: SB,
                                       payload: dict = Depends(get_jwt_payload)):
    store_id = payload.get("store_id")
    resp = await eq_store_id(sb.table("restaurant_settings").select("*").eq("id", restaurant_id), store_id).execute()

    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no restaurant with the id of {restaurant_id}")

    return resp.data[0]


@router.patch("/{restaurant_id}",
              response_model=schemas.RestaurantSettingResponse)
async def update_restaurant_setting_by_id(restaurant_id: int,
                                    update_data: schemas.RestaurantSettingUpdate,
                                    sb: SB,
                                    payload: dict = Depends(require_admin)):
    store_id = payload.get("store_id")
    update_dict = update_data.model_dump(mode="json", exclude_unset=True)

    if not update_dict:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="There is nothing to update")

    resp = await sb.table("restaurant_settings").update(update_dict).eq("id", restaurant_id).eq("store_id", store_id).execute()

    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no restaurant with the id of {restaurant_id}")

    return resp.data[0]


@router.delete("/{restaurant_id}",
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_restaurant_setting_by_id(restaurant_id: int,
                                    sb: SB,
                                    payload: dict = Depends(require_admin)):
    store_id = payload.get("store_id")
    query_restaurant = await sb.table("restaurant_settings").select("id").eq("id", restaurant_id).eq("store_id", store_id).execute()

    if not query_restaurant.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no restaurant with the id of {restaurant_id}")

    await sb.table("restaurant_settings").delete().eq("id", restaurant_id) \
        .eq("store_id", store_id).execute()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
