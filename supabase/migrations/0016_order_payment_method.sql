-- Record how each order was paid.
--
-- The cashier picks cash, card or QR on the checkout page, but checkout_table
-- had nowhere to put it, so the choice was thrown away and the receipt only
-- echoed what the browser still held. orders gains a nullable payment_method,
-- restricted to the three methods the cashier can pick, and checkout_table
-- stores it on the order it marks paid.
--
-- The new parameter is last and defaults to null, and every existing parameter
-- keeps its name, position and type. A caller that still sends only
-- p_table_id, p_num_customers and p_store_id (the backend deployed before this
-- change) resolves to the new function by named arguments and checks out as
-- before, leaving payment_method null. That is also why the old signature can
-- be dropped: nothing that calls it is left without a match, and keeping it
-- would make the three-argument call ambiguous between the two overloads.
-- Orders paid before this migration keep a null payment_method.

alter table orders add column if not exists payment_method text
    constraint orders_payment_method_check check (payment_method in ('cash', 'card', 'qr'));

drop function if exists checkout_table(integer, integer, integer);

-- Redefinition of 0014_item_performance_charged_amount.sql. Changes: the
-- p_payment_method parameter, its check, the column in the final orders
-- update, and the method echoed back in the result. The lock order and every
-- other step are unchanged.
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
