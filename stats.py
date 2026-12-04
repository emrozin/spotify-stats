"""Your listening stats, from the plays saved by import_history.py.

A play counts as a stream once it has played 30 seconds, the way Spotify counts streams; minutes
count every play, however short. Times are shown in your time zone (TIMEZONE in config.py).
"""

import pandas as pd

from config import MIN_STREAM_MS, TIMEZONE

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def load(conn, timezone: str = TIMEZONE) -> pd.DataFrame:
    """Every play, oldest first, with local time columns. If both kinds of download were imported,
    the basic one only adds plays after the extended one ends (they overlap otherwise)."""
    df = pd.read_sql("SELECT * FROM plays", conn)
    if df.empty:
        return df
    extended = df[df["source"] == "extended"]
    if not extended.empty:
        df = df[(df["source"] == "extended") | (df["played_at"] > extended["played_at"].max())]
    when = pd.to_datetime(df["played_at"]).dt.tz_localize("UTC").dt.tz_convert(timezone)
    df = df.assign(when=when, day=when.dt.date, year=when.dt.year, month=when.dt.strftime("%Y-%m"),
                   hour=when.dt.hour, weekday=when.dt.dayofweek, minutes=df["ms_played"] / 60000,
                   stream=df["ms_played"] >= MIN_STREAM_MS)
    return df.sort_values("when").reset_index(drop=True)


def years(df: pd.DataFrame) -> list[int]:
    return sorted(df["year"].unique().tolist(), reverse=True) if not df.empty else []


def in_period(df: pd.DataFrame, year: int | None) -> pd.DataFrame:
    return df if year is None else df[df["year"] == year]


def totals(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"minutes": 0, "hours": 0, "streams": 0, "artists": 0, "tracks": 0, "days": 0, "per_day": 0}
    days = df["day"].nunique()
    minutes = df["minutes"].sum()
    return {"minutes": int(round(minutes)), "hours": int(round(minutes / 60)), "streams": int(df["stream"].sum()),
            "artists": int(df["artist"].nunique()), "tracks": int(df.groupby(["artist", "track"]).ngroups), "days": int(days),
            "per_day": int(round(minutes / days)) if days else 0,
            "first": df["when"].min(), "last": df["when"].max()}


def top_artists(df: pd.DataFrame, n: int = 10) -> list[dict]:
    """By minutes listened, with streams."""
    if df.empty:
        return []
    g = df.groupby("artist").agg(minutes=("minutes", "sum"), streams=("stream", "sum"), tracks=("track", "nunique"))
    g = g.sort_values("minutes", ascending=False).head(n)
    top = g["minutes"].max()
    return [{"name": a, "minutes": int(round(r.minutes)), "streams": int(r.streams), "tracks": int(r.tracks),
             "share": r.minutes / top} for a, r in g.iterrows()]


def top_tracks(df: pd.DataFrame, n: int = 10) -> list[dict]:
    """By streams, then minutes."""
    if df.empty:
        return []
    g = df.groupby(["artist", "track"]).agg(streams=("stream", "sum"), minutes=("minutes", "sum"))
    g = g.sort_values(["streams", "minutes"], ascending=False).head(n)
    top = g["streams"].max() or 1
    return [{"artist": a, "name": t, "streams": int(r.streams), "minutes": int(round(r.minutes)), "share": r.streams / top}
            for (a, t), r in g.iterrows()]


def top_albums(df: pd.DataFrame, n: int = 5) -> list[dict]:
    part = df.dropna(subset=["album"]) if "album" in df else df.iloc[0:0]
    if part.empty:
        return []
    g = part.groupby(["artist", "album"])["minutes"].sum().sort_values(ascending=False).head(n)
    return [{"artist": a, "name": al, "minutes": int(round(m))} for (a, al), m in g.items()]


MONTHLY_UP_TO = 36     # all time is charted by month when the history is this many months or fewer


def months_spanned(df: pd.DataFrame) -> int:
    if df.empty:
        return 0
    first, last = df["when"].min(), df["when"].max()
    return (last.year - first.year) * 12 + last.month - first.month + 1


def period_unit(df: pd.DataFrame, year: int | None) -> str:
    """'month' for a single year or a short history (the basic download covers one year), else 'year'."""
    return "month" if year is not None or months_spanned(df) <= MONTHLY_UP_TO else "year"


def by_period(df: pd.DataFrame, year: int | None) -> list[dict]:
    """Minutes per month (a year, or all of a short history) or per year (all time), with no gaps."""
    if df.empty:
        return []
    if year is None and period_unit(df, year) == "month":
        g = df.groupby(df["when"].dt.to_period("M"))["minutes"].sum()
        g = g.reindex(pd.period_range(g.index.min(), g.index.max(), freq="M"), fill_value=0)
        return [{"label": p.strftime("%b %y").replace(" ", " \u2019"), "minutes": int(round(m))} for p, m in g.items()]
    if year is None:
        g = df.groupby("year")["minutes"].sum()
        g = g.reindex(range(int(g.index.min()), int(g.index.max()) + 1), fill_value=0)
        return [{"label": str(y), "minutes": int(round(m))} for y, m in g.items()]
    g = df.groupby(df["when"].dt.month)["minutes"].sum().reindex(range(1, 13), fill_value=0)
    return [{"label": pd.Timestamp(2000, m, 1).strftime("%b"), "minutes": int(round(v))} for m, v in g.items()]


def heatmap(df: pd.DataFrame) -> list[dict]:
    """Minutes for each weekday and hour: rows Mon-Sun, 24 cells each, with a 0-1 strength."""
    grid = df.groupby(["weekday", "hour"])["minutes"].sum().unstack(fill_value=0).reindex(index=range(7), columns=range(24), fill_value=0)
    top = grid.to_numpy().max() or 1
    return [{"day": WEEKDAYS[d], "cells": [{"hour": h, "minutes": int(round(grid.at[d, h])), "strength": round(grid.at[d, h] / top, 3)}
                                           for h in range(24)]} for d in range(7)]


def streaks(df: pd.DataFrame) -> dict:
    """Longest run of days in a row with at least one stream, and the run going into the last day."""
    days = sorted(set(df.loc[df["stream"], "day"])) if not df.empty else []
    if not days:
        return {"longest": 0, "longest_from": None, "longest_to": None, "latest": 0}
    best = run = 1
    best_end = start = days[0]
    best_start = days[0]
    for prev, cur in zip(days, days[1:]):
        if (cur - prev).days == 1:
            run += 1
        else:
            run, start = 1, cur
        if run > best:
            best, best_start, best_end = run, start, cur
    return {"longest": best, "longest_from": best_start, "longest_to": best_end, "latest": run}


def new_artists(df_all: pd.DataFrame, df: pd.DataFrame, n: int = 8) -> list[dict]:
    """Artists first heard in this period (with at least 3 streams in it), by minutes."""
    if df.empty:
        return []
    first = df_all[df_all["stream"]].groupby("artist")["when"].min()
    start = df["when"].min()
    fresh = first[first >= start].index
    part = df[df["artist"].isin(fresh)]
    g = part.groupby("artist").agg(minutes=("minutes", "sum"), streams=("stream", "sum"))
    g = g[g["streams"] >= 3].sort_values("minutes", ascending=False).head(n)
    return [{"name": a, "minutes": int(round(r.minutes)), "first": first[a]} for a, r in g.iterrows()]


def skips_recorded(df: pd.DataFrame) -> pd.DataFrame:
    """The plays whose skips Spotify recorded. Older downloads mark every play before Spotify started
    recording skips (around 2022) as not skipped, so plays before the first recorded skip don't count."""
    part = df[df["skipped"].notna()] if "skipped" in df else df.iloc[0:0]
    if part.empty or not (part["skipped"] == 1).any():
        return part.iloc[0:0]
    return part[part["when"] >= part.loc[part["skipped"] == 1, "when"].min()]


def habits(df: pd.DataFrame) -> dict:
    """Skips, shuffle and devices (extended download only), and the biggest day."""
    out = {"skip_rate": None, "shuffle_rate": None, "devices": [], "biggest_day": None}
    if df.empty:
        return out
    recorded = skips_recorded(df)
    if not recorded.empty:
        out["skip_rate"] = round(100 * recorded["skipped"].mean())
    if df["shuffle"].notna().any():
        out["shuffle_rate"] = round(100 * df["shuffle"].fillna(0).mean())
    if df["platform"].notna().any():
        dev = df.groupby("platform")["minutes"].sum().sort_values(ascending=False)
        out["devices"] = [{"name": k, "share": round(100 * v / dev.sum())} for k, v in dev.items()]
    day = df.groupby("day")["minutes"].sum()
    out["biggest_day"] = {"day": day.idxmax(), "minutes": int(round(day.max()))}
    return out


def artist_summary(df: pd.DataFrame, artist: str) -> dict | None:
    part = df[df["artist"] == artist]
    if part.empty:
        return None
    by_month = part.groupby("month")["minutes"].sum()
    months = pd.period_range(part["when"].min().strftime("%Y-%m"), part["when"].max().strftime("%Y-%m"), freq="M").strftime("%Y-%m")
    by_month = by_month.reindex(months, fill_value=0)
    ranks = df.groupby("artist")["minutes"].sum().rank(ascending=False, method="min")
    return {"name": artist, "totals": totals(part), "rank": int(ranks[artist]), "tracks": top_tracks(part, 15),
            "albums": top_albums(part, 5),
            "by_month": [{"label": pd.Timestamp(m + "-01").strftime("%b '%y"), "minutes": int(round(v))} for m, v in by_month.items()],
            "first": part["when"].min(), "last": part["when"].max()}
