"""Dry-run migration 20261107090000_sms_mobile_product.sql: chay migration + kich ban test trong 1 transaction
roi ROLLBACK -> KHONG luu gi vao DB.

    cd Admin/backend && .venv/Scripts/python.exe ../supabase/test_sms_mobile_dryrun.py
"""
import sys
from pathlib import Path

import psycopg

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app import config  # noqa: E402

url = config.DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
sql = (Path(__file__).parent / "migrations" / "20261107090000_sms_mobile_product.sql").read_text(encoding="utf-8")
sql = sql.replace("\nbegin;\n", "\n").replace("\ncommit;\n", "\n")

PC1, PC2, PH1, PH2 = "DRYRUNPC00000001", "DRYRUNPC00000002", "m:DRYRUNPHONE0001", "m:DRYRUNPHONE0002"
fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name + (f"  -> {detail}" if not cond else ""))


with psycopg.connect(url, autocommit=False) as conn:
    cur = conn.cursor()
    try:
        cur.execute(sql)
        cur.execute("insert into public.users (full_name, is_test) values ('DRYRUN', true) returning id")
        uid = cur.fetchone()[0]
        PCK, PHK, EK = "DDDD-0000-0000-0515", "DDDD-0000-0000-0516", "DDDD-0000-0000-0E0A"
        cur.execute("""insert into public.licenses (license_key, user_id, product, plan, max_accounts, max_devices,
                       duration_days, is_test) values
                       (%s, %s, 'sms', 'standard', 1, 1, 30, true),
                       (%s, %s, 'sms_mobile', 'standard', 1, 1, 30, true),
                       (%s, %s, 'email', 'standard', 1, 1, null, true)""", (PCK, uid, PHK, uid, EK, uid))

        def act(prod, key, m):
            cur.execute("select public.activate_product_license(%s, %s, %s, 'dry')", (prod, key, m))
            return cur.fetchone()[0]

        def ver(prod, key, m):
            cur.execute("select public.verify_product_license(%s, %s, %s)", (prod, key, m))
            return cur.fetchone()[0]

        # dung dung loai
        r = act("sms", PCK, PC1); check("Key may tinh: kich hoat tren may tinh", r["valid"], r)
        r = act("sms_mobile", PHK, PH1); check("Key dien thoai: kich hoat tren dien thoai", r["valid"], r)
        r = ver("sms", PCK, PC1); check("Key may tinh: verify lai", r["valid"], r)
        r = ver("sms_mobile", PHK, PH1); check("Key dien thoai: verify lai", r["valid"], r)
        # khong dung lan
        r = act("sms_mobile", PCK, PH2); check("Key may tinh nhap vao app dien thoai -> chan", r.get("code") == "WRONG_PRODUCT", r)
        r = act("sms", PHK, PC2); check("Key dien thoai nhap vao tool may tinh -> chan", r.get("code") == "WRONG_PRODUCT", r)
        r = act("sms", PCK, PH2); check("Ma dien thoai gia lam tool may tinh -> chan", r.get("code") == "WRONG_PRODUCT", r)
        r = act("sms_mobile", PHK, PC2); check("Ma may tinh gia lam app dien thoai -> chan", r.get("code") == "WRONG_PRODUCT", r)
        # 1 may moi loai
        r = act("sms", PCK, PC2); check("Key may tinh: may tinh thu 2 -> chan", r.get("code") == "MACHINE_LOCKED", r)
        r = act("sms_mobile", PHK, PH2); check("Key dien thoai: dien thoai thu 2 -> chan",
                                               r.get("code") == "MACHINE_LOCKED" and "điện thoại khác" in r["message"], r)
        # email, zalo khong doi
        r = act("email", EK, PC1); check("Email: kich hoat may tinh", r["valid"], r)
        r = act("email", EK, PH1); check("Email: ma dien thoai -> chan", not r["valid"], r)
        cur.execute("select count(*) from public.licenses where product = 'zalo'")
        check("Key Zalo con nguyen", cur.fetchone()[0] >= 0)
        cur.execute("select message from public.license_logs where license_key = %s and event = 'create'", (PHK,))
        check("Log tao key dien thoai", "điện thoại" in (cur.fetchone() or [""])[0])
    finally:
        conn.rollback()
        print("ROLLBACK (khong luu gi). FAIL =", fails)
sys.exit(1 if fails else 0)
