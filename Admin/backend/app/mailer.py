"""Gui email qua SMTP (cau hinh bang bien moi truong SMTP_*)."""
import html
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from . import config

log = logging.getLogger("uvicorn.error")


def smtp_configured() -> bool:
    return bool(config.SMTP_HOST and config.SMTP_FROM_EMAIL)


def send(to: str, subject: str, text: str, html_body: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((config.APP_NAME, config.SMTP_FROM_EMAIL))
    msg["To"] = to
    msg["Message-ID"] = make_msgid(domain=config.SMTP_FROM_EMAIL.split("@")[-1])
    msg.set_content(text)
    msg.add_alternative(html_body, subtype="html")

    ctx = ssl.create_default_context()
    if config.SMTP_PORT == 465:
        server = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=20, context=ctx)
    else:
        server = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=20)
    with server:
        if config.SMTP_PORT != 465 and config.SMTP_TLS:
            server.starttls(context=ctx)
        if config.SMTP_USER:
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
        server.send_message(msg)


def send_password_reset(to: str, display_name: str, link: str) -> None:
    """Chay trong BackgroundTasks: loi SMTP chi ghi log (khong kem link/token), khong bao cho nguoi yeu cau."""
    if not smtp_configured():
        log.warning("Chưa cấu hình SMTP_HOST/SMTP_FROM_EMAIL - không gửi được email đặt lại mật khẩu")
        return
    minutes = config.RESET_TOKEN_MINUTES
    app = config.APP_NAME
    subject = "Yêu cầu đặt lại mật khẩu tài khoản Admin"
    text = (
        f"Xin chào {display_name},\n\n"
        f"Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản Admin của bạn tại {app}.\n\n"
        f"Mở liên kết sau để đặt mật khẩu mới (chỉ có hiệu lực trong {minutes} phút và dùng được 1 lần):\n{link}\n\n"
        "Nếu bạn không yêu cầu đặt lại mật khẩu, hãy bỏ qua email này — mật khẩu của bạn sẽ không thay đổi.\n\n"
        f"— {app}"
    )
    name, app_h, link_h = html.escape(display_name), html.escape(app), html.escape(link, quote=True)
    html_body = f"""<!doctype html>
<html lang="vi"><body style="margin:0;padding:0;background:#f4f6fa;font-family:Segoe UI,Roboto,Arial,sans-serif;color:#1d2433">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f6fa;padding:32px 12px">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#ffffff;border:1px solid #e3e7ef;border-radius:12px">
<tr><td style="background:#141b2d;border-radius:12px 12px 0 0;padding:18px 28px;color:#ffffff;font-size:18px;font-weight:700">&#128273; {app_h}</td></tr>
<tr><td style="padding:28px">
<h1 style="margin:0 0 16px;font-size:20px">Đặt lại mật khẩu</h1>
<p style="margin:0 0 12px;line-height:1.6">Xin chào <b>{name}</b>,</p>
<p style="margin:0 0 20px;line-height:1.6">Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản Admin của bạn. Bấm nút bên dưới để đặt mật khẩu mới.</p>
<p style="margin:0 0 24px;text-align:center">
<a href="{link_h}" style="display:inline-block;background:#2f6fed;color:#ffffff;text-decoration:none;font-weight:600;padding:12px 28px;border-radius:8px">Đặt lại mật khẩu</a></p>
<p style="margin:0 0 20px;padding:10px 14px;background:#fdf1e1;color:#8a5a0b;border-radius:8px;font-size:14px">
&#9200; Liên kết chỉ có hiệu lực trong <b>{minutes} phút</b> và chỉ dùng được <b>1 lần</b>.</p>
<p style="margin:0 0 8px;font-size:13px;color:#6b7489">Nếu nút không hoạt động, sao chép liên kết sau vào trình duyệt:</p>
<p style="margin:0 0 20px;font-size:13px;word-break:break-all"><a href="{link_h}" style="color:#2f6fed">{link_h}</a></p>
<hr style="border:0;border-top:1px solid #e3e7ef;margin:20px 0">
<p style="margin:0;font-size:13px;color:#6b7489;line-height:1.6">Nếu bạn không yêu cầu đặt lại mật khẩu, hãy bỏ qua email này — mật khẩu hiện tại của bạn vẫn giữ nguyên. Không chia sẻ liên kết này cho bất kỳ ai.</p>
</td></tr></table>
<p style="font-size:12px;color:#9aa3b5;margin:16px 0 0">Email tự động từ {app_h} — vui lòng không trả lời.</p>
</td></tr></table></body></html>"""
    try:
        send(to, subject, text, html_body)
    except Exception as e:  # noqa: BLE001 - khong de loi SMTP lam lo thong tin cho nguoi yeu cau
        log.error("Gửi email đặt lại mật khẩu thất bại: %s", type(e).__name__)
