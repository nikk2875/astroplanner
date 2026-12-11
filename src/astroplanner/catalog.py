"""SQLite database operations for astronomical catalogs."""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Project root: .../src/astroplanner/catalog.py -> .../astroplanner.db
DB_PATH = Path(__file__).resolve().parent.parent.parent / "astroplanner.db"

DSO_SCHEMA = """
CREATE TABLE IF NOT EXISTS deep_sky_objects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    constellation TEXT NOT NULL,
    ra_hours REAL NOT NULL,
    ra_minutes REAL NOT NULL,
    ra_seconds REAL NOT NULL,
    dec_degrees REAL NOT NULL,
    dec_minutes REAL NOT NULL,
    dec_seconds REAL NOT NULL,
    ra_decimal REAL NOT NULL,
    dec_decimal REAL NOT NULL,
    magnitude REAL NOT NULL,
    obj_type TEXT NOT NULL,
    angular_size TEXT NOT NULL,
    cross_ref_messier TEXT,
    surface_brightness REAL,
    source TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dso_ra ON deep_sky_objects(ra_decimal);
CREATE INDEX IF NOT EXISTS idx_dso_dec ON deep_sky_objects(dec_decimal);
CREATE INDEX IF NOT EXISTS idx_dso_constellation ON deep_sky_objects(constellation);
"""

DS_SCHEMA = """
CREATE TABLE IF NOT EXISTS double_stars (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    constellation TEXT NOT NULL,
    ra_hours REAL NOT NULL,
    ra_minutes REAL NOT NULL,
    ra_seconds REAL NOT NULL,
    dec_degrees REAL NOT NULL,
    dec_minutes REAL NOT NULL,
    dec_seconds REAL NOT NULL,
    ra_decimal REAL NOT NULL,
    dec_decimal REAL NOT NULL,
    mag_primary REAL,
    mag_secondary REAL,
    separation_arcsec REAL,
    position_angle REAL,
    source TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ds_ra ON double_stars(ra_decimal);
CREATE INDEX IF NOT EXISTS idx_ds_dec ON double_stars(dec_decimal);
CREATE INDEX IF NOT EXISTS idx_ds_constellation ON double_stars(constellation);
"""

DSO_INSERT = """
INSERT INTO deep_sky_objects
    (name, constellation, ra_hours, ra_minutes, ra_seconds,
     dec_degrees, dec_minutes, dec_seconds,
     ra_decimal, dec_decimal, magnitude, obj_type, angular_size,
     cross_ref_messier, surface_brightness, source)
VALUES
    (:name, :constellation, :ra_hours, :ra_minutes, :ra_seconds,
     :dec_degrees, :dec_minutes, :dec_seconds,
     :ra_decimal, :dec_decimal, :magnitude, :obj_type, :angular_size,
     :cross_ref_messier, :surface_brightness, :source)
"""

DS_INSERT = """
INSERT INTO double_stars
    (name, constellation, ra_hours, ra_minutes, ra_seconds,
     dec_degrees, dec_minutes, dec_seconds,
     ra_decimal, dec_decimal, mag_primary, mag_secondary,
     separation_arcsec, position_angle, source)
VALUES
    (:name, :constellation, :ra_hours, :ra_minutes, :ra_seconds,
     :dec_degrees, :dec_minutes, :dec_seconds,
     :ra_decimal, :dec_decimal, :mag_primary, :mag_secondary,
     :separation_arcsec, :position_angle, :source)
"""


def _get_connection(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    """Get a new SQLite connection."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | str = DB_PATH) -> None:
    """Create tables if they do not exist."""
    path = Path(db_path)
    logger.info("Initializing database at %s", path)
    conn = _get_connection(path)
    try:
        conn.executescript(DSO_SCHEMA)
        conn.executescript(DS_SCHEMA)
        conn.commit()
    finally:
        conn.close()


_TABLE_SCHEMAS: dict[str, str] = {
    "deep_sky_objects": DSO_SCHEMA,
    "double_stars": DS_SCHEMA,
}


def clear_table(table_name: str, db_path: Path | str = DB_PATH) -> None:
    """Drop and recreate a single table (for --clear flag)."""
    if table_name not in _TABLE_SCHEMAS:
        raise ValueError(f"Unknown table: {table_name!r}")
    path = Path(db_path)
    logger.info("Clearing table %s in %s", table_name, path)
    conn = _get_connection(path)
    try:
        conn.execute(f"DROP TABLE IF EXISTS {table_name}")
        conn.executescript(_TABLE_SCHEMAS[table_name])
        conn.commit()
    finally:
        conn.close()


def clear_tables(db_path: Path | str = DB_PATH) -> None:
    """Drop and recreate both tables (for --clear flag)."""
    clear_table("deep_sky_objects", db_path)
    clear_table("double_stars", db_path)


def insert_dso_batch(
    records: list[dict[str, Any]], db_path: Path | str = DB_PATH
) -> int:
    """Batch insert DSO records. Returns number of rows inserted."""
    path = Path(db_path)
    if not records:
        return 0
    conn = _get_connection(path)
    try:
        before = conn.total_changes
        conn.executemany(DSO_INSERT, records)
        conn.commit()
        # changes() only reports the last statement execution; use the
        # total_changes delta to count all inserted rows.
        count = conn.total_changes - before
        logger.info("Inserted %d DSOs into %s", count, path)
        return count
    finally:
        conn.close()


def insert_ds_batch(
    records: list[dict[str, Any]], db_path: Path | str = DB_PATH
) -> int:
    """Batch insert double star records. Returns number of rows inserted."""
    path = Path(db_path)
    if not records:
        return 0
    conn = _get_connection(path)
    try:
        before = conn.total_changes
        conn.executemany(DS_INSERT, records)
        conn.commit()
        # changes() only reports the last statement execution; use the
        # total_changes delta to count all inserted rows.
        count = conn.total_changes - before
        logger.info("Inserted %d double stars into %s", count, path)
        return count
    finally:
        conn.close()


def get_all_dso(db_path: Path | str = DB_PATH) -> list[dict[str, Any]]:
    """Fetch all DSO records as a list of dicts."""
    path = Path(db_path)
    conn = _get_connection(path)
    try:
        rows = conn.execute("SELECT * FROM deep_sky_objects").fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_all_double_stars(db_path: Path | str = DB_PATH) -> list[dict[str, Any]]:
    """Fetch all double star records as a list of dicts."""
    path = Path(db_path)
    conn = _get_connection(path)
    try:
        rows = conn.execute("SELECT * FROM double_stars").fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def count_dso(db_path: Path | str = DB_PATH) -> int:
    """Return the count of DSOs in the database."""
    path = Path(db_path)
    conn = _get_connection(path)
    try:
        return conn.execute("SELECT COUNT(*) FROM deep_sky_objects").fetchone()[0]
    finally:
        conn.close()


def count_double_stars(db_path: Path | str = DB_PATH) -> int:
    """Return the count of double stars in the database."""
    path = Path(db_path)
    conn = _get_connection(path)
    try:
        return conn.execute("SELECT COUNT(*) FROM double_stars").fetchone()[0]
    finally:
        conn.close()
