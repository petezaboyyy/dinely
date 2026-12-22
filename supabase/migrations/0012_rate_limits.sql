-- Throttle the two unauthenticated credential-guessing routes.
--
-- Neither POST /api/login/local nor POST /api/qr/{qr_token} had any rate
-- limiting, lockout or backoff. Staff passwords could be guessed at full
-- request rate, and the 8 character join code could be attacked in parallel
-- against a printed, public qr_token to join a seated party's session. The
-- comment on generate_join_code() rests that code's security on its size
-- "because there is no rate limiting in front of the login route", which is
-- the assumption this removes.
--
-- The counter lives here rather than in the process because the API runs on
-- Vercel, where a request may land on any instance and instances come and go.
-- An in-process counter would reset constantly and be trivially outrun by
-- opening parallel connections, which is worse than no control at all because
-- it looks like one. Postgres is the only state every instance already shares,
-- and no new service or dependency is introduced by using it.

create table if not exists rate_limits (
    bucket text primary key,
    window_started_at timestamptz not null,
    attempts integer not null default 0
);

alter table rate_limits enable row level security;

-- One statement, so two instances racing the same bucket cannot both read a
-- stale count: the ON CONFLICT path takes a row lock and the arithmetic
-- happens inside it. The window is fixed rather than sliding, which is the
-- cheaper approximation: an attacker can spend one full allowance at the end
-- of a window and another at the start of the next. That is bounded at twice
-- the limit and irrelevant at these numbers.
create or replace function consume_rate_limit(
    p_bucket text,
    p_limit integer,
    p_window_seconds integer
)
returns jsonb language plpgsql
set search_path = public, pg_temp
as $$
declare
    v_now timestamptz := now();
    v_expired_before timestamptz := now() - make_interval(secs => p_window_seconds);
    v_attempts integer;
    v_window timestamptz;
begin
    insert into rate_limits (bucket, window_started_at, attempts)
    values (p_bucket, v_now, 1)
    on conflict (bucket) do update
    set attempts = case
            when rate_limits.window_started_at < v_expired_before then 1
            else rate_limits.attempts + 1
        end,
        window_started_at = case
            when rate_limits.window_started_at < v_expired_before then v_now
            else rate_limits.window_started_at
        end
    returning attempts, window_started_at into v_attempts, v_window;

    return jsonb_build_object(
        'allowed', v_attempts <= p_limit,
        'attempts', v_attempts,
        'retry_after', greatest(
            0,
            ceil(extract(epoch from (v_window + make_interval(secs => p_window_seconds)) - v_now))
        )
    );
end;
$$;

-- Rows for windows nobody has touched in a day are dead weight. There is no
-- scheduler configured on this project, so this is a function the operator can
-- call rather than a cron job; the table stays small either way, since a
-- bucket is reused rather than appended to.
create or replace function prune_rate_limits()
returns integer language plpgsql
set search_path = public, pg_temp
as $$
declare
    v_deleted integer;
begin
    delete from rate_limits where window_started_at < now() - interval '1 day';
    get diagnostics v_deleted = row_count;
    return v_deleted;
end;
$$;

-- Called after a successful authentication so an honest sign-in does not leave
-- the account's budget spent. Without it the counter climbs on successes too,
-- and an attacker could hold a named staff account at the cap with roughly one
-- request every ninety seconds.
create or replace function clear_rate_limit(p_bucket text)
returns void language plpgsql
set search_path = public, pg_temp
as $$
begin
    delete from rate_limits where bucket = p_bucket;
end;
$$;

notify pgrst, 'reload schema';
