"""Cấu hình chung. Khi Zalo đổi giao diện, chỉ cần sửa các SEL_* ở đây."""
import logging
import os
import sys
from pathlib import Path

# Ban dong goi PyInstaller (.exe): mau, log, File Excel nam canh file .exe; tai khoan + profile o APPDATA (xem DATA_DIR)
FROZEN = getattr(sys, "frozen", False)
BASE_DIR = Path(sys.executable).parent if FROZEN else Path(__file__).resolve().parent
# Trinh duyet: chay tu ma nguon -> Chromium cua Playwright (playwright install chromium).
# Ban .exe -> Chromium dong goi kem (thu muc ms-playwright canh .exe) neu co, khong thi dung Microsoft Edge
# co san tren moi may Windows 10/11 (khach khong phai cai them gi).
BUNDLED_BROWSERS = BASE_DIR / "ms-playwright"
if FROZEN and BUNDLED_BROWSERS.is_dir():
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(BUNDLED_BROWSERS)
BROWSER_CHANNEL = "msedge" if FROZEN and not BUNDLED_BROWSERS.is_dir() else None
APPDATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "ZaloSender"
# Tài khoản + profile (phiên đăng nhập Zalo) nằm trong APPDATA_DIR: bản chạy mã nguồn và bản .exe dùng chung,
# build lại (PyInstaller --noconfirm xóa dist\ZaloTool) không mất phiên. Dữ liệu cũ cạnh tool tự chuyển sang khi mở.
DATA_DIR = APPDATA_DIR
PROFILE_DIR = str(DATA_DIR / "zalo_profile")   # profile mặc định (tài khoản 1)
PROFILES_SUBDIR = "zalo_profiles"               # profile của các tài khoản thêm sau
ACCOUNTS_FILE = DATA_DIR / "accounts.json"     # danh sách tài khoản (tên tab -> thư mục profile)
LEGACY_DATA_DIR = BASE_DIR                     # vị trí cũ của accounts.json / zalo_profile / zalo_profiles
DEFAULT_ACCOUNT_COUNT = 5    # số tài khoản có sẵn khi mở tool (thiếu thì tự thêm ô trống)
TEMPLATES_FILE = BASE_DIR / "templates.json"   # mẫu nội dung tin nhắn ở cột phải
UI_SETTINGS_FILE = BASE_DIR / "ui_settings.json"   # tùy chọn giao diện (sáng/tối)
LOG_FILE = BASE_DIR / "zalo_sender.log"
EXPORT_DIR = BASE_DIR / "File Excel"           # nơi lưu file khi bấm "Xuất Excel"
EXPORT_NAME_FORMAT = "%d-%m-%y_%H-%M-%S"       # Windows không cho "/" và ":" trong tên file
ZALO_URL = "https://chat.zalo.me"

# ---- Bản quyền (Supabase, cấu trúc DB trong D:\Spam\Admin\supabase) ----
# Publishable key được phép đặt trong app (chỉ gọi được 3 hàm RPC bản quyền). KHÔNG dùng secret/service_role key.
SUPABASE_URL = "https://xwnnwaoauynqszgcmnyz.supabase.co"
SUPABASE_KEY = "sb_publishable_veYhYiqRwkKCuNrcpoADbA_Xag5qWR0"
LICENSE_FILE = APPDATA_DIR / "license.json"          # key + kết quả verify gần nhất (cache) trên máy này
LEGACY_LICENSE_FILE = BASE_DIR / "license.json"      # vị trí cũ, tự chuyển sang APPDATA_DIR khi mở tool
LICENSE_TIMEOUT = 10                       # giây chờ server trả lời
LICENSE_CACHE_HOURS = 24                   # trong 24h kể từ lần verify thành công thì dùng cache, không gọi server
LICENSE_OFFLINE_HOURS = 72                 # quá hạn cache mà mất mạng vẫn dùng được tới 72h kể từ lần verify gần nhất
LICENSE_RETRY_OFFLINE_SECONDS = 300        # vừa mất mạng -> 5 phút sau mới gọi lại server bản quyền
LICENSE_RECHECK_MS = 60 * 60 * 1000        # đang mở tool thì mỗi giờ xem cache hết hạn chưa (chỉ gọi server khi hết)
DEFAULT_HEADLESS = True   # gửi tin bằng trình duyệt chạy ẩn; tự hiện cửa sổ khi cần quét QR

# ---- Thời gian ----
DEFAULT_DELAY = 15        # giây giữa 2 tin
MIN_DELAY = 5
DELAY_JITTER = 5          # cộng thêm ngẫu nhiên 0..5 giây
# Zalo không công bố giới hạn ký tự tin nhắn cá nhân -> chỉ cảnh báo mềm trong ô soạn tin.
# Tin thực sự không gửi được sẽ bị zalo_client phát hiện (chữ còn nằm trong ô soạn) và báo lỗi.
LONG_MESSAGE_CHARS = 2000
DEFAULT_MAX_PER_HOUR = 30   # tối đa số tin gửi thành công trong 60 phút (mỗi tài khoản, sửa được trên GUI)
RATE_WINDOW = 3600          # giây
SEND_HISTORY_FILE = "send_history.json"   # mốc thời gian các tin đã gửi, nằm trong thư mục profile của tài khoản
LOGIN_TIMEOUT_MS = 600_000  # Tăng lên 10 phút để bạn có thời gian quét QR thoải mái

# ---- Trạng thái ----
STATUS_PENDING = "Chưa gửi"
STATUS_SENDING = "Đang gửi..."
STATUS_OK = "Đã gửi"
STATUS_NOT_FOUND = "Không tìm thấy"
STATUS_INVALID = "SĐT không hợp lệ"
STATUS_ERROR = "Lỗi"

# ---- Cột "Thông báo" (chi tiết cho từng dòng) ----
NOTE_NOT_FOUND = "Không tìm thấy"
NOTE_INVALID = "SĐT không hợp lệ (cần ít nhất 10 số)"
NOTE_SENT_FRIEND = "Đã gửi (bạn bè) lúc {time}"
NOTE_SENT_STRANGER = "Đã gửi (người lạ) lúc {time}"
NOTE_ERROR = "Lỗi: {reason}"

# ---- Selector Zalo Web (CẦN KIỂM TRA bằng: playwright codegen https://chat.zalo.me) ----
SEL_SEARCH_INPUT = '#contact-search-input'   # đã kiểm tra 28/10/2026: ô này không có placeholder
SEL_MESSAGE_BOX = 'div[contenteditable="true"]'
SEL_NAV_PROFILE = '.nav__tabs__zalo'          # avatar góc trên trái
# 04/12/2026: Zalo chuyển title (= tên Zalo đang đăng nhập) từ .nav__tabs__zalo xuống thẻ con .zavatar-container
SEL_NAV_NAME = '.nav__tabs__zalo .zavatar-container[title]:not([title=""])'
SEL_NAV_AVATAR = '.nav__tabs__zalo img'
TEXT_MESSAGE_BUTTON = "Nhắn tin"   # nút trong popup hồ sơ khi tìm người chưa kết bạn


def setup_logging(console: bool = True) -> None:
    handlers = [logging.FileHandler(LOG_FILE, encoding="utf-8")]
    if console:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=handlers,
    )
