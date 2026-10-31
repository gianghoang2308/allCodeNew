"""Dry-run migration 20261101100000_license_products.sql: chay migration + kich ban test trong 1 transaction
roi ROLLBACK -> KHONG luu gi vao DB.

    cd Admin/backend && .venv/Scripts/python.exe ../supabase/test_products_dryrun.py
"""
import json
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app import config  # noqa: E402

url = config.DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
sql = (Path(__file__).parent / "migrations" / "20261101100000_license_products.sql").read_text(encoding="utf-8")
sql = sql.replace("\nbegin;\n", "\n").replace("\ncommit;\n", "\n")   # transaction do script nay quan ly

A, B = "DRYRUNMACHINEAAAA", "DRYRUNMACHINEBBBB"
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
        cur.execute("""insert into public.licenses (license_key, user_id, product, plan, max_accounts, max_devices,
                       duration_days, is_test) values
                       ('DDDD-0000-0000-0515', %s, 'sms', 'standard', 1, 1, 30, true),
                       ('DDDD-0000-0000-0E0A', %s, 'email', 'standard', 1, 1, null, true),
                       ('DDDD-0000-0000-020A', %s, 'zalo', 'basic', 5, 3, 30, true)""",
                    (uid, uid, uid))

        def rpc(q, *args, role="anon"):
            cur.execute("savepoint s")
            cur.execute(f"set local role {role}")
            try:
                cur.execute(q, args)
                r = cur.fetchone()[0]
            except psycopg.Error as e:
                cur.execute("rollback to savepoint s")
                return {"error": str(e).splitlines()[0]}
            cur.execute("reset role")
            cur.execute("release savepoint s")
            return r

        act = "select public.activate_product_license(%s, %s, %s, 'PC')"
        ver = "select public.verify_product_license(%s, %s, %s, 'login')"

        r = rpc(act, "sms", "DDDD-0000-0000-0515", A)
        check("SMS kich hoat may A", r.get("valid") is True and r.get("product") == "sms", r)
        r = rpc(ver, "sms", "DDDD-0000-0000-0515", A)
        check("SMS verify may A", r.get("valid") is True, r)
        r = rpc(act, "sms", "DDDD-0000-0000-0515", A)
        check("SMS kich hoat lai chinh may A", r.get("valid") is True, r)
        r = rpc(act, "sms", "DDDD-0000-0000-0515", B)
        check("SMS may B bi chan (MACHINE_LOCKED)", r.get("code") == "MACHINE_LOCKED", r)
        r = rpc("select public.deactivate_device(%s, %s)", "DDDD-0000-0000-0515", A)
        check("SMS dang xuat khong nha slot", r.get("ok") is False, r)
        r = rpc(act, "sms", "DDDD-0000-0000-0515", B)
        check("SMS may B van bi chan sau khi A dang xuat", r.get("code") == "MACHINE_LOCKED", r)
        cur.execute("delete from public.license_devices where license_id = (select id from public.licenses where license_key='DDDD-0000-0000-0515')")
        r = rpc(act, "sms", "DDDD-0000-0000-0515", B)
        check("SMS: xoa may trong license_devices nhung con bound -> B van bi chan", r.get("code") == "MACHINE_LOCKED", r)
        cur.execute("update public.licenses set bound_machine_id = null, bound_at = null where license_key='DDDD-0000-0000-0515'")
        r = rpc(act, "sms", "DDDD-0000-0000-0515", B)
        check("SMS: Super Admin go gan may -> B kich hoat duoc", r.get("valid") is True, r)

        r = rpc(act, "email", "DDDD-0000-0000-0515", A)
        check("Key SMS khong dung cho tool Email", r.get("code") == "WRONG_PRODUCT", r)
        r = rpc("select public.activate_license(%s, %s, 'PC')", "DDDD-0000-0000-0515", A)
        check("Key SMS khong dung cho tool Zalo (RPC cu)", r.get("code") == "WRONG_PRODUCT", r)
        r = rpc(act, "email", "DDDD-0000-0000-0E0A", A)
        check("Email kich hoat may A", r.get("valid") is True and r.get("expires_at") is None, r)
        r = rpc(act, "email", "DDDD-0000-0000-0E0A", B)
        check("Email may B bi chan", r.get("code") == "MACHINE_LOCKED", r)

        r = rpc("select public.activate_license(%s, %s, 'PC')", "DDDD-0000-0000-020A", A)
        check("Zalo RPC cu van chay", r.get("valid") is True and r.get("max_accounts") == 5, r)
        r = rpc("select public.activate_license(%s, %s, 'PC')", "DDDD-0000-0000-020A", B)
        check("Zalo may thu 2 OK (toi da 3)", r.get("valid") is True and r.get("machines_used") == 2, r)
        r = rpc("select public.deactivate_device(%s, %s)", "DDDD-0000-0000-020A", B)
        check("Zalo dang xuat nha slot", r.get("removed") is True, r)
        r = rpc(act, "sms", "DDDD-0000-0000-020A", A)
        check("Key Zalo khong dung cho tool SMS", r.get("code") == "WRONG_PRODUCT", r)

        r = rpc("select public._license_check_p('sms', 'x', 'y', 'verify', false)::jsonb")
        check("anon khong goi duoc ham noi bo", "error" in r, r)
        cur.execute("savepoint c")
        try:
            cur.execute("""insert into public.licenses (user_id, product, plan, max_accounts, max_devices, is_test)
                           values (%s, 'sms', 'standard', 1, 3, true)""", (uid,))
            check("CHECK chan key SMS 3 may", False, "insert thanh cong")
        except psycopg.Error:
            cur.execute("rollback to savepoint c")
            check("CHECK chan key SMS 3 may", True)
        cur.execute("select count(*) from public.licenses where product <> 'zalo' and not is_test")
        check("Key that cu khong bi doi san pham", cur.fetchone()[0] == 0)
    finally:
        conn.rollback()
        print("ROLLBACK xong - khong luu gi.", "Tat ca PASS" if not fails else f"{fails} FAIL")
sys.exit(1 if fails else 0)
