-- AffordEat's shared catalogue on Supabase (Catalogue/cloud_catalogue.py).
-- Run this once in the Supabase dashboard: SQL Editor -> New query -> paste -> Run.
-- Running it again is safe.
--
-- What's in it (nothing personal: no names, pantries, plans, diets or who paid what):
--   catalogue_recipes      recipes the AI wrote, so other copies can plan without the AI
--   catalogue_appliances   appliance models looked up online, so none is looked up twice
--   catalogue_prices       each copy's published shared prices (already the middle of
--                          3+ people's), combined below by price_figures()
-- Each copy of AffordEat is a random id ("install"), not a person.
--
-- The publishable (anon) key can only read, and add through the functions at the
-- bottom, which check everything. It can't change or delete anything.

create table if not exists public.catalogue_recipes (
    name_key   text primary key check (char_length(name_key) between 1 and 80),
    name       text not null check (char_length(name) between 1 and 80),
    recipe     jsonb not null check (octet_length(recipe::text) <= 30000),
    install    uuid not null,
    added_at   timestamptz not null default now()
);
create index if not exists catalogue_recipes_added on public.catalogue_recipes (added_at);

create table if not exists public.catalogue_appliances (
    lookup_key      text primary key check (char_length(lookup_key) between 3 and 130),
    kind            text not null check (char_length(kind) <= 30),
    brand           text not null default '' check (char_length(brand) <= 40),
    model           text not null default '' check (char_length(model) <= 40),
    name            text not null default '' check (char_length(name) <= 80),
    best_for        jsonb not null default '[]',
    can_do          jsonb not null default '[]',
    capacity_litres real check (capacity_litres is null or capacity_litres between 0 and 1000),
    power_watts     integer check (power_watts is null or power_watts between 0 and 100000),
    source          text not null check (source in ('web', 'ai')),
    source_urls     jsonb not null default '[]',
    install         uuid not null,
    added_at        timestamptz not null default now()
);
create index if not exists catalogue_appliances_added on public.catalogue_appliances (added_at);

create table if not exists public.catalogue_prices (
    install        uuid not null,
    ingredient_key text not null check (char_length(ingredient_key) between 1 and 60),
    ingredient     text not null check (char_length(ingredient) between 1 and 60),
    product        text not null default '' check (char_length(product) <= 80),
    store          text not null check (char_length(store) between 1 and 40),
    channel        text not null check (channel in ('in_store', 'online')),
    price          numeric(8, 2) not null check (price > 0 and price <= 500),
    people         integer not null check (people between 3 and 100000),
    updated_at     timestamptz not null default now(),
    primary key (install, ingredient_key, store, channel)
);

-- one figure per item and shop: the middle of every copy's figure from the last 60 days.
-- A function, not a view: Supabase runs views with the reader's rights, and readers
-- can't see catalogue_prices itself (each copy's own rows stay hidden)
drop view if exists public.catalogue_price_figures;
create or replace function public.price_figures()
returns table (ingredient_key text, ingredient text, product text, store text,
               channel text, price numeric, low numeric, high numeric, people integer,
               copies integer, latest timestamptz)
language sql stable security definer set search_path = public as $$
    select ingredient_key,
           min(ingredient),
           coalesce(max(nullif(product, '')), ''),
           min(store),
           channel,
           round(percentile_cont(0.5) within group (order by price)::numeric, 2),
           min(price)::numeric,
           max(price)::numeric,
           sum(people)::integer,
           count(*)::integer,
           max(updated_at)
    from catalogue_prices
    where updated_at > now() - interval '60 days'
    group by ingredient_key, lower(store), channel
    limit 5000;
$$;

-- reading: recipes, appliances and (through price_figures) the combined prices only
alter table public.catalogue_recipes enable row level security;
alter table public.catalogue_appliances enable row level security;
alter table public.catalogue_prices enable row level security;
drop policy if exists "anyone can read recipes" on public.catalogue_recipes;
create policy "anyone can read recipes" on public.catalogue_recipes
    for select to anon, authenticated using (true);
drop policy if exists "anyone can read appliances" on public.catalogue_appliances;
create policy "anyone can read appliances" on public.catalogue_appliances
    for select to anon, authenticated using (true);
-- no policy on catalogue_prices: each copy's own rows aren't readable, only the figures
revoke insert, update, delete on public.catalogue_recipes, public.catalogue_appliances,
    public.catalogue_prices from anon, authenticated;
revoke select on public.catalogue_prices from anon, authenticated;
grant select on public.catalogue_recipes, public.catalogue_appliances to anon, authenticated;

-- adding: new recipes (a name already there is kept as it was)
create or replace function public.add_recipes(p_install uuid, p_recipes jsonb)
returns integer language plpgsql security definer set search_path = public as $$
declare
    entry jsonb;
    added integer := 0;
    rows_added integer;
begin
    if jsonb_typeof(p_recipes) <> 'array' or jsonb_array_length(p_recipes) > 200 then
        raise exception 'Send up to 200 recipes at a time.';
    end if;
    for entry in select * from jsonb_array_elements(p_recipes) loop
        if jsonb_typeof(entry->'recipe') <> 'object'
                or jsonb_typeof(entry->'recipe'->'ingredients') <> 'array'
                or char_length(coalesce(entry->>'name', '')) not between 1 and 80
                or char_length(coalesce(entry->>'name_key', '')) not between 1 and 80
                or octet_length((entry->'recipe')::text) > 30000 then
            continue;
        end if;
        insert into catalogue_recipes (name_key, name, recipe, install)
        values (entry->>'name_key', entry->>'name', entry->'recipe', p_install)
        on conflict (name_key) do nothing;
        get diagnostics rows_added = row_count;
        added := added + rows_added;
    end loop;
    return added;
end $$;

-- adding: appliance models (one already there is kept as it was)
create or replace function public.add_appliances(p_install uuid, p_appliances jsonb)
returns integer language plpgsql security definer set search_path = public as $$
declare
    entry jsonb;
    added integer := 0;
    rows_added integer;
begin
    if jsonb_typeof(p_appliances) <> 'array' or jsonb_array_length(p_appliances) > 200 then
        raise exception 'Send up to 200 appliances at a time.';
    end if;
    for entry in select * from jsonb_array_elements(p_appliances) loop
        if char_length(coalesce(entry->>'model', '')) = 0
                or coalesce(entry->>'source', '') not in ('web', 'ai')
                or jsonb_typeof(coalesce(entry->'best_for', '[]')) <> 'array'
                or jsonb_typeof(coalesce(entry->'can_do', '[]')) <> 'array'
                or jsonb_typeof(coalesce(entry->'source_urls', '[]')) <> 'array' then
            continue;
        end if;
        begin
            insert into catalogue_appliances (lookup_key, kind, brand, model, name, best_for,
                can_do, capacity_litres, power_watts, source, source_urls, install)
            values (entry->>'lookup_key', entry->>'kind', coalesce(entry->>'brand', ''),
                entry->>'model', coalesce(entry->>'name', ''),
                coalesce(entry->'best_for', '[]'), coalesce(entry->'can_do', '[]'),
                nullif(entry->>'capacity_litres', '')::real,
                nullif(entry->>'power_watts', '')::integer,
                entry->>'source', coalesce(entry->'source_urls', '[]'), p_install)
            on conflict (lookup_key) do nothing;
            get diagnostics rows_added = row_count;
            added := added + rows_added;
        exception when check_violation or not_null_violation or invalid_text_representation
                or numeric_value_out_of_range then
            continue;           -- a bad entry is skipped, the rest still go in
        end;
    end loop;
    return added;
end $$;

-- this copy's published shared prices: they replace what it sent before
create or replace function public.set_prices(p_install uuid, p_prices jsonb)
returns integer language plpgsql security definer set search_path = public as $$
declare
    entry jsonb;
    added integer := 0;
begin
    if jsonb_typeof(p_prices) <> 'array' or jsonb_array_length(p_prices) > 2000 then
        raise exception 'Send up to 2000 prices at a time.';
    end if;
    delete from catalogue_prices where install = p_install;
    for entry in select * from jsonb_array_elements(p_prices) loop
        begin
            insert into catalogue_prices (install, ingredient_key, ingredient, product, store,
                channel, price, people)
            values (p_install, entry->>'ingredient_key', entry->>'ingredient',
                coalesce(entry->>'product', ''), entry->>'store', entry->>'channel',
                (entry->>'price')::numeric, (entry->>'people')::integer)
            on conflict do nothing;
            added := added + 1;
        exception when check_violation or not_null_violation or invalid_text_representation
                or numeric_value_out_of_range then
            continue;
        end;
    end loop;
    return added;
end $$;

revoke all on function public.add_recipes(uuid, jsonb) from public;
revoke all on function public.add_appliances(uuid, jsonb) from public;
revoke all on function public.set_prices(uuid, jsonb) from public;
revoke all on function public.price_figures() from public;
grant execute on function public.add_recipes(uuid, jsonb) to anon, authenticated;
grant execute on function public.add_appliances(uuid, jsonb) to anon, authenticated;
grant execute on function public.set_prices(uuid, jsonb) to anon, authenticated;
grant execute on function public.price_figures() to anon, authenticated;
