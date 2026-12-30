"""What the service sends: email to providers (smtp.json) and a Telegram message to the owner (admin-notify.json),
for a new price submission and for a customer's experience waiting to be read.

Both are optional files beside the reader's state. Without smtp.json nothing is emailed, and the service says so
wherever it matters (a submission goes straight to review, unconfirmed; a rejection note isn't sent). A message that
fails is logged and the request goes on: a mail server being down never loses a submission.
"""

from __future__ import annotations

import json
import logging
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path
from typing import Any

log = logging.getLogger("finops_submit")


def _settings(state_dir: Path, name: str) -> dict[str, Any] | None:
    path = state_dir / name
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.warning("%s isn't readable JSON", name)
        return None


def email_configured(state_dir: Path) -> bool:
    s = _settings(state_dir, "smtp.json")
    return bool(s and s.get("host") and s.get("from"))


def send_email(state_dir: Path, to: str, subject: str, body: str) -> bool:
    s = _settings(state_dir, "smtp.json")
    if not (s and s.get("host") and s.get("from")):
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s["from"], to, subject
    msg.set_content(body)
    port = int(s.get("port") or (465 if s.get("security", "ssl") == "ssl" else 587))
    try:
        if s.get("security", "ssl") == "ssl":
            server: smtplib.SMTP = smtplib.SMTP_SSL(s["host"], port, timeout=20, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(s["host"], port, timeout=20)
            server.starttls(context=ssl.create_default_context())
        with server:
            if s.get("username"):
                server.login(s["username"], s.get("password", ""))
            server.send_message(msg)
        return True
    except (OSError, smtplib.SMTPException) as exc:
        log.warning("email to %s failed: %s", to.rpartition("@")[2], type(exc).__name__)
        return False


def notify_owner(state_dir: Path, text: str, button: tuple[str, str] | None = None) -> bool:
    """A Telegram message to the owner; `button` (its words, its address) puts one link under the message."""
    s = _settings(state_dir, "admin-notify.json")
    tg = (s or {}).get("telegram") or {}
    if not (tg.get("token") and tg.get("chat_id")):
        return False
    import httpx

    data = {"chat_id": tg["chat_id"], "text": text, "disable_web_page_preview": "true"}
    if button:
        data["reply_markup"] = json.dumps({"inline_keyboard": [[{"text": button[0], "url": button[1]}]]})
    try:
        r = httpx.post(f"https://api.telegram.org/bot{tg['token']}/sendMessage", timeout=15, data=data)
        return r.status_code < 400
    except httpx.HTTPError as exc:
        log.warning("Telegram message failed: %s", type(exc).__name__)
        return False


def verify_email(name: str, company: str, link: str) -> tuple[str, str]:
    return ("تأیید ثبت قیمت در صرفه / Confirm your price submission to Sarfeh", f"""سلام {name}،

برای تأیید درخواست ثبت قیمت‌های «{company}» در صفحه قیمت صرفه، این پیوند را باز کنید:
{link}

این پیوند تا دو روز کار می‌کند. پس از تأیید، درخواست بررسی می‌شود و نتیجه را با ایمیل خبر می‌دهیم.
اگر شما این درخواست را نفرستاده‌اید، این ایمیل را نادیده بگیرید.

---
Hello {name},

To confirm the request to list {company}'s prices on Sarfeh's price page, open this link:
{link}

It works for two days. Once confirmed, the request is reviewed and we'll email you the result.
If you didn't send this request, ignore this email.

صرفه - Sarfeh, by Pendar Solutions
""")


def approved_email(name: str, company: str, prices_url: str) -> tuple[str, str]:
    return ("قیمت‌های شما در صرفه منتشر شد / Your prices are on Sarfeh", f"""سلام {name}،

قیمت‌های «{company}» بررسی و روی صفحه قیمت صرفه منتشر شد:
{prices_url}

قیمت‌ها با تاریخ امروز و به نام خودتان نمایش داده می‌شوند و پس از ۱۴ روز «قدیمی» علامت می‌خورند؛ هر وقت قیمت‌ها
عوض شد، یا برای تازه نگه داشتنشان، فایل را دوباره بفرستید.

---
Hello {name},

{company}'s prices were reviewed and are now on Sarfeh's price page:
{prices_url}

They're shown as your own submission, dated today, and marked old after 14 days: send the file again whenever your
prices change, or to keep them current.

صرفه - Sarfeh, by Pendar Solutions
""")


def rejected_email(name: str, company: str, note: str, submit_url: str) -> tuple[str, str]:
    return ("درخواست ثبت قیمت در صرفه / Your price submission to Sarfeh", f"""سلام {name}،

درخواست ثبت قیمت‌های «{company}» بررسی شد و این بار منتشر نشد.

توضیح: {note}

می‌توانید پس از اصلاح، دوباره بفرستید: {submit_url}

---
Hello {name},

The request to list {company}'s prices was reviewed and wasn't published this time.

Note: {note}

You can send it again once it's fixed: {submit_url}

صرفه - Sarfeh, by Pendar Solutions
""")
