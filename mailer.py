"""Outbound email via SMTP. Configure in .env:

    SMTP_HOST=smtp.example.com
    SMTP_PORT=587            # 587 = STARTTLS, 465 = SSL (or set SMTP_SSL=1)
    SMTP_USER=you@example.com
    SMTP_PASSWORD=secret
    MAIL_FROM="The Emery College <no-reply@theemeryschool.com>"

Without SMTP_HOST, messages are printed to the console (development only).
"""
import os
import smtplib
import sys
from email.message import EmailMessage
from html import escape

TIMEOUT = 15


def _auth(smtp):
    user, password = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASSWORD")
    if user:
        smtp.login(user, password)


def _html(body):
    """Wrap a plain-text body in a simple branded HTML shell."""
    paras = "".join(f"<p style='margin:0 0 14px'>{escape(p).replace(chr(10), '<br>')}</p>"
                    for p in body.split("\n\n") if p.strip())
    return f"""<!DOCTYPE html><html><body style="margin:0;padding:24px;background:#f4f7f5;font-family:Arial,Helvetica,sans-serif">
<div style="max-width:560px;margin:0 auto;background:#ffffff;border:1px solid #dbe5de">
  <div style="background:#0b241d;color:#ffffff;padding:18px 26px;font-size:18px;font-weight:bold">The Emery College</div>
  <div style="padding:26px;color:#1c2b26;font-size:15px;line-height:1.6">{paras}</div>
  <div style="padding:14px 26px;border-top:1px solid #dbe5de;color:#5d6f68;font-size:12px">
    The Emery College &middot; Audu Road, East Legon Hills, Accra &middot; theemeryschool.com
  </div>
</div></body></html>"""


def send_mail(to, subject, body):
    """Send an email (plain text + branded HTML). True on success, False on failure."""
    host = os.environ.get("SMTP_HOST")
    sender = os.environ.get("MAIL_FROM", "no-reply@theemeryschool.com")
    if not host:
        print(f"[mail:dev] To: {to}\nSubject: {subject}\n{body}")
        return True
    port = int(os.environ.get("SMTP_PORT", "587"))
    use_ssl = os.environ.get("SMTP_SSL") == "1" or port == 465
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, to, subject
    msg.set_content(body)
    msg.add_alternative(_html(body), subtype="html")
    try:
        if use_ssl:
            with smtplib.SMTP_SSL(host, port, timeout=TIMEOUT) as smtp:
                _auth(smtp)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=TIMEOUT) as smtp:
                smtp.starttls()
                _auth(smtp)
                smtp.send_message(msg)
        return True
    except Exception as exc:
        print(f"[mail:error] failed to send to {to}: {exc}", file=sys.stderr)
        return False
