from fastapi import APIRouter, status, HTTPException, Response, Depends

from typing import List
from datetime import date

from app.supabase_client import SB
from app.utilities.auth import require_admin_read_only, require_admin
from app.schemas import schemas as schemas

router = APIRouter(prefix="/api/daily_business_stats",
                   tags=["Daily Business Stats"])


@router.get("/all",
            response_model=List[schemas.DailyBusinessStatsResponse])
async def get_all_daily_business_stat(
    sb: SB,
    payload: dict = Depends(require_admin_read_only)
):
    store_id = payload.get("store_id")
    resp = await sb.table("daily_business_stats").select("*").eq("store_id", store_id).execute()
    return resp.data


# THIS FUNCTION USE QUERY PARAMETER INSTEAD
# USE /api/daily_business_stats/date/?tf_date=YYYY-MM-DD
@router.get("/date/",
            response_model=schemas.DailyBusinessStatsResponse)
async def get_daily_business_stat_by_date(
    tf_date: date,
    sb: SB,
    payload: dict = Depends(require_admin_read_only)
):
    store_id = payload.get("store_id")
    resp = await sb.table("daily_business_stats").select("*") \
        .eq("date", tf_date.isoformat()).eq("store_id", store_id).execute()

    if not resp.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Daily business stats of date {tf_date} is not existed")

    return resp.data[0]


@router.delete("/range",
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_daily_business_stats_by_range(
    start_date: date,
    end_date: date,
    sb: SB,
    payload: dict = Depends(require_admin)
):
    store_id = payload.get("store_id")

    if start_date > end_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="start_date must be before or equal to end_date")

    await sb.table("daily_business_stats").delete().eq("store_id", store_id) \
        .gte("date", start_date.isoformat()).lte("date", end_date.isoformat()).execute()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
