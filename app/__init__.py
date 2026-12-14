"""A small business dashboard: upload a sales file, see the numbers.

The page is server-rendered, the chart is hand-written SVG, and the figures are
computed from the uploaded rows with SQL. No JavaScript library, no external
service, no build step.
"""

import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from flask import Flask, current_app, flash, g, redirect, render_template, request, url_for

from .sales import parse_sales_file

SCHEMA = """
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sold_on TEXT NOT NULL,
    product TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price_cents INTEGER NOT NULL,
    channel TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_sales_date ON sales(sold_on);
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


def date_range(db):
    row = db.execute("SELECT MIN(sold_on) AS first, MAX(sold_on) AS last FROM sales").fetchone()
    return row["first"], row["last"]


def summary(db, start, end):
    params = {"start": start, "end": end}
    totals = db.execute(
        "SELECT COUNT(*) AS orders, COALESCE(SUM(quantity), 0) AS units, "
        "COALESCE(SUM(quantity * unit_price_cents), 0) AS revenue "
        "FROM sales WHERE sold_on BETWEEN :start AND :end",
        params,
    ).fetchone()
    average = totals["revenue"] / totals["orders"] if totals["orders"] else 0
    return {
        "orders": totals["orders"],
        "units": totals["units"],
        "revenue_cents": totals["revenue"],
        "average_cents": int(round(average)),
    }


def daily_series(db, start, end):
    rows = db.execute(
        "SELECT sold_on, SUM(quantity * unit_price_cents) AS revenue "
        "FROM sales WHERE sold_on BETWEEN ? AND ? GROUP BY sold_on ORDER BY sold_on",
        (start, end),
    ).fetchall()
    return [(row["sold_on"], row["revenue"]) for row in rows]


def top_products(db, start, end, limit=5):
    return db.execute(
        "SELECT product, SUM(quantity) AS units, SUM(quantity * unit_price_cents) AS revenue "
        "FROM sales WHERE sold_on BETWEEN ? AND ? GROUP BY product "
        "ORDER BY revenue DESC LIMIT ?",
        (start, end, limit),
    ).fetchall()


def by_channel(db, start, end):
    return db.execute(
        "SELECT COALESCE(NULLIF(channel, ''), 'unknown') AS channel, "
        "SUM(quantity * unit_price_cents) AS revenue "
        "FROM sales WHERE sold_on BETWEEN ? AND ? GROUP BY channel ORDER BY revenue DESC",
        (start, end),
    ).fetchall()


def chart_points(series, width=720, height=220, padding=28):
    """Turn (date, revenue) pairs into an SVG polyline and its labels."""
    if not series:
        return {"points": "", "area": "", "labels": [], "max": 0, "width": width, "height": height}
    values = [value for _, value in series]
    peak = max(values) or 1
    step = (width - 2 * padding) / max(len(series) - 1, 1)
    points = []
    for index, (_, value) in enumerate(series):
        x = padding + index * step
        y = height - padding - (value / peak) * (height - 2 * padding)
        points.append(f"{x:.1f},{y:.1f}")
    area = f"{padding},{height - padding} " + " ".join(points) + f" {padding + step * (len(series) - 1):.1f},{height - padding}"
    labels = [series[0][0], series[len(series) // 2][0], series[-1][0]] if len(series) > 2 else [s[0] for s in series]
    return {
        "points": " ".join(points),
        "area": area,
        "labels": labels,
        "max": peak,
        "width": width,
        "height": height,
    }


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "demo-key-not-for-production"),
        DATABASE=os.environ.get("DATABASE", str(Path(app.instance_path) / "sales.sqlite")),
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.instance_path, exist_ok=True)

    with app.app_context():
        get_db().executescript(SCHEMA)
        get_db().commit()

    @app.get("/")
    def dashboard():
        db = get_db()
        first, last = date_range(db)
        if first is None:
            return render_template("empty.html")

        end = request.args.get("end") or last
        start = request.args.get("start") or (
            date.fromisoformat(end) - timedelta(days=29)
        ).isoformat()
        series = daily_series(db, start, end)
        return render_template(
            "dashboard.html",
            start=start,
            end=end,
            first=first,
            last=last,
            summary=summary(db, start, end),
            series=series,
            chart=chart_points(series),
            top=top_products(db, start, end),
            channels=by_channel(db, start, end),
        )

    @app.post("/upload")
    def upload():
        upload_file = request.files.get("file")
        if upload_file is None or not upload_file.filename:
            flash("Choose a CSV or Excel file first.", "error")
            return redirect(url_for("dashboard"))
        try:
            rows, skipped = parse_sales_file(upload_file.filename, upload_file.read())
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("dashboard"))
        if not rows:
            flash("No usable rows in that file.", "error")
            return redirect(url_for("dashboard"))
        db = get_db()
        db.execute("DELETE FROM sales")
        db.executemany(
            "INSERT INTO sales (sold_on, product, quantity, unit_price_cents, channel) "
            "VALUES (:sold_on, :product, :quantity, :unit_price_cents, :channel)",
            rows,
        )
        db.commit()
        flash(f"Loaded {len(rows)} rows, skipped {skipped}.", "success")
        return redirect(url_for("dashboard"))

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5008)
