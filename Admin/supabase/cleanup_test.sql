-- Xoa du lieu mau: CHI xoa dong is_test = true (may + log cua key TEST xoa theo).
begin;
delete from public.license_logs
where license_id in (select id from public.licenses where is_test)
   or user_id    in (select id from public.users    where is_test)
   or license_key like 'AAAA-0000-0000-%';
delete from public.licenses where is_test;   -- license_devices xoa theo (on delete cascade)
delete from public.users    where is_test;
commit;
