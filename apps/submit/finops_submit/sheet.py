"""The spreadsheet a provider fills with its plans: the template, and reading a filled one back.

Columns are found by the words in their header, in Persian or English, not by position, so a provider can reorder
them, translate a header or add a title row above. A file is read whole and every problem is reported with its row,
so the provider fixes them all at once instead of one per upload.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

#: a filled template of 300 plans is about 20 KB; the edge proxy refuses bodies over 64 KB on this domain
MAX_BYTES = 60 * 1024
MAX_PLANS = 300
#: an .xlsx is a zip of XML: refuse one that would unpack to more than this (a "zip bomb" is a few KB that unpacks to GB)
MAX_UNPACKED = 20 * 1024 * 1024

TRAFFIC_MODES = ("unlimited", "quota_download", "quota_upload", "quota_total")

#: key, header in the template, and the words that find the column. Checked in this order, so "نوع دیسک" (disk type)
#: is taken before the plain disk column and "لینک سفارش" before anything else that could match.
COLUMNS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("disk_type", "نوع دیسک / Disk type (SSD, NVMe, HDD)", ("نوع", "type")),
    ("order_url", "لینک سفارش / Order link", ("لینک", "link", "url")),
    ("datacenter", "دیتاسنتر / Datacenter", ("دیتاسنتر", "مرکز داده", "datacenter", "data center", "location")),
    ("monthly_toman", "قیمت ماهانه (تومان) / Monthly price (Toman)", ("قیمت", "price")),
    ("traffic_gb", "ترافیک ماهانه (گیگابایت) / Monthly traffic (GB)", ("ترافیک", "traffic")),
    ("vcpu", "هسته / vCPU", ("هسته", "پردازنده", "cpu", "core")),
    ("ram_gb", "حافظه (گیگابایت) / RAM (GB)", ("حافظه", "رم", "ram", "memory")),
    ("disk_gb", "دیسک (گیگابایت) / Disk (GB)", ("دیسک", "فضا", "disk", "storage")),
    ("name", "نام پلن / Plan name", ("نام", "name", "plan")),
)
#: the order the template lays them out in
TEMPLATE_ORDER = ("name", "vcpu", "ram_gb", "disk_gb", "disk_type", "monthly_toman", "traffic_gb", "datacenter",
                  "order_url")
REQUIRED = ("name", "vcpu", "ram_gb", "disk_gb", "monthly_toman")
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
UNLIMITED_WORDS = ("نامحدود", "unlimited", "∞")
#: a monthly price below this is far more likely thousands of Toman or a typo than a real plan: a warning, not an error
LOW_PRICE = Decimal(50_000)


@dataclass
class Problem:
    message_fa: str
    message_en: str
    row: int | None = None
    column: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"row": self.row, "column": self.column, "message_fa": self.message_fa, "message_en": self.message_en}


@dataclass
class Sheet:
    plans: list[dict[str, Any]] = field(default_factory=list)
    errors: list[Problem] = field(default_factory=list)
    warnings: list[Problem] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"plans": self.plans, "errors": [e.as_dict() for e in self.errors],
                "warnings": [w.as_dict() for w in self.warnings]}


class Unreadable(ValueError):
    """The file isn't a spreadsheet this can read at all (as opposed to one with mistakes in some rows)."""

    def __init__(self, message_fa: str, message_en: str) -> None:
        super().__init__(message_en)
        self.message_fa, self.message_en = message_fa, message_en


# --------------------------------------------------------------------------------------------- the template


def template() -> bytes:
    """The .xlsx a provider downloads: a plans sheet with the headers (and a dropdown for the disk type), and a guide."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    headers = {key: header for key, header, _ in COLUMNS}
    wb = Workbook()
    ws = wb.active
    ws.title = "پلن‌ها - Plans"
    ws.sheet_view.rightToLeft = True
    ws.append([headers[k] for k in TEMPLATE_ORDER])
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="E8EEF7")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for col, width in zip("ABCDEFGHI", (22, 10, 14, 14, 18, 22, 22, 20, 34), strict=True):
        ws.column_dimensions[col].width = width
    ws.row_dimensions[1].height = 34
    ws.freeze_panes = "A2"
    disk = DataValidation(type="list", formula1='"SSD,NVMe,HDD"', allow_blank=True)
    ws.add_data_validation(disk)
    disk.add("E2:E400")

    guide = wb.create_sheet("راهنما - Guide")
    guide.sheet_view.rightToLeft = True
    guide.column_dimensions["A"].width = 110
    lines = [
        "هر ردیف برگه «پلن‌ها» یک پلن است. سرستون‌ها را عوض نکنید؛ ترتیبشان مهم نیست.",
        "ستون‌های الزامی: نام پلن، هسته، حافظه، دیسک، قیمت ماهانه. قیمت ماهانه به تومان و بدون مالیات بر ارزش افزوده است، "
        "مگر در فرم بگویید شامل مالیات است.",
        "ترافیک: اگر ترافیک هر پلن سهمیه ماهانه دارد، گیگابایتش را بنویسید؛ اگر نامحدود است خالی بگذارید یا «نامحدود» بنویسید.",
        "نوع دیسک: SSD، NVMe یا HDD. لینک سفارش: نشانی صفحه خرید همان پلن (اختیاری).",
        "عددها را می‌توانید با رقم فارسی یا انگلیسی و با جداکننده هزارگان بنویسید.",
        "نمونه: Cloud-2 | 2 | 4 | 50 | NVMe | 1200000 | 1000 | تهران | https://example.ir/order/cloud-2",
        "",
        "Each row of the Plans sheet is one plan. Keep the headers; their order doesn't matter.",
        "Required: plan name, vCPU, RAM, disk, monthly price. The monthly price is in Toman, without VAT unless the form "
        "says your prices include it.",
        "Traffic: a monthly quota in GB, or empty (or 'unlimited') when traffic is unlimited.",
        "Disk type: SSD, NVMe or HDD. Order link: the page where that plan is bought (optional).",
        "Example: Cloud-2 | 2 | 4 | 50 | NVMe | 1200000 | 1000 | Tehran | https://example.ir/order/cloud-2",
    ]
    for line in lines:
        guide.append([line])
        guide.cell(guide.max_row, 1).alignment = Alignment(wrap_text=True)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------------------------------------- reading


def _rows_xlsx(data: bytes) -> list[list[Any]]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
                raise Unreadable("فایل بیش از حد بزرگ است.", "The file is too large once unpacked.")
    except zipfile.BadZipFile as exc:
        raise Unreadable("این فایل اکسل (xlsx) خوانا نیست.", "This isn't a readable Excel (.xlsx) file.") from exc
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - openpyxl raises many kinds for a broken file
        raise Unreadable("این فایل اکسل (xlsx) خوانا نیست.", "This isn't a readable Excel (.xlsx) file.") from exc
    try:
        # the first sheet with a header row of plans (the guide sheet has none)
        for ws in wb.worksheets:
            rows = [list(r) for _, r in zip(range(2000), ws.iter_rows(values_only=True), strict=False)]
            if _header(rows) is not None:
                return rows
        return [list(r) for _, r in zip(range(2000), wb.worksheets[0].iter_rows(values_only=True), strict=False)]
    finally:
        wb.close()


def _rows_csv(data: bytes) -> list[list[Any]]:
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise Unreadable("فایل CSV باید با UTF-8 ذخیره شده باشد (یا فایل xlsx بفرستید).",
                         "Save the CSV as UTF-8 (or send an .xlsx file).")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return [row for _, row in zip(range(2000), csv.reader(io.StringIO(text), dialect), strict=False)]


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value).split())


def _header(rows: list[list[Any]]) -> tuple[int, dict[str, int]] | None:
    """The header row (index) and the column of each key: the first of the top ten rows naming three columns or more."""
    for i, row in enumerate(rows[:10]):
        found: dict[str, int] = {}
        for j, cell in enumerate(row):
            text = _text(cell).lower()
            if not text:
                continue
            for key, _, words in COLUMNS:
                if key not in found and any(w in text for w in words):
                    found[key] = j
                    break
        if len(found) >= 3:
            return i, found
    return None


def _number(text: str) -> Decimal | None:
    s = text.translate(DIGITS).replace("٫", ".").strip()
    s = re.sub(r"[,\s٬،']", "", s)
    s = re.sub(r"(?i)(gb|گیگ|گیگابایت|تومان|toman|ریال)$", "", s).strip()
    if not s:
        return None
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def _fmt(d: Decimal) -> str:
    return format(d.normalize(), "f")


def read(data: bytes, filename: str, traffic_mode: str) -> Sheet:
    """Read a filled template. Raises Unreadable for a file that isn't a spreadsheet; mistakes in rows are returned."""
    if len(data) > MAX_BYTES:
        raise Unreadable("فایل بزرگ‌تر از ۶۰ کیلوبایت است.", "The file is larger than 60 KB.")
    name = filename.lower()
    if name.endswith(".xlsx") or data[:2] == b"PK":
        rows = _rows_xlsx(data)
    elif name.endswith((".csv", ".txt")):
        rows = _rows_csv(data)
    else:
        raise Unreadable("فقط فایل xlsx یا csv پذیرفته می‌شود.", "Only .xlsx or .csv files are accepted.")
    header = _header(rows)
    if header is None:
        raise Unreadable("سرستون‌های قالب در فایل پیدا نشد؛ از قالب صرفه استفاده کنید.",
                         "The template's headers aren't in the file; please use Sarfeh's template.")
    start, cols = header
    sheet = Sheet()
    for key in REQUIRED:
        if key not in cols:
            header_text = next(h for k, h, _ in COLUMNS if k == key)
            sheet.errors.append(Problem(f"ستون «{header_text}» در فایل نیست.", f"The column '{header_text}' is missing.",
                                        None, key))
    if sheet.errors:
        return sheet
    quota = traffic_mode != "unlimited"
    seen: dict[str, int] = {}
    for offset, row in enumerate(rows[start + 1:], start=start + 2):
        cells = {key: _text(row[j]) if j < len(row) else "" for key, j in cols.items()}
        if not any(cells.values()):
            continue
        if len(sheet.plans) >= MAX_PLANS:
            sheet.errors.append(Problem(f"بیش از {MAX_PLANS} پلن؛ بقیه خوانده نشد.",
                                        f"More than {MAX_PLANS} plans; the rest weren't read.", offset))
            break
        plan, problems = _plan(cells, offset, quota, seen)
        sheet.errors += [p for p in problems if p is not None and not isinstance(p, _Warning)]
        sheet.warnings += [p for p in problems if isinstance(p, _Warning)]
        if plan is not None:
            sheet.plans.append(plan)
    if not sheet.plans and not sheet.errors:
        sheet.errors.append(Problem("هیچ پلنی در فایل نیست.", "The file has no plans."))
    if not quota and any(p["traffic_gb"] for p in sheet.plans):
        sheet.warnings.append(Problem("ترافیک را نامحدود اعلام کرده‌اید؛ ستون ترافیک در نظر گرفته نمی‌شود.",
                                      "You said traffic is unlimited, so the traffic column is ignored."))
        for p in sheet.plans:
            p["traffic_gb"] = None
    return sheet


class _Warning(Problem):
    pass


def _plan(cells: dict[str, str], row: int, quota: bool, seen: dict[str, int]) -> tuple[dict[str, Any] | None, list]:
    problems: list[Problem] = []

    def err(column: str, fa: str, en: str) -> None:
        problems.append(Problem(fa, en, row, column))

    name = cells.get("name", "")
    if not name:
        err("name", "نام پلن خالی است.", "The plan name is empty.")
    elif len(name) > 80:
        err("name", "نام پلن بیش از ۸۰ نویسه است.", "The plan name is longer than 80 characters.")
    elif name.lower() in seen:
        err("name", f"نام پلن تکراری است (ردیف {seen[name.lower()]}).", f"The plan name repeats row {seen[name.lower()]}.")
    else:
        seen[name.lower()] = row

    values: dict[str, Decimal | None] = {}
    for key, fa, en in (("vcpu", "هسته", "vCPU"), ("ram_gb", "حافظه", "RAM"), ("disk_gb", "دیسک", "disk"),
                        ("monthly_toman", "قیمت ماهانه", "monthly price")):
        raw = cells.get(key, "")
        d = _number(raw)
        if not raw:
            err(key, f"{fa} خالی است.", f"The {en} is empty.")
        elif d is None or d <= 0:
            err(key, f"{fa} باید عددی بزرگ‌تر از صفر باشد («{raw}»).", f"The {en} must be a number above zero ('{raw}').")
        values[key] = d
    price = values["monthly_toman"]
    if price is not None and price > 0:
        if price != price.to_integral_value():
            err("monthly_toman", "قیمت باید عدد صحیح تومان باشد.", "The price must be a whole number of Toman.")
        elif price < LOW_PRICE:
            problems.append(_Warning("این قیمت برای یک ماه خیلی کم است؛ مطمئن شوید به تومان است، نه هزار تومان.",
                                     "This is very low for a month; check it's in Toman, not thousands of Toman.",
                                     row, "monthly_toman"))

    traffic_raw = cells.get("traffic_gb", "")
    traffic: Decimal | None = None
    if traffic_raw and not any(w in traffic_raw.lower() for w in UNLIMITED_WORDS):
        traffic = _number(traffic_raw)
        if traffic is None or traffic < 0:
            err("traffic_gb", f"ترافیک باید عدد گیگابایت باشد («{traffic_raw}»).",
                f"Traffic must be a number of GB ('{traffic_raw}').")
            traffic = None
    if quota and traffic is None and not any(p.column == "traffic_gb" for p in problems):
        err("traffic_gb", "ترافیک سهمیه‌ای اعلام کرده‌اید؛ سهمیه این پلن را بنویسید.",
            "You said traffic is a quota; give this plan's quota in GB.")

    disk_raw = cells.get("disk_type", "").lower()
    disk_type = None
    if disk_raw:
        disk_type = ("nvme" if "nvme" in disk_raw else "ssd" if "ssd" in disk_raw
                     else "hdd" if ("hdd" in disk_raw or "sata" in disk_raw) else None)
        if disk_type is None:
            err("disk_type", f"نوع دیسک را نشناختیم («{cells['disk_type']}»)؛ SSD، NVMe یا HDD.",
                f"Unknown disk type ('{cells['disk_type']}'); use SSD, NVMe or HDD.")

    url = cells.get("order_url", "") or None
    if url and (not re.match(r"^https?://[^\s/]+\.[^\s]+$", url) or len(url) > 500):
        err("order_url", "لینک سفارش باید نشانی کامل با http یا https باشد.",
            "The order link must be a full http(s) address.")
        url = None
    datacenter = cells.get("datacenter", "") or None
    if datacenter and len(datacenter) > 80:
        err("datacenter", "نام دیتاسنتر بیش از ۸۰ نویسه است.", "The datacenter is longer than 80 characters.")

    if any(not isinstance(p, _Warning) for p in problems):
        return None, problems
    return {
        "row": row, "name": name, "vcpu": _fmt(values["vcpu"]), "ram_gb": _fmt(values["ram_gb"]),
        "disk_gb": _fmt(values["disk_gb"]), "disk_type": disk_type, "monthly_toman": _fmt(price),
        "traffic_gb": _fmt(traffic) if traffic is not None else None, "datacenter": datacenter, "order_url": url,
    }, problems
