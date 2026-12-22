-- One username per store.
--
-- staff.username had no unique constraint at all, so two stores could each
-- have an "admin" and POST /api/login/local, where store_id is optional, would
-- check the supplied password against whichever row PostgREST returned first.
-- The route now refuses an ambiguous bare username outright; this constraint
-- is what stops the ambiguity from being created in the first place.
--
-- Two notes for whoever applies this:
--
--  * The migration fails if the live table already holds duplicate
--    (store_id, username) pairs. Dedupe them first. This query lists them:
--        select store_id, username, count(*)
--        from staff group by store_id, username having count(*) > 1;
--
--  * staff.store_id is nullable, and Postgres treats every null as distinct
--    under a plain unique constraint, so pre-existing rows with a null store
--    can still share a username with each other. Those rows come from the old
--    unauthenticated /api/staff/setup, which now always writes a real
--    store_id, so no new ones are created. Making store_id NOT NULL would fix
--    the remainder but it is a schema change beyond this finding.

alter table staff
    add constraint staff_store_id_username_key unique (store_id, username);
