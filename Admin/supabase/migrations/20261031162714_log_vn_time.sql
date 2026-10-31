-- Noi dung log "Gia han" hien gio Viet Nam (truoc day hien gio UTC cua server).
-- Chi thay than ham trigger, khong dong vao du lieu.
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
