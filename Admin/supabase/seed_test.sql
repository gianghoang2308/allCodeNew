-- Du lieu mau de kiem tra (is_test = true). Chay lai nhieu lan khong bi trung.
-- Xoa bang supabase/cleanup_test.sql (chi xoa dong is_test).
begin;

insert into public.users (full_name, email, phone, note, is_test) values
  ('TEST Nguyễn Văn A', 'test.a@example.com', '0900000001', 'Dữ liệu mẫu', true),
  ('TEST Trần Thị B',   'test.b@example.com', '0900000002', 'Dữ liệu mẫu', true),
  ('TEST Lê Văn C',     'test.c@example.com', '0900000003', 'Dữ liệu mẫu - khách bị khóa', true)
on conflict do nothing;
update public.users set status = 'blocked' where email = 'test.c@example.com' and is_test;

-- Key mau co dinh (hex) de de test tu app Tkinter
with u as (select id, email from public.users where is_test)
insert into public.licenses (license_key, user_id, plan, max_accounts, duration_days, created_at, note, is_test)
select v.k, u.id, v.plan, v.acc, v.days, now() - make_interval(days => v.age), v.note, true
from (values
  ('AAAA-0000-0000-0030', 'test.a@example.com', 'basic',  5, 30,   0,  'Còn hạn 30 ngày'),
  ('AAAA-0000-0000-0090', 'test.a@example.com', 'bronze', 10, 90,   0,  'Còn hạn 90 ngày'),
  ('AAAA-0000-0000-0180', 'test.b@example.com', 'silver', 15, 180,  0,  'Còn hạn 180 ngày'),
  ('AAAA-0000-0000-0365', 'test.b@example.com', 'gold',  20, 365,  0,  'Còn hạn 365 ngày'),
  ('AAAA-0000-0000-FFFF', 'test.b@example.com', 'gold',  20, null, 0,  'Vĩnh viễn'),
  ('AAAA-0000-0000-0E0D', 'test.a@example.com', 'basic',  5, 30,   40, 'Đã hết hạn (tạo 40 ngày trước)'),
  ('AAAA-0000-0000-10CC', 'test.a@example.com', 'silver', 15, 90,   0,  'Sẽ bị khóa'),
  ('AAAA-0000-0000-DEAD', 'test.b@example.com', 'silver', 15, 90,   0,  'Sẽ bị thu hồi'),
  ('AAAA-0000-0000-0C00', 'test.c@example.com', 'basic',  5, 30,   0,  'Key của khách bị khóa')
) as v(k, email, plan, acc, days, age, note)
join u on u.email = v.email
on conflict (license_key) do nothing;

update public.licenses set status = 'locked', lock_reason = 'TEST khóa tạm'
where license_key = 'AAAA-0000-0000-10CC' and status = 'active';
update public.licenses set status = 'revoked', revoke_reason = 'TEST thu hồi'
where license_key = 'AAAA-0000-0000-DEAD' and status = 'active';

-- Key 365 ngay da dung du 3/3 may
insert into public.license_devices (license_id, machine_id, device_name, last_seen_at)
select l.id, d.m, d.n, now()
from public.licenses l
cross join (values ('TESTMACHINE00001', 'PC-TEST-1'), ('TESTMACHINE00002', 'PC-TEST-2'),
                   ('TESTMACHINE00003', 'PC-TEST-3')) as d(m, n)
where l.license_key = 'AAAA-0000-0000-0365'
on conflict (license_id, machine_id) do nothing;

commit;
