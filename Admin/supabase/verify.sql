-- Kiem tra cau truc sau khi trien khai (chi doc, khong thay doi gi)

-- 1. Bang + RLS
select c.relname as table, c.relrowsecurity as rls_enabled,
       (select count(*) from pg_policies p where p.schemaname = 'public' and p.tablename = c.relname) as policies
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public' and c.relkind = 'r'
order by 1;

-- 2. Khoa ngoai
select conrelid::regclass as table, conname, pg_get_constraintdef(oid) as definition
from pg_constraint
where contype = 'f' and connamespace = 'public'::regnamespace
order by 1, 2;

-- 3. Check constraint
select conrelid::regclass as table, conname, pg_get_constraintdef(oid) as definition
from pg_constraint
where contype = 'c' and connamespace = 'public'::regnamespace
order by 1, 2;

-- 4. Index
select tablename, indexname, indexdef from pg_indexes where schemaname = 'public' order by 1, 2;

-- 5. anon/authenticated KHONG duoc co quyen tren bang (ket qua phai rong)
select grantee, table_name, privilege_type
from information_schema.role_table_grants
where table_schema = 'public' and grantee in ('anon', 'authenticated');

-- 6. Ham anon goi duoc (chi 3 RPC)
select p.proname, has_function_privilege('anon', p.oid, 'execute') as anon_exec, p.prosecdef as security_definer
from pg_proc p where p.pronamespace = 'public'::regnamespace
order by 2 desc, 1;

-- 7. Trigger
select event_object_table as table, trigger_name, action_timing, string_agg(event_manipulation, ',') as events
from information_schema.triggers where trigger_schema = 'public'
group by 1, 2, 3 order by 1, 2;
