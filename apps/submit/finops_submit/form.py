"""The form beside the spreadsheet: who the provider is, how to reach them, and the terms that hold for every plan.

Checked by hand rather than with pydantic so every message comes in both languages, keyed by the field it belongs to.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlsplit

from .sheet import DIGITS, TRAFFIC_MODES

CPU = ("shared", "dedicated", "not_stated")
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[A-Za-z]{2,}$")
PROVIDER_ID = re.compile(r"^[a-z][a-z0-9]{1,30}$")


class FormError(ValueError):
    def __init__(self, errors: list[dict[str, str]]) -> None:
        super().__init__("; ".join(e["message_en"] for e in errors))
        self.errors = errors


def _err(field: str, fa: str, en: str) -> dict[str, str]:
    return {"field": field, "message_fa": fa, "message_en": en}


def _str(raw: dict[str, Any], key: str) -> str:
    value = raw.get(key)
    return " ".join(str(value).split()) if value is not None else ""


def _amount(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    s = re.sub(r"[,\s٬،]", "", str(value).translate(DIGITS))
    try:
        d = Decimal(s)
    except InvalidOperation:
        return Decimal(-1)
    return d if d.is_finite() else Decimal(-1)


def website_host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def validate(raw: Any) -> dict[str, Any]:
    """The cleaned form, or FormError listing every problem."""
    if not isinstance(raw, dict):
        raise FormError([_err("", "داده فرم خوانا نیست.", "The form data isn't readable.")])
    errors: list[dict[str, str]] = []
    company = raw.get("company") if isinstance(raw.get("company"), dict) else {}
    contact = raw.get("contact") if isinstance(raw.get("contact"), dict) else {}
    terms = raw.get("terms") if isinstance(raw.get("terms"), dict) else {}

    def text(section: dict[str, Any], prefix: str, key: str, fa: str, en: str, required: bool, limit: int) -> str:
        value = _str(section, key)
        if required and not value:
            errors.append(_err(f"{prefix}.{key}", f"{fa} را بنویسید.", f"Please give the {en}."))
        elif len(value) > limit:
            errors.append(_err(f"{prefix}.{key}", f"{fa} بیش از {limit} نویسه است.", f"The {en} is over {limit} characters."))
        return value

    name_fa = text(company, "company", "name_fa", "نام فارسی شرکت", "company's Persian name", True, 80)
    name_en = text(company, "company", "name_en", "نام انگلیسی شرکت", "company's English name", True, 80)
    website = text(company, "company", "website", "نشانی وب‌سایت", "website", True, 200)
    if website and not website.lower().startswith(("http://", "https://")):
        website = "https://" + website
    if website and "." not in website_host(website):
        errors.append(_err("company.website", "نشانی وب‌سایت درست نیست.", "The website address isn't valid."))
    person = text(contact, "contact", "name", "نام شما", "your name", True, 80)
    email = text(contact, "contact", "email", "ایمیل", "email", True, 120).lower()
    if email and not EMAIL.match(email):
        errors.append(_err("contact.email", "ایمیل درست نیست.", "The email address isn't valid."))
    phone = text(contact, "contact", "phone", "تلفن", "phone", False, 40)

    cpu = _str(terms, "cpu") or "not_stated"
    if cpu not in CPU:
        errors.append(_err("terms.cpu", "نوع پردازنده را انتخاب کنید.", "Please choose the CPU type."))
    traffic_mode = _str(terms, "traffic_mode")
    if traffic_mode not in TRAFFIC_MODES:
        errors.append(_err("terms.traffic_mode", "شرایط ترافیک را انتخاب کنید.", "Please choose the traffic terms."))
    overage = _amount(terms.get("overage_toman_per_gb"))
    if overage is not None and overage < 0:
        errors.append(_err("terms.overage_toman_per_gb", "هزینه ترافیک اضافه باید عدد باشد.",
                           "The extra traffic price must be a number."))
    try:
        ipv4 = int(str(terms.get("ipv4_included", 1)).translate(DIGITS))
    except ValueError:
        ipv4 = -1
    if not 0 <= ipv4 <= 16:
        errors.append(_err("terms.ipv4_included", "تعداد IPv4 همراه پلن باید عددی از ۰ تا ۱۶ باشد.",
                           "The IPv4 included must be a number from 0 to 16."))
    ipv4_extra = _amount(terms.get("ipv4_extra_toman"))
    if ipv4_extra is not None and ipv4_extra <= 0:
        errors.append(_err("terms.ipv4_extra_toman", "قیمت IPv4 اضافه باید عددی بزرگ‌تر از صفر باشد.",
                           "The extra IPv4 price must be a number above zero."))
    vat_included = terms.get("vat_included")
    if not isinstance(vat_included, bool):
        errors.append(_err("terms.vat_included", "بگویید قیمت‌ها شامل مالیات بر ارزش افزوده هست یا نه.",
                           "Please say whether the prices include VAT."))
    note = _str(raw, "note")
    if len(note) > 2000:
        errors.append(_err("note", "توضیح بیش از ۲۰۰۰ نویسه است.", "The note is over 2000 characters."))
    if errors:
        raise FormError(errors)
    return {
        "company": {"name_fa": name_fa, "name_en": name_en, "website": website},
        "contact": {"name": person, "email": email, "phone": phone or None},
        "terms": {"cpu": cpu, "traffic_mode": traffic_mode,
                  "overage_toman_per_gb": format(overage.normalize(), "f") if overage is not None else None,
                  "ipv4_included": ipv4,
                  "ipv4_extra_toman": format(ipv4_extra.normalize(), "f") if ipv4_extra is not None else None,
                  "vat_included": vat_included},
        "note": note or None,
    }


def suggest_provider_id(company: dict[str, Any]) -> str:
    """An id from the website ("example.co.ir" -> "example"), or from the English name when that gives nothing."""
    labels = [label for label in website_host(company.get("website") or "").split(".") if label]
    while len(labels) > 2 and labels[-2] in ("co", "com", "ac", "org", "net", "gov", "id"):
        labels.pop(-1)
    candidates = [labels[-2]] if len(labels) >= 2 else []
    candidates.append(company.get("name_en") or "")
    for c in candidates:
        slug = re.sub(r"[^a-z0-9]", "", c.lower())
        slug = re.sub(r"^[0-9]+", "", slug)[:31]
        if PROVIDER_ID.match(slug):
            return slug
    return "provider"


def email_matches_website(form: dict[str, Any]) -> bool:
    """Whether the contact's address is on the company's domain: a sales@company address says more than a gmail one."""
    domain = form["contact"]["email"].rpartition("@")[2]
    host = website_host(form["company"]["website"])
    return bool(domain) and (domain == host or host.endswith("." + domain) or domain.endswith("." + host))
