-- Close the order state machine and the two RPC races recorded in the
-- 2026-09-02 re-scan.
--
-- 1. cancel_order cancelled any order, including one checkout_table had already
--    marked paid. The sale stayed booked in daily_business_stats while the
--    order left the paid history, and the state machine has no paid to
--    cancelled edge. It now cancels only a pending order.
-- 2. checkout_table ran every guard as a plain SELECT, so two concurrent calls
--    (a double click, a client retry) both passed and both booked the sale.
-- 3. make_order looked up the pending order without a lock, so two concurrent
--    calls from one diner each inserted an order; checkout bills only one, and
--    the other's items were cooked and never paid for.
--
-- The fix for 2 and 3 is one lock: all three functions take the tables row
-- FOR UPDATE before they read anything that decides what they write, so calls
-- against one table run one after another and each sees the state the last one
-- committed. Taking the tables row first in every function is also what keeps
-- them from deadlocking against each other; kitchen_done, which locked
-- order_items before tables, is brought into the same order by 0015.
--
-- Signatures are unchanged, so the API, the rpc() calls and 0010's ALTERs all
-- stay valid, and the backend may deploy before or after this migration.
-- CREATE OR REPLACE resets a function's SET clauses, which is how 0006 dropped
-- checkout_table's pin, so each definition restates search_path itself.

create or replace function cancel_order(p_order_id integer, p_store_id integer)
returns jsonb language plpgsql
set search_path = public, pg_temp
as $$
declare
    v_table_id integer;
begin
    select table_id into v_table_id from orders
    where id = p_order_id and store_id = p_store_id;
    if not found then
        raise exception 'Order not found' using errcode = 'P0404';
    end if;

    -- Serialise with checkout_table on the same table, so a cancel cannot land
    -- between checkout reading the order as pending and marking it paid.
    perform 1 from tables where id = v_table_id and store_id = p_store_id for update;

    update orders set status = 'cancelled', updated_at = now()
    where id = p_order_id and store_id = p_store_id and status = 'pending';
    if not found then
        raise exception 'Only a pending order can be cancelled' using errcode = 'P0400';
    end if;

    update order_items set kitchen_status = 'cancelled' where order_id = p_order_id;

    return jsonb_build_object('message', 'Order is cancelled');
end;
$$;

-- Redefinition of 0006_table_join_code.sql:55. Changes: the tables row is read
-- FOR UPDATE, and the final orders update requires the order to still be
-- pending.
create or replace function checkout_table(p_table_id integer, p_num_customers integer, p_store_id integer)
returns jsonb language plpgsql
set search_path = public, pg_temp
as $$
declare
    v_table tables%rowtype;
    v_order orders%rowtype;
    v_now timestamptz := now();
    v_revenue numeric := 0;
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
        v_revenue := v_revenue + (r.unit_price + addons_total(r.add_ons)) * r.quantity;
        if r.menu_item_id is not null then
            perform upsert_item_performance(p_store_id, r.menu_item_id, r.quantity);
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

-- Redefinition of 0008_make_order_session_liveness.sql:19. Only change: the
-- tables row is read FOR UPDATE, before the cart check, so a second concurrent
-- call waits and then finds the cart the first one already emptied.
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
               mi.stock_enabled, mi.stock_quantity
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

        update order_items
        set quantity = quantity + r.quantity
        where order_id = v_order_id
          and store_id = p_store_id
          and menu_item_id = r.menu_item_id
          and notes is not distinct from r.notes
          and coalesce(add_ons, '{}'::jsonb) = coalesce(r.add_ons, '{}'::jsonb)
          and kitchen_status = 'preparing';
        get diagnostics v_updated = row_count;

        if v_updated = 0 then
            insert into order_items (store_id, order_id, menu_item_id, name, quantity, unit_price,
                                     add_ons, notes, kitchen_status, created_at)
            values (p_store_id, v_order_id, r.menu_item_id, r.name, r.quantity, r.price,
                    r.add_ons, r.notes, 'preparing', v_now);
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

-- Backstop for the make_order race: at most one pending order per seated
-- party. Abort rather than guess which duplicate to keep if any exist.
do $$
begin
    if exists (
        select 1 from orders
        where status = 'pending' and session_token is not null
        group by table_id, session_token
        having count(*) > 1
    ) then
        raise exception 'Duplicate pending orders exist; resolve them before applying 0013';
    end if;
end;
$$;

create unique index if not exists orders_one_pending_per_session
    on orders (table_id, session_token)
    where status = 'pending' and session_token is not null;
