"""Tests for catalog.py."""

import sqlite3
from pathlib import Path

import pytest

from astroplanner.catalog import (
    clear_tables,
    count_double_stars,
    count_dso,
    get_all_double_stars,
    get_all_dso,
    init_db,
    insert_ds_batch,
    insert_dso_batch,
)


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    """Create a temporary database for testing."""
    return tmp_path / "test_astroplanner.db"


class TestInitDB:
    """Tests for database initialization."""

    def test_init_creates_tables(self, temp_db: Path):
        """Test that init_db creates both tables."""
        init_db(temp_db)
        assert temp_db.exists()

        conn = sqlite3.connect(str(temp_db))
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        table_names = {t[0] for t in tables}
        conn.close()

        assert "deep_sky_objects" in table_names
        assert "double_stars" in table_names

    def test_init_is_idempotent(self, temp_db: Path):
        """Test that calling init_db multiple times doesn't cause errors."""
        init_db(temp_db)
        init_db(temp_db)  # Should not raise
        assert temp_db.exists()


class TestClearTables:
    """Tests for table clearing."""

    def test_clear_tables_removes_data(self, temp_db: Path):
        """Test that clear_tables removes all data."""
        init_db(temp_db)
        insert_dso_batch(
            [
                {
                    "name": "M31",
                    "constellation": "Andromeda",
                    "ra_hours": 0,
                    "ra_minutes": 42,
                    "ra_seconds": 42,
                    "dec_degrees": 41,
                    "dec_minutes": 16,
                    "dec_seconds": 49,
                    "ra_decimal": 0.7117,
                    "dec_decimal": 41.2803,
                    "magnitude": 3.4,
                    "obj_type": "Galaxy",
                    "angular_size": "62.0 x 38.0",
                    "cross_ref_messier": "M31",
                    "surface_brightness": 22.5,
                    "source": "test",
                }
            ],
            temp_db,
        )
        assert count_dso(temp_db) > 0

        clear_tables(temp_db)
        assert count_dso(temp_db) == 0
        assert count_double_stars(temp_db) == 0

    def test_clear_recreates_tables(self, temp_db: Path):
        """Test that clear_tables recreates the tables."""
        init_db(temp_db)
        clear_tables(temp_db)
        assert count_dso(temp_db) == 0
        assert count_double_stars(temp_db) == 0


class TestInsertDSOBatch:
    """Tests for DSO batch insertion."""

    def test_insert_single_dso(self, temp_db: Path):
        """Test inserting a single DSO."""
        init_db(temp_db)
        records = [
            {
                "name": "M31",
                "constellation": "Andromeda",
                "ra_hours": 0,
                "ra_minutes": 42,
                "ra_seconds": 42,
                "dec_degrees": 41,
                "dec_minutes": 16,
                "dec_seconds": 49,
                "ra_decimal": 0.7117,
                "dec_decimal": 41.2803,
                "magnitude": 3.4,
                "obj_type": "Galaxy",
                "angular_size": "62.0 x 38.0",
                "cross_ref_messier": "M31",
                "surface_brightness": 22.5,
                "source": "test",
            }
        ]
        count = insert_dso_batch(records, temp_db)
        assert count == 1
        assert count_dso(temp_db) == 1

    def test_insert_multiple_dso(self, temp_db: Path):
        """Test inserting multiple DSOs."""
        init_db(temp_db)
        records = [
            {
                "name": f"M{i}",
                "constellation": "Test",
                "ra_hours": i,
                "ra_minutes": 0,
                "ra_seconds": 0,
                "dec_degrees": i,
                "dec_minutes": 0,
                "dec_seconds": 0,
                "ra_decimal": float(i),
                "dec_decimal": float(i),
                "magnitude": 5.0 + i,
                "obj_type": "Galaxy",
                "angular_size": "10.0 x 5.0",
                "cross_ref_messier": f"M{i}",
                "surface_brightness": None if i % 2 else 22.0 + i,
                "source": "test",
            }
            for i in range(1, 6)
        ]
        count = insert_dso_batch(records, temp_db)
        assert count == 5
        assert count_dso(temp_db) == 5

    def test_insert_empty_list(self, temp_db: Path):
        """Test inserting empty list returns 0."""
        count = insert_dso_batch([], temp_db)
        assert count == 0


class TestInsertDSBatch:
    """Tests for double star batch insertion."""

    def test_insert_single_ds(self, temp_db: Path):
        """Test inserting a single double star."""
        init_db(temp_db)
        records = [
            {
                "name": "Mizar",
                "constellation": "Ursa Major",
                "ra_hours": 13,
                "ra_minutes": 23,
                "ra_seconds": 21,
                "dec_degrees": 42,
                "dec_minutes": 0,
                "dec_seconds": 0,
                "ra_decimal": 13.3892,
                "dec_decimal": 42.0,
                "mag_primary": 2.2,
                "mag_secondary": 4.0,
                "separation_arcsec": 14.38,
                "position_angle": 181.5,
                "source": "Struve_from_WDS",
            }
        ]
        count = insert_ds_batch(records, temp_db)
        assert count == 1
        assert count_double_stars(temp_db) == 1

    def test_insert_empty_list(self, temp_db: Path):
        """Test inserting empty list returns 0."""
        count = insert_ds_batch([], temp_db)
        assert count == 0


class TestGetAllDSO:
    """Tests for DSO retrieval."""

    def test_get_all_empty(self, temp_db: Path):
        """Test getting all DSOs from empty database."""
        init_db(temp_db)
        result = get_all_dso(temp_db)
        assert result == []

    def test_get_all_after_insert(self, temp_db: Path):
        """Test getting all DSOs after insertion."""
        init_db(temp_db)
        insert_dso_batch(
            [
                {
                    "name": "M31",
                    "constellation": "Andromeda",
                    "ra_hours": 0,
                    "ra_minutes": 42,
                    "ra_seconds": 42,
                    "dec_degrees": 41,
                    "dec_minutes": 16,
                    "dec_seconds": 49,
                    "ra_decimal": 0.7117,
                    "dec_decimal": 41.2803,
                    "magnitude": 3.4,
                    "obj_type": "Galaxy",
                    "angular_size": "62.0 x 38.0",
                    "cross_ref_messier": "M31",
                    "surface_brightness": 22.5,
                    "source": "test",
                }
            ],
            temp_db,
        )
        result = get_all_dso(temp_db)
        assert len(result) == 1
        assert result[0]["name"] == "M31"
        assert result[0]["surface_brightness"] == pytest.approx(22.5)


class TestGetAllDoubleStars:
    """Tests for double star retrieval."""

    def test_get_all_empty(self, temp_db: Path):
        """Test getting all double stars from empty database."""
        init_db(temp_db)
        result = get_all_double_stars(temp_db)
        assert result == []

    def test_get_all_after_insert(self, temp_db: Path):
        """Test getting all double stars after insertion."""
        init_db(temp_db)
        insert_ds_batch(
            [
                {
                    "name": "Mizar",
                    "constellation": "Ursa Major",
                    "ra_hours": 13,
                    "ra_minutes": 23,
                    "ra_seconds": 21,
                    "dec_degrees": 42,
                    "dec_minutes": 0,
                    "dec_seconds": 0,
                    "ra_decimal": 13.3892,
                    "dec_decimal": 42.0,
                    "mag_primary": 2.2,
                    "mag_secondary": 4.0,
                    "separation_arcsec": 14.38,
                    "position_angle": 181.5,
                    "source": "Struve_from_WDS",
                }
            ],
            temp_db,
        )
        result = get_all_double_stars(temp_db)
        assert len(result) == 1
        assert result[0]["name"] == "Mizar"
