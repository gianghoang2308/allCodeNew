"""Danh sách tài khoản Zalo. Mỗi tài khoản có thư mục profile Chromium riêng (giữ phiên đăng nhập)."""
import json
import shutil
import time
from pathlib import Path

import config as cfg

# Tài khoản cũ (trước khi có đa tài khoản) dùng thư mục zalo_profile -> giữ nguyên để khỏi quét QR lại
DEFAULT_ACCOUNTS = [{"name": "Tài khoản 1", "profile": "zalo_profile"}]


def load(count: int = cfg.DEFAULT_ACCOUNT_COUNT) -> list[dict]:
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
    cfg.ACCOUNTS_FILE.write_text(json.dumps(accounts, ensure_ascii=False, indent=2), encoding="utf-8")


def new_account(name: str) -> dict:
    return {"name": name, "profile": f"{cfg.PROFILES_SUBDIR}/acc_{int(time.time() * 1000)}"}


def profile_dir(account: dict) -> str:
    return str(cfg.BASE_DIR / account["profile"])


def find(accounts: list[dict], name: str) -> dict | None:
    return next((a for a in accounts if a["name"].lower() == name.lower()), None)


def has_profile(account: dict) -> bool:
    return Path(profile_dir(account)).is_dir()


def avatar_path(account: dict) -> Path:
    # Nằm trong thư mục profile -> đăng xuất (xóa profile) là mất luôn
    return Path(profile_dir(account)) / "tool_avatar.jpg"


def apply_profile(account: dict, info: dict) -> None:
    """Ghi thông tin Zalo (tên, uid, ảnh) lấy được sau khi đăng nhập vào tài khoản."""
    account["zalo_name"] = info.get("zalo_name", "")
    account["uid"] = info.get("uid", "")
    if info.get("avatar"):
        avatar_path(account).write_bytes(info["avatar"])


def clear_profile(account: dict) -> None:
    account.pop("zalo_name", None)
    account.pop("uid", None)


def delete_profile(account: dict) -> None:
    shutil.rmtree(profile_dir(account), ignore_errors=True)
    clear_profile(account)
