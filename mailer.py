"""Outbound email via SMTP. Configure in .env:

    SMTP_HOST=smtp.gmail.com
    SMTP_PORT=465             # 465 = SSL (587 STARTTLS is often blocked)
    SMTP_USER=you@gmail.com
    SMTP_PASSWORD=app-password
    MAIL_FROM=you@gmail.com   # the authenticated sender address

Without SMTP_HOST, messages are printed to the console (development only).
The display name shown to recipients comes from the `brand` argument.
"""
import os
import re
import smtplib
import sys
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr
from html import escape

TIMEOUT = 15


def _log_mail(level, text):
    """Append mail diagnostics to instance/mail.log (readable via cPanel)."""
    try:
        from flask import current_app, has_app_context
        base = current_app.instance_path if has_app_context() else os.path.join(os.getcwd(), "instance")
        os.makedirs(base, exist_ok=True)
        stamp = datetime.now(timezone.utc).isoformat()
        with open(os.path.join(base, "mail.log"), "a", encoding="utf-8") as fh:
            fh.write(f"[{stamp}] {level}: {text}\n")
    except Exception:
        pass


def _auth(smtp):
    user = (os.environ.get("SMTP_USER") or "").strip().strip('"').strip("'")
    password = (os.environ.get("SMTP_PASSWORD") or "").strip().strip('"').strip("'").replace(" ", "")
    if user:
        smtp.login(user, password)


def _sender_address():
    raw = os.environ.get("MAIL_FROM", "")
    match = re.search(r"<([^>]+)>", raw)
    return (match.group(1) if match else raw).strip() or os.environ.get("SMTP_USER", "")


def _html(body, brand):
    """Wrap a plain-text body in a simple branded HTML shell."""
    paras = "".join(f"<p style='margin:0 0 14px'>{escape(p).replace(chr(10), '<br>')}</p>"
                    for p in body.split("\n\n") if p.strip())
    return f"""<!DOCTYPE html><html><body style="margin:0;padding:24px;background:#f4f7f5;font-family:Arial,Helvetica,sans-serif">
<div style="max-width:560px;margin:0 auto;background:#ffffff;border:1px solid #dbe5de">
  <div style="background:#0b241d;color:#ffffff;padding:18px 26px;font-size:18px;font-weight:bold">{escape(brand)}</div>
  <div style="padding:26px;color:#1c2b26;font-size:15px;line-height:1.6">{paras}</div>
  <div style="padding:14px 26px;border-top:1px solid #dbe5de;color:#5d6f68;font-size:12px">
    {escape(brand)} &middot; Audu Road, East Legon Hills, Accra &middot; theemeryschool.com
  </div>
</div></body></html>"""


def send_mail(to, subject, body, brand="The Emery College"):
    """Send an email (plain text + branded HTML). True on success, False on failure."""
    host = os.environ.get("SMTP_HOST")
    sender = formataddr((brand, _sender_address()))
    user = os.environ.get("SMTP_USER", "")
    if not host:
        print(f"[mail:dev] To: {to}\nSubject: {subject}\n{body}")
        _log_mail("dev-no-smtp", f"SMTP_HOST not set; would send to={to} subject={subject!r}")
        return True
    port = int(os.environ.get("SMTP_PORT", "465"))
    use_ssl = os.environ.get("SMTP_SSL") == "1" or port == 465
    _log_mail("attempt", f"via {host}:{port} ssl={use_ssl} user={user or '<none>'} from={sender} to={to}")
    print(f"[mail:debug] sending via {host}:{port} (ssl={use_ssl}) "
          f"user={user or '<none>'} from={sender} to={to}")
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, to, subject
    msg.set_content(body)
    msg.add_alternative(_html(body, brand), subtype="html")

    def deliver(p, ssl_mode):
        if ssl_mode:
            with smtplib.SMTP_SSL(host, p, timeout=TIMEOUT) as smtp:
                _auth(smtp)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, p, timeout=TIMEOUT) as smtp:
                smtp.set_debuglevel(1)
                smtp.starttls()
                _auth(smtp)
                smtp.send_message(msg)

    try:
        deliver(port, use_ssl)
        print("[mail:debug] authenticated")
        print(f"[mail:debug] sent OK to {to}")
        _log_mail("sent", f"to={to} subject={subject!r}")
        return True
    except Exception as exc:
        # Some networks drop STARTTLS on 587 — fall back to implicit SSL on 465.
        if port != 465:
            print(f"[mail:debug] {port} failed ({exc!r}); retrying on 465/SSL", file=sys.stderr)
            _log_mail("retry", f"port {port} failed ({exc!r}); retrying 465/SSL")
            try:
                deliver(465, True)
                print(f"[mail:debug] sent OK to {to} via 465 fallback")
                _log_mail("sent", f"to={to} subject={subject!r} via 465 fallback")
                return True
            except Exception as exc2:
                exc = exc2
        print(f"[mail:error] failed to send to {to}: {exc!r}", file=sys.stderr)
        _log_mail("error", f"to={to} subject={subject!r} error={exc!r}")
        return False


def notify_admin(subject, body, brand="The Emery College"):
    """Email a staff notification (form submissions) to NOTIFY_EMAIL."""
    to = os.environ.get("NOTIFY_EMAIL", "edu@theemeryschool.com").strip()
    if not to:
        return False
    return send_mail(to, subject, body, brand=brand)
