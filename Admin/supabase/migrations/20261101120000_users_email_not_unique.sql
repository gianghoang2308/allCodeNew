-- Cho phep nhieu khach hang trung email (ten va SDT von da duoc trung).
-- Chi doi index: bo unique index ux_users_email, thay bang index thuong de van tim nhanh theo email.
-- Khong dong vao du lieu khach hang nao.
begin;
drop index if exists public.ux_users_email;
create index if not exists ix_users_email on public.users (lower(email)) where email is not null;
commit;
