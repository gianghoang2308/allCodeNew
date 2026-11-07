-- San pham moi: email_mobile = tool Email ban DIEN THOAI (app Android).
--   email        : key Email ban MAY TINH, chi kich hoat tren may tinh
--   email_mobile : key Email ban DIEN THOAI, chi kich hoat tren dien thoai
--   Hai loai khong dung lan (giong sms / sms_mobile): sai loai -> WRONG_PRODUCT.
--   Ca hai: goi 'standard', 1 may co dinh.
-- Chot chan ma may: app Android gui ma may tien to 'm:'. Key *_mobile chi nhan ma 'm:', key sms/email khong nhan ma 'm:'.
-- An toan voi du lieu cu: chi noi rong rang buoc san pham, khong doi dong nao.
begin;

alter table public.licenses drop constraint if exists licenses_product_check;
alter table public.licenses add constraint licenses_product_check
  check (product in ('zalo', 'sms', 'sms_mobile', 'email', 'email_mobile'));
comment on column public.licenses.product is
  'zalo | sms (may tinh) | sms_mobile (dien thoai) | email (may tinh) | email_mobile (dien thoai)';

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
  one_machine_msg text;
begin
  if prod not in ('zalo', 'sms', 'sms_mobile', 'email', 'email_mobile') then
    code := 'INVALID_INPUT'; msg := 'Sản phẩm không hợp lệ';
  elsif length(k) <> 19 or length(m) < 8 then
    code := 'INVALID_INPUT'; msg := 'Key hoặc mã máy không hợp lệ';
  elsif prod <> 'zalo' and (prod in ('sms_mobile', 'email_mobile')) <> (left(m, 2) = 'm:') then
    code := 'WRONG_PRODUCT';
    msg := case prod when 'sms_mobile'   then 'Key SMS điện thoại chỉ dùng trong app SMS trên điện thoại'
                     when 'email_mobile' then 'Key Email điện thoại chỉ dùng trong app Email trên điện thoại'
                     else 'Key này chỉ dùng trên máy tính, không dùng được trên điện thoại' end;
  else
    select * into lic from public.licenses where license_key = k for update;
    if not found then
      code := 'NOT_FOUND'; msg := 'Key không tồn tại';
    else
      select * into usr from public.users where id = lic.user_id;
      one_machine_msg := case when lic.product in ('sms_mobile', 'email_mobile')
        then 'Key đã được kích hoạt trên điện thoại khác. Mỗi key chỉ dùng cho 1 điện thoại — vui lòng mua key mới cho điện thoại này'
        else 'Key đã được kích hoạt trên máy tính khác. Mỗi key chỉ dùng cho 1 máy — vui lòng mua key mới cho máy này' end;
      if lic.product <> prod then
        code := 'WRONG_PRODUCT';
        msg := 'Key này dành cho ' || case lic.product when 'zalo' then 'tool Zalo'
                                                       when 'sms' then 'tool SMS bản máy tính'
                                                       when 'sms_mobile' then 'app SMS trên điện thoại'
                                                       when 'email_mobile' then 'app Email trên điện thoại'
                                                       else 'tool Email bản máy tính' end
               || ', không dùng được ở đây';
      elsif lic.status = 'revoked' then
        code := 'REVOKED'; msg := 'Key đã bị thu hồi';
      elsif lic.status = 'locked' then
        code := 'LOCKED'; msg := 'Key đang bị khóa' || coalesce(': ' || lic.lock_reason, '');
      elsif usr.status = 'blocked' then
        code := 'USER_BLOCKED'; msg := 'Tài khoản khách hàng đã bị khóa';
      elsif lic.expires_at is not null and lic.expires_at <= now() then
        code := 'EXPIRED'; msg := 'Key đã hết hạn';
      elsif prod <> 'zalo' and lic.bound_machine_id is not null and lic.bound_machine_id <> m then
        code := 'MACHINE_LOCKED'; msg := one_machine_msg;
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
              else one_machine_msg end;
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

revoke execute on function public._license_check_p(text, text, text, text, boolean, text) from public, anon, authenticated;

-- Log "Tao key" ghi ro loai may tinh / dien thoai
create or replace function public.tg_licenses_after()
returns trigger language plpgsql set search_path = '' as $$
declare ev text; msg text;
begin
  if tg_op = 'INSERT' then
    ev := 'create';
    msg := case new.product when 'zalo'         then 'Tạo key Zalo gói ' || new.plan
                            when 'sms'          then 'Tạo key SMS máy tính (1 máy)'
                            when 'sms_mobile'   then 'Tạo key SMS điện thoại (1 điện thoại)'
                            when 'email'        then 'Tạo key Email máy tính (1 máy)'
                            when 'email_mobile' then 'Tạo key Email điện thoại (1 điện thoại)'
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

revoke execute on function public.tg_licenses_after() from public, anon, authenticated;

commit;
