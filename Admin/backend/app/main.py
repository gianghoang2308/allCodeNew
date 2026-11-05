from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from . import config
from .database import Base, SessionLocal, engine
from .models import Admin
from .routers import admins, auth, licenses, users
from .security import set_password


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


@asynccontextmanager
async def lifespan(_: FastAPI):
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


@app.get("/api/health")
def health():
    return {"ok": True}
