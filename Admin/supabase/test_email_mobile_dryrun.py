"""Dry-run migration 20261107120000_email_mobile_product.sql: chay migration + kich ban test trong 1 transaction
roi ROLLBACK -> KHONG luu gi vao DB.

    cd Admin/backend && .venv/Scripts/python.exe ../supabase/test_email_mobile_dryrun.py
"""
import sys
from pathlib import Path

import psycopg

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app import config  # noqa: E402

url = config.DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
sql = (Path(__file__).parent / "migrations" / "20261107120000_email_mobile_product.sql").read_text(encoding="utf-8")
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
        EPC, EPH, SPC, SPH = "DDDD-0000-0000-0E01", "DDDD-0000-0000-0E02", "DDDD-0000-0000-0501", "DDDD-0000-0000-0502"
        cur.execute("""insert into public.licenses (license_key, user_id, product, plan, max_accounts, max_devices,
                       duration_days, is_test) values
                       (%s, %s, 'email', 'standard', 1, 1, 30, true),
                       (%s, %s, 'email_mobile', 'standard', 1, 1, 30, true),
                       (%s, %s, 'sms', 'standard', 1, 1, 30, true),
                       (%s, %s, 'sms_mobile', 'standard', 1, 1, 30, true)""",
                    (EPC, uid, EPH, uid, SPC, uid, SPH, uid))

        def act(prod, key, m):
            cur.execute("select public.activate_product_license(%s, %s, %s, 'dry')", (prod, key, m))
            return cur.fetchone()[0]

        def ver(prod, key, m):
            cur.execute("select public.verify_product_license(%s, %s, %s)", (prod, key, m))
            return cur.fetchone()[0]

        # dung loai
        r = act("email", EPC, PC1); check("Email may tinh: kich hoat tren may tinh", r["valid"], r)
        r = act("email_mobile", EPH, PH1); check("Email dien thoai: kich hoat tren dien thoai", r["valid"], r)
        r = ver("email_mobile", EPH, PH1); check("Email dien thoai: verify lai", r["valid"], r)
        # khong dung lan
        r = act("email_mobile", EPC, PH2); check("Key Email may tinh nhap vao app dien thoai -> chan", r.get("code") == "WRONG_PRODUCT", r)
        r = act("email", EPH, PC2); check("Key Email dien thoai nhap vao tool may tinh -> chan", r.get("code") == "WRONG_PRODUCT", r)
        r = act("email", EPC, PH2); check("Ma dien thoai gia lam tool Email may tinh -> chan", r.get("code") == "WRONG_PRODUCT", r)
        r = act("email_mobile", EPH, PC2); check("Ma may tinh gia lam app Email dien thoai -> chan", r.get("code") == "WRONG_PRODUCT", r)
        r = act("sms_mobile", EPH, PH1); check("Key Email dien thoai nhap vao app SMS dien thoai -> chan",
                                               r.get("code") == "WRONG_PRODUCT" and "Email" in r["message"], r)
        # 1 dien thoai
        r = act("email_mobile", EPH, PH2); check("Email dien thoai: dien thoai thu 2 -> chan",
                                                 r.get("code") == "MACHINE_LOCKED" and "điện thoại khác" in r["message"], r)
        # SMS khong doi
        r = act("sms", SPC, PC1); check("SMS may tinh van chay", r["valid"], r)
        r = act("sms_mobile", SPH, PH1); check("SMS dien thoai van chay", r["valid"], r)
        r = act("sms_mobile", SPC, PH2); check("SMS: key may tinh vao app dien thoai van bi chan", r.get("code") == "WRONG_PRODUCT", r)
        cur.execute("select message from public.license_logs where license_key = %s and event = 'create'", (EPH,))
        check("Log tao key Email dien thoai", "Email điện thoại" in (cur.fetchone() or [""])[0])
    finally:
        conn.rollback()
        print("ROLLBACK (khong luu gi). FAIL =", fails)
sys.exit(1 if fails else 0)
