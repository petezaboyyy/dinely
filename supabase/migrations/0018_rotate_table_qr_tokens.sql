-- Give every table a fresh qr_token.
--
-- Until the backend change that ships with this migration, the printed token
-- reached three logs: supabase-py's httpx client printed every PostgREST URL,
-- table lookups included, and the customer join route and the page a scan
-- opens both carried the token in their URL, which the host keeps in its
-- request log. The code no longer does any of that, but every token issued
-- before it may sit in a retained log, and a token alone opens a free table.
-- Replacing them all makes those copies worthless.
--
-- Effect: every printed sticker stops seating diners as soon as this runs.
-- Print the new QR for each table from the admin table view, which now encodes
-- the token in the URL fragment (/customer#token=...). Parties already seated
-- are not affected: their session hangs on session_token, which is untouched.
--
-- The new value is two random UUIDs without dashes: 64 hex characters, about
-- 244 random bits, the full width of the varchar(64) column. gen_random_uuid()
-- is built into Postgres 13 and later, so no extension is required.

update tables
set qr_token = replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', ''),
    updated_at = now();
