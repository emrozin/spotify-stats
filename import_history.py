"""Import your listening history from Spotify's data download.

Usage:
    python -m import_history ~/Downloads/my_spotify_data.zip     # the zip Spotify emails you
    python -m import_history ~/Downloads/Spotify\\ Extended\\ Streaming\\ History   # or the unzipped folder

How to get the download: on spotify.com, open your profile, Account, Privacy settings, "Download
your data", and tick "Extended streaming history" (every play since your account was made).
"Account data" also has a basic history, but only for the last year; both kinds are read.

Safe to re-run, and that's how to refresh: request a new download later and import it the same
way. Plays already saved are skipped, so only new ones are added.

Only music is imported. Podcast episodes, audiobooks and videos in the download are skipped.
"""

import json
import sys
import zipfile
from pathlib import Path

import pandas as pd

from db import connect, save_plays


def platform_kind(platform) -> str | None:
    """Spotify's device strings ('iOS 17.2 (iPhone15,3)', 'OS X 14.1 [arm 2]', 'web_player ...') as a kind of device."""
    if not isinstance(platform, str) or not platform:
        return None
    p = platform.lower()
    if any(k in p for k in ("ios", "android", "iphone", "ipad")):
        return "Phone"
    if any(k in p for k in ("web", "chrome", "firefox", "safari", "edge")):
        return "Web player"
    if any(k in p for k in ("os x", "osx", "macos", "windows", "linux")):
        return "Computer"
    if any(k in p for k in ("tv", "cast", "speaker", "sonos", "alexa", "echo", "playstation", "xbox", "car", "partner")):
        return "Speaker, TV or car"
    return "Other"


def utc_text(value) -> str | None:
    """Any of Spotify's timestamp styles as UTC 'YYYY-MM-DD HH:MM:SS'."""
    try:
        ts = pd.Timestamp(value)
    except (ValueError, TypeError):
        return None
    if ts.tzinfo is not None:
        ts = ts.tz_convert("UTC").tz_localize(None)
    return ts.strftime("%Y-%m-%d %H:%M:%S")


def flag(value) -> int | None:
    return None if value is None else int(bool(value))


def parse_records(records: list) -> tuple[str | None, list[dict]]:
    """('extended' / 'basic' / None for something else, the music plays in it)."""
    if not records or not isinstance(records, list) or not isinstance(records[0], dict):
        return None, []
    first = records[0]
    rows = []
    if "ts" in first and "ms_played" in first:                     # extended streaming history
        for r in records:
            track, artist = r.get("master_metadata_track_name"), r.get("master_metadata_album_artist_name")
            when = utc_text(r.get("ts"))
            if not track or not artist or when is None:             # a podcast, audiobook or video
                continue
            rows.append({"played_at": when, "track": track, "artist": artist,
                         "album": r.get("master_metadata_album_album_name"), "track_uri": r.get("spotify_track_uri"),
                         "ms_played": int(r.get("ms_played") or 0), "skipped": flag(r.get("skipped")),
                         "shuffle": flag(r.get("shuffle")), "platform": platform_kind(r.get("platform")), "source": "extended"})
        return "extended", rows
    if "endTime" in first and "msPlayed" in first:                  # the basic history in "Account data"
        if "trackName" not in first:                                # podcast history
            return "basic", []
        for r in records:
            when = utc_text(r.get("endTime"))
            if not r.get("trackName") or not r.get("artistName") or when is None:
                continue
            rows.append({"played_at": when, "track": r["trackName"], "artist": r["artistName"],
                         "ms_played": int(r.get("msPlayed") or 0), "source": "basic"})
        return "basic", rows
    return None, []


def read_files(path: Path):
    """(name, parsed JSON) for every .json file in a folder (any depth), a zip, or one file."""
    path = Path(path).expanduser()
    if path.is_dir():
        for f in sorted(path.rglob("*.json")):
            yield f.name, json.loads(f.read_text(encoding="utf-8"))
    elif path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            for name in sorted(z.namelist()):
                if name.lower().endswith(".json") and not name.startswith("__MACOSX"):
                    yield Path(name).name, json.loads(z.read(name).decode("utf-8"))
    elif path.suffix.lower() == ".json":
        yield path.name, json.loads(path.read_text(encoding="utf-8"))
    else:
        raise SystemExit(f"{path} isn't a folder, a .zip or a .json file.")


def import_path(conn, path) -> dict:
    """Import everything at path. Returns counts: files, plays read, plays added."""
    files = read = added = 0
    for name, records in read_files(path):
        kind, rows = parse_records(records)
        if kind is None or not rows:
            continue
        new = save_plays(conn, rows)
        conn.execute("INSERT INTO imports (file, plays_read, plays_added) VALUES (?, ?, ?)", (name, len(rows), new))
        conn.commit()
        files, read, added = files + 1, read + len(rows), added + new
        print(f"  {name}: {len(rows):,} plays ({kind}), {new:,} new")
    return {"files": files, "read": read, "added": added}


def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        raise SystemExit(__doc__)
    path = Path(argv[0]).expanduser()
    if not path.exists():
        raise SystemExit(f"Can't find {path}.")
    conn = connect()
    counts = import_path(conn, path)
    span = conn.execute("SELECT MIN(played_at), MAX(played_at), COUNT(*) FROM plays").fetchone()
    conn.close()
    if counts["files"] == 0:
        raise SystemExit("No listening history found there. Look for files named Streaming_History_Audio_... "
                         "(extended) or StreamingHistory_music_... (basic).")
    print(f"\nRead {counts['read']:,} plays from {counts['files']} file(s); {counts['added']:,} were new.")
    print(f"Your history now has {span[2]:,} plays, {span[0][:10]} to {span[1][:10]}.")


if __name__ == "__main__":
    main()
