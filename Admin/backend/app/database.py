from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config


def _connect_args() -> dict:
    url = make_url(config.DATABASE_URL)
    if url.get_backend_name() != "postgresql":
        return {}
    args = {}
    # Supabase bat buoc SSL (Postgres chay local thi khong can)
    if "sslmode" not in url.query and url.host not in ("127.0.0.1", "localhost"):
        args["sslmode"] = "require"
    # Transaction pooler (cong 6543) khong ho tro prepared statement
    if url.port == 6543:
        args["prepare_threshold"] = None
    return args


engine = create_engine(
    config.DATABASE_URL,
    connect_args=_connect_args(),
    pool_pre_ping=True,
    pool_recycle=1800,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
