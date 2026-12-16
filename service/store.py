"""Durable state shared by the loopback API and the offline worker."""
import json
import os
import sqlite3
import time
from pathlib import Path

ROOT = Path(os.getenv("YOINK_DATA", "/data/yoink"))
MEDIA = ROOT / "library"
OUTPUT = ROOT / "outputs"
TTL = 1800
LIMIT = 32 * 1024 * 1024
SAMPLE = "https://yoink.example/media/sticky-blob"

def connect():
    db = sqlite3.connect(ROOT / "state/jobs.sqlite", isolation_level=None, timeout=8)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=8000")
    return db

def initialize():
    for folder in (ROOT / "state", MEDIA, OUTPUT):
        folder.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS jobs (
          id TEXT PRIMARY KEY, owner TEXT NOT NULL, request TEXT NOT NULL,
          url TEXT NOT NULL, format TEXT NOT NULL, state TEXT NOT NULL,
          created INTEGER NOT NULL, updated INTEGER NOT NULL,
          attempts INTEGER NOT NULL DEFAULT 0, progress INTEGER NOT NULL DEFAULT 0,
          UNIQUE(owner,request)
        );
        CREATE TABLE IF NOT EXISTS heartbeat (id INTEGER PRIMARY KEY, seen INTEGER);
        """)
        db.execute("BEGIN IMMEDIATE")
        columns={row["name"] for row in db.execute("PRAGMA table_info(jobs)")}
        for name,definition in (("height","INTEGER DEFAULT 0"),("start","REAL DEFAULT 0"),("end","REAL"),("output_bytes","INTEGER DEFAULT 0")):
            if name not in columns:
                db.execute(f"ALTER TABLE jobs ADD COLUMN {name} {definition}")
        db.commit()

def now():
    return int(time.time())

def catalog():
    return json.loads((MEDIA / "catalog.json").read_text())

def public_job(row):
    return {key: row[key] for key in ("id", "state", "format", "progress", "updated", "output_bytes")}

