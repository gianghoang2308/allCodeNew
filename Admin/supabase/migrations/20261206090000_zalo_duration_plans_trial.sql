-- Goi Zalo moi theo thoi han + key dung thu 1 ngay cho moi tool.
--   trial    : dung thu 1 ngay,  toi da 1 tai khoan Zalo
--   month1   : 1 thang (30 ngay),  3 tai khoan
--   month3   : 3 thang (90 ngay),  5 tai khoan
--   month6   : 6 thang (180 ngay), 15 tai khoan
--   year1    : 1 nam (365 ngay),  20 tai khoan
--   lifetime : vinh vien, so tai khoan admin tu nhap
-- Goi cu basic/bronze/silver/gold GIU NGUYEN (key da ban van chay), chi khong tao moi tren trang admin.
-- Key SMS / Email: them thoi han 1 ngay (dung thu).
-- KHONG doi/xoa dong nao: chi noi rong CHECK.
begin;

alter table public.licenses drop constraint if exists licenses_plan_check;
alter table public.licenses add constraint licenses_plan_check
  check (plan in ('trial', 'month1', 'month3', 'month6', 'year1', 'lifetime',
                  'basic', 'bronze', 'silver', 'gold', 'standard'));

alter table public.licenses drop constraint if exists licenses_duration_check;
alter table public.licenses add constraint licenses_duration_check
  check (duration_days is null or duration_days in (1, 30, 90, 180, 365));

comment on column public.licenses.plan is
  'zalo: trial(1 ngay,1 TK) month1(3) month3(5) month6(15) year1(20) lifetime(tuy chinh); cu: basic/bronze/silver/gold; sms/email: standard';
comment on column public.licenses.duration_days is '1 (dung thu) / 30 / 90 / 180 / 365, NULL = vinh vien';

commit;
