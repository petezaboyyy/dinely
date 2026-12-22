-- Bring kitchen_done into the lock order 0013 set.
--
-- 0013 made make_order, checkout_table and cancel_order take the tables row
-- FOR UPDATE before touching orders or order_items. kitchen_done went the other
-- way: it updated order_items first and the tables row last. A kitchen "done"
-- click racing a diner's re-order on the same table, or a cashier closing it,
-- could then hold an order_items row while waiting on the tables row that the
-- other side held while waiting on that order_items row, and Postgres would
-- abort one of them with a deadlock error.
--
-- kitchen_done now locks every table its items belong to first, in id order so
-- two kitchen calls spanning the same tables also agree on the order, and only
-- then marks the items. Holding the table lock also closes the older race
-- where a re-order added preparing lines between the "nothing left preparing"
-- check and the move to waiting_for_payment.
--
-- The signature is unchanged; the definition restates search_path because
-- CREATE OR REPLACE resets it.

create or replace function kitchen_done(p_item_ids integer[], p_store_id integer)
returns jsonb language plpgsql
set search_path = public, pg_temp
as $$
declare
    v_count integer;
    v_table_id integer;
begin
    perform 1 from tables
    where id in (
        select o.table_id
        from order_items oi join orders o on o.id = oi.order_id
        where oi.id = any(p_item_ids) and oi.store_id = p_store_id and o.table_id is not null
    )
    order by id
    for update;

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
