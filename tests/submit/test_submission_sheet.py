"""The spreadsheet providers fill: the template reads back, and every mistake is reported with its row."""

import io

import pytest
from openpyxl import Workbook, load_workbook

from finops_submit.form import FormError, email_matches_website, suggest_provider_id, validate
from finops_submit.sheet import COLUMNS, TEMPLATE_ORDER, Unreadable, read, template

HEADERS = {key: header for key, header, _ in COLUMNS}


def xlsx(rows, headers=None, title_row=False):
    wb = Workbook()
    ws = wb.active
    if title_row:
        ws.append(["قیمت‌های ما"])
    ws.append(headers or [HEADERS[k] for k in TEMPLATE_ORDER])
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_the_template_has_every_column_and_reads_back_as_empty():
    data = template()
    ws = load_workbook(io.BytesIO(data)).worksheets[0]
    assert [c.value for c in ws[1]] == [HEADERS[k] for k in TEMPLATE_ORDER]
    sheet = read(data, "sarfeh-prices-template.xlsx", "unlimited")
    assert sheet.plans == [] and [e.message_en for e in sheet.errors] == ["The file has no plans."]


def test_a_filled_template_reads_every_plan():
    data = xlsx([["Cloud-1", 1, 2, 25, "SSD", 650000, None, "تهران", "https://example.ir/order/1"],
                 ["Cloud-2", "۲", "۴", "۵۰", "nvme", "۱٬۲۰۰٬۰۰۰", "", None, None]])
    sheet = read(data, "prices.xlsx", "unlimited")
    assert sheet.errors == []
    assert sheet.plans[0] == {"row": 2, "name": "Cloud-1", "vcpu": "1", "ram_gb": "2", "disk_gb": "25",
                              "disk_type": "ssd", "monthly_toman": "650000", "traffic_gb": None, "datacenter": "تهران",
                              "order_url": "https://example.ir/order/1"}
    # Persian digits and thousands separators
    assert (sheet.plans[1]["vcpu"], sheet.plans[1]["monthly_toman"], sheet.plans[1]["disk_type"]) == ("2", "1200000", "nvme")


def test_columns_are_found_by_their_words_in_any_order_and_under_a_title_row():
    data = xlsx([[1200000, "Cloud-2", 4, 2, 50]], headers=["Price", "Plan name", "RAM", "CPU cores", "Disk"],
                title_row=True)
    sheet = read(data, "prices.xlsx", "unlimited")
    assert sheet.errors == [] and sheet.plans[0]["vcpu"] == "2" and sheet.plans[0]["ram_gb"] == "4"


def test_every_mistake_comes_with_its_row_and_column():
    data = xlsx([["A", 1, 2, 25, "SSD", 650000],
                 ["A", 0, 2, 25, "floppy", "free"],
                 ["", 1, 2, 25, None, 650000, None, None, "example.ir"]])
    sheet = read(data, "prices.xlsx", "unlimited")
    got = {(e.row, e.column) for e in sheet.errors}
    assert {(3, "name"), (3, "vcpu"), (3, "disk_type"), (3, "monthly_toman"), (4, "name"), (4, "order_url")} <= got
    assert [p["name"] for p in sheet.plans] == ["A"]
    assert all(e.message_fa and e.message_en for e in sheet.errors)


def test_a_quota_needs_each_plans_traffic_and_unlimited_ignores_it():
    data = xlsx([["Cloud-1", 1, 2, 25, None, 650000, 1000], ["Cloud-2", 2, 4, 50, None, 1200000, None]])
    quota = read(data, "prices.xlsx", "quota_download")
    assert [(e.row, e.column) for e in quota.errors] == [(3, "traffic_gb")]
    unlimited = read(data, "prices.xlsx", "unlimited")
    assert unlimited.errors == [] and {p["traffic_gb"] for p in unlimited.plans} == {None}
    assert any("ignored" in w.message_en for w in unlimited.warnings)


def test_a_price_that_looks_like_thousands_of_toman_is_a_warning():
    sheet = read(xlsx([["Cloud-1", 1, 2, 25, None, 650]]), "prices.xlsx", "unlimited")
    assert sheet.errors == [] and [(w.row, w.column) for w in sheet.warnings] == [(2, "monthly_toman")]


def test_csv_in_utf8_reads_like_xlsx():
    text = "نام پلن,هسته,حافظه,دیسک,قیمت ماهانه\nCloud-1,1,2,25,650000\n"
    sheet = read(text.encode("utf-8-sig"), "prices.csv", "unlimited")
    assert sheet.errors == [] and sheet.plans[0]["name"] == "Cloud-1"


@pytest.mark.parametrize("data,name", [(b"not a sheet", "prices.xlsx"), (b"%PDF-1.4", "prices.pdf"),
                                       (b"a,b\n1,2\n", "prices.csv")])
def test_a_file_that_isnt_the_template_is_unreadable(data, name):
    with pytest.raises(Unreadable):
        read(data, name, "unlimited")


def test_the_form_is_checked_with_both_languages_and_a_provider_id_suggested():
    with pytest.raises(FormError) as exc:
        validate({"company": {"name_fa": "", "website": "nope"}, "contact": {"email": "x"}, "terms": {}})
    fields = {e["field"] for e in exc.value.errors}
    assert {"company.name_fa", "company.name_en", "company.website", "contact.name", "contact.email",
            "terms.traffic_mode", "terms.vat_included"} <= fields
    form = validate({"company": {"name_fa": "نمونه", "name_en": "Example Host", "website": "www.example.co.ir"},
                     "contact": {"name": "Ali", "email": "Sales@Example.co.ir"},
                     "terms": {"cpu": "dedicated", "traffic_mode": "unlimited", "ipv4_included": "۱",
                               "vat_included": False}})
    assert form["company"]["website"] == "https://www.example.co.ir" and form["contact"]["email"] == "sales@example.co.ir"
    assert form["terms"]["ipv4_included"] == 1 and suggest_provider_id(form["company"]) == "example"
    assert email_matches_website(form)
