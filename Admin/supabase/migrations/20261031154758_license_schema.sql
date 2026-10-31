-- =====================================================================
-- License Key system cho ClaudeSpamZalo (Python Tkinter)
-- Bang: admins, users, licenses, license_devices, license_logs
--
-- An toan voi du lieu cu: chi CREATE ... IF NOT EXISTS / ADD COLUMN IF NOT EXISTS,
-- khong DROP bang/cot, khong xoa dong nao. Bang license_machines cu (neu co) duoc
-- chep sang license_devices va giu nguyen.
--
-- Bao mat: bat RLS tren moi bang, KHONG co policy cho anon/authenticated
-- -> app Tkinter (anon key) khong doc/ghi bang truc tiep duoc, chi goi 3 ham RPC:
--    activate_license, verify_license, deactivate_device
-- Server admin (FastAPI) ket noi bang DATABASE_URL (role postgres) -> khong bi RLS chan.
-- =====================================================================

begin;

-- ---------------------------------------------------------------------
-- 1. admins (tai khoan quan tri - giong model FastAPI hien tai)
-- ---------------------------------------------------------------------
create table if not exists public.admins (
  id             serial primary key,
  username       varchar(64)  not null unique,
  password_hash  varchar(128) not null,
  password_enc   text,
  full_name      varchar(128),
  is_superadmin  boolean      not null default false,
  is_active      boolean      not null default true,
  created_by_id  integer references public.admins(id) on delete set null,
  created_at     timestamptz  not null default now(),
  last_login_at  timestamptz
);
create index if not exists ix_admins_created_by_id on public.admins(created_by_id);

-- ---------------------------------------------------------------------
-- 2. users (ho so khach hang - khong dang nhap, chi so huu key)
-- ---------------------------------------------------------------------
create table if not exists public.users (
  id             bigint generated always as identity primary key,
  full_name      varchar(128) not null,
  email          varchar(255),
  phone          varchar(32),
  status         varchar(16)  not null default 'active',
  note           text,
  is_test        boolean      not null default false,
  created_by_id  integer references public.admins(id) on delete set null,
  created_at     timestamptz  not null default now(),
  updated_at     timestamptz  not null default now(),
  constraint users_status_check check (status in ('active', 'blocked')),
  constraint users_email_check  check (email is null or email ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$')
);
create unique index if not exists ux_users_email on public.users (lower(email)) where email is not null;
create index if not exists ix_users_phone         on public.users (phone);
create index if not exists ix_users_created_by_id on public.users (created_by_id);

-- ---------------------------------------------------------------------
-- 3. licenses
-- ---------------------------------------------------------------------
-- Key dang XXXX-XXXX-XXXX-XXXX (16 ky tu hex lay tu UUID4)
create or replace function public.gen_license_key()
returns text
language sql
volatile
set search_path = ''
as $$
  select regexp_replace(upper(left(replace(gen_random_uuid()::text, '-', ''), 16)),
                        '(.{4})(.{4})(.{4})(.{4})', '\1-\2-\3-\4');
$$;

create table if not exists public.licenses (
  id             serial primary key,
  license_key    varchar(19) not null unique default public.gen_license_key(),
  plan           varchar(16) not null,
  max_accounts   integer     not null,
  customer_name  varchar(128),
  customer_contact varchar(128),
  note           text,
  status         varchar(16) not null default 'active',
  expires_at     timestamptz,
  activated_at   timestamptz,
  last_check_at  timestamptz,
  created_by_id  integer references public.admins(id) on delete set null,
  created_at     timestamptz not null default now()
);

-- Cot moi (them vao bang cu neu FastAPI da tao truoc do)
alter table public.licenses add column if not exists user_id       bigint references public.users(id) on delete restrict;
alter table public.licenses add column if not exists duration_days integer;      -- null = vinh vien
alter table public.licenses add column if not exists max_devices   integer not null default 3;
alter table public.licenses add column if not exists locked_at     timestamptz;
alter table public.licenses add column if not exists lock_reason   text;
alter table public.licenses add column if not exists revoked_at    timestamptz;
alter table public.licenses add column if not exists revoke_reason text;
alter table public.licenses add column if not exists is_test       boolean not null default false;
alter table public.licenses add column if not exists updated_at    timestamptz not null default now();
alter table public.licenses alter column license_key set default public.gen_license_key();
alter table public.licenses alter column status      set default 'active';
alter table public.licenses alter column created_at  set default now();
alter table public.admins   alter column is_superadmin set default false;
alter table public.admins   alter column is_active     set default true;
alter table public.admins   alter column created_at    set default now();

-- Bang cu cua FastAPI dung timestamp (khong mui gio) -> doi sang timestamptz, gia tri cu hieu la gio UTC
do $$
declare r record;
begin
  for r in select table_name, column_name from information_schema.columns
           where table_schema = 'public' and table_name in ('admins', 'licenses')
             and data_type = 'timestamp without time zone' loop
    execute format('alter table public.%I alter column %I type timestamptz using %I at time zone ''UTC''',
                   r.table_name, r.column_name, r.column_name);
  end loop;
end $$;

-- Key cu chua co chu: tao ho so khach tu customer_name/customer_contact roi gan vao
do $$
declare r record; new_id bigint;
begin
  for r in select id, customer_name, customer_contact, created_by_id from public.licenses where user_id is null loop
    insert into public.users (full_name, phone, note, created_by_id)
    values (coalesce(nullif(trim(r.customer_name), ''), 'Khách key #' || r.id),
            left(r.customer_contact, 32),
            'Tự tạo khi chuyển dữ liệu key cũ',
            r.created_by_id)
    returning id into new_id;
    update public.licenses set user_id = new_id where id = r.id;
  end loop;
end $$;

alter table public.licenses alter column user_id set not null;

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'licenses_key_format_check') then
    alter table public.licenses add constraint licenses_key_format_check
      check (license_key ~ '^[0-9A-Z]{4}-[0-9A-Z]{4}-[0-9A-Z]{4}-[0-9A-Z]{4}$');
  end if;
  if not exists (select 1 from pg_constraint where conname = 'licenses_plan_check') then
    alter table public.licenses add constraint licenses_plan_check check (plan in ('basic', 'gold', 'vip'));
  end if;
  if not exists (select 1 from pg_constraint where conname = 'licenses_status_check') then
    alter table public.licenses add constraint licenses_status_check check (status in ('active', 'locked', 'revoked'));
  end if;
  if not exists (select 1 from pg_constraint where conname = 'licenses_duration_check') then
    alter table public.licenses add constraint licenses_duration_check
      check (duration_days is null or duration_days in (30, 90, 180, 365));
  end if;
  if not exists (select 1 from pg_constraint where conname = 'licenses_max_devices_check') then
    alter table public.licenses add constraint licenses_max_devices_check check (max_devices between 1 and 3);
  end if;
  if not exists (select 1 from pg_constraint where conname = 'licenses_max_accounts_check') then
    alter table public.licenses add constraint licenses_max_accounts_check check (max_accounts > 0);
  end if;
end $$;

create index if not exists ix_licenses_user_id       on public.licenses (user_id);
create index if not exists ix_licenses_status        on public.licenses (status);
create index if not exists ix_licenses_plan          on public.licenses (plan);
create index if not exists ix_licenses_expires_at    on public.licenses (expires_at) where expires_at is not null;
create index if not exists ix_licenses_created_by_id on public.licenses (created_by_id);

-- ---------------------------------------------------------------------
-- 4. license_devices (toi da licenses.max_devices = 3 may / key)
-- ---------------------------------------------------------------------
create table if not exists public.license_devices (
  id            bigint generated always as identity primary key,
  license_id    integer      not null references public.licenses(id) on delete cascade,
  machine_id    varchar(128) not null,
  device_name   varchar(128),
  activated_at  timestamptz  not null default now(),
  last_seen_at  timestamptz,
  last_ip       inet,
  constraint license_devices_license_machine_key unique (license_id, machine_id),
  constraint license_devices_machine_id_check check (length(machine_id) between 8 and 128)
);
create index if not exists ix_license_devices_machine_id on public.license_devices (machine_id);

-- Chep may tu bang cu license_machines (khong xoa bang cu)
do $$
begin
  if to_regclass('public.license_machines') is not null then
    insert into public.license_devices (license_id, machine_id, activated_at, last_seen_at)
    select license_id, machine_id, coalesce(activated_at, now()), last_check_at
    from public.license_machines
    where length(machine_id) between 8 and 128
    on conflict (license_id, machine_id) do nothing;
  end if;
end $$;

-- ---------------------------------------------------------------------
-- 5. license_logs (lich su kich hoat / dang nhap / khoa / thu hoi)
-- ---------------------------------------------------------------------
create table if not exists public.license_logs (
  id           bigint generated always as identity primary key,
  license_id   integer references public.licenses(id) on delete set null,
  user_id      bigint  references public.users(id)    on delete set null,
  license_key  varchar(32),             -- giu lai key da nhap (ke ca key sai) de tra cuu
  machine_id   varchar(128),
  event        varchar(16) not null,
  success      boolean     not null,
  message      text,
  ip           inet,
  created_at   timestamptz not null default now(),
  constraint license_logs_event_check check (event in
    ('create', 'activate', 'verify', 'login', 'deactivate', 'lock', 'unlock', 'revoke', 'renew', 'update'))
);
create index if not exists ix_license_logs_license_created on public.license_logs (license_id, created_at desc);
create index if not exists ix_license_logs_user_id         on public.license_logs (user_id);
create index if not exists ix_license_logs_created_at      on public.license_logs (created_at desc);
create index if not exists ix_license_logs_machine_id      on public.license_logs (machine_id);

-- ---------------------------------------------------------------------
-- 6. Trigger
-- ---------------------------------------------------------------------
create or replace function public.tg_set_updated_at()
returns trigger language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;

drop trigger if exists trg_users_updated_at on public.users;
create trigger trg_users_updated_at before update on public.users
  for each row execute function public.tg_set_updated_at();

-- Thoi han tinh tu luc tao key; quy tac chuyen trang thai khoa / mo khoa / thu hoi
create or replace function public.tg_licenses_before()
returns trigger language plpgsql set search_path = '' as $$
begin
  if tg_op = 'INSERT' then
    if new.duration_days is not null and new.expires_at is null then
      new.expires_at := coalesce(new.created_at, now()) + make_interval(days => new.duration_days);
    end if;
  else
    if old.status = 'revoked' and new.status <> 'revoked' then
      raise exception 'License % đã bị thu hồi, không thể kích hoạt lại', old.license_key
        using errcode = 'check_violation';
    end if;
    if new.status = 'locked' and old.status <> 'locked' then
      new.locked_at := now();
    elsif new.status = 'active' and old.status = 'locked' then
      new.locked_at := null;
      new.lock_reason := null;
    end if;
    if new.status = 'revoked' and old.status <> 'revoked' then
      new.revoked_at := now();
    end if;
    new.updated_at := now();
  end if;
  return new;
end $$;

drop trigger if exists trg_licenses_before on public.licenses;
create trigger trg_licenses_before before insert or update on public.licenses
  for each row execute function public.tg_licenses_before();

-- Ghi log tao key / khoa / mo khoa / thu hoi / gia han; thu hoi -> go het may
create or replace function public.tg_licenses_after()
returns trigger language plpgsql set search_path = '' as $$
declare ev text; msg text;
begin
  if tg_op = 'INSERT' then
    ev := 'create'; msg := 'Tạo key gói ' || new.plan;
  elsif new.status is distinct from old.status then
    ev := case new.status when 'locked' then 'lock' when 'revoked' then 'revoke' else 'unlock' end;
    msg := coalesce(case new.status when 'locked' then new.lock_reason when 'revoked' then new.revoke_reason end,
                    old.status || ' -> ' || new.status);
    if new.status = 'revoked' then
      delete from public.license_devices where license_id = new.id;
    end if;
  elsif new.expires_at is distinct from old.expires_at then
    ev := 'renew'; msg := 'Hạn: ' || coalesce(to_char(new.expires_at, 'YYYY-MM-DD HH24:MI'), 'vĩnh viễn');
  else
    return null;
  end if;
  insert into public.license_logs (license_id, user_id, license_key, event, success, message)
  values (new.id, new.user_id, new.license_key, ev, true, msg);
  return null;
end $$;

drop trigger if exists trg_licenses_after on public.licenses;
create trigger trg_licenses_after after insert or update on public.licenses
  for each row execute function public.tg_licenses_after();

-- Chan may thu 4: khoa dong license de 2 may kich hoat cung luc khong vuot gioi han
create or replace function public.tg_license_devices_limit()
returns trigger language plpgsql set search_path = '' as $$
declare lim integer; used integer;
begin
  select max_devices into lim from public.licenses where id = new.license_id for update;
  -- May da co (insert ... on conflict do nothing) -> khong tinh la may moi
  if exists (select 1 from public.license_devices where license_id = new.license_id and machine_id = new.machine_id) then
    return new;
  end if;
  select count(*) into used from public.license_devices where license_id = new.license_id;
  if used >= lim then
    raise exception 'DEVICE_LIMIT: key đã kích hoạt đủ %/% máy', used, lim using errcode = 'check_violation';
  end if;
  return new;
end $$;

drop trigger if exists trg_license_devices_limit on public.license_devices;
create trigger trg_license_devices_limit before insert on public.license_devices
  for each row execute function public.tg_license_devices_limit();

-- ---------------------------------------------------------------------
-- 7. RPC cho app Tkinter (anon key). SECURITY DEFINER: chay voi quyen owner,
--    chi tra ve thong tin cua dung key duoc hoi. Loi tra ve {"valid": false, ...}
--    (khong raise) de log that bai van duoc luu.
-- ---------------------------------------------------------------------
create or replace function public._normalize_key(p_key text)
returns text language sql immutable set search_path = '' as $$
  select regexp_replace(left(regexp_replace(upper(coalesce(p_key, '')), '[^0-9A-Z]', '', 'g'), 16),
                        '(.{4})(?=.)', '\1-', 'g');
$$;

create or replace function public._request_ip()
returns inet language plpgsql stable set search_path = '' as $$
declare h text;
begin
  h := split_part(coalesce(current_setting('request.headers', true)::json ->> 'x-forwarded-for', ''), ',', 1);
  return nullif(trim(h), '')::inet;
exception when others then
  return null;
end $$;

create or replace function public._license_check(
  p_license_key text, p_machine_id text, p_event text, p_bind boolean, p_device_name text default null)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  k     text := public._normalize_key(p_license_key);
  m     text := left(trim(coalesce(p_machine_id, '')), 128);
  ip    inet := public._request_ip();
  lic   public.licenses%rowtype;
  usr   public.users%rowtype;
  dev_id bigint;
  used  integer;
  code  text;
  msg   text;
begin
  if length(k) <> 19 or length(m) < 8 then
    code := 'INVALID_INPUT'; msg := 'Key hoặc mã máy không hợp lệ';
  else
    select * into lic from public.licenses where license_key = k for update;
    if not found then
      code := 'NOT_FOUND'; msg := 'Key không tồn tại';
    else
      select * into usr from public.users where id = lic.user_id;
      if lic.status = 'revoked' then
        code := 'REVOKED'; msg := 'Key đã bị thu hồi';
      elsif lic.status = 'locked' then
        code := 'LOCKED'; msg := 'Key đang bị khóa' || coalesce(': ' || lic.lock_reason, '');
      elsif usr.status = 'blocked' then
        code := 'USER_BLOCKED'; msg := 'Tài khoản khách hàng đã bị khóa';
      elsif lic.expires_at is not null and lic.expires_at <= now() then
        code := 'EXPIRED'; msg := 'Key đã hết hạn';
      else
        select id into dev_id from public.license_devices where license_id = lic.id and machine_id = m;
        if dev_id is null then
          select count(*) into used from public.license_devices where license_id = lic.id;
          if not p_bind then
            code := 'NOT_ACTIVATED'; msg := 'Máy này chưa được kích hoạt key hoặc đã bị đăng xuất';
          elsif used >= lic.max_devices then
            code := 'DEVICE_LIMIT';
            msg := format('Key đã đăng nhập đủ %s/%s máy. Đăng xuất key trên 1 máy cũ rồi kích hoạt lại trên máy này',
                          used, lic.max_devices);
          else
            insert into public.license_devices (license_id, machine_id, device_name, last_seen_at, last_ip)
            values (lic.id, m, left(p_device_name, 128), now(), ip);
          end if;
        else
          update public.license_devices set last_seen_at = now(), last_ip = ip,
                 device_name = coalesce(left(p_device_name, 128), device_name)
          where id = dev_id;
        end if;
        if code is null then
          update public.licenses set last_check_at = now(), activated_at = coalesce(activated_at, now())
          where id = lic.id;
        end if;
      end if;
    end if;
  end if;

  insert into public.license_logs (license_id, user_id, license_key, machine_id, event, success, message, ip)
  values (lic.id, lic.user_id, left(coalesce(nullif(k, ''), p_license_key), 32), nullif(m, ''),
          p_event, code is null, coalesce(msg, 'OK'), ip);

  if code is not null then
    return jsonb_build_object('valid', false, 'code', code, 'message', msg);
  end if;

  select count(*) into used from public.license_devices where license_id = lic.id;
  return jsonb_build_object(
    'valid',         true,
    'license_key',   lic.license_key,
    'plan',          lic.plan,
    'max_accounts',  lic.max_accounts,
    'expires_at',    lic.expires_at,
    'duration_days', lic.duration_days,
    'customer_name', coalesce(usr.full_name, lic.customer_name),
    'machines_used', used,
    'max_machines',  lic.max_devices
  );
end $$;

-- Kich hoat key tren may nay (chiem 1 slot neu chua co) hoac xac thuc lai may da kich hoat
create or replace function public.activate_license(p_license_key text, p_machine_id text, p_device_name text default null)
returns jsonb language sql security definer set search_path = '' as $$
  select public._license_check(p_license_key, p_machine_id, 'activate', true, p_device_name);
$$;

-- Kiem tra dinh ky; p_event = 'login' khi mo app, 'verify' khi kiem tra trong luc chay
create or replace function public.verify_license(p_license_key text, p_machine_id text, p_event text default 'verify')
returns jsonb language sql security definer set search_path = '' as $$
  select public._license_check(p_license_key, p_machine_id,
                               case when p_event = 'login' then 'login' else 'verify' end, false);
$$;

-- May dang xuat -> nha slot cho may khac
create or replace function public.deactivate_device(p_license_key text, p_machine_id text)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare
  k   text := public._normalize_key(p_license_key);
  m   text := left(trim(coalesce(p_machine_id, '')), 128);
  lic public.licenses%rowtype;
  n   integer;
begin
  select * into lic from public.licenses where license_key = k;
  delete from public.license_devices where license_id = lic.id and machine_id = m;
  get diagnostics n = row_count;
  insert into public.license_logs (license_id, user_id, license_key, machine_id, event, success, message, ip)
  values (lic.id, lic.user_id, left(k, 32), nullif(m, ''), 'deactivate', n > 0,
          case when n > 0 then 'Đã nhả slot máy' else 'Máy không có trong danh sách' end, public._request_ip());
  return jsonb_build_object('ok', true, 'removed', n > 0);
end $$;

-- ---------------------------------------------------------------------
-- 8. Phan quyen + RLS
-- ---------------------------------------------------------------------
alter table public.admins          enable row level security;
alter table public.users           enable row level security;
alter table public.licenses        enable row level security;
alter table public.license_devices enable row level security;
alter table public.license_logs    enable row level security;
do $$
begin
  if to_regclass('public.license_machines') is not null then
    execute 'alter table public.license_machines enable row level security';
    execute 'revoke all on public.license_machines from anon, authenticated';
  end if;
end $$;

-- Khong tao policy nao: anon/authenticated khong doc/ghi bang truc tiep (them lop chan bang GRANT)
revoke all on public.admins, public.users, public.licenses, public.license_devices, public.license_logs
  from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;

-- Ham: mac dinh PUBLIC duoc EXECUTE -> thu lai, chi mo 3 RPC cho app
revoke execute on all functions in schema public from public, anon, authenticated;
grant execute on function public.activate_license(text, text, text) to anon, authenticated;
grant execute on function public.verify_license(text, text, text)   to anon, authenticated;
grant execute on function public.deactivate_device(text, text)      to anon, authenticated;

commit;
