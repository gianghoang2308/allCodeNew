-- Key theo san pham: zalo | sms | email
--   zalo : giu nguyen nhu cu (goi basic/bronze/silver/gold, toi da 3 may, dang xuat thi nha slot)
--   sms / email : goi 'standard', CHI 1 MAY. Lan kich hoat dau tien gan key vinh vien vao may do
--                 (licenses.bound_machine_id). Sang may khac -> phai mua key moi.
--                 App khong dang xuat/nha slot duoc; chi Super Admin go gan may (vd khach cai lai Win).
--
-- An toan voi du lieu cu: chi ADD COLUMN IF NOT EXISTS, key cu mac dinh product = 'zalo'.
-- Rang buoc goi (licenses_plan_check) duoc thay bang ban rong hon (them 'standard'), khong doi dong nao.
-- Cac RPC cu (activate_license / verify_license / deactivate_device) giu nguyen chu ky -> tool Zalo khong can sua,
-- nhung tu nay chi chap nhan key Zalo.
begin;

-- ---------------------------------------------------------------------
-- 1. Cot moi
-- ---------------------------------------------------------------------
alter table public.licenses add column if not exists product          varchar(16) not null default 'zalo';
alter table public.licenses add column if not exists bound_machine_id varchar(128);
alter table public.licenses add column if not exists bound_at         timestamptz;
comment on column public.licenses.product is 'zalo | sms | email';
comment on column public.licenses.bound_machine_id is 'sms/email: may duoc gan vinh vien tu lan kich hoat dau (NULL = chua kich hoat)';

alter table public.licenses drop constraint if exists licenses_plan_check;
alter table public.licenses add constraint licenses_plan_check
  check (plan in ('basic', 'bronze', 'silver', 'gold', 'standard'));

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'licenses_product_check') then
    alter table public.licenses add constraint licenses_product_check
      check (product in ('zalo', 'sms', 'email'));
  end if;
  if not exists (select 1 from pg_constraint where conname = 'licenses_product_plan_check') then
    alter table public.licenses add constraint licenses_product_plan_check
      check ((product = 'zalo' and plan <> 'standard') or (product <> 'zalo' and plan = 'standard'));
  end if;
  if not exists (select 1 from pg_constraint where conname = 'licenses_single_device_check') then
    alter table public.licenses add constraint licenses_single_device_check
      check (product = 'zalo' or max_devices = 1);
  end if;
end $$;

create index if not exists ix_licenses_product on public.licenses (product);

-- ---------------------------------------------------------------------
-- 2. Kiem tra key theo san pham
-- ---------------------------------------------------------------------
create or replace function public._license_check_p(
  p_product text, p_license_key text, p_machine_id text, p_event text, p_bind boolean, p_device_name text default null)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  k     text := public._normalize_key(p_license_key);
  m     text := left(trim(coalesce(p_machine_id, '')), 128);
  prod  text := lower(coalesce(p_product, ''));
  ip    inet := public._request_ip();
  lic   public.licenses%rowtype;
  usr   public.users%rowtype;
  dev_id bigint;
  used  integer;
  code  text;
  msg   text;
begin
  if prod not in ('zalo', 'sms', 'email') then
    code := 'INVALID_INPUT'; msg := 'Sản phẩm không hợp lệ';
  elsif length(k) <> 19 or length(m) < 8 then
    code := 'INVALID_INPUT'; msg := 'Key hoặc mã máy không hợp lệ';
  else
    select * into lic from public.licenses where license_key = k for update;
    if not found then
      code := 'NOT_FOUND'; msg := 'Key không tồn tại';
    else
      select * into usr from public.users where id = lic.user_id;
      if lic.product <> prod then
        code := 'WRONG_PRODUCT';
        msg := 'Key này dành cho tool ' || case lic.product when 'zalo' then 'Zalo' when 'sms' then 'SMS' else 'Email' end
               || ', không dùng được cho tool này';
      elsif lic.status = 'revoked' then
        code := 'REVOKED'; msg := 'Key đã bị thu hồi';
      elsif lic.status = 'locked' then
        code := 'LOCKED'; msg := 'Key đang bị khóa' || coalesce(': ' || lic.lock_reason, '');
      elsif usr.status = 'blocked' then
        code := 'USER_BLOCKED'; msg := 'Tài khoản khách hàng đã bị khóa';
      elsif lic.expires_at is not null and lic.expires_at <= now() then
        code := 'EXPIRED'; msg := 'Key đã hết hạn';
      elsif prod <> 'zalo' and lic.bound_machine_id is not null and lic.bound_machine_id <> m then
        code := 'MACHINE_LOCKED';
        msg := 'Key đã được kích hoạt trên máy tính khác. Mỗi key chỉ dùng cho 1 máy — vui lòng mua key mới cho máy này';
      else
        select id into dev_id from public.license_devices where license_id = lic.id and machine_id = m;
        if dev_id is null then
          select count(*) into used from public.license_devices where license_id = lic.id;
          if not p_bind then
            code := 'NOT_ACTIVATED'; msg := 'Máy này chưa được kích hoạt key hoặc đã bị đăng xuất';
          elsif used >= lic.max_devices then
            code := 'DEVICE_LIMIT';
            msg := case when prod = 'zalo'
              then format('Key đã đăng nhập đủ %s/%s máy. Đăng xuất key trên 1 máy cũ rồi kích hoạt lại trên máy này',
                          used, lic.max_devices)
              else 'Key đã được kích hoạt trên máy tính khác. Mỗi key chỉ dùng cho 1 máy — vui lòng mua key mới cho máy này' end;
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
          update public.licenses set last_check_at = now(), activated_at = coalesce(activated_at, now()),
                 bound_machine_id = case when prod <> 'zalo' then coalesce(bound_machine_id, m) else bound_machine_id end,
                 bound_at = case when prod <> 'zalo' then coalesce(bound_at, now()) else bound_at end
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
    'product',       lic.product,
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

-- Ham cu (tool Zalo goi qua activate_license / verify_license) -> chi nhan key Zalo
create or replace function public._license_check(
  p_license_key text, p_machine_id text, p_event text, p_bind boolean, p_device_name text default null)
returns jsonb language sql security definer set search_path = '' as $$
  select public._license_check_p('zalo', p_license_key, p_machine_id, p_event, p_bind, p_device_name);
$$;

-- RPC moi cho tool SMS / Email
create or replace function public.activate_product_license(
  p_product text, p_license_key text, p_machine_id text, p_device_name text default null)
returns jsonb language sql security definer set search_path = '' as $$
  select public._license_check_p(p_product, p_license_key, p_machine_id, 'activate', true, p_device_name);
$$;

create or replace function public.verify_product_license(
  p_product text, p_license_key text, p_machine_id text, p_event text default 'verify')
returns jsonb language sql security definer set search_path = '' as $$
  select public._license_check_p(p_product, p_license_key, p_machine_id,
                                 case when p_event = 'login' then 'login' else 'verify' end, false);
$$;

-- Dang xuat: key sms/email gan co dinh 1 may -> khong nha slot
create or replace function public.deactivate_device(p_license_key text, p_machine_id text)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare
  k   text := public._normalize_key(p_license_key);
  m   text := left(trim(coalesce(p_machine_id, '')), 128);
  lic public.licenses%rowtype;
  n   integer := 0;
begin
  select * into lic from public.licenses where license_key = k;
  if lic.product is not null and lic.product <> 'zalo' then
    insert into public.license_logs (license_id, user_id, license_key, machine_id, event, success, message, ip)
    values (lic.id, lic.user_id, left(k, 32), nullif(m, ''), 'deactivate', false,
            'Key ' || upper(lic.product) || ' gắn cố định 1 máy, không đăng xuất được', public._request_ip());
    return jsonb_build_object('ok', false, 'removed', false);
  end if;
  delete from public.license_devices where license_id = lic.id and machine_id = m;
  get diagnostics n = row_count;
  insert into public.license_logs (license_id, user_id, license_key, machine_id, event, success, message, ip)
  values (lic.id, lic.user_id, left(k, 32), nullif(m, ''), 'deactivate', n > 0,
          case when n > 0 then 'Đã nhả slot máy' else 'Máy không có trong danh sách' end, public._request_ip());
  return jsonb_build_object('ok', true, 'removed', n > 0);
end $$;

-- Log "Tao key" ghi them san pham
create or replace function public.tg_licenses_after()
returns trigger language plpgsql set search_path = '' as $$
declare ev text; msg text;
begin
  if tg_op = 'INSERT' then
    ev := 'create';
    msg := case when new.product = 'zalo' then 'Tạo key Zalo gói ' || new.plan
                else 'Tạo key ' || upper(new.product) || ' (1 máy)' end;
  elsif new.status is distinct from old.status then
    ev := case new.status when 'locked' then 'lock' when 'revoked' then 'revoke' else 'unlock' end;
    msg := coalesce(case new.status when 'locked' then new.lock_reason when 'revoked' then new.revoke_reason end,
                    old.status || ' -> ' || new.status);
    if new.status = 'revoked' then
      delete from public.license_devices where license_id = new.id;
    end if;
  elsif new.expires_at is distinct from old.expires_at then
    ev := 'renew';
    msg := 'Hạn mới: ' || coalesce(to_char(new.expires_at at time zone 'Asia/Ho_Chi_Minh', 'DD/MM/YYYY HH24:MI'),
                                    'vĩnh viễn');
  else
    return null;
  end if;
  insert into public.license_logs (license_id, user_id, license_key, event, success, message)
  values (new.id, new.user_id, new.license_key, ev, true, msg);
  return null;
end $$;

-- ---------------------------------------------------------------------
-- 3. Quyen: ham noi bo khong cho anon goi, chi mo RPC
-- ---------------------------------------------------------------------
revoke execute on function public._license_check_p(text, text, text, text, boolean, text) from public, anon, authenticated;
revoke execute on function public._license_check(text, text, text, boolean, text)         from public, anon, authenticated;
revoke execute on function public.tg_licenses_after()                                     from public, anon, authenticated;
revoke execute on function public.activate_product_license(text, text, text, text) from public;
revoke execute on function public.verify_product_license(text, text, text, text)   from public;
grant execute on function public.activate_product_license(text, text, text, text) to anon, authenticated;
grant execute on function public.verify_product_license(text, text, text, text)   to anon, authenticated;
grant execute on function public.deactivate_device(text, text)                     to anon, authenticated;

commit;
