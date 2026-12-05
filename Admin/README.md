# License Admin — ClaudeSpamZalo

Dashboard tạo & quản lý key bản quyền.

- **Backend**: Python FastAPI + SQLAlchemy + PostgreSQL / Supabase (`backend/`)
- **Frontend**: ReactJS + Vite (`frontend/`)

## Gói bản quyền

Gói Zalo: thời hạn và số tài khoản đi theo gói.

| Gói        | Thời hạn   | Số tài khoản Zalo |
|------------|------------|-------------------|
| `trial`    | 1 ngày (dùng thử) | 1          |
| `month1`   | 1 tháng (30 ngày) | 3          |
| `month3`   | 3 tháng (90 ngày) | 5          |
| `month6`   | 6 tháng (180 ngày) | 15        |
| `year1`    | 1 năm (365 ngày) | 20          |
| `lifetime` | vĩnh viễn  | admin tự nhập     |

Gói cũ `basic` 5 / `bronze` 10 / `silver` 15 / `gold` 20 vẫn chạy với key đã bán, chỉ không tạo mới trên trang admin.
Key SMS / Email chọn thời hạn 1 ngày (dùng thử) / 30 / 90 / 180 / 365 ngày hoặc vĩnh viễn.

Sửa trong `backend/app/config.py` → `ZALO_PLANS`, `LEGACY_PLANS`. Cần chạy migration `supabase/migrations/20261206090000_zalo_duration_plans_trial.sql`.

## Sản phẩm (cột `licenses.product`)

| Sản phẩm | Gói | Số máy | Chuyển máy |
|----------|-----|--------|-----------|
| `zalo`   | trial / month1 / month3 / month6 / year1 / lifetime (cũ: basic / bronze / silver / gold) | tối đa 3 | Đăng xuất trong tool để nhả slot; admin gỡ máy được |
| `sms`    | `standard` | **1 máy tính** | **Không** — máy kích hoạt đầu tiên được gắn cố định (`bound_machine_id`), máy khác phải mua key mới |
| `sms_mobile` | `standard` | **1 điện thoại** | như `sms`, nhưng chỉ dùng trong app Android (mã máy tiền tố `m:`) |
| `email`  | `standard` | **1 máy tính** | như `sms` |
| `email_mobile` | `standard` | **1 điện thoại** | như `sms_mobile`, dùng trong app Email Android |

- Key của sản phẩm nào chỉ dùng cho tool đó (RPC trả `WRONG_PRODUCT`). Key máy tính (`sms`, `email`) và key điện thoại (`sms_mobile`, `email_mobile`) **không dùng lẫn**: server còn kiểm tra mã máy, mã `m:` chỉ hợp lệ với key điện thoại.
- Tool Zalo vẫn gọi `activate_license` / `verify_license` / `deactivate_device` như cũ (chỉ nhận key Zalo).
- Tool SMS / Email gọi `activate_product_license(p_product, ...)` / `verify_product_license(p_product, ...)`;
  `deactivate_device` không nhả slot key SMS/Email.
- Gỡ gắn máy key SMS/Email (vd khách cài lại Windows): Admin và Super Admin đều làm được (nút ✕ cạnh máy / *Gỡ gắn máy*).
- Migration: `supabase/migrations/20261101100000_license_products.sql`; chạy thử không lưu: `supabase/test_products_dryrun.py`.
- Key SMS điện thoại: `supabase/migrations/20261107090000_sms_mobile_product.sql`; chạy thử không lưu: `supabase/test_sms_mobile_dryrun.py`.
- Key Email điện thoại: `supabase/migrations/20261107120000_email_mobile_product.sql`; chạy thử không lưu: `supabase/test_email_mobile_dryrun.py`.

Key dạng `XXXX-XXXX-XXXX-XXXX` (16 ký tự lấy từ UUID4), lưu ở bảng `licenses`.

## Phân quyền

- **Super Admin**: tạo/quản lý key + tạo/khóa/xóa admin. Tài khoản `admin` tự tạo lần chạy đầu với mật khẩu `DEFAULT_ADMIN_PASSWORD`.
- **Admin**: chỉ tạo/quản lý key (kể cả gỡ máy key SMS/Email).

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

**Mô hình đang dùng: 1 dịch vụ duy nhất.** Tên miền `https://admintools.hostless.app` gắn vào dịch vụ Docker này
(dịch vụ frontend tĩnh riêng trước đây bị bỏ — nó build không có `VITE_API_URL` nên gọi `/api` vào chính trang tĩnh → lỗi 405).
Trong container:
- `/` và mọi đường dẫn khác (vd link `/#reset-password=...`) → `index.html` (không cache, deploy bản mới là có ngay); `/assets/*` → file JS/CSS có hash.
- `/api/*` → API; đường dẫn `/api/...` không tồn tại luôn trả **404 JSON**, không bao giờ trả trang React.
- `GET` và `HEAD` đều được trên `/` và `/api/health` (health check của host).
- Frontend gọi API cùng domain (`VITE_API_URL` để trống trong Dockerfile).

- **Repo**: `gianghoang2308/Admin`, nhánh `main` — **Build**: Dockerfile ở gốc repo (`Dockerfile`), build context = gốc repo
  (trong repo tổng `allCodeNew` thì là thư mục `Admin/`)
- **Cổng**: `8000` (hoặc host tự cấp qua biến `PORT`) — **Health check**: `/api/health`
- **Cài đặt hostless**: file [`hostless.yaml`](hostless.yaml) (đã commit cùng thư mục). Chỉ **1 dịch vụ**, KHÔNG tạo dịch vụ riêng cho `backend/` hay `frontend/`
  - `build.system: docker` (không để `auto`: hostless sẽ dùng Railpack và báo "could not determine how to build the app")
  - `dockerfile_path: ./Dockerfile`
  - `build_context_directory: /` (gốc repo, để các lệnh `COPY frontend/...`, `COPY backend/...` trong Dockerfile chạy được)
  - `working_directory: /` (KHÔNG để `/backend`: code trong container nằm ở `/app`, để `/backend` thì app không chạy được)
  - `health_check.http_path: /api/health`
- **Biến môi trường** (nhập trên hostless, KHÔNG commit `.env`):

| Biến | Giá trị |
|------|---------|
| `DATABASE_URL` | URI Supabase **Session pooler** (cổng 5432), dạng `postgresql://postgres.<ref>:<mật khẩu>@<pooler-host>:5432/postgres` — copy nguyên từ Supabase, host tùy region/cluster (vd `aws-0-ap-southeast-1.pooler.supabase.com` hoặc `aws-1-...`); KHÔNG phải link `https://supabase.com/dashboard/...`; không dùng Direct connection (`db.xxx.supabase.co`, chỉ IPv6); mật khẩu có `@ # / :` phải URL-encode (`@` → `%40`) |
| `JWT_SECRET` | chuỗi ngẫu nhiên dài, đặt 1 lần rồi không đổi |
| `DEFAULT_ADMIN_PASSWORD` | mật khẩu Super Admin (chỉ dùng khi chưa có tài khoản `admin`) |
| `FRONTEND_URL` | `https://admintools.hostless.app` — dùng tạo link trong email quên MK. Để mặc định (`localhost`) thì link hỏng; backend ghi cảnh báo lúc khởi động |
| `CORS_ORIGINS` | `https://admintools.hostless.app` (cùng domain thì thực ra không cần CORS; nếu còn giữ domain `admintools-api...` thì thêm vào, cách nhau bằng dấu phẩy) |
| `SMTP_HOST` `SMTP_PORT` `SMTP_USER` `SMTP_PASSWORD` `SMTP_FROM_EMAIL` | vd Gmail: `smtp.gmail.com`, `465`, App Password |

Biến `PORT`, `FORWARDED_ALLOW_IPS="*"`, `TRUSTED_PROXY_HOPS=1` đã đặt sẵn trong Dockerfile (IP cho rate limit lấy từ phần tử X-Forwarded-For do proxy hostless ghi) — không cần nhập lại.
Tóm tắt biến cần nhập trên dashboard: `DATABASE_URL`, `JWT_SECRET`, `DEFAULT_ADMIN_PASSWORD`, `FRONTEND_URL`, `CORS_ORIGINS` (+ `SMTP_*` nếu dùng Quên mật khẩu).

Thử trên máy (không cần Docker): `cd frontend && npm run build`, rồi `cd ../backend && set FRONTEND_DIST=../frontend/dist && python run.py` → mở http://localhost:8000.

### Test backend
SQLite chỉ dùng cho dev/test và phải bật rõ `ALLOW_SQLITE=1` (production bắt buộc PostgreSQL; SQLite không có trigger/RPC của Supabase).
```bash
cd backend
.venv\Scripts\python -m pip install pytest httpx
.venv\Scripts\python -m pytest tests     # dùng SQLite tạm, không đụng Supabase, không gửi email
```

Lấy `DATABASE_URL`: Supabase → nút **Connect** (hoặc Project Settings → Database) → **Connection string → URI** → chọn **Session pooler**. Thiếu SMTP thì chức năng *Quên mật khẩu* không gửi được email (backend chỉ ghi cảnh báo). Supabase Free tạm dừng project sau 7 ngày không có truy cập.

## App ClaudeSpamZalo

App Tkinter gọi thẳng RPC của Supabase (`/rest/v1/rpc/*`) bằng publishable key, không đi qua backend này. Xem `docs/ket-noi-tkinter-supabase.md`.

Admin có thể gỡ máy trên dashboard để khách kích hoạt lại trên máy khác.
