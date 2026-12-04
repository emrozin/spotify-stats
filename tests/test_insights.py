"""Wrapped, eras, on repeat, rediscover, search, track and album pages, and skips, on made-up plays."""

import datetime as dt

import db
import import_history
import insights
import stats
from test_stats_app import conn, extended  # noqa: F401  (the fixture and the play builder)


def load(conn, rows):
    db.save_plays(conn, import_history.parse_records(rows)[1])
    return stats.load(conn, "UTC")


def test_wrapped_a_year(conn):
    rows = [extended(f"2024-0{m}-1{d}T20:00:00Z", f"Song {m}", "Star") for m in (1, 2) for d in range(3)]
    rows += [extended("2025-03-01T10:00:00Z", "Fresh", "Newcomer"), extended("2025-03-02T10:00:00Z", "Fresh", "Newcomer"),
             extended("2025-03-03T10:00:00Z", "Fresh", "Newcomer"), extended("2025-03-04T10:00:00Z", "Old", "Star"),
             extended("2025-03-04T10:05:00Z", "Old", "Star"), extended("2025-07-01T10:00:00Z", "Once", "Passerby")]
    df = load(conn, rows)
    w = insights.wrapped(df, 2025)
    assert w["artists"][0]["name"] == "Newcomer" and w["monthly"][2]["track"] == "Fresh" and w["monthly"][0]["track"] is None
    assert w["new_count"] == 1                                   # the one-play passerby doesn't count as a discovery
    assert w["repeat"] == {"day": dt.date(2025, 3, 4), "artist": "Star", "track": "Old", "streams": 2}
    assert w["minutes_change"] == round(100 * (6 - 6) / 6) and not w["first_year"]
    assert insights.wrapped(df, 2024)["first_year"] and insights.wrapped(df, 1999) is None


def test_eras_and_reigns(conn):
    rows = [extended(f"2024-0{m}-10T20:00:00Z", "A song", "Alpha") for m in (1, 2, 3)]
    rows += [extended("2024-04-10T20:00:00Z", "B song", "Beta")]
    e = insights.eras(load(conn, rows))
    cells = e["years"][0]["cells"]
    assert [c["artist"] for c in cells[:4]] == ["Alpha", "Alpha", "Alpha", "Beta"] and cells[4] is None
    assert e["reigns"][0] == {"artist": "Alpha", "months": 3, "from": "Jan 2024", "to": "Mar 2024"}
    assert e["crowns"][0] == {"artist": "Alpha", "months": 3}
    assert cells[0]["slot"] == 1 and cells[3]["slot"] == 2 and e["legend"][0] == {"artist": "Alpha", "slot": 1, "months": 3}


def test_on_repeat_and_weekly_number_ones(conn):
    rows = [extended(f"2024-05-06T1{h}:00:00Z", "Loop", "Band") for h in range(5)]          # 5 plays on Monday
    rows += [extended(f"2024-05-1{d}T10:00:00Z", "Other", "Band") for d in (3, 4, 5)]         # next week: 3 plays
    r = insights.on_repeat(load(conn, rows))
    assert r["days"][0] == {"day": dt.date(2024, 5, 6), "artist": "Band", "track": "Loop", "streams": 5}
    assert [t["track"] for t in r["number_ones"]] == ["Loop", "Other"] and r["weeks_counted"] == 2


def test_rediscover_finds_old_favorites(conn):
    rows = [extended(f"2022-01-{d:02d}T10:00:00Z", "Old flame", "Band") for d in range(1, 21)]
    rows += [extended("2024-06-01T10:00:00Z", "Now", "Other")]
    r = insights.rediscover(load(conn, rows))
    assert r["tracks"][0]["track"] == "Old flame" and r["tracks"][0]["peak_year"] == 2022
    assert all(t["track"] != "Now" for t in r["tracks"])


def test_search_and_track_and_album_pages(conn):
    df = load(conn, [extended("2024-01-01T10:00:00Z", "Love Song", "Band"), extended("2024-01-02T22:00:00Z", "Love Song", "Band")])
    s = insights.search(df, "love")
    assert s["tracks"][0]["name"] == "Love Song" and not s["artists"] and insights.search(df, "l")["tracks"] == []
    t = insights.track_summary(df, "Band", "Love Song")
    assert t["streams"] == 2 and t["days"] == 2 and t["rank"] == 1 and t["album"] == "Band LP" and t["skip_rate"] is None
    assert insights.album_summary(df, "Band", "Band LP")["tracks"][0]["name"] == "Love Song"
    assert insights.track_summary(df, "Band", "Nope") is None


def test_skips_only_count_once_spotify_recorded_them(conn):
    rows = [extended(f"2021-0{m}-01T10:00:00Z", "Tune", "Band") for m in range(1, 10)]         # before: all "not skipped"
    rows += [extended(f"2023-0{m}-01T10:00:00Z", "Tune", "Band", skipped=m % 2 == 0) for m in range(1, 10)]
    rows += [extended(f"2023-0{m}-02T10:00:00Z", "Tune", "Band", skipped=True) for m in range(1, 9)]
    df = load(conn, rows)
    s = insights.skips(df, min_plays=5)
    assert s["since"].year == 2023 and s["overall"] == round(100 * 12 / 16)                   # 2021 plays left out
    assert stats.habits(df)["skip_rate"] == s["overall"]


def test_new_pages(conn, tmp_path):
    from fastapi.testclient import TestClient
    import app
    import sample_data
    sample_data.main([str(tmp_path / "sample")])
    import_history.import_path(conn, tmp_path / "sample")
    app._cache.clear()
    client = TestClient(app.app)
    year = stats.years(stats.load(conn))[0]
    for path in ["/wrapped/", f"/wrapped/{year}/", "/eras/", "/repeat/", "/rediscover/", "/skips/", "/search/?q=ko", "/search/"]:
        assert client.get(path).status_code == 200, path
    assert client.get("/wrapped/1990/").status_code == 404 and client.get("/track/?artist=x&name=y").status_code == 404


def test_on_this_day(conn):
    rows = [extended("2023-12-04T09:00:00Z", "Opener", "Early"), extended("2023-12-04T12:00:00Z", "Loop", "Star"),
            extended("2023-12-04T13:00:00Z", "Loop", "Star"), extended("2023-12-04T22:00:00Z", "Closer", "Late"),
            extended("2023-11-01T10:00:00Z", "Opener", "Early"),            # heard before, so not new on Dec 4
            extended("2025-12-04T10:00:00Z", "Later", "Star"), extended("2024-06-01T10:00:00Z", "Other day", "Star")]
    df = load(conn, rows)
    r = insights.on_this_day(df, 12, 4, today=dt.date(2026, 12, 4))
    assert [m["year"] for m in r["memories"]] == [2025, 2023]              # newest first; 2024 had nothing on Dec 4
    m = r["memories"][1]
    assert m["ago"] == 3 and m["streams"] == 4 and m["top_artist"] == "Star"
    assert m["songs"][0] == {"artist": "Star", "track": "Loop", "plays": 2}
    assert m["opener"]["track"] == "Opener" and m["closer"]["track"] == "Closer"
    assert {s["track"] for s in m["new"]} == {"Loop", "Closer"} and m["new_count"] == 2
    assert insights.on_this_day(df, 12, 4, today=dt.date(2026, 12, 3))["memories"][0]["ago"] == 0   # a day before the anniversary
    assert insights.on_this_day(df, 7, 4)["memories"] == []
    assert (12, 4) in insights.days_with_memories(df) and (7, 4) not in insights.days_with_memories(df)
