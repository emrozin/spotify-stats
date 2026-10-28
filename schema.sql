-- Every play from Spotify's data download.
CREATE TABLE IF NOT EXISTS plays (
    played_at   TEXT NOT NULL,        -- UTC, 'YYYY-MM-DD HH:MM:SS': when the play ended
    track       TEXT NOT NULL,
    artist      TEXT NOT NULL,
    album       TEXT,                 -- (not in the basic download)
    track_uri   TEXT,                 -- 'spotify:track:...' (not in the basic download)
    ms_played   INTEGER NOT NULL,     -- how long it played
    skipped     INTEGER,              -- 1 if skipped (extended download only)
    shuffle     INTEGER,              -- 1 if on shuffle (extended download only)
    platform    TEXT,                 -- the device type (extended download only)
    source      TEXT NOT NULL,        -- 'extended' or 'basic': which kind of download it came from
    PRIMARY KEY (played_at, track, artist, source)
);

-- Each file imported, so a re-import can report what was new.
CREATE TABLE IF NOT EXISTS imports (
    file         TEXT NOT NULL,
    imported_at  TEXT NOT NULL DEFAULT (datetime('now')),
    plays_read   INTEGER NOT NULL,
    plays_added  INTEGER NOT NULL
);
