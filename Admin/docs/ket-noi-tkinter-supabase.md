# Kết nối Python Tkinter với Supabase (License Key)

Tài liệu cho phần mềm ClaudeSpamZalo (`D:\Spam\ClaudeSpamZalo`) kiểm tra bản quyền trực tiếp với Supabase.

- Project: `zalo-license` — ref `xwnnwaoauynqszgcmnyz` — region Singapore (`ap-southeast-1`), PostgreSQL 17
- Cấu trúc DB: `supabase/migrations/20261031154758_license_schema.sql`

## 1. Kiến trúc

```
App Tkinter ──(publishable key, HTTPS)──► Supabase REST /rest/v1/rpc/*
                                              │  activate_license / verify_license / deactivate_device
                                              ▼  (SECURITY DEFINER, chỉ trả thông tin của đúng key được hỏi)
                                         PostgreSQL: users, licenses, license_devices, license_logs, admins
                                              ▲
Admin dashboard (FastAPI, hostless) ──(DATABASE_URL, role postgres)──┘
```

- App **không** đọc/ghi bảng trực tiếp: RLS bật trên mọi bảng, không có policy, quyền bảng của `anon`/`authenticated` đã bị thu hồi.
- App chỉ gọi được **3 hàm RPC**. Mọi hàm khác (`_license_check`, `gen_license_key`, trigger…) bị chặn.

## 2. Khóa nào được đặt trong app?

| Khóa | Đặt trong app Python? | Ghi chú |
|---|---|---|
| Publishable key `sb_publishable_...` (hoặc anon key cũ `eyJ...`) | ✅ Có | Công khai được; chỉ gọi được 3 RPC |
| Secret key `sb_secret_...` / service_role | ❌ **Tuyệt đối không** | Bỏ qua RLS, đọc/sửa được toàn bộ DB |
| Mật khẩu DB / `DATABASE_URL` | ❌ Không | Chỉ dùng cho server admin |
| Personal access token `sbp_...` | ❌ Không | Toàn quyền tài khoản Supabase |

Lấy publishable key: Supabase Dashboard → **Project Settings → API Keys**.

## 3. Cấu hình trong app

`config.py`:
```python
SUPABASE_URL = "https://xwnnwaoauynqszgcmnyz.supabase.co"
SUPABASE_KEY = "sb_publishable_..."      # publishable key
LICENSE_TIMEOUT = 10                     # giây
LICENSE_CACHE_HOURS = 24                 # dùng cache, không gọi server trong 24h
LICENSE_OFFLINE_HOURS = 72               # mất mạng vẫn dùng được 72h kể từ lần verify gần nhất
```

Không cần cài thêm thư viện — `licensing.py` dùng `urllib` có sẵn của Python.

## 4. API (RPC)

Gọi: `POST {SUPABASE_URL}/rest/v1/rpc/<tên hàm>` với header `apikey: <publishable key>`, `Content-Type: application/json`.

| Hàm | Tham số | Khi nào gọi |
|---|---|---|
| `activate_license` | `p_license_key`, `p_machine_id`, `p_device_name` (tùy chọn) | Khách nhập key lần đầu trên máy (chiếm 1 slot) |
| `verify_license` | `p_license_key`, `p_machine_id`, `p_event` = `"login"` \| `"verify"` | `login` khi mở tool, `verify` khi kiểm tra định kỳ |
| `deactivate_device` | `p_license_key`, `p_machine_id` | Khách bấm đăng xuất key → nhả slot |

Key được chuẩn hóa phía server (`aaaa0000 0000 0030` → `AAAA-0000-0000-0030`). `p_machine_id` dài 8–128 ký tự.

**Thành công** (HTTP 200):
```json
{"valid": true, "license_key": "AAAA-0000-0000-0030", "plan": "basic", "max_accounts": 5,
 "expires_at": "2026-11-30T15:48:24.48+00:00", "duration_days": 30,
 "customer_name": "Nguyễn Văn A", "machines_used": 1, "max_machines": 3}
```
`expires_at` là giờ UTC (`null` = vĩnh viễn).

**Bị từ chối** (vẫn HTTP 200 để lần thử thất bại được ghi log):
```json
{"valid": false, "code": "DEVICE_LIMIT", "message": "Key đã đăng nhập đủ 3/3 máy. ..."}
```

| `code` | Ý nghĩa |
|---|---|
| `INVALID_INPUT` | Key/mã máy sai định dạng |
| `NOT_FOUND` | Key không tồn tại |
| `REVOKED` | Key đã bị thu hồi (vĩnh viễn) |
| `LOCKED` | Key đang bị khóa tạm (`message` có lý do) |
| `USER_BLOCKED` | Khách hàng sở hữu key bị khóa |
| `EXPIRED` | Key hết hạn |
| `DEVICE_LIMIT` | Đã đủ 3 máy |
| `NOT_ACTIVATED` | (`verify_license`) máy này chưa kích hoạt / đã bị đăng xuất |

## 5. Code Python mẫu

Bản tối giản (đã có đầy đủ trong `ClaudeSpamZalo/licensing.py`):

```python
import json, urllib.request, urllib.error

SUPABASE_URL = "https://xwnnwaoauynqszgcmnyz.supabase.co"
SUPABASE_KEY = "sb_publishable_..."

class LicenseError(Exception): ...

def rpc(fn: str, **params) -> dict:
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/rpc/{fn}", method="POST",
        data=json.dumps(params).encode("utf-8"),
        headers={"Content-Type": "application/json", "apikey": SUPABASE_KEY})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            data = json.loads(res.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError):
        raise LicenseError("Không kết nối được máy chủ bản quyền")
    if data.get("valid") is False:
        raise LicenseError(data["message"])
    return data

info = rpc("activate_license", p_license_key="AAAA-0000-0000-0030",
           p_machine_id="MAY-CUA-KHACH-0001", p_device_name="PC-KHACH")
print(info["plan"], info["max_accounts"], info["expires_at"])
```

Nếu thích dùng thư viện chính thức: `pip install supabase`, rồi
```python
from supabase import create_client
sb = create_client(SUPABASE_URL, SUPABASE_KEY)
info = sb.rpc("verify_license", {"p_license_key": key, "p_machine_id": mid, "p_event": "login"}).execute().data
```

## 6. Gắn vào giao diện Tkinter

Gọi mạng trong **luồng phụ** để cửa sổ không bị treo, rồi đưa kết quả về luồng giao diện bằng `after()`:

```python
import threading
from tkinter import messagebox
import licensing

def on_activate_click(self):
    key = self.key_var.get()
    self.btn.configure(state="disabled", text="Đang kiểm tra...")

    def work():
        try:
            info, err = licensing.activate(key), None
        except licensing.LicenseError as e:
            info, err = None, e
        self.after(0, lambda: done(info, err))

    def done(info, err):
        self.btn.configure(state="normal", text="Kích hoạt")
        if err:
            messagebox.showerror("Kích hoạt thất bại", str(err))
        else:
            messagebox.showinfo("Thành công", licensing.describe(info))

    threading.Thread(target=work, daemon=True).start()
```

Luồng trong ClaudeSpamZalo:
1. Mở tool → `licensing.check_saved()` → dùng cache nếu < 24h, quá thì gọi `verify_license(p_event="login")`; mất mạng vẫn cho dùng tới 72h.
2. Chưa có key / key hỏng → màn hình nhập key → `licensing.activate(key)`.
3. Đang chạy → mỗi giờ `licensing.refresh(key)` (chỉ gọi server khi cache hết hạn).
4. Đăng xuất → `licensing.deactivate(key)` nhả slot cho máy khác.

Mã máy: `licensing.machine_id()` = SHA-256 của Windows MachineGuid + MAC + tên máy (32 ký tự).

## 7. Quản lý key (admin)

Dùng dashboard admin, hoặc chạy SQL trong Supabase → **SQL Editor** (chạy với quyền postgres):

```sql
-- Tạo khách + key 90 ngày (hạn tính từ lúc tạo; key tự sinh)
with u as (insert into users (full_name, email, phone) values ('Nguyễn Văn A', 'a@gmail.com', '0901234567') returning id)
insert into licenses (user_id, plan, max_accounts, duration_days)
select id, 'silver', 15, 90 from u returning license_key, expires_at;

-- Vĩnh viễn: duration_days = null
-- Khóa / mở khóa / thu hồi (trigger tự ghi license_logs; thu hồi tự gỡ hết máy, không mở lại được)
update licenses set status = 'locked', lock_reason = 'Chưa thanh toán' where license_key = 'XXXX-XXXX-XXXX-XXXX';
update licenses set status = 'active'  where license_key = 'XXXX-XXXX-XXXX-XXXX';
update licenses set status = 'revoked', revoke_reason = 'Hoàn tiền' where license_key = 'XXXX-XXXX-XXXX-XXXX';

-- Gia hạn thêm 30 ngày (tính từ hạn cũ, hoặc từ hôm nay nếu đã hết hạn; key vĩnh viễn không bị đụng tới)
update licenses set expires_at = greatest(expires_at, now()) + interval '30 days'
where license_key = '...' and expires_at is not null;

-- Gỡ 1 máy cho khách
delete from license_devices where machine_id = '...' and license_id = (select id from licenses where license_key = '...');

-- Lịch sử 50 sự kiện gần nhất của 1 key
select created_at, event, success, machine_id, ip, message from license_logs
where license_key = '...' order by created_at desc limit 50;
```

Ràng buộc trong DB: thời hạn chỉ nhận 30/90/180/365 ngày hoặc `null`; `max_devices` 1–3; gói `basic` 5 / `bronze` (Đồng) 10 / `silver` (Bạc) 15 / `gold` (Vàng) 20 tài khoản; mỗi key bắt buộc thuộc 1 khách (`user_id`).

## 8. Quản lý phiên bản DB (migration)

```bash
cd D:\Spam\Admin
npx supabase login                                  # 1 lần
npx supabase link --project-ref xwnnwaoauynqszgcmnyz
npx supabase migration list                         # đối chiếu local vs remote
npx supabase migration new ten_thay_doi              # tạo file supabase/migrations/<timestamp>_ten_thay_doi.sql
npx supabase db push                                # áp các migration chưa chạy lên Supabase
```

Quy tắc: không sửa file migration đã chạy — luôn tạo file mới; chỉ thêm (`add column if not exists`…), không `drop` khi chưa sao lưu.

## 9. Dữ liệu mẫu

`supabase/seed_test.sql` (đã chạy) tạo 3 khách + 9 key có `is_test = true`:

| Key | Trạng thái |
|---|---|
| `AAAA-0000-0000-0030` / `-0090` / `-0180` / `-0365` | Còn hạn 30/90/180/365 ngày (`-0365` đã đủ 3/3 máy) |
| `AAAA-0000-0000-FFFF` | Vĩnh viễn |
| `AAAA-0000-0000-0E0D` | Hết hạn |
| `AAAA-0000-0000-10CC` | Đang khóa |
| `AAAA-0000-0000-DEAD` | Đã thu hồi |
| `AAAA-0000-0000-0C00` | Khách bị khóa |

Xóa trước khi phát hành: chạy `supabase/cleanup_test.sql` (chỉ xóa dòng `is_test`).
Kiểm tra cấu trúc: `supabase/verify.sql` (chỉ đọc).

## 10. Xử lý sự cố

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| HTTP 401 `Invalid API key` | Sai `SUPABASE_KEY` hoặc key đã bị đổi trong Dashboard |
| HTTP 404 `Could not find the function` | Sai tên hàm/tham số (tên tham số phải đúng `p_license_key`, `p_machine_id`…) |
| `Không kết nối được máy chủ bản quyền` | Mất mạng/tường lửa; app vẫn dùng cache tối đa 72h |
| Project bị tạm dừng | Gói Free dừng sau 7 ngày không có truy cập → Dashboard → **Restore** |
| Đọc bảng trả 401/permission denied | Đúng thiết kế — app chỉ được gọi RPC |
