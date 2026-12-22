-- A4: the QR token is printed and public, so it cannot be the credential that
-- lets a device join a table session. Demote qr_token to a table identifier and
-- introduce a per-session join code held by the people actually at the table.

alter table tables add column if not exists join_code varchar(16);

-- Tables that are mid-session when this migration lands would otherwise hold a
-- null join_code for the rest of that session, and the login route fails closed
-- on null. That is safe but it strands a seated party: they would be told to ask
-- for a code that does not exist. Mint one for each of them.
--
-- One UPDATE per row, deliberately. The generator is an uncorrelated sub-select,
-- so as a single set-based UPDATE the planner hoists it to an InitPlan and
-- evaluates it exactly once, handing every table the SAME code. Verified against
-- this project: the set-based form returned one identical code for three rows.
-- A separate statement per row re-evaluates it each time.
--
-- Built only on core functions, so this migration assumes no extension and no
-- extensions schema. gen_random_uuid has been in core since PostgreSQL 13 and is
-- CSPRNG-backed. Its version and variant nibbles are fixed, at 1-indexed
-- positions 13 and 17 of the dashless text, so they are stripped first: left in,
-- the seventh character would be drawn from 16 values rather than 30.
--
-- Ambiguous characters (I, L, O, U, 0, 1) are left out so a code survives being
-- read aloud. Mirrors generate_join_code() in fastapi/app/utilities/qr_code.py.
-- The modulo folds 256 onto 30, which favours the first 16 characters by 9/256
-- against 8/256: about 0.01 bits per character, immaterial against a code that
-- dies at checkout.
do $backfill$
declare
    r record;
begin
    -- Mirrors the login gate exactly. Not status <> 'free': tables.status is
    -- nullable, NULL <> 'free' is NULL, and a staff PATCH can leave a NULL
    -- status on a table that still holds a live session_token.
    for r in select id from tables where session_token is not null and join_code is null loop
        update tables set join_code = (
            select string_agg(
                substr('ABCDEFGHJKMNPQRSTVWXYZ23456789',
                       1 + (('x' || substr(hx, 1 + i * 2, 2))::bit(8)::int % 30), 1),
                '' order by i)
            from (
                select substr(u, 1, 12) || substr(u, 14, 3) || substr(u, 18, 15) as hx
                from (select replace(gen_random_uuid()::text, '-', '') as u) raw
            ) s,
            generate_series(0, 7) as i
        )
        where id = r.id;
    end loop;
end
$backfill$;

-- Redefinition of 0002_functions.sql:158. Only change: the join code is cleared
-- with the session token at checkout, so a code never outlives its party.
create or replace function checkout_table(p_table_id integer, p_num_customers integer, p_store_id integer)
returns jsonb language plpgsql as $$
declare
    v_table tables%rowtype;
    v_order orders%rowtype;
    v_now timestamptz := now();
    v_revenue numeric := 0;
    r record;
    v_order_number integer;
begin
    select * into v_table from tables where id = p_table_id and store_id = p_store_id;
    if not found then
        raise exception 'Invalid table id : %', p_table_id using errcode = 'P0400';
    end if;
    if v_table.status = 'free' then
        raise exception 'This table is currently free' using errcode = 'P0400';
    end if;
    if v_table.status <> 'waiting_for_payment' then
        raise exception 'Table must be in ''Waiting for Payment'' status to checkout' using errcode = 'P0400';
    end if;

    if not exists (select 1 from customers where table_id = p_table_id and is_active is true) then
        raise exception 'No customer on this table at the moment' using errcode = 'P0400';
    end if;

    select * into v_order from orders
    where table_id = p_table_id and session_token = v_table.session_token and status = 'pending'
    limit 1;
    if not found then
        raise exception 'There is no active order for table %', p_table_id using errcode = 'P0400';
    end if;

    for r in select * from order_items where order_id = v_order.id loop
        v_revenue := v_revenue + (r.unit_price + addons_total(r.add_ons)) * r.quantity;
        if r.menu_item_id is not null then
            perform upsert_item_performance(p_store_id, r.menu_item_id, r.quantity);
        end if;
    end loop;

    perform upsert_business_stats(p_store_id, v_revenue, 1, 1, 0, p_num_customers);

    select greatest(coalesce(sum(total_orders), 0)::integer, 1) into v_order_number
    from daily_business_stats where store_id = p_store_id;

    update orders set status = 'paid', updated_at = v_now, is_paid = true, order_number = v_order_number
    where id = v_order.id;

    update tables set status = 'free', session_token = null, join_code = null,
                      session_started_at = null, updated_at = v_now
    where id = p_table_id;

    update customers set is_active = false, updated_at = v_now
    where table_id = p_table_id and is_active is true;

    return jsonb_build_object('message', 'Checkout successfully', 'order_number', v_order_number);
end;
$$;
