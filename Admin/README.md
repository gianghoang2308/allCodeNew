# License Admin — ClaudeSpamZalo

Dashboard tạo & quản lý key bản quyền.

- **Backend**: Python FastAPI + SQLAlchemy + PostgreSQL / Supabase (`backend/`)
- **Frontend**: ReactJS + Vite (`frontend/`)

## Gói bản quyền

| Gói            | Số tài khoản Zalo |
|----------------|-------------------|
| basic          | 5                 |
| bronze (Đồng)  | 10                |
| silver (Bạc)   | 15                |
| gold (Vàng)    | 20                |

Sửa trong `backend/app/config.py` → `PLANS`.

## Sản phẩm (cột `licenses.product`)

| Sản phẩm | Gói | Số máy | Chuyển máy |
|----------|-----|--------|-----------|
| `zalo`   | basic / bronze / silver / gold | tối đa 3 | Đăng xuất trong tool để nhả slot; admin gỡ máy được |
| `sms`    | `standard` | **1 máy tính** | **Không** — máy kích hoạt đầu tiên được gắn cố định (`bound_machine_id`), máy khác phải mua key mới |
| `sms_mobile` | `standard` | **1 điện thoại** | như `sms`, nhưng chỉ dùng trong app Android (mã máy tiền tố `m:`) |
| `email`  | `standard` | **1 máy tính** | như `sms` |
| `email_mobile` | `standard` | **1 điện thoại** | như `sms_mobile`, dùng trong app Email Android |

- Key của sản phẩm nào chỉ dùng cho tool đó (RPC trả `WRONG_PRODUCT`). Key máy tính (`sms`, `email`) và key điện thoại (`sms_mobile`, `email_mobile`) **không dùng lẫn**: server còn kiểm tra mã máy, mã `m:` chỉ hợp lệ với key điện thoại.
- Tool Zalo vẫn gọi `activate_license` / `verify_license` / `deactivate_device` như cũ (chỉ nhận key Zalo).
- Tool SMS / Email gọi `activate_product_license(p_product, ...)` / `verify_product_license(p_product, ...)`;
  `deactivate_device` không nhả slot key SMS/Email.
- Gỡ gắn máy key SMS/Email (vd khách cài lại Windows): **chỉ Super Admin** (nút ✕ cạnh máy / *Gỡ gắn máy*).
- Migration: `supabase/migrations/20261101100000_license_products.sql`; chạy thử không lưu: `supabase/test_products_dryrun.py`.
- Key SMS điện thoại: `supabase/migrations/20261107090000_sms_mobile_product.sql`; chạy thử không lưu: `supabase/test_sms_mobile_dryrun.py`.
- Key Email điện thoại: `supabase/migrations/20261107120000_email_mobile_product.sql`; chạy thử không lưu: `supabase/test_email_mobile_dryrun.py`.

Key dạng `XXXX-XXXX-XXXX-XXXX` (16 ký tự lấy từ UUID4), lưu ở bảng `licenses`.

## Phân quyền

- **Super Admin**: tạo/quản lý key + tạo/khóa/xóa admin. Tài khoản `admin` tự tạo lần chạy đầu với mật khẩu `DEFAULT_ADMIN_PASSWORD`.
- **Admin**: chỉ tạo/quản lý key.

## Mật khẩu admin

- Chỉ lưu `password_hash` (bcrypt). Không lưu mật khẩu gốc hay bản mã hóa giải ngược được — không ai xem lại được mật khẩu.
- Quy tắc: 8–72 ký tự, có chữ và số, không chứa tên đăng nhập, không có khoảng trắng đầu/cuối.
- **Đổi mật khẩu** (menu *Đổi mật khẩu*): cần mật khẩu hiện tại; các phiên đăng nhập khác bị đăng xuất. Cũng tại đây cài **Email khôi phục**.
- **Quên mật khẩu** (màn hình đăng nhập): nhập tên đăng nhập + email khôi phục (phải khớp cả hai) → nhận link `FRONTEND_URL/#reset-password=<token>`, hiệu lực 15 phút, dùng 1 lần. DB chỉ lưu SHA-256 của token (`admin_password_resets`).
- Mỗi lần đổi/đặt lại mật khẩu, `admins.token_version` tăng → mọi JWT cũ của admin đó mất hiệu lực.
- Chống spam: đăng nhập sai 10 lần/15 phút; quên MK 5 lần/15 phút/IP, 3 email/giờ/tài khoản, cách nhau ≥ 60 giây.

## Chạy

### 1. PostgreSQL
Dùng Supabase (xem mục *Deploy* bên dưới để lấy `DATABASE_URL`) hoặc Postgres chạy local. Schema tạo bằng các file trong `supabase/migrations/` (chạy theo thứ tự tên file); backend không tự tạo bảng.

### 2. Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # sửa DATABASE_URL, JWT_SECRET
set DEV=1 && python run.py  # http://localhost:8000  (API docs: /docs), DEV=1 bật auto-reload
```

### 3. Frontend
```bash
cd frontend
npm install
npm run dev                 # http://localhost:5173
```
Vite proxy `/api` → `http://127.0.0.1:8000`. Khi deploy riêng, build với `VITE_API_URL=https://your-api npm run build`.

## Deploy lên hostless.cloud (1 container) + Supabase

Database giữ trên Supabase. Frontend + backend đóng chung 1 Docker image (`Admin/Dockerfile`): backend FastAPI phục vụ luôn trang React đã build → cùng 1 domain, không cần `VITE_API_URL`/CORS.

- **Repo**: `gianghoang2308/Admin`, nhánh `main` — **Build**: Dockerfile ở gốc repo (`Dockerfile`), build context = gốc repo
  (trong repo tổng `allCodeNew` thì là thư mục `Admin/`)
- **Cổng**: `8000` (hoặc host tự cấp qua biến `PORT`) — **Health check**: `/api/health`
- **Biến môi trường** (nhập trên hostless, KHÔNG commit `.env`):

| Biến | Giá trị |
|------|---------|
| `DATABASE_URL` | URI Supabase **Session pooler** (cổng 5432) |
| `JWT_SECRET` | chuỗi ngẫu nhiên dài, đặt 1 lần rồi không đổi |
| `DEFAULT_ADMIN_PASSWORD` | mật khẩu Super Admin (chỉ dùng khi chưa có tài khoản `admin`) |
| `FRONTEND_URL` | URL thật của app trên hostless, vd `https://admin.xxx.hostless.cloud` (link trong email quên MK) |
| `CORS_ORIGINS` | cùng URL trên |
| `SMTP_HOST` `SMTP_PORT` `SMTP_USER` `SMTP_PASSWORD` `SMTP_FROM_EMAIL` | vd Gmail: `smtp.gmail.com`, `465`, App Password |

Thử trên máy (không cần Docker): `cd frontend && npm run build`, rồi `cd ../backend && set FRONTEND_DIST=../frontend/dist && python run.py` → mở http://localhost:8000.

## Deploy lên Render + Supabase

1. **Supabase** → tạo project → nút **Connect** (hoặc Project Settings → Database) → **Connection string → URI**, chọn **Session pooler** (cổng 5432).
   - Không dùng *Direct connection* (`db.xxx.supabase.co`): chỉ có IPv6, Render không kết nối được.
   - Mật khẩu có ký tự đặc biệt (`@ # / :` …) phải URL-encode, vd `@` → `%40`.
2. **Render** → New → **Blueprint** → chọn repo này (đọc `render.yaml` ở thư mục gốc). Khi được hỏi, nhập:
   - `DATABASE_URL`: chuỗi URI ở bước 1
   - `DEFAULT_ADMIN_PASSWORD`: mật khẩu Super Admin
   - `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`: tài khoản gửi email quên mật khẩu (vd Gmail + App Password). Thiếu SMTP thì chức năng *Quên mật khẩu* không gửi được email (backend chỉ ghi cảnh báo).
3. Nếu Render đổi tên service do trùng, sửa `CORS_ORIGINS`, `FRONTEND_URL` (API) và `VITE_API_URL` (web) cho khớp URL thật rồi deploy lại.

Lưu ý: `JWT_SECRET` do Render tự sinh — đừng đổi. Gói Free của Render ngủ sau 15 phút không có request (lần gọi đầu mất ~30–50s); Supabase Free tạm dừng project sau 7 ngày không có truy cập.

## App ClaudeSpamZalo

App Tkinter gọi thẳng RPC của Supabase (`/rest/v1/rpc/*`) bằng publishable key, không đi qua backend này. Xem `docs/ket-noi-tkinter-supabase.md`.

Admin có thể gỡ máy trên dashboard để khách kích hoạt lại trên máy khác.
