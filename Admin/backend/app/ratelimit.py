"""Gioi han tan suat trong bo nho (sliding window). Du cho 1 instance; nhieu instance thi dung Redis."""
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int):
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        hits = self._hits[key]
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        return hits

    def hit(self, key: str) -> bool:
        """Ghi 1 lan; False neu da vuot gioi han (lan nay khong duoc tinh)."""
        now = time.monotonic()
        with self._lock:
            hits = self._prune(key, now)
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True

    def blocked(self, key: str) -> bool:
        with self._lock:
            return len(self._prune(key, time.monotonic())) >= self.limit

    def retry_after(self, key: str) -> int:
        with self._lock:
            hits = self._prune(key, time.monotonic())
            return int(hits[0] + self.window - time.monotonic()) + 1 if hits else 0

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def check(self, key: str, message: str) -> None:
        if not self.hit(key):
            raise too_many(message, self.retry_after(key))


def too_many(message: str, retry_after: int) -> HTTPException:
    minutes = max(1, (retry_after + 59) // 60)
    return HTTPException(429, f"{message}. Vui lòng thử lại sau {minutes} phút.",
                         headers={"Retry-After": str(retry_after)})


# So proxy dang tin dung truoc app (hostless: 1). 0 = khong doc X-Forwarded-For (chay truc tiep / local).
TRUSTED_PROXY_HOPS = int(os.getenv("TRUSTED_PROXY_HOPS", "0"))


def client_ip(request: Request) -> str:
    # Lay IP tu PHAI sang trong X-Forwarded-For: moi proxy NOI THEM IP no thay vao cuoi, nen phan tu thu N tu
    # cuoi (N = so proxy tin dung) do proxy cua minh ghi, client khong gia duoc. Phan tu dau tien thi client tu
    # dien tuy y -> khong dung request.client (uvicorn voi FORWARDED_ALLOW_IPS="*" lay phan tu dau).
    if TRUSTED_PROXY_HOPS > 0:
        hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
        if hops:
            return hops[-min(TRUSTED_PROXY_HOPS, len(hops))]
    return request.client.host if request.client else "unknown"


login_fail_limiter = RateLimiter(10, 15 * 60)      # 10 lan sai / 15 phut / (IP + username)
forgot_ip_limiter = RateLimiter(5, 15 * 60)        # 5 yeu cau quen mat khau / 15 phut / IP
forgot_email_limiter = RateLimiter(3, 60 * 60)     # 3 yeu cau / gio / email
reset_ip_limiter = RateLimiter(20, 15 * 60)        # 20 lan thu token / 15 phut / IP
change_fail_limiter = RateLimiter(5, 15 * 60)      # 5 lan sai mat khau hien tai / 15 phut / admin
