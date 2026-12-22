from fastapi import APIRouter, status, HTTPException, Response, Depends

from typing import List
from datetime import date

from app.supabase_client import SB
from app.utilities.auth import require_admin_read_only, require_admin
from app.schemas import schemas as schemas

router = APIRouter(prefix="/api/daily_item_performance",
                   tags=["Daily Item Performance"])


@router.get("/all",
            response_model=List[schemas.DailyItemPerformanceResponse])
async def get_all_daily_item_performace(
    sb: SB,
    payload: dict = Depends(require_admin_read_only)
):
    store_id = payload.get("store_id")
    resp = await sb.table("daily_item_performance").select("*, menu_item:menu_items(*)").eq("store_id", store_id).execute()
    return resp.data


# item_id = menu_item_id (daily item performace dont have id)
@router.get("/all_time/{item_id}",
            response_model=List[schemas.DailyItemPerformanceResponse])
async def get_all_time_daily_item_performance_by_id(
    item_id: int,
    sb: SB,
    payload: dict = Depends(require_admin_read_only)
):
    store_id = payload.get("store_id")
    menu_item = await sb.table("menu_items").select("id").eq("id", item_id).eq("store_id", store_id).execute()
    if not menu_item.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"There is no menu item with id {item_id}")

    resp = await sb.table("daily_item_performance").select("*, menu_item:menu_items(*)") \
        .eq("menu_item_id", item_id).eq("store_id", store_id).execute()

    return resp.data


@router.delete("/range",
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_daily_item_performance_by_range(
    start_date: date,
    end_date: date,
    sb: SB,
    payload: dict = Depends(require_admin)
):
    store_id = payload.get("store_id")

    if start_date > end_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="start_date must be before or equal to end_date")

    await sb.table("daily_item_performance").delete().eq("store_id", store_id) \
        .gte("date", start_date.isoformat()).lte("date", end_date.isoformat()).execute()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
