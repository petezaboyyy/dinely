-- 0005: validate stored add-on totals and isolate daily item performance by store.

create or replace function addons_total(p_add_ons jsonb)
returns numeric language sql immutable as $$
    select coalesce(sum(case when value ~ '^[0-9]+(\.[0-9]+)?$' then value::numeric else 0 end), 0)
    from jsonb_each_text(coalesce(p_add_ons, '{}'::jsonb));
$$;

-- Recover the tenant for legacy rows where the menu item still identifies it.
update daily_item_performance dip
set store_id = mi.store_id
from menu_items mi
where dip.menu_item_id = mi.id
  and dip.store_id is null;

-- Never guess a tenant for rows that cannot be recovered. Abort safely so the
-- existing data remains intact and the migration can be retried after repair.
do $$
begin
    if exists (select 1 from daily_item_performance where store_id is null) then
        raise exception 'Cannot scope daily_item_performance rows with missing store_id';
    end if;
end;
$$;

alter table daily_item_performance
    alter column store_id set not null;

alter table daily_item_performance
    drop constraint daily_item_performance_pkey;

alter table daily_item_performance
    add primary key (date, store_id, menu_item_id);

create or replace function upsert_item_performance(p_store_id integer, p_menu_item_id integer, p_quantity integer)
returns jsonb language plpgsql as $$
declare
    v_price numeric;
    v_date date := (now() at time zone 'Asia/Bangkok')::date;
    v_created boolean;
begin
    select price into v_price
    from menu_items
    where id = p_menu_item_id
      and store_id = p_store_id;
    if not found then
        raise exception 'There is no menu item with id % in store %', p_menu_item_id, p_store_id using errcode = 'P0400';
    end if;

    insert into daily_item_performance (date, store_id, menu_item_id, quantity_sold, gross_revenue)
    values (v_date, p_store_id, p_menu_item_id, p_quantity, v_price * p_quantity)
    on conflict (date, store_id, menu_item_id) do update
        set quantity_sold = daily_item_performance.quantity_sold + excluded.quantity_sold,
            gross_revenue = v_price * (daily_item_performance.quantity_sold + excluded.quantity_sold)
    returning (xmax = 0) into v_created;

    return jsonb_build_object('created', v_created);
end;
$$;
