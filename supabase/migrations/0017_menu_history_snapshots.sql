-- Keep sales history independent of later menu edits.
--
-- Bills already are: order_items stores the item's name, unit price and add-on
-- prices when the order is placed, and checkout_table books revenue from those.
-- Three places still followed the live menu:
--
-- 1. daily_item_performance had no name, so the statistics page joined
--    menu_items for it and a rename relabelled every past day. It now stores
--    item_name, the name the item was sold under on that day (the latest one,
--    if it was renamed mid-day). Existing rows are backfilled with the current
--    name, the best that can be recovered for them.
-- 2. make_order merged a repeat order of the same item into the earlier
--    order_items row whenever item, notes and add-ons matched, without
--    comparing price or name. After a price change mid-visit the new order was
--    folded into the old line and charged at the old price. The merge now also
--    requires the same name and unit price.
-- 3. make_order took add-on prices from the cart, which copied them when the
--    item was added. They are now read from the menu when the order is placed,
--    the same moment the item's own price is read, and an add-on the menu no
--    longer offers (removed, or disabled by the kitchen) is dropped.
--
-- Signatures of make_order and checkout_table are unchanged, so the backend
-- deployed before this migration keeps working. upsert_item_performance gains
-- a trailing p_item_name with a default and is only called by checkout_table.

alter table daily_item_performance add column if not exists item_name text;

update daily_item_performance dip
set item_name = mi.name
from menu_items mi
where mi.id = dip.menu_item_id
  and dip.item_name is null;

drop function if exists upsert_item_performance(integer, integer, integer, numeric);

-- Redefinition of 0014_item_performance_charged_amount.sql. Changes: the
-- p_item_name parameter, stored on the row (falling back to the menu's
-- current name when a caller does not pass one).
create or replace function upsert_item_performance(
    p_store_id integer, p_menu_item_id integer, p_quantity integer, p_amount numeric,
    p_item_name text default null
)
returns jsonb language plpgsql
set search_path = public, pg_temp
as $$
declare
    v_date date := (now() at time zone 'Asia/Bangkok')::date;
    v_created boolean;
    v_menu_name text;
begin
    select name into v_menu_name from menu_items
    where id = p_menu_item_id
      and store_id = p_store_id;
    if not found then
        raise exception 'There is no menu item with id % in store %', p_menu_item_id, p_store_id using errcode = 'P0400';
    end if;

    insert into daily_item_performance (date, store_id, menu_item_id, quantity_sold, gross_revenue, item_name)
    values (v_date, p_store_id, p_menu_item_id, p_quantity, p_amount, coalesce(p_item_name, v_menu_name))
    on conflict (date, store_id, menu_item_id) do update
        set quantity_sold = daily_item_performance.quantity_sold + excluded.quantity_sold,
            gross_revenue = coalesce(daily_item_performance.gross_revenue, 0) + excluded.gross_revenue,
            item_name = excluded.item_name
    returning (xmax = 0) into v_created;

    return jsonb_build_object('created', v_created);
end;
$$;

-- Redefinition of 0016_order_payment_method.sql. Changes: the item's name as
-- sold (order_items.name) is passed to upsert_item_performance, and lines are
-- booked in the order they were placed, so when one bill holds an item under
-- two names the newer name is the one the day keeps.
create or replace function checkout_table(
    p_table_id integer, p_num_customers integer, p_store_id integer,
    p_payment_method text default null
)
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
    -- Checked before any lock or write, so a bad method books nothing. The
    -- column constraint would refuse it too, but only after the stats were
    -- written, and with a message that names the constraint.
    if p_payment_method is not null and p_payment_method not in ('cash', 'card', 'qr') then
        raise exception 'Invalid payment method' using errcode = 'P0400';
    end if;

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

    for r in select * from order_items where order_id = v_order.id order by id loop
        v_line := (r.unit_price + addons_total(r.add_ons)) * r.quantity;
        v_revenue := v_revenue + v_line;
        if r.menu_item_id is not null then
            perform upsert_item_performance(p_store_id, r.menu_item_id, r.quantity, v_line, r.name);
        end if;
    end loop;

    perform upsert_business_stats(p_store_id, v_revenue, 1, 1, 0, p_num_customers);

    select greatest(coalesce(sum(total_orders), 0)::integer, 1) into v_order_number
    from daily_business_stats where store_id = p_store_id;

    -- Backstop for any writer that changes an order without the table lock:
    -- raising here rolls back the stats booked above along with everything else.
    update orders set status = 'paid', updated_at = v_now, is_paid = true, order_number = v_order_number,
                      payment_method = p_payment_method
    where id = v_order.id and status = 'pending';
    if not found then
        raise exception 'Order % is no longer pending', v_order.id using errcode = 'P0400';
    end if;

    update tables set status = 'free', session_token = null, join_code = null,
                      session_started_at = null, updated_at = v_now
    where id = p_table_id;

    update customers set is_active = false, updated_at = v_now
    where table_id = p_table_id and is_active is true;

    return jsonb_build_object('message', 'Checkout successfully', 'order_number', v_order_number,
                              'payment_method', p_payment_method);
end;
$$;

-- Redefinition of 0013_order_state_locks.sql. Changes: add-on prices are read
-- from the menu at order time (dropping any the menu no longer offers), and a
-- repeat order only merges into a line with the same name and unit price.
create or replace function make_order(p_customer_id integer, p_store_id integer)
returns jsonb language plpgsql
set search_path = public, pg_temp
as $$
declare
    v_customer customers%rowtype;
    v_table tables%rowtype;
    v_order_id integer;
    v_now timestamptz := now();
    r record;
    v_updated integer;
    v_add_ons jsonb;
begin
    select * into v_customer from customers
    where id = p_customer_id and store_id = p_store_id;
    if not found then
        raise exception 'There is no customer with id %', p_customer_id using errcode = 'P0400';
    end if;

    select * into v_table from tables
    where id = v_customer.table_id and store_id = p_store_id
    for update;
    if not found then
        raise exception 'Invalid table id %', v_customer.table_id using errcode = 'P0400';
    end if;

    -- Re-read after the lock: the row read above may predate a checkout that
    -- the lock just waited for, and the liveness check below must see the
    -- customer as that checkout left it.
    select * into v_customer from customers
    where id = p_customer_id and store_id = p_store_id;

    if not exists (
        select 1 from cart_items
        where customer_id = p_customer_id and store_id = p_store_id
    ) then
        raise exception 'There is no cart item for customer with id %', p_customer_id using errcode = 'P0400';
    end if;

    -- Both sides are checked against null separately, so a freed table and a
    -- tokenless customer row never compare equal to each other.
    if v_customer.is_active is not true
       or v_customer.session_token is null
       or v_table.session_token is null
       or v_customer.session_token <> v_table.session_token
    then
        raise exception 'This session has ended' using errcode = 'P0400';
    end if;

    select id into v_order_id from orders
    where table_id = v_table.id
      and store_id = p_store_id
      and status = 'pending'
      and session_token = v_table.session_token
    limit 1;

    if v_order_id is null then
        insert into orders (store_id, table_id, session_token, customer_id, customer_name,
                            status, created_at, updated_at, is_paid)
        values (p_store_id, v_table.id, v_table.session_token, p_customer_id, v_customer.name,
                'pending', v_now, v_now, false)
        returning id into v_order_id;
    end if;

    for r in
        select ci.quantity, ci.add_ons, ci.notes,
               mi.id as menu_item_id, mi.name, mi.price, mi.deleted_at, mi.available,
               mi.stock_enabled, mi.stock_quantity,
               mi.add_ons as menu_add_ons, mi.disabled_add_ons as menu_disabled_add_ons
        from cart_items ci
        join menu_items mi on mi.id = ci.menu_item_id and mi.store_id = p_store_id
        where ci.customer_id = p_customer_id and ci.store_id = p_store_id
    loop
        if r.deleted_at is not null or r.available is false then
            raise exception 'Sorry % is no longer available', r.name using errcode = 'P0400';
        end if;

        if r.stock_enabled then
            if r.quantity > r.stock_quantity then
                raise exception 'Sorry, only have % of % left', r.stock_quantity, r.name using errcode = 'P0400';
            end if;
            update menu_items
            set stock_quantity = stock_quantity - r.quantity
            where id = r.menu_item_id and store_id = p_store_id;
        end if;

        -- The add-ons the guest picked, priced as the menu has them now.
        select coalesce(jsonb_object_agg(k.name, r.menu_add_ons -> k.name), '{}'::jsonb)
        into v_add_ons
        from jsonb_object_keys(coalesce(r.add_ons, '{}'::jsonb)) as k(name)
        where coalesce(r.menu_add_ons, '{}'::jsonb) ? k.name
          and not coalesce(r.menu_disabled_add_ons, '{}'::jsonb) ? k.name;

        update order_items
        set quantity = quantity + r.quantity
        where order_id = v_order_id
          and store_id = p_store_id
          and menu_item_id = r.menu_item_id
          and name = r.name
          and unit_price = r.price
          and notes is not distinct from r.notes
          and coalesce(add_ons, '{}'::jsonb) = v_add_ons
          and kitchen_status = 'preparing';
        get diagnostics v_updated = row_count;

        if v_updated = 0 then
            insert into order_items (store_id, order_id, menu_item_id, name, quantity, unit_price,
                                     add_ons, notes, kitchen_status, created_at)
            values (p_store_id, v_order_id, r.menu_item_id, r.name, r.quantity, r.price,
                    v_add_ons, r.notes, 'preparing', v_now);
        end if;
    end loop;

    delete from cart_items
    where customer_id = p_customer_id and store_id = p_store_id;

    update tables
    set status = 'preparing', updated_at = v_now
    where id = v_table.id and store_id = p_store_id;

    return jsonb_build_object('message', 'Order placed successfully', 'order_id', v_order_id);
end;
$$;
