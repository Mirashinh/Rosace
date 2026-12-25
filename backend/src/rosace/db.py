"""SQLite storage for metadata. Audio and predictions live on the filesystem."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA_VERSION = 7

# An AI review of one draft of a tab, and what it changed in each passage.
REVIEWS = (
    """
CREATE TABLE reviews (
    id TEXT PRIMARY KEY,
    song_id TEXT NOT NULL REFERENCES songs (id) ON DELETE CASCADE,
    draft TEXT NOT NULL,
    model TEXT NOT NULL,
    model_name TEXT NOT NULL,
    error TEXT,
    created_at REAL NOT NULL
);
""",
    """
CREATE TABLE review_passages (
    review_id TEXT NOT NULL REFERENCES reviews (id) ON DELETE CASCADE,
    number INTEGER NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    edits TEXT NOT NULL,
    refused INTEGER NOT NULL,
    finished_at REAL NOT NULL,
    PRIMARY KEY (review_id, number)
);
""",
)

# What the owner corrected in the tab of a song, as one JSON list.
CORRECTIONS = """
CREATE TABLE corrections (
    song_id TEXT PRIMARY KEY REFERENCES songs (id) ON DELETE CASCADE,
    notes TEXT NOT NULL,
    updated_at REAL NOT NULL
);
"""

# Which songs are recordings of a data set with a known tab. No clip: looked, and it is none.
ORIGINALS = """
CREATE TABLE originals (
    song_id TEXT PRIMARY KEY REFERENCES songs (id) ON DELETE CASCADE,
    clip TEXT,
    later REAL,
    likeness REAL,
    checked_at REAL NOT NULL
);
"""

# iPhones that may read the library. Of the token only a hash is kept.
PHONES = """
CREATE TABLE phones (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    paired_at REAL NOT NULL,
    last_seen_at REAL
);
"""

SCHEMA = (
    """
CREATE TABLE songs (
    id TEXT PRIMARY KEY,
    source_hash TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    artist TEXT,
    original_filename TEXT NOT NULL,
    format TEXT NOT NULL,
    sample_rate INTEGER NOT NULL,
    channels INTEGER NOT NULL,
    duration REAL NOT NULL,
    created_at REAL NOT NULL,
    last_opened_at REAL,
    has_video INTEGER NOT NULL DEFAULT 0,
    source_url TEXT,
    tuning TEXT NOT NULL DEFAULT 'auto',
    capo INTEGER NOT NULL DEFAULT 0
);
-- One row per inference that finished. Rows are never updated.
CREATE TABLE runs (
    id TEXT PRIMARY KEY,
    cache_key TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    kind TEXT NOT NULL,
    info TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX runs_by_key ON runs (cache_key, created_at);
-- Which run a song currently shows for each kind of analysis.
CREATE TABLE active_runs (
    song_id TEXT NOT NULL REFERENCES songs (id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
    PRIMARY KEY (song_id, kind)
);
CREATE TABLE jobs (
    id TEXT PRIMARY KEY,
    song_id TEXT NOT NULL REFERENCES songs (id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    model_id TEXT NOT NULL,
    status TEXT NOT NULL,
    stage TEXT,
    progress REAL,
    error TEXT,
    from_cache INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    finished_at REAL
);
"""
    + "".join(REVIEWS)
    + CORRECTIONS
    + ORIGINALS
    + PHONES
)

# How to bring an older library up to date: version found -> statements.
MIGRATIONS = {
    1: [
        "ALTER TABLE songs ADD COLUMN has_video INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE songs ADD COLUMN source_url TEXT",
    ],
    2: [
        "ALTER TABLE songs ADD COLUMN tuning TEXT NOT NULL DEFAULT 'auto'",
        "ALTER TABLE songs ADD COLUMN capo INTEGER NOT NULL DEFAULT 0",
    ],
    3: REVIEWS,
    4: [CORRECTIONS],
    5: [ORIGINALS],
    6: [PHONES],
}


class Database:
    def __init__(self, path: Path):
        self.path = path
        with self.connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.executescript(SCHEMA)
                db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            elif version > SCHEMA_VERSION:
                raise RuntimeError(f"Unsupported database version {version} in {path}")
            elif version < SCHEMA_VERSION:
                db.execute("BEGIN")  # all or nothing: sqlite3 does not open one for ALTER
                for step in range(version, SCHEMA_VERSION):
                    for statement in MIGRATIONS[step]:
                        db.execute(statement)
                db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """One short transaction. Connections are cheap and never shared by threads."""
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()
