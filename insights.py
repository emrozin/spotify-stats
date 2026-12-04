"""The deeper pages: Wrapped for any year, eras, on repeat, rediscover, search, track and album pages,
and skips. Everything works from the plays DataFrame that stats.load() returns.

Conventions (the same as stats.py): a stream is a play of 30 seconds or more; songs are ranked by
streams and artists and albums by minutes; times are in your time zone.
"""

import pandas as pd

import stats

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def streams(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["stream"]]


def change(now: float, before: float) -> int | None:
    """Percent change, or None without a year before to compare with."""
    return round(100 * (now - before) / before) if before else None


# ---------------------------------------------------------------- Wrapped

def wrapped(df: pd.DataFrame, year: int) -> dict | None:
    part = df[df["year"] == year]
    if part.empty:
        return None
    before = df[df["year"] == year - 1]
    t, b = stats.totals(part), stats.totals(before)
    s = streams(part)
    monthly = []
    for m in range(1, 13):
        month = s[s["when"].dt.month == m]
        if month.empty:
            monthly.append({"month": MONTHS[m - 1], "track": None})
            continue
        top = month.groupby(["artist", "track"]).size().sort_values(ascending=False)
        (artist, track), n = top.index[0], int(top.iloc[0])
        monthly.append({"month": MONTHS[m - 1], "track": track, "artist": artist, "streams": n})
    # the song you played most in a single day
    per_day = s.groupby(["day", "artist", "track"]).size().sort_values(ascending=False)
    repeat = None
    if len(per_day):
        (day, artist, track), n = per_day.index[0], int(per_day.iloc[0])
        repeat = {"day": day, "artist": artist, "track": track, "streams": n}
    hours = part.groupby("hour")["minutes"].sum()
    month_minutes = part.groupby(part["when"].dt.month)["minutes"].sum().reindex(range(1, 13), fill_value=0)
    hour_minutes = hours.reindex(range(24), fill_value=0)
    first_heard = streams(df).groupby("artist")["when"].min()
    in_year = streams(part).groupby("artist").size()
    fresh = [a for a in first_heard[first_heard.dt.year == year].index if in_year.get(a, 0) >= 3]   # 3+ streams, as on the overview
    discovery = part[part["artist"].isin(fresh)]["minutes"].sum() / part["minutes"].sum() if part["minutes"].sum() else 0
    artists = stats.top_artists(part, 5)
    return {"year": year, "totals": t, "minutes_change": change(t["minutes"], b["minutes"]) if not before.empty else None,
            "artists": artists, "tracks": stats.top_tracks(part, 5), "albums": stats.top_albums(part, 3),
            "top_artist_share": round(100 * artists[0]["minutes"] / t["minutes"]) if artists and t["minutes"] else None,
            "monthly": monthly, "repeat": repeat, "new_artists": stats.new_artists(df, part, 6),
            "new_count": int(len(fresh)), "discovery": round(100 * discovery),
            "peak_hour": int(hours.idxmax()) if len(hours) else None,
            "month_bars": [{"month": MONTHS[m - 1], "minutes": int(round(v)), "share": v / (month_minutes.max() or 1)}
                           for m, v in month_minutes.items()],
            "hour_bars": [{"hour": h, "share": v / (hour_minutes.max() or 1)} for h, v in hour_minutes.items()],
            "streak": stats.streaks(part), "habits": stats.habits(part),
            "first_year": year == min(stats.years(df)), "partial": partial_year(df, year)}


def partial_year(df: pd.DataFrame, year: int) -> str | None:
    """'starts' / 'ends' when the history doesn't cover the whole year."""
    first, last = df["when"].min(), df["when"].max()
    if first.year == year and (first.month, first.day) > (1, 7):
        return f"starts {first:%-d %B}"
    if last.year == year and (last.month, last.day) < (12, 24):
        return f"ends {last:%-d %B}"
    return None


def hour_label(h: int | None) -> str:
    if h is None:
        return ""
    return f"{(h % 12) or 12} {'am' if h < 12 else 'pm'}"


# ---------------------------------------------------------------- eras

ERA_COLORS = 6      # categorical colors on the eras grid; every cell also shows the artist's name

def eras(df: pd.DataFrame) -> dict:
    """Your top artist (by minutes) and song (by streams) every month, and the longest reigns."""
    if df.empty:
        return {"years": [], "reigns": []}
    by_artist = df.groupby(["month", "artist"])["minutes"].sum()
    top_artist = by_artist.groupby(level=0).idxmax().map(lambda x: x[1])
    artist_minutes = by_artist.groupby(level=0).max()
    month_minutes = df.groupby("month")["minutes"].sum()
    s = streams(df)
    by_song = s.groupby(["month", "artist", "track"]).size()
    top_song = by_song.groupby(level=0).idxmax()
    months = pd.period_range(df["month"].min(), df["month"].max(), freq="M").strftime("%Y-%m")
    years = {}
    for m in months:
        y, mo = int(m[:4]), int(m[5:])
        cell = {"month": MONTHS[mo - 1], "key": m}
        if m in top_artist.index:
            song = top_song.get(m)
            cell.update(artist=top_artist[m], share=round(100 * artist_minutes[m] / month_minutes[m]),
                        song=song[2] if song else None, song_artist=song[1] if song else None)
        years.setdefault(y, [None] * 12)[mo - 1] = cell
    # reigns: months in a row with the same #1 artist
    reigns, run = [], None
    for m in months:
        a = top_artist.get(m)
        if run and a == run["artist"]:
            run["months"] += 1
            run["to"] = m
        else:
            if run:
                reigns.append(run)
            run = {"artist": a, "months": 1, "from": m, "to": m} if a else None
    if run:
        reigns.append(run)
    reigns = sorted((r for r in reigns if r["months"] >= 2), key=lambda r: (-r["months"], r["from"]))[:10]
    crowns = top_artist.value_counts().head(10)
    # the artists who were #1 most often get a color each (ERA_COLORS slots); everyone else is neutral
    colored = {a: k + 1 for k, a in enumerate(crowns.index[:ERA_COLORS])}
    for cells in years.values():
        for c in cells:
            if c and c.get("artist"):
                c["slot"] = colored.get(c["artist"], 0)
    return {"years": [{"year": y, "cells": cells} for y, cells in sorted(years.items(), reverse=True)],
            "legend": [{"artist": a, "slot": k, "months": int(crowns[a])} for a, k in colored.items()],
            "reigns": [{**r, "from": month_label(r["from"]), "to": month_label(r["to"])} for r in reigns],
            "crowns": [{"artist": a, "months": int(n)} for a, n in crowns.items()]}


def month_label(m: str) -> str:
    return f"{MONTHS[int(m[5:]) - 1]} {m[:4]}"


# ---------------------------------------------------------------- on repeat

def on_repeat(df: pd.DataFrame, n: int = 15) -> dict:
    """Biggest one-day and one-week binges of a single song, and your weekly #1s."""
    s = streams(df)
    if s.empty:
        return {"days": [], "weeks": [], "number_ones": [], "chart": []}
    days = s.groupby(["day", "artist", "track"]).size().sort_values(ascending=False).head(n)
    week = s["when"].dt.tz_localize(None).dt.to_period("W-SUN")
    weeks = s.groupby([week, "artist", "track"]).size().sort_values(ascending=False)
    best_weeks = weeks.head(n)
    # each week's #1 song (ties go to the song with more minutes that week)
    minutes = s.groupby([week, "artist", "track"])["minutes"].sum()
    table = pd.DataFrame({"streams": weeks, "minutes": minutes.reindex(weeks.index)}).reset_index()
    table.columns = ["week", "artist", "track", "streams", "minutes"]
    ones = table.sort_values(["week", "streams", "minutes"], ascending=[True, False, False]).drop_duplicates("week")
    ones = ones[ones["streams"] >= 3]
    counts = ones.groupby(["artist", "track"]).agg(weeks=("week", "size"), first=("week", "min"), last=("week", "max"))
    counts = counts.sort_values(["weeks", "first"], ascending=[False, True]).head(n)
    recent = ones.sort_values("week", ascending=False).head(12)
    return {
        "days": [{"day": d, "artist": a, "track": t, "streams": int(v)} for (d, a, t), v in days.items()],
        "weeks": [{"week": week_label(w), "artist": a, "track": t, "streams": int(v)} for (w, a, t), v in best_weeks.items()],
        "number_ones": [{"artist": a, "track": t, "weeks": int(r.weeks), "first": week_label(r.first), "last": week_label(r.last)}
                        for (a, t), r in counts.iterrows()],
        "chart": [{"week": week_label(r.week), "artist": r.artist, "track": r.track, "streams": int(r.streams)} for r in recent.itertuples()],
        "weeks_counted": int(len(ones))}


def week_label(period) -> str:
    start = period.start_time
    return f"week of {start:%-d %b %Y}"


# ---------------------------------------------------------------- rediscover

def rediscover(df: pd.DataFrame, min_streams: int = 15, away_days: int = 365, n: int = 40) -> dict:
    """Songs and artists you played a lot that you haven't played for at least away_days."""
    s = streams(df)
    if s.empty:
        return {"tracks": [], "artists": [], "since": None}
    end = df["when"].max()
    cutoff = end - pd.Timedelta(days=away_days)
    g = s.groupby(["artist", "track"]).agg(streams=("stream", "size"), last=("when", "max"), first=("when", "min"))
    peak = s.groupby(["artist", "track", "year"]).size().reset_index(name="n").sort_values("n", ascending=False).drop_duplicates(["artist", "track"])
    g = g.join(peak.set_index(["artist", "track"])["year"].rename("peak_year"))
    gone = g[(g["streams"] >= min_streams) & (g["last"] < cutoff)].sort_values("streams", ascending=False).head(n)
    a = df.groupby("artist").agg(minutes=("minutes", "sum"), last=("when", "max"))
    gone_artists = a[(a["minutes"] >= 300) & (a["last"] < cutoff)].sort_values("minutes", ascending=False).head(20)
    return {"since": cutoff, "end": end,
            "tracks": [{"artist": ar, "track": t, "streams": int(r.streams), "last": r["last"], "peak_year": int(r.peak_year)}
                       for (ar, t), r in gone.iterrows()],
            "artists": [{"name": ar, "minutes": int(round(r.minutes)), "last": r["last"]} for ar, r in gone_artists.iterrows()]}


# ---------------------------------------------------------------- on this day

def first_heard(df: pd.DataFrame) -> pd.Series:
    """The day each song was first streamed, indexed by (artist, track)."""
    return streams(df).groupby(["artist", "track"])["day"].min()


def on_this_day(df: pd.DataFrame, month: int, day: int, first: pd.Series | None = None, n: int = 5, today=None) -> dict:
    """A memory for every past year: what you played on this calendar day (month, day) that year.
    Per year: minutes, the most-played songs and artist, the first and last song of the day, and the
    songs you heard for the first time that day."""
    if df.empty:
        return {"memories": [], "month": month, "day": day}
    first = first_heard(df) if first is None else first
    when = df["when"]
    part = df[(when.dt.month == month) & (when.dt.day == day)]
    today = today or pd.Timestamp.now(tz=df["when"].dt.tz).date()
    memories = []
    for year, p in sorted(part.groupby("year"), key=lambda x: -x[0]):
        s = streams(p)
        if s.empty:
            continue
        songs = s.groupby(["artist", "track"]).agg(plays=("stream", "size"), first=("when", "min")).sort_values(["plays", "first"], ascending=[False, True])
        artists = p.groupby("artist")["minutes"].sum().sort_values(ascending=False)
        day_date = s["day"].iloc[0]
        new = [k for k in songs.index if first.get(k) == day_date]
        opener, closer = s.iloc[0], s.iloc[-1]
        memories.append({
            "year": int(year), "ago": int(today.year - year - ((today.month, today.day) < (month, day))),
            "date": day_date, "minutes": int(round(p["minutes"].sum())), "streams": int(len(s)),
            "songs": [{"artist": a, "track": t, "plays": int(r.plays)} for (a, t), r in songs.head(n).iterrows()],
            "top_artist": artists.index[0], "top_artist_minutes": int(round(artists.iloc[0])),
            "opener": {"artist": opener.artist, "track": opener.track, "when": opener.when},
            "closer": {"artist": closer.artist, "track": closer.track, "when": closer.when},
            "new": [{"artist": a, "track": t} for a, t in new[:n]], "new_count": len(new)})
    return {"memories": memories, "month": month, "day": day}


def days_with_memories(df: pd.DataFrame) -> list[tuple[int, int]]:
    """Every calendar (month, day) with at least one stream in some year: for "Surprise me"."""
    s = streams(df)
    return sorted(set(zip(s["when"].dt.month, s["when"].dt.day)))


# ---------------------------------------------------------------- search

def search(df: pd.DataFrame, q: str, n: int = 20) -> dict:
    q = (q or "").strip().lower()
    if len(q) < 2 or df.empty:
        return {"artists": [], "tracks": [], "albums": []}
    a = df[df["artist"].str.lower().str.contains(q, regex=False, na=False)]
    t = df[df["track"].str.lower().str.contains(q, regex=False, na=False)]
    al = df[df["album"].fillna("").str.lower().str.contains(q, regex=False)]
    return {"artists": stats.top_artists(a, n), "tracks": stats.top_tracks(t, n), "albums": stats.top_albums(al, n)}


# ---------------------------------------------------------------- track and album pages

def by_month(part: pd.DataFrame) -> list[dict]:
    g = part.groupby("month")["minutes"].sum()
    months = pd.period_range(part["month"].min(), part["month"].max(), freq="M").strftime("%Y-%m")
    return [{"label": pd.Timestamp(m + "-01").strftime("%b '%y"), "minutes": int(round(v))} for m, v in g.reindex(months, fill_value=0).items()]


def track_summary(df: pd.DataFrame, artist: str, track: str) -> dict | None:
    part = df[(df["artist"] == artist) & (df["track"] == track)]
    if part.empty:
        return None
    s = streams(part)
    ranks = streams(df).groupby(["artist", "track"]).size().rank(ascending=False, method="min")
    recorded = stats.skips_recorded(df)          # when Spotify started recording skips, across all plays
    since = recorded["when"].min() if len(recorded) else None
    skipped = part.loc[(part["when"] >= since) & part["skipped"].notna(), "skipped"] if since is not None else part["skipped"].iloc[0:0]
    hours = part.groupby("hour").size().reindex(range(24), fill_value=0)
    years = s.groupby("year").size()
    albums = part["album"].dropna()
    return {"artist": artist, "track": track, "album": albums.mode().iloc[0] if len(albums) else None,
            "streams": int(len(s)), "plays": int(len(part)), "minutes": int(round(part["minutes"].sum())),
            "rank": int(ranks.get((artist, track), 0)) or None, "days": int(part["day"].nunique()),
            "first": part["when"].min(), "last": part["when"].max(),
            "skip_rate": round(100 * skipped.mean()) if len(skipped) else None,
            "by_month": by_month(part), "best_year": int(years.idxmax()) if len(years) else None,
            "best_year_streams": int(years.max()) if len(years) else 0,
            "hours": [{"hour": h, "plays": int(v), "share": v / (hours.max() or 1)} for h, v in hours.items()],
            "peak_hour": hour_label(int(hours.idxmax())) if hours.max() else None}


def album_summary(df: pd.DataFrame, artist: str, album: str) -> dict | None:
    part = df[(df["artist"] == artist) & (df["album"] == album)]
    if part.empty:
        return None
    return {"artist": artist, "album": album, "totals": stats.totals(part), "tracks": stats.top_tracks(part, 50),
            "by_month": by_month(part), "first": part["when"].min(), "last": part["when"].max()}


# ---------------------------------------------------------------- skips

def skips(df: pd.DataFrame, min_plays: int = 15, n: int = 15) -> dict | None:
    """Skip rates (extended download only): most-skipped songs and artists, and how shuffle changes them."""
    part = stats.skips_recorded(df)
    if part.empty:
        return None
    rate = lambda x: round(100 * x["skipped"].mean())
    tr = part.groupby(["artist", "track"]).agg(plays=("skipped", "size"), rate=("skipped", "mean"))
    tr = tr[tr["plays"] >= min_plays]
    ar = part.groupby("artist").agg(plays=("skipped", "size"), rate=("skipped", "mean"))
    ar = ar[ar["plays"] >= 4 * min_plays]
    by_year = part.groupby("year")["skipped"].mean()
    out = {"overall": rate(part),
           "tracks": [{"artist": a, "track": t, "plays": int(r.plays), "rate": round(100 * r.rate)}
                      for (a, t), r in tr.sort_values(["rate", "plays"], ascending=False).head(n).iterrows()],
           "least": [{"artist": a, "track": t, "plays": int(r.plays), "rate": round(100 * r.rate)}
                     for (a, t), r in tr.sort_values(["rate", "plays"], ascending=[True, False]).head(n).iterrows()],
           "artists": [{"name": a, "plays": int(r.plays), "rate": round(100 * r.rate)}
                       for a, r in ar.sort_values("rate", ascending=False).head(n).iterrows()],
           "by_year": [{"label": str(y), "rate": round(100 * v)} for y, v in by_year.items()],
           "since": part["when"].min()}
    shuffled = part[part["shuffle"].notna()]
    if not shuffled.empty and shuffled["shuffle"].nunique() == 2:
        out["shuffle_on"] = rate(shuffled[shuffled["shuffle"] == 1])
        out["shuffle_off"] = rate(shuffled[shuffled["shuffle"] == 0])
    return out
