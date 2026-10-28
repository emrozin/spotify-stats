"""Settings, read from an optional .env file next to this one (see .env.example)."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "listening.db"
SCHEMA_PATH = ROOT / "schema.sql"


def read_env(path: Path = ROOT / ".env") -> dict:
    """KEY=value lines; blank lines and # comments are skipped. Real environment variables win."""
    values = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    return {**values, **{k: os.environ[k] for k in ("PORT", "TIMEZONE") if os.environ.get(k)}}


_env = read_env()
PORT = int(_env.get("PORT", "8001"))
TIMEZONE = _env.get("TIMEZONE", "America/New_York")   # for "what time of day do I listen"
MIN_STREAM_MS = 30_000    # a play counts as a stream after 30 seconds, as Spotify counts them
