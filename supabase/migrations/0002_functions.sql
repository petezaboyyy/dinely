-- Atomic flows and aggregate helpers, replacing multi-statement SQLAlchemy transactions.

create or replace function addons_total(p_add_ons jsonb)
returns numeric language sql immutable as $$
    select coalesce(sum(case when value ~ '^-?[0-9]+(\.[0-9]+)?$' then value::numeric else 0 end), 0)
    from jsonb_each_text(coalesce(p_add_ons, '{}'::jsonb));
$$;

create or replace function upsert_item_performance(p_store_id integer, p_menu_item_id integer, p_quantity integer)
returns jsonb language plpgsql as $$
declare
    v_price numeric;
    v_date date := (now() at time zone 'Asia/Bangkok')::date;
    v_created boolean;
begin
    select price into v_price from menu_items where id = p_menu_item_id;
    if not found then
        raise exception 'There is no menu item with id %', p_menu_item_id using errcode = 'P0400';
    end if;

    insert into daily_item_performance (date, store_id, menu_item_id, quantity_sold, gross_revenue)
    values (v_date, p_store_id, p_menu_item_id, p_quantity, v_price * p_quantity)
    on conflict (date, menu_item_id) do update
        set quantity_sold = daily_item_performance.quantity_sold + excluded.quantity_sold,
            gross_revenue = v_price * (daily_item_performance.quantity_sold + excluded.quantity_sold)
    returning (xmax = 0) into v_created;

    return jsonb_build_object('created', v_created);
end;
$$;

create or replace function upsert_business_stats(
    p_store_id integer,
    p_total_revenue numeric,
    p_total_orders integer,
    p_completed integer,
    p_cancelled integer,
    p_customers integer
)
returns jsonb language plpgsql as $$
declare
    v_date date := (now() at time zone 'Asia/Bangkok')::date;
    v_now timestamptz := now();
    v_stat jsonb;
    v_created boolean;
begin
    insert into daily_business_stats as dbs
        (date, store_id, total_revenue, total_orders, completed_orders, cancelled_orders,
         total_customers, average_order_value, updated_at)
    values
        (v_date, p_store_id, coalesce(p_total_revenue, 0), coalesce(p_total_orders, 0),
         coalesce(p_completed, 0), coalesce(p_cancelled, 0), coalesce(p_customers, 0),
         case when coalesce(p_total_orders, 0) = 0 then 0
              else round(coalesce(p_total_revenue, 0) / p_total_orders, 2) end,
         v_now)
    on conflict (date, store_id) do update set
        total_revenue = coalesce(dbs.total_revenue, 0) + coalesce(excluded.total_revenue, 0),
        total_orders = coalesce(dbs.total_orders, 0) + coalesce(excluded.total_orders, 0),
        completed_orders = coalesce(dbs.completed_orders, 0) + coalesce(excluded.completed_orders, 0),
        cancelled_orders = coalesce(dbs.cancelled_orders, 0) + coalesce(excluded.cancelled_orders, 0),
        total_customers = coalesce(dbs.total_customers, 0) + coalesce(excluded.total_customers, 0),
        average_order_value = case
            when coalesce(dbs.total_orders, 0) + coalesce(excluded.total_orders, 0) = 0 then 0
            else round((coalesce(dbs.total_revenue, 0) + coalesce(excluded.total_revenue, 0))
                       / (coalesce(dbs.total_orders, 0) + coalesce(excluded.total_orders, 0)), 2) end,
        updated_at = v_now
    returning to_jsonb(dbs), (xmax = 0) into v_stat, v_created;

    return jsonb_build_object('created', v_created, 'stat', v_stat);
end;
$$;

create or replace function make_order(p_customer_id integer)
returns jsonb language plpgsql as $$
declare
    v_customer customers%rowtype;
    v_table tables%rowtype;
    v_order_id integer;
    v_now timestamptz := now();
    r record;
    v_updated integer;
begin
    select * into v_customer from customers where id = p_customer_id;
    if not found then
        raise exception 'There is no customer with id %', p_customer_id using errcode = 'P0400';
    end if;

    select * into v_table from tables where id = v_customer.table_id;
    if not found then
        raise exception 'Invalid table id %', v_customer.table_id using errcode = 'P0400';
    end if;

    if v_table.session_token is null then
        update tables set session_token = v_customer.session_token where id = v_table.id;
        v_table.session_token := v_customer.session_token;
    end if;

    if not exists (select 1 from cart_items where customer_id = p_customer_id) then
        raise exception 'There is no cart item for customer with id %', p_customer_id using errcode = 'P0400';
    end if;

    select id into v_order_id from orders
    where table_id = v_table.id and status = 'pending' and session_token = v_table.session_token
    limit 1;

    if v_order_id is null then
        insert into orders (store_id, table_id, session_token, customer_id, customer_name,
                            status, created_at, updated_at, is_paid)
        values (v_table.store_id, v_table.id, v_table.session_token, p_customer_id, v_customer.name,
                'pending', v_now, v_now, false)
        returning id into v_order_id;
    end if;

    for r in
        select ci.quantity, ci.add_ons, ci.notes,
               mi.id as menu_item_id, mi.name, mi.price, mi.deleted_at, mi.available,
               mi.stock_enabled, mi.stock_quantity
        from cart_items ci
        join menu_items mi on mi.id = ci.menu_item_id
        where ci.customer_id = p_customer_id
    loop
        if r.deleted_at is not null or r.available is false then
            raise exception 'Sorry % is no longer available', r.name using errcode = 'P0400';
        end if;

        if r.stock_enabled then
            if r.quantity > r.stock_quantity then
                raise exception 'Sorry, only have % of % left', r.stock_quantity, r.name using errcode = 'P0400';
            end if;
            update menu_items set stock_quantity = stock_quantity - r.quantity where id = r.menu_item_id;
        end if;

        update order_items
        set quantity = quantity + r.quantity
        where order_id = v_order_id
          and menu_item_id = r.menu_item_id
          and notes is not distinct from r.notes
          and coalesce(add_ons, '{}'::jsonb) = coalesce(r.add_ons, '{}'::jsonb)
          and kitchen_status = 'preparing';
        get diagnostics v_updated = row_count;

        if v_updated = 0 then
            insert into order_items (store_id, order_id, menu_item_id, name, quantity, unit_price,
                                     add_ons, notes, kitchen_status, created_at)
            values (v_table.store_id, v_order_id, r.menu_item_id, r.name, r.quantity, r.price,
                    r.add_ons, r.notes, 'preparing', v_now);
        end if;
    end loop;

    delete from cart_items where customer_id = p_customer_id;

    update tables set status = 'preparing', updated_at = v_now where id = v_table.id;

    return jsonb_build_object('message', 'Order placed successfully', 'order_id', v_order_id);
end;
$$;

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

    update tables set status = 'free', session_token = null, session_started_at = null, updated_at = v_now
    where id = p_table_id;

    update customers set is_active = false, updated_at = v_now
    where table_id = p_table_id and is_active is true;

    return jsonb_build_object('message', 'Checkout successfully', 'order_number', v_order_number);
end;
$$;

create or replace function cancel_order(p_order_id integer, p_store_id integer)
returns jsonb language plpgsql as $$
begin
    update orders set status = 'cancelled', updated_at = now()
    where id = p_order_id and store_id = p_store_id;
    if not found then
        raise exception 'Order not found' using errcode = 'P0404';
    end if;

    update order_items set kitchen_status = 'cancelled' where order_id = p_order_id;

    return jsonb_build_object('message', 'Order is cancelled');
end;
$$;

create or replace function kitchen_done(p_item_ids integer[], p_store_id integer)
returns jsonb language plpgsql as $$
declare
    v_count integer;
    v_table_id integer;
begin
    update order_items set kitchen_status = 'finished'
    where id = any(p_item_ids) and store_id = p_store_id;
    get diagnostics v_count = row_count;
    if v_count = 0 then
        raise exception 'No matching items found' using errcode = 'P0404';
    end if;

    for v_table_id in
        select distinct o.table_id
        from order_items oi join orders o on o.id = oi.order_id
        where oi.id = any(p_item_ids) and oi.store_id = p_store_id and o.table_id is not null
    loop
        if not exists (
            select 1 from order_items oi join orders o on o.id = oi.order_id
            where o.table_id = v_table_id and o.status = 'pending' and o.store_id = p_store_id
              and oi.kitchen_status = 'preparing'
        ) then
            update tables set status = 'waiting_for_payment'
            where id = v_table_id and status = 'preparing';
        end if;
    end loop;

    return jsonb_build_object('message', v_count || ' items marked as finished');
end;
$$;

create or replace function register_merchant(
    p_store_id integer,
    p_auth_user_id integer,
    p_username text,
    p_password_hash text,
    p_display_name text
)
returns jsonb language plpgsql as $$
declare
    v_staff staff%rowtype;
begin
    if exists (select 1 from staff where username = p_username and store_id = p_store_id) then
        raise exception 'Username already taken' using errcode = 'P0400';
    end if;

    insert into staff (store_id, username, password_hash, display_name, role, is_active)
    values (p_store_id, p_username, p_password_hash, p_display_name, 'admin', true)
    returning * into v_staff;

    update auth_users set is_registered = true where id = p_auth_user_id;
    if not found then
        raise exception 'Auth user not found' using errcode = 'P0404';
    end if;

    return to_jsonb(v_staff);
end;
$$;

create or replace function create_store_with_owner(p_email text, p_name text, p_avatar_url text)
returns jsonb language plpgsql as $$
declare
    v_store_id integer;
    v_user auth_users%rowtype;
begin
    insert into stores (owner_email, name) values (p_email, p_name) returning id into v_store_id;

    insert into auth_users (email, name, avatar_url, store_id, is_registered)
    values (p_email, p_name, p_avatar_url, v_store_id, false)
    returning * into v_user;

    -- replaces the old lifespan seed: every new store gets its own Recommend category
    insert into categories (store_id, name, sort_order) values (v_store_id, 'Recommend', 0);

    return to_jsonb(v_user);
end;
$$;
