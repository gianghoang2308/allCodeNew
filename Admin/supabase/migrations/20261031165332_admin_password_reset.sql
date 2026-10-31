-- =====================================================================
-- Quen mat khau / doi mat khau cho Admin (FastAPI + bcrypt + JWT)
-- - admins: them email (khoi phuc), token_version (vo hieu hoa JWT cu), password_changed_at
-- - admin_password_resets: token dat lai mat khau (chi luu SHA-256 hash, 15 phut, dung 1 lan)
-- - Bo ban mat khau ma hoa giai nguoc duoc (password_enc = NULL, giu cot)
-- Khong DROP bang/cot, khong xoa dong nao.
-- =====================================================================
begin;

alter table public.admins add column if not exists email               varchar(255);
alter table public.admins add column if not exists token_version       integer not null default 0;
alter table public.admins add column if not exists password_changed_at timestamptz;

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'admins_email_check') then
    alter table public.admins add constraint admins_email_check
      check (email is null or email ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$');
  end if;
end $$;
create unique index if not exists ux_admins_email on public.admins (lower(email)) where email is not null;

create table if not exists public.admin_password_resets (
  id          bigint generated always as identity primary key,
  admin_id    integer     not null references public.admins(id) on delete cascade,
  token_hash  char(64)    not null unique,          -- SHA-256 hex cua token, khong luu token goc
  expires_at  timestamptz not null,
  used_at     timestamptz,
  request_ip  inet,
  created_at  timestamptz not null default now()
);
create index if not exists ix_admin_password_resets_admin_created
  on public.admin_password_resets (admin_id, created_at desc);

-- Chi luu bcrypt hash: xoa ban ma hoa giai nguoc duoc (cot giu lai, khong ghi nua)
update public.admins set password_enc = null where password_enc is not null;
comment on column public.admins.password_enc is 'Không dùng nữa (đã bỏ lưu mật khẩu giải ngược được)';

alter table public.admin_password_resets enable row level security;
revoke all on public.admin_password_resets from anon, authenticated;

commit;
