import time

from fastapi import Request
from sqlalchemy import create_engine, event, exc
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config

# Server hostless o xa Supabase (do 16/11/2026: ~258 ms moi vong goi DB) -> moi vong goi thua deu thay ro.
# Chi ping lai ket noi khi no da nam khong trong pool lau hon so giay nay (pooler co the da cat ket noi);
# dang thao tac lien tuc thi bo qua ping, tiet kiem 1 vong moi request.
PING_IF_IDLE_SECONDS = 30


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
    pool_recycle=1800,
    # Supabase Session pooler cho TOI DA 15 client cho ca project (loi EMAXCONNSESSION khi vuot). Mac dinh 5+10 overflow
    # co the chiem het 15; ket noi overflow lai mo moi (~1 s vi server o xa) roi dong ngay.
    # -> giu co dinh 6 ket noi, khong overflow: request du thi xep hang cho ket noi ranh (nhanh hon mo moi).
    # Luc deploy container cu + moi chay chong nhau toi da 12 < 15, con cho cho dashboard/script.
    pool_size=6,
    max_overflow=0,
)
IS_POSTGRES = engine.dialect.name == "postgresql"
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@event.listens_for(engine, "checkin")
def _mark_idle(dbapi_conn, record):
    record.info["idle_since"] = time.monotonic()


@event.listens_for(engine, "checkout")
def _ping_if_idle(dbapi_conn, record, proxy):
    """Thay pool_pre_ping (ping MOI lan lay ket noi): chi ping ket noi da nghi lau. Ket noi chet -> pool tu thay
    ket noi moi (DisconnectionError). Ket noi vua tao (chua tung tra ve pool) thi khong can ping."""
    idle_since = record.info.get("idle_since")
    if not IS_POSTGRES or idle_since is None or time.monotonic() - idle_since < PING_IF_IDLE_SECONDS:
        return
    try:
        dbapi_conn.autocommit = True   # ping khong mo transaction -> khong ton them vong BEGIN/ROLLBACK
        try:
            dbapi_conn.execute("SELECT 1")
        finally:
            dbapi_conn.autocommit = False
    except Exception as e:
        raise exc.DisconnectionError() from e


class Base(DeclarativeBase):
    pass


def get_db(request: Request):
    db = SessionLocal()
    if IS_POSTGRES and request.method in ("GET", "HEAD"):
        # Request chi doc: autocommit -> khong gui BEGIN/ROLLBACK (bot 2 vong goi DB moi request)
        db.connection(execution_options={"isolation_level": "AUTOCOMMIT"})
    try:
        yield db
    finally:
        db.close()
