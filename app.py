"""The website: python -m uvicorn app:app --port 8001 --reload, then open http://127.0.0.1:8001

Pages:
    /                  overview, for all time or one year (?year=2025)
    /artists/          top 50 artists        /tracks/   top 50 tracks
    /artist/<name>/    one artist: minutes by month, top tracks and albums
    /track/?artist=&name=, /album/?artist=&name=     one song, one album
    /wrapped/<year>/   a year in review, for any year         /eras/   your #1 artist and song every month
    /repeat/           binges and your weekly #1s             /rediscover/   songs you used to love
    /skips/            what you skip                          /search/?q=    find an artist, song or album
    /how/              how to get and import your data download
"""

from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import pandas as pd

import charts
import insights
import stats
from config import ROOT, TIMEZONE
from db import connect

app = FastAPI(title="Listening stats")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(directory=ROOT / "templates")
templates.env.globals["artist_url"] = lambda name: f"/artist/{quote(name, safe='')}/"
templates.env.globals["track_url"] = lambda artist, name: f"/track/?artist={quote(artist, safe='')}&name={quote(name, safe='')}"
templates.env.globals["album_url"] = lambda artist, name: f"/album/?artist={quote(artist, safe='')}&name={quote(name, safe='')}"
templates.env.globals["hour_label"] = insights.hour_label
templates.env.globals["asset_v"] = str(int(max((ROOT / "static" / f).stat().st_mtime for f in ("style.css", "chart.js"))))
templates.env.filters["minutes"] = charts.fmt_minutes
templates.env.filters["thousands"] = lambda n: f"{n:,}"
templates.env.filters["day"] = lambda d: f"{d:%a %-d %b %Y}" if d is not None else ""

_cache: dict = {}


def plays():
    """All plays, reloaded when the database changes (after an import)."""
    conn = connect()
    stamp = conn.execute("SELECT COUNT(*), MAX(rowid) FROM plays").fetchone()
    if _cache.get("stamp") != stamp:
        _cache.clear()
        _cache.update(stamp=stamp, df=stats.load(conn))
    conn.close()
    return _cache["df"]


def memo(key: str, make):
    """A whole-history result, kept until the next import."""
    df = plays()
    if key not in _cache:
        _cache[key] = make(df)
    return _cache[key]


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
        "chart": charts.bar_chart(stats.by_period(part, year)), "chart_by": stats.period_unit(part, year),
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


@app.get("/track/", response_class=HTMLResponse)
def track(request: Request, artist: str, name: str):
    t = insights.track_summary(plays(), artist, name)
    if t is None:
        raise HTTPException(status_code=404)
    return page(request, "track.html", {"active": "tracks", "hide_years": True, "t": t,
                                        "chart": charts.bar_chart(t["by_month"], max_labels=12)})


@app.get("/album/", response_class=HTMLResponse)
def album(request: Request, artist: str, name: str):
    a = insights.album_summary(plays(), artist, name)
    if a is None:
        raise HTTPException(status_code=404)
    return page(request, "album.html", {"active": "artists", "hide_years": True, "al": a,
                                        "chart": charts.bar_chart(a["by_month"], max_labels=12)})


@app.get("/wrapped/", response_class=HTMLResponse)
def wrapped_index(request: Request):
    df = plays()
    if df.empty:
        return page(request, "empty.html", {"active": "wrapped"})
    cards = [{"year": y, **stats.totals(df[df["year"] == y]), "top": (stats.top_artists(df[df["year"] == y], 1) or [{}])[0].get("name")}
             for y in stats.years(df)]
    return page(request, "wrapped_index.html", {"active": "wrapped", "cards": cards})


@app.get("/wrapped/{year}/", response_class=HTMLResponse)
def wrapped(request: Request, year: int):
    w = insights.wrapped(plays(), year)
    if w is None:
        raise HTTPException(status_code=404)
    years = stats.years(plays())
    return page(request, "wrapped.html", {"active": "wrapped", "w": w, "prev": year - 1 if year - 1 in years else None,
                                          "next": year + 1 if year + 1 in years else None})


@app.get("/eras/", response_class=HTMLResponse)
def eras(request: Request):
    return page(request, "eras.html", {"active": "eras", "e": memo("eras", insights.eras)})


@app.get("/repeat/", response_class=HTMLResponse)
def repeat(request: Request):
    return page(request, "repeat.html", {"active": "repeat", "r": memo("repeat", insights.on_repeat)})


@app.get("/rediscover/", response_class=HTMLResponse)
def rediscover(request: Request):
    return page(request, "rediscover.html", {"active": "rediscover", "r": memo("rediscover", insights.rediscover)})


@app.get("/skips/", response_class=HTMLResponse)
def skips(request: Request):
    return page(request, "skips.html", {"active": "skips", "s": memo("skips", insights.skips)})


@app.get("/on-this-day/", response_class=HTMLResponse)
def on_this_day(request: Request, date: str = "", surprise: int = 0):
    """date is MM-DD; without it, today. surprise=1 picks a random day that has memories."""
    import random
    from datetime import date as Date, timedelta
    df = plays()
    today = pd.Timestamp.now(tz=TIMEZONE).date() if not df.empty else Date.today()
    if surprise:
        days = memo("memory_days", insights.days_with_memories)
        if days:
            m, d = random.choice(days)
            return RedirectResponse(f"/on-this-day/?date={m:02d}-{d:02d}", status_code=302)
    try:
        m, d = (int(x) for x in date.split("-")) if date else (today.month, today.day)
        shown = Date(2000, m, d)                        # a leap year, so 02-29 is allowed
    except ValueError:
        raise HTTPException(status_code=404)
    r = insights.on_this_day(df, m, d, memo("first_heard", insights.first_heard), today=today) if not df.empty else {"memories": []}
    step = lambda k: (shown + timedelta(days=k)).strftime("%m-%d")
    return page(request, "on_this_day.html", {"active": "otd", "r": r, "label": shown.strftime("%B %-d"),
                                              "is_today": (m, d) == (today.month, today.day),
                                              "prev": step(-1), "next": step(1), "value": shown.strftime("%m-%d")})


@app.get("/search/", response_class=HTMLResponse)
def search(request: Request, q: str = ""):
    return page(request, "search.html", {"active": "search", "q": q, "r": insights.search(plays(), q)})


@app.get("/how/", response_class=HTMLResponse)
def how(request: Request):
    conn = connect()
    imports = conn.execute("SELECT file, imported_at, plays_read, plays_added FROM imports ORDER BY rowid DESC LIMIT 20").fetchall()
    conn.close()
    return page(request, "how.html", {"active": "how", "imports": imports, "timezone": TIMEZONE})


@app.exception_handler(404)
def not_found(request: Request, exc):
    return templates.TemplateResponse(request, "missing.html", {"years": [], "active": None}, status_code=404)
