from typing import Annotated

from fastapi import Depends
from supabase import AsyncClient, acreate_client

from app.config import settings

_client: AsyncClient | None = None


async def get_supabase() -> AsyncClient:
    global _client
    if _client is None:
        _client = await acreate_client(
            settings.supabase_project_url,
            settings.supabase_service_role_key,
        )
    return _client


SB = Annotated[AsyncClient, Depends(get_supabase)]


def eq_store_id(query, store_id: int | None):
    """
    Filter by store_id, translating None to IS NULL instead of PostgREST's
    literal "None" string (which .eq("store_id", None) would send, causing a
    type error). Matches the pre-migration SQLAlchemy `Model.store_id == None`
    behavior.

    store_id is nullable on most tenant tables (only the two stats tables
    declare it NOT NULL), so a None store_id selects the shared unowned rows,
    not nothing. That is why neither session check lets a store-less token
    through: _assert_staff_session_live and _assert_customer_session_live both
    reject one before any route can reach this helper with None.
    """
    if store_id is None:
        return query.is_("store_id", "null")
    return query.eq("store_id", store_id)
