"""Danh sách tài khoản Zalo. Mỗi tài khoản có thư mục profile Chromium riêng (giữ phiên đăng nhập)."""
import json
import logging
import shutil
import time
from pathlib import Path

import config as cfg

log = logging.getLogger(__name__)

# Tài khoản cũ (trước khi có đa tài khoản) dùng thư mục zalo_profile -> giữ nguyên để khỏi quét QR lại
DEFAULT_ACCOUNTS = [{"name": "Tài khoản 1", "profile": "zalo_profile"}]


def migrate_legacy(src: Path | str | None = None) -> bool:
    """Chuyển accounts.json + thư mục profile từ vị trí cũ (cạnh tool) sang cfg.DATA_DIR, một lần duy nhất.
    Chỉ chạy khi DATA_DIR chưa có accounts.json. Chép (không di chuyển) nên dữ liệu cũ vẫn còn nếu có sự cố.
    Trả về True nếu đã chuyển."""
    src = Path(src or cfg.LEGACY_DATA_DIR)
    dst = Path(cfg.DATA_DIR)
    if cfg.ACCOUNTS_FILE.exists() or src.resolve() == dst.resolve():
        return False
    legacy_file = src / "accounts.json"
    try:
        data = json.loads(legacy_file.read_text(encoding="utf-8"))
        if not isinstance(data, list) or not data:
            return False
    except FileNotFoundError:
        if not (src / DEFAULT_ACCOUNTS[0]["profile"]).is_dir():
            return False
        data = [dict(a) for a in DEFAULT_ACCOUNTS]   # bản rất cũ: chỉ có zalo_profile, chưa có accounts.json
    except ValueError:
        return False
    dst.mkdir(parents=True, exist_ok=True)
    for acc in data:
        rel = acc.get("profile") if isinstance(acc, dict) else None
        if not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
            continue
        s, d = src / rel, dst / rel
        if not s.is_dir() or d.exists():
            continue
        try:
            shutil.copytree(s, d, ignore=shutil.ignore_patterns("Singleton*", "lockfile"))
        except OSError as e:
            log.warning("Không chép được profile %s sang %s: %s", s, d, e)
            shutil.rmtree(d, ignore_errors=True)
    save(data)   # profile nào chép lỗi thì tài khoản đó phải quét QR lại; bản cũ vẫn còn ở src
    log.info("Đã chuyển dữ liệu tài khoản từ %s sang %s", src, dst)
    return True


def load(count: int = cfg.DEFAULT_ACCOUNT_COUNT) -> list[dict]:
    migrate_legacy()
    accounts = [dict(a) for a in DEFAULT_ACCOUNTS]
    try:
        data = json.loads(cfg.ACCOUNTS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list) and data:
            accounts = data
    except (FileNotFoundError, ValueError):
        pass
    if fill_defaults(accounts, count):
        save(accounts)
    return accounts


def fill_defaults(accounts: list[dict], count: int = cfg.DEFAULT_ACCOUNT_COUNT) -> bool:
    """Thêm ô tài khoản trống cho đủ count (số tài khoản của gói bản quyền). Trả về True nếu có thêm."""
    added = False
    n = len(accounts)
    while len(accounts) < count:
        n += 1
        name = f"Tài khoản {n}"
        if find(accounts, name):
            continue
        acc = new_account(name)
        acc["profile"] += f"_{n}"   # tạo nhiều ô trong cùng 1 ms -> thêm hậu tố để khỏi trùng thư mục
        accounts.append(acc)
        added = True
    return added


def save(accounts: list[dict]) -> None:
    cfg.ACCOUNTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    cfg.ACCOUNTS_FILE.write_text(json.dumps(accounts, ensure_ascii=False, indent=2), encoding="utf-8")


def new_account(name: str) -> dict:
    return {"name": name, "profile": f"{cfg.PROFILES_SUBDIR}/acc_{int(time.time() * 1000)}"}


def profile_dir(account: dict) -> str:
    return str(Path(cfg.DATA_DIR) / account["profile"])


def find(accounts: list[dict], name: str) -> dict | None:
    return next((a for a in accounts if a["name"].lower() == name.lower()), None)


def has_profile(account: dict) -> bool:
    return Path(profile_dir(account)).is_dir()


def avatar_path(account: dict) -> Path:
    # Nằm trong thư mục profile -> đăng xuất (xóa profile) là mất luôn
    return Path(profile_dir(account)) / "tool_avatar.jpg"


def apply_profile(account: dict, info: dict) -> None:
    """Ghi thông tin Zalo (tên, uid, ảnh) lấy được sau khi đăng nhập vào tài khoản."""
    name = info.get("zalo_name", "")
    uid = info.get("uid", "")
    # Tên tạm (không đọc được tên thật) không được ghi đè tên thật đã lưu của cùng tài khoản
    same_account = not uid or not account.get("uid") or account.get("uid") == uid
    if info.get("name_known", True) or not account.get("zalo_name") or not same_account:
        account["zalo_name"] = name
    if uid:   # không đọc được uid lần này -> giữ uid cũ để vẫn phát hiện trùng tài khoản
        account["uid"] = uid
    if info.get("avatar"):
        avatar_path(account).write_bytes(info["avatar"])


def clear_profile(account: dict) -> None:
    account.pop("zalo_name", None)
    account.pop("uid", None)


def delete_profile(account: dict) -> None:
    shutil.rmtree(profile_dir(account), ignore_errors=True)
    clear_profile(account)
