-- Goi ban quyen moi: basic 5, bronze (Dong) 10, silver (Bac) 15, gold (Vang) 20 tai khoan Zalo.
-- KHONG xoa key nao. Doi ten goi cu cho khop so tai khoan:
--   gold (15 TK) -> silver,  vip (20 TK) -> gold,  basic 10 TK -> basic 5 TK
begin;
alter table public.licenses drop constraint if exists licenses_plan_check;
update public.licenses set plan = 'silver' where plan = 'gold';
update public.licenses set plan = 'gold'   where plan = 'vip';
update public.licenses set max_accounts = 5 where plan = 'basic' and max_accounts = 10;
alter table public.licenses add constraint licenses_plan_check
  check (plan in ('basic', 'bronze', 'silver', 'gold'));
comment on column public.licenses.plan is 'basic=5, bronze(Đồng)=10, silver(Bạc)=15, gold(Vàng)=20 tài khoản Zalo';
commit;
