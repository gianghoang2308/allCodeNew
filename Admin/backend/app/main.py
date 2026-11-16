import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text

from . import config
from .database import Base, SessionLocal, engine
from .models import Admin
from .routers import admins, auth, licenses, users
from .security import set_password

log = logging.getLogger("uvicorn.error")


def seed_default_admin() -> None:
    """Cau truc DB do supabase/migrations quan ly; o day chi tao Super Admin mac dinh neu chua co."""
    if engine.dialect.name.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if db.scalar(select(Admin).where(Admin.username == config.DEFAULT_ADMIN_USERNAME)) is None:
            admin = Admin(username=config.DEFAULT_ADMIN_USERNAME, full_name="Super Admin", is_superadmin=True)
            set_password(admin, config.DEFAULT_ADMIN_PASSWORD)
            db.add(admin)
            db.commit()


def warn_insecure_config() -> None:
    """FRONTEND_URL mac dinh la localhost -> link dat lai mat khau trong email se hong khi deploy that."""
    if os.getenv("DEV", "") != "1" and any(h in config.FRONTEND_URL for h in ("://localhost", "://127.0.0.1")):
        log.warning("FRONTEND_URL=%s dang tro ve localhost - link dat lai mat khau trong email se khong mo duoc. "
                    "Hay dat bien moi truong FRONTEND_URL = dia chi trang admin that.", config.FRONTEND_URL)


@asynccontextmanager
async def lifespan(_: FastAPI):
    warn_insecure_config()
    seed_default_admin()
    yield


app = FastAPI(title="ClaudeSpamZalo License Admin", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(admins.router)
app.include_router(users.router)
app.include_router(licenses.router)
app.include_router(licenses.logs_router)


@app.middleware("http")
async def server_timing(request: Request, call_next):
    """Header Server-Timing: thoi gian server xu ly (xem trong DevTools > Network > Timing) de biet cham o server
    hay o duong mang."""
    start = time.perf_counter()
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Server-Timing"] = f"app;dur={(time.perf_counter() - start) * 1000:.1f}"
    return response


# HEAD: health check / proxy cua host hay goi HEAD -> khong duoc tra 405
@app.api_route("/api/health", methods=["GET", "HEAD"])
def health(db: int = 0):
    """?db=1: do thoi gian 1 vong goi tu server toi database (SELECT 1, 3 lan) - khong tra du lieu nao."""
    if not db:
        return {"ok": True}
    samples = []
    with engine.connect() as conn:
        for _ in range(3):
            t = time.perf_counter()
            conn.execute(text("SELECT 1"))
            samples.append(round((time.perf_counter() - t) * 1000, 1))
    return {"ok": True, "db_roundtrip_ms": samples}


# Deploy 1 container (Dockerfile): backend phuc vu luon trang React da build -> cung domain, khong can CORS.
# Chay local (npm run dev) thi thu muc nay khong ton tai -> bo qua.
_static = Path(os.getenv("FRONTEND_DIST", Path(__file__).resolve().parent.parent / "static"))
if _static.is_dir():
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")

    # /api/* khong ton tai -> luon 404 JSON (moi method), khong bao gio roi xuong trang React ben duoi
    @app.api_route("/api/{rest:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"],
                   include_in_schema=False)
    def api_not_found(rest: str):
        raise HTTPException(404, "Not Found")

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not Found")
        f = (_static / path).resolve()
        if path and f.is_file() and f.is_relative_to(_static.resolve()):
            return FileResponse(f)
        # index.html khong cache: deploy ban moi la trinh duyet lay ngay (file trong /assets co hash nen cache duoc)
        return FileResponse(_static / "index.html", headers={"Cache-Control": "no-cache"})
else:
    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def root():
        return {"ok": True, "app": config.APP_NAME}
