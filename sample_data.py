"""Made-up listening history in the same format as Spotify's extended download, for trying the app
before your real download arrives:

    python -m sample_data                      # writes data/sample/Streaming_History_Audio_*.json
    python -m import_history data/sample       # then import it like a real download

Delete data/listening.db before importing your real history, so the made-up plays don't mix in.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from config import DATA_DIR

ARTISTS = {
    "The Midnight Lanterns": ["Neon Harbor", "Glass Rivers", "Afterglow Drive", "Static Hearts", "Paper Moons"],
    "Kora Vale": ["Gold Hour", "Undertow", "Satellite Bloom", "Low Tide"],
    "DJ Fennec": ["Sand Dunes", "Fox Run", "Midnight Oasis"],
    "Hollow Pines": ["Cabin Fever", "Woodsmoke", "Northern Lights", "Pine Needle Waltz"],
    "Marisol Reyes": ["Corazón de Neón", "Mareas", "Luz de Luna"],
    "The Tin Kites": ["Breakaway", "Rust Belt Radio", "Kite Strings"],
    "Odessa Fields": ["Harvest", "Long Way Home"],
    "Byte Theory": ["Overclock", "Cache Miss", "Kernel Panic", "Segfault Serenade"],
}
PLATFORMS = ["iOS 17.4 (iPhone15,3)", "OS X 14.4.1 [arm 2]", "web_player osx 14.4;chrome 123.0", "android OS 13 API 33"]


def sample(seed: int = 7, start: str = "2023-01-01", end: str = "2026-10-01") -> list[dict]:
    rng = np.random.default_rng(seed)
    names = list(ARTISTS)
    # tastes drift: each artist has a popularity that rises and falls over time
    days = pd.date_range(start, end, freq="D")
    weights = np.abs(rng.normal(1, 0.6, (len(names), 1)) + np.cumsum(rng.normal(0, 0.05, (len(names), len(days))), axis=1))
    rows = []
    for d, day in enumerate(days):
        if rng.random() < 0.12:                 # some days without music
            continue
        n = int(rng.poisson(14 if day.dayofweek < 5 else 22))
        p = weights[:, d] / weights[:, d].sum()
        for _ in range(n):
            a = names[rng.choice(len(names), p=p)]
            track = ARTISTS[a][rng.integers(len(ARTISTS[a]))]
            hour = int(rng.choice([8, 9, 12, 13, 16, 17, 18, 20, 21, 22, 23]))
            when = day + pd.Timedelta(hours=hour + 4, minutes=int(rng.integers(60)), seconds=int(rng.integers(60)))
            skipped = rng.random() < 0.18
            rows.append({"ts": when.strftime("%Y-%m-%dT%H:%M:%SZ"), "platform": PLATFORMS[rng.integers(len(PLATFORMS))],
                         "ms_played": int(rng.integers(3000, 25000) if skipped else rng.integers(150000, 260000)),
                         "conn_country": "US", "master_metadata_track_name": track, "master_metadata_album_artist_name": a,
                         "master_metadata_album_album_name": f"{a} (Album)", "spotify_track_uri": f"spotify:track:sample{names.index(a)}x{ARTISTS[a].index(track)}",
                         "episode_name": None, "episode_show_name": None, "spotify_episode_uri": None,
                         "reason_start": "trackdone", "reason_end": "fwdbtn" if skipped else "trackdone",
                         "shuffle": bool(rng.random() < 0.5), "skipped": bool(skipped), "offline": False, "incognito_mode": False})
    # one podcast episode, which the importer should skip
    rows.append({"ts": "2024-05-01T12:00:00Z", "platform": PLATFORMS[0], "ms_played": 1800000, "master_metadata_track_name": None,
                 "master_metadata_album_artist_name": None, "master_metadata_album_album_name": None, "spotify_track_uri": None,
                 "episode_name": "Episode 12", "episode_show_name": "A Podcast", "spotify_episode_uri": "spotify:episode:x"})
    return sorted(rows, key=lambda r: r["ts"])


def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    folder = Path(argv[0]) if argv else DATA_DIR / "sample"
    folder.mkdir(parents=True, exist_ok=True)
    rows = sample()
    by_year = {}
    for r in rows:
        by_year.setdefault(r["ts"][:4], []).append(r)
    for year, part in by_year.items():
        (folder / f"Streaming_History_Audio_{year}_{list(by_year).index(year)}.json").write_text(json.dumps(part, indent=1))
    print(f"Wrote {len(rows):,} made-up plays to {folder}. Import them with: python -m import_history {folder}")


if __name__ == "__main__":
    main()
