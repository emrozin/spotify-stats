"""The importer, the stats and the pages, on made-up data in a temporary database."""

import datetime as dt
import json
import zipfile

import pytest

import db
import import_history
import sample_data
import stats


def extended(ts, track, artist, ms=200_000, **extra):
    return {"ts": ts, "platform": "iOS 17.4 (iPhone15,3)", "ms_played": ms, "master_metadata_track_name": track,
            "master_metadata_album_artist_name": artist, "master_metadata_album_album_name": f"{artist} LP",
            "spotify_track_uri": f"spotify:track:{track}", "shuffle": False, "skipped": False, **extra}


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "listening.db")
    c = db.connect(tmp_path / "listening.db")
    yield c
    c.close()


def test_extended_history_skips_podcasts_and_reads_devices():
    podcast = extended("2024-01-01T10:00:00Z", None, None) | {"episode_name": "Ep 1"}
    kind, rows = import_history.parse_records([extended("2024-01-01T09:00:00Z", "Song", "Band"), podcast])
    assert kind == "extended" and len(rows) == 1
    assert rows[0]["played_at"] == "2024-01-01 09:00:00" and rows[0]["platform"] == "Phone" and rows[0]["skipped"] == 0


def test_basic_history_and_unknown_files():
    kind, rows = import_history.parse_records([{"endTime": "2024-02-01 13:05", "artistName": "Band", "trackName": "Song", "msPlayed": 1000}])
    assert kind == "basic" and rows[0]["played_at"] == "2024-02-01 13:05:00" and rows[0]["source"] == "basic"
    assert import_history.parse_records([{"endTime": "x", "podcastName": "P", "episodeName": "E", "msPlayed": 1}]) == ("basic", [])
    assert import_history.parse_records({"userName": "me"}) == (None, [])
    assert import_history.platform_kind("OS X 14.4.1 [arm 2]") == "Computer"
    assert import_history.platform_kind("web_player osx 14.4;chrome 123") == "Web player"


def test_import_a_zip_twice_adds_nothing_the_second_time(conn, tmp_path):
    plays = [extended(f"2024-03-0{d}T20:00:00Z", "Song", "Band") for d in range(1, 6)]
    path = tmp_path / "my_spotify_data.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Spotify Extended Streaming History/Streaming_History_Audio_2024.json", json.dumps(plays))
        z.writestr("Spotify Extended Streaming History/ReadMeFirst.pdf.json", json.dumps({"not": "history"}))
    assert import_history.import_path(conn, path) == {"files": 1, "read": 5, "added": 5}
    assert import_history.import_path(conn, path) == {"files": 1, "read": 5, "added": 0}
    assert conn.execute("SELECT COUNT(*) FROM imports").fetchone()[0] == 2


def test_basic_history_only_adds_plays_after_the_extended_one(conn):
    db.save_plays(conn, import_history.parse_records([extended("2024-03-01T20:00:00Z", "Song", "Band")])[1])
    db.save_plays(conn, [{"played_at": "2024-03-01 20:00:00", "track": "Song", "artist": "Band", "ms_played": 200000, "source": "basic"},
                         {"played_at": "2024-04-01 20:00:00", "track": "New", "artist": "Band", "ms_played": 200000, "source": "basic"}])
    df = stats.load(conn, "UTC")
    assert len(df) == 2 and sorted(df["track"]) == ["New", "Song"]


def test_totals_streaks_and_tops(conn):
    rows = []
    for day in (1, 2, 3, 5, 6):                                   # a 3-day run, a gap, then 2 days
        rows.append(extended(f"2024-05-0{day}T18:00:00Z", "Hit", "Star"))
    rows.append(extended("2024-05-06T18:30:00Z", "Short", "Other", ms=10_000))       # under 30 s: not a stream
    db.save_plays(conn, import_history.parse_records(rows)[1])
    df = stats.load(conn, "UTC")
    t = stats.totals(df)
    assert t["streams"] == 5 and t["artists"] == 2 and t["days"] == 5
    s = stats.streaks(df)
    assert s["longest"] == 3 and s["longest_from"] == dt.date(2024, 5, 1) and s["latest"] == 2
    assert stats.top_artists(df)[0]["name"] == "Star" and stats.top_tracks(df)[0] == {"artist": "Star", "name": "Hit", "streams": 5,
                                                                                        "minutes": 17, "share": 1.0}
    heat = stats.heatmap(df)
    assert len(heat) == 7 and all(len(r["cells"]) == 24 for r in heat)
    assert max(c["strength"] for r in heat for c in r["cells"]) == 1
    assert stats.by_period(df, 2024)[4]["label"] == "May" and len(stats.by_period(df, 2024)) == 12


def test_local_time_is_used_for_days_and_hours(conn):
    db.save_plays(conn, import_history.parse_records([extended("2024-06-02T02:30:00Z", "Late", "Owl")])[1])
    df = stats.load(conn, "America/New_York")                      # 10:30 pm the evening before
    assert df.loc[0, "day"] == dt.date(2024, 6, 1) and df.loc[0, "hour"] == 22


def test_pages(conn, tmp_path):
    from fastapi.testclient import TestClient
    import app
    app._cache.clear()
    client = TestClient(app.app)
    assert "No listening history yet" in client.get("/").text
    sample_data.main([str(tmp_path / "sample")])
    import_history.import_path(conn, tmp_path / "sample")
    app._cache.clear()
    home = client.get("/").text
    assert "All time" in home and "Top artists" in home and "When you listen" in home
    for path in ["/?year=2025", "/artists/", "/tracks/?year=2024", "/artist/Kora%20Vale/", "/how/", "/on-this-day/", "/on-this-day/?date=02-29"]:
        assert client.get(path).status_code == 200, path
    assert client.get("/artist/Nobody/").status_code == 404
    assert client.get("/?year=1990").status_code == 404
    assert client.get("/on-this-day/?date=13-40").status_code == 404
    assert client.get("/on-this-day/?surprise=1", follow_redirects=False).headers["location"].startswith("/on-this-day/?date=")
    assert "Streaming_History_Audio_2023_0.json" in client.get("/how/").text


def test_a_short_history_is_charted_by_month():
    import pandas as pd
    import stats
    when = pd.to_datetime(["2025-12-05 10:00", "2026-01-10 10:00", "2026-03-02 10:00"]).tz_localize("America/New_York")
    df = pd.DataFrame({"when": when, "minutes": [10.0, 20.0, 30.0], "year": when.year})
    assert stats.period_unit(df, None) == "month" and stats.period_unit(df, 2026) == "month"
    months = stats.by_period(df, None)
    assert [m["minutes"] for m in months] == [10, 20, 0, 30] and months[0]["label"] == "Dec ’25"
    long = pd.DataFrame({"when": pd.to_datetime(["2020-01-01", "2026-01-01"]).tz_localize("America/New_York"),
                         "minutes": [1.0, 1.0], "year": [2020, 2026]})
    assert stats.period_unit(long, None) == "year"
