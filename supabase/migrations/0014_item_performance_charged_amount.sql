-- Record item performance at the amount actually charged.
--
-- upsert_item_performance recomputed gross_revenue as the item's current menu
-- price times the day's running quantity. It threw away what each sale was
-- charged, ignored add-ons, and let an admin who edited a price mid-day
-- rewrite that morning's revenue for the item. The figure never reconciled
-- with daily_business_stats, which checkout_table books from
-- unit_price + addons_total(add_ons).
--
-- The function now takes the charged amount for the line and adds it, the same
-- way upsert_business_stats accumulates. It is only called from
-- checkout_table, never from the API, so the signature change stays inside the
-- database. Rows already written keep their old figure: what was charged for
-- them is not recoverable from daily_item_performance alone.

drop function if exists upsert_item_performance(integer, integer, integer);

create or replace function upsert_item_performance(
    p_store_id integer, p_menu_item_id integer, p_quantity integer, p_amount numeric
)
returns jsonb language plpgsql
set search_path = public, pg_temp
as $$
declare
    v_date date := (now() at time zone 'Asia/Bangkok')::date;
    v_created boolean;
begin
    perform 1 from menu_items
    where id = p_menu_item_id
      and store_id = p_store_id;
    if not found then
        raise exception 'There is no menu item with id % in store %', p_menu_item_id, p_store_id using errcode = 'P0400';
    end if;

    insert into daily_item_performance (date, store_id, menu_item_id, quantity_sold, gross_revenue)
    values (v_date, p_store_id, p_menu_item_id, p_quantity, p_amount)
    on conflict (date, store_id, menu_item_id) do update
        set quantity_sold = daily_item_performance.quantity_sold + excluded.quantity_sold,
            gross_revenue = coalesce(daily_item_performance.gross_revenue, 0) + excluded.gross_revenue
    returning (xmax = 0) into v_created;

    return jsonb_build_object('created', v_created);
end;
$$;

-- Redefinition of 0013_order_state_locks.sql. Only change: the line's charged
-- amount is computed once and passed to upsert_item_performance.
create or replace function checkout_table(p_table_id integer, p_num_customers integer, p_store_id integer)
returns jsonb language plpgsql
set search_path = public, pg_temp
as $$
declare
    v_table tables%rowtype;
    v_order orders%rowtype;
    v_now timestamptz := now();
    v_revenue numeric := 0;
    v_line numeric;
    r record;
    v_order_number integer;
begin
    -- The lock is taken before the status checks, so a second concurrent
    -- checkout waits here and then sees the table the first one freed.
    select * into v_table from tables where id = p_table_id and store_id = p_store_id for update;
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
        v_line := (r.unit_price + addons_total(r.add_ons)) * r.quantity;
        v_revenue := v_revenue + v_line;
        if r.menu_item_id is not null then
            perform upsert_item_performance(p_store_id, r.menu_item_id, r.quantity, v_line);
        end if;
    end loop;

    perform upsert_business_stats(p_store_id, v_revenue, 1, 1, 0, p_num_customers);

    select greatest(coalesce(sum(total_orders), 0)::integer, 1) into v_order_number
    from daily_business_stats where store_id = p_store_id;

    -- Backstop for any writer that changes an order without the table lock:
    -- raising here rolls back the stats booked above along with everything else.
    update orders set status = 'paid', updated_at = v_now, is_paid = true, order_number = v_order_number
    where id = v_order.id and status = 'pending';
    if not found then
        raise exception 'Order % is no longer pending', v_order.id using errcode = 'P0400';
    end if;

    update tables set status = 'free', session_token = null, join_code = null,
                      session_started_at = null, updated_at = v_now
    where id = p_table_id;

    update customers set is_active = false, updated_at = v_now
    where table_id = p_table_id and is_active is true;

    return jsonb_build_object('message', 'Checkout successfully', 'order_number', v_order_number);
end;
$$;
