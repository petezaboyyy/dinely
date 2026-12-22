-- Pin search_path on every function.
--
-- None of these is SECURITY DEFINER, confirmed by both reviewers, so an
-- unpinned search_path is not a privilege escalation path in this schema: a
-- function runs as its caller, and a caller who could plant a shadowing object
-- on the search path could already do whatever the function does. It is still
-- the Supabase linter finding that has been open on this project, and pinning
-- it removes a whole class of future surprise if any of these ever becomes
-- SECURITY DEFINER.
--
-- ALTER FUNCTION is used rather than restating the bodies, so this migration
-- changes no logic and cannot drift from what the bodies actually do. Each
-- signature below is the live one after 0004, 0005, 0006 and 0008; the
-- one-argument make_order from 0002 was dropped by 0004 and is not listed.

alter function addons_total(jsonb)
    set search_path = public, pg_temp;

alter function upsert_item_performance(integer, integer, integer)
    set search_path = public, pg_temp;

alter function upsert_business_stats(integer, numeric, integer, integer, integer, integer)
    set search_path = public, pg_temp;

alter function make_order(integer, integer)
    set search_path = public, pg_temp;

alter function checkout_table(integer, integer, integer)
    set search_path = public, pg_temp;

alter function cancel_order(integer, integer)
    set search_path = public, pg_temp;

alter function kitchen_done(integer[], integer)
    set search_path = public, pg_temp;

alter function register_merchant(integer, integer, text, text, text)
    set search_path = public, pg_temp;

-- create_store_with_owner is not listed here. 0011 replaces it with a
-- four-argument form that pins search_path in its own definition, and pinning
-- the three-argument form first would only be undone a migration later.
