"""The website: python -m uvicorn app:app --port 8001 --reload, then open http://127.0.0.1:8001

Pages:
    /                  overview, for all time or one year (?year=2025)
    /artists/          top 50 artists        /tracks/   top 50 tracks
    /artist/<name>/    one artist: minutes by month, top tracks and albums
    /how/              how to get and import your data download
"""

from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import charts
import stats
from config import ROOT, TIMEZONE
from db import connect

app = FastAPI(title="Listening stats")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(directory=ROOT / "templates")
templates.env.globals["artist_url"] = lambda name: f"/artist/{quote(name, safe='')}/"
templates.env.filters["minutes"] = charts.fmt_minutes
templates.env.filters["thousands"] = lambda n: f"{n:,}"
templates.env.filters["day"] = lambda d: f"{d:%a %-d %b %Y}" if d is not None else ""

_cache: dict = {}


def plays():
    """All plays, reloaded when the database changes (after an import)."""
    conn = connect()
    stamp = conn.execute("SELECT COUNT(*), MAX(rowid) FROM plays").fetchone()
    if _cache.get("stamp") != stamp:
        _cache.update(stamp=stamp, df=stats.load(conn))
    conn.close()
    return _cache["df"]


def pick_year(df, year: int | None) -> int | None:
    if year is not None and year not in stats.years(df):
        raise HTTPException(status_code=404)
    return year


def page(request: Request, name: str, context: dict):
    df = plays()
    return templates.TemplateResponse(request, name, {"years": stats.years(df), "has_data": not df.empty, **context})


@app.get("/", response_class=HTMLResponse)
def overview(request: Request, year: int | None = None):
    df = plays()
    if df.empty:
        return page(request, "empty.html", {"active": "overview"})
    year = pick_year(df, year)
    part = stats.in_period(df, year)
    return page(request, "overview.html", {
        "active": "overview", "year": year, "totals": stats.totals(part),
        "chart": charts.bar_chart(stats.by_period(part, year)), "chart_by": "month" if year else "year",
        "artists": stats.top_artists(part, 10), "tracks": stats.top_tracks(part, 10), "albums": stats.top_albums(part, 5),
        "heatmap": stats.heatmap(part), "streaks": stats.streaks(part), "habits": stats.habits(part),
        "new_artists": stats.new_artists(df, part) if year and year != min(stats.years(df)) else []})


@app.get("/artists/", response_class=HTMLResponse)
def artists(request: Request, year: int | None = None):
    df = plays()
    year = pick_year(df, year)
    return page(request, "list.html", {"active": "artists", "year": year, "kind": "artists",
                                       "rows": stats.top_artists(stats.in_period(df, year), 50)})


@app.get("/tracks/", response_class=HTMLResponse)
def tracks(request: Request, year: int | None = None):
    df = plays()
    year = pick_year(df, year)
    return page(request, "list.html", {"active": "tracks", "year": year, "kind": "tracks",
                                       "rows": stats.top_tracks(stats.in_period(df, year), 50)})


@app.get("/artist/{name}/", response_class=HTMLResponse)
def artist(request: Request, name: str):
    summary = stats.artist_summary(plays(), name)
    if summary is None:
        raise HTTPException(status_code=404)
    return page(request, "artist.html", {"active": "artists", "hide_years": True, "a": summary, "chart": charts.bar_chart(summary["by_month"], max_labels=12)})


@app.get("/how/", response_class=HTMLResponse)
def how(request: Request):
    conn = connect()
    imports = conn.execute("SELECT file, imported_at, plays_read, plays_added FROM imports ORDER BY rowid DESC LIMIT 20").fetchall()
    conn.close()
    return page(request, "how.html", {"active": "how", "imports": imports, "timezone": TIMEZONE})


@app.exception_handler(404)
def not_found(request: Request, exc):
    return templates.TemplateResponse(request, "missing.html", {"years": [], "active": None}, status_code=404)
