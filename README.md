# Small business dashboard

Upload a sales sheet, see the numbers: revenue, orders, average order, units,
revenue by day, best sellers and where the money came from — with a date range
you choose. Server-rendered, no JavaScript library, no external service, no
build step.

## What it does

- **Upload** a CSV or Excel file with date, product, quantity and price columns
  (English or Arabic headers). A channel column is used if present.
- **Dashboard** at `/`: four headline figures, a revenue-by-day chart drawn as
  inline SVG, the best sellers by revenue, and revenue by channel.
- **Date range**: pick any start and end inside the uploaded data.
- **Rows it cannot read are skipped and counted**, never guessed. A file with a
  missing required column is refused with the column names it needs.
- Re-uploading replaces the whole data set, so the dashboard always shows one
  file's numbers rather than a silent mixture.

## What it does not do

- No logins and no per-user accounts: this is a one-person dashboard. Put it
  behind your host's basic auth or a private network before it holds real data.
- No live connection to a shop or POS. The data arrives as a file.
- No forecasting, no cohort analysis, no profit (costs are not in the file).
- One file at a time; there is no history of past uploads.
- Sample data is generated for the demo, not a real business's sales.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py            # http://127.0.0.1:5008
```

Then upload `data/sample_sales.csv` (60 days of generated sample sales) to see
the dashboard populated.

## Tests

```bash
PYTHONPATH=. pytest -q
```

8 tests: the empty state, upload then the figures, the average order, the date
filter, skipped rows reported, a missing column refused, an Excel file
accepted, and the parser's own output.

## Layout

```
app/__init__.py        app factory, SQL aggregation, SVG chart points
app/sales.py           CSV/Excel parsing and validation
app/templates/dashboard.html
app/templates/empty.html
data/sample_sales.csv  generated sample data for the demo
tests/test_dashboard.py
```
