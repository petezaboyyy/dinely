-- Record which OAuth provider owns an account.
--
-- Both callbacks resolved the local account by email alone, and auth_users
-- recorded nothing about who issued the identity, so an address that signed up
-- through Google could be signed in through LINE and vice versa. When
-- is_registered is true the backend copies the store's first admin staff row
-- into the token, so the second provider's session arrives as admin of the
-- first provider's store.
--
-- The column is nullable on purpose. Rows that already exist cannot say who
-- created them, so the backend adopts them for whichever provider signs in
-- next and refuses the other one from then on. Setting it NOT NULL would need
-- a backfill nobody can compute correctly.

alter table auth_users
    add column if not exists provider varchar(20);

comment on column auth_users.provider is
    'OAuth provider that owns this identity: google or line. Null on rows created before this column existed; the backend adopts those on the next sign-in.';

-- create_store_with_owner gains the provider so a new account is stamped at
-- creation rather than adopted afterwards. The three-argument form is dropped
-- because leaving it in place would let a caller keep creating unstamped rows.

drop function if exists create_store_with_owner(text, text, text);

create or replace function create_store_with_owner(p_email text, p_name text, p_avatar_url text, p_provider text)
returns jsonb language plpgsql
set search_path = public, pg_temp
as $$
declare
    v_store_id integer;
    v_user auth_users%rowtype;
begin
    insert into stores (owner_email, name) values (p_email, p_name) returning id into v_store_id;

    insert into auth_users (email, name, avatar_url, store_id, is_registered, provider)
    values (p_email, p_name, p_avatar_url, v_store_id, false, p_provider)
    returning * into v_user;

    -- replaces the old lifespan seed: every new store gets its own Recommend category
    insert into categories (store_id, name, sort_order) values (v_store_id, 'Recommend', 0);

    return to_jsonb(v_user);
end;
$$;
