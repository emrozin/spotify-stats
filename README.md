# Listening stats

A small web app that turns your Spotify listening history into stats: hours listened, top artists and tracks (all time or by year), listening by month, what hours and days you listen, your longest streak, skips, shuffle and devices, artists new to you each year, and a page for every artist with how your listening to them changed month by month.

It reads Spotify's **data download** (the "Extended streaming history" you can request from your account), so it covers every play since you made your account, not just the last 50 the API remembers. It runs only on your computer, and your history stays in a local SQLite database.

## Setup

Requires Python 3.11+.

```bash
cd spotify-stats
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
```

## Getting your history

1. On spotify.com, open your profile, then **Account**, **Privacy settings**, **Download your data**.
2. Tick **Extended streaming history** and request it, then click the link in the confirmation email. Spotify emails a zip when it's ready: usually within a few days, up to 30.
3. Import it (the zip or the unzipped folder):

```bash
python -m import_history ~/Downloads/my_spotify_data.zip
```

To refresh later, request a new download and import it the same way: plays already saved are skipped, so only new ones are added.

No download yet? Try it with made-up history:

```bash
python -m sample_data                  # writes data/sample/
python -m import_history data/sample
```

(Delete `data/listening.db` before importing your real history so the made-up plays don't mix in.)

## Running it

```bash
python -m uvicorn app:app --port 8001 --reload
```

Then open http://127.0.0.1:8001. Port 8001 keeps it out of the way of the sports site on 8000. Settings (port, time zone) can go in a `.env` file: see `.env.example`.

## How it counts

- **Music only.** Podcasts, audiobooks and videos in the download are skipped.
- **Streams** are plays of 30 seconds or more, the way Spotify counts them. **Time listened** includes every play.
- **Times** are in your time zone (`TIMEZONE`, New York by default), so "when you listen" and streaks follow your days, not UTC's.
- **Both kinds of download.** The "Account data" download has a basic history of the last year (no albums, skips or devices). If you import both, the basic one only adds plays after the extended one ends, so nothing is counted twice.

## Project structure

```
app.py              The web pages (FastAPI and Jinja templates)
import_history.py   Reads Spotify's data download (zip, folder or file) into the database
stats.py            The stats: totals, top lists, by month, heatmap, streaks, habits, new artists
charts.py           SVG bar charts, drawn on the server
sample_data.py      Made-up history in the download's format, for trying the app
db.py, schema.sql   The SQLite database (data/listening.db)
config.py           Settings (.env)
templates/, static/ Page templates and styles
tests/              pytest tests on made-up data
```
