import io

import pytest
from openpyxl import Workbook

from app import create_app
from app.sales import parse_sales_file

CSV = (
    "date,product,quantity,unit price,channel\n"
    "2026-01-01,Sourdough loaf,2,35.00,walk-in\n"
    "2026-01-01,Flat white,1,45.00,walk-in\n"
    "2026-01-02,Sourdough loaf,3,35.00,whatsapp\n"
    "2026-01-03,Croissant,4,18.00,delivery\n"
)


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "sales.sqlite"),
                       "SECRET_KEY": "test"})


@pytest.fixture
def client(app):
    return app.test_client()


def load(client, payload=CSV, filename="sales.csv"):
    return client.post("/upload", data={"file": (io.BytesIO(payload.encode()), filename)},
                       content_type="multipart/form-data", follow_redirects=True)


def test_empty_state_asks_for_a_file(client):
    assert b"Upload a sales sheet" in client.get("/").data


def test_upload_then_dashboard_shows_the_numbers(client):
    load(client)
    page = client.get("/?start=2026-01-01&end=2026-01-03").data
    assert b"EGP 292.00" in page          # 2*35 + 45 + 3*35 + 4*18
    assert b"Sourdough loaf" in page
    assert b"walk-in" in page


def test_average_order_is_revenue_over_orders(client):
    load(client)
    page = client.get("/?start=2026-01-01&end=2026-01-03").data
    assert b"EGP 73.00" in page            # 292 / 4 rows


def test_date_filter_narrows_the_range(client):
    load(client)
    page = client.get("/?start=2026-01-02&end=2026-01-02").data
    assert b"EGP 105.00" in page           # only the 3 loaves
    assert b"Croissant" not in page


def test_bad_rows_are_skipped_and_reported(client):
    payload = CSV + "not-a-date,Broken,1,10.00,walk-in\n"
    response = load(client, payload)
    assert b"skipped 1" in response.data


def test_missing_columns_is_an_error(client):
    response = load(client, "date,product\n2026-01-01,Bread\n")
    assert b"Missing column" in response.data


def test_xlsx_is_accepted(client):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["date", "product", "quantity", "unit price"])
    sheet.append(["2026-02-01", "Bagel", 5, 12.5])
    buffer = io.BytesIO()
    workbook.save(buffer)
    response = client.post("/upload", data={"file": (io.BytesIO(buffer.getvalue()), "sales.xlsx")},
                           content_type="multipart/form-data", follow_redirects=True)
    assert b"Loaded 1 rows" in response.data
    assert b"Bagel" in client.get("/").data


def test_parse_sales_file_returns_clean_rows():
    rows, skipped = parse_sales_file("s.csv", CSV.encode())
    assert skipped == 0
    assert rows[0]["sold_on"] == "2026-01-01"
    assert rows[0]["unit_price_cents"] == 3500
