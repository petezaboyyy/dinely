-- Refuse make_order for a customer whose session is no longer the one the
-- table is seating.
--
-- 0004 did the opposite on an idle table: when tables.session_token was null it
-- adopted the caller's own stale token, wrote it back onto the table and opened
-- a fresh order under it. A diner whose party had been checked out could
-- therefore reopen the table hours later from their old cookie, and because
-- join_code stays null while status is not 'free', the next real party's QR
-- scan was then refused.
--
-- The predicate here is the same one the API layer applies per request: the
-- customer row must still be active and its session token must still be the
-- token the table is currently seating. It is repeated inside the function so
-- that any future caller of make_order inherits the guard rather than relying
-- on the route that happens to call it today.

drop function if exists make_order(integer, integer);

create or replace function make_order(p_customer_id integer, p_store_id integer)
returns jsonb language plpgsql as $$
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
    where id = v_customer.table_id and store_id = p_store_id;
    if not found then
        raise exception 'Invalid table id %', v_customer.table_id using errcode = 'P0400';
    end if;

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
