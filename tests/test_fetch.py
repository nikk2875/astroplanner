"""Tests for fetch.py."""

from pathlib import Path

import pytest

from astroplanner.fetch import (
    _dms_to_sexagesimal,
    _hms_to_sexagesimal,
    _parse_dms_to_decimal,
    _parse_hms_to_decimal,
    _parse_wds_line,
    fetch_catalogs,
    fetch_openngc,
    fetch_struve_from_wds,
)

# Real USNO WDS web-format lines (fixed-width, 130 cols), from
# https://crf.usno.navy.mil/data_products/WDS/Webtextfiles/wdsnewerweb1.txt
_WDS_LINE_POS_DEC = (
    "00011+6935STTA253AB    1875 2023   25 353 353 100.5 101.8"
    "  7.57  8.03 B9        +006-007 +012+002 +68 1418 N"
    "    000104.51+693432.0"
)
_WDS_LINE_NEG_DEC = (
    "00076-0433STF3063      1831 2024   58 233 190   1.8   0.9"
    "  9.30 10.29 G0        -067-109 -067-109 -05    2  O"
    "   000735.68-043251.1"
)
_WDS_LINE_NON_STRUVE = (
    "00000+7530A  1248      1904 1982    5 246 235   0.8   0.6"
    " 10.27 11.5  A7IV      +034+005          +74 1056"
    "      000006.64+752859.8"
)


class TestParseHMS:
    """Tests for HMS to decimal conversion."""

    def test_basic_conversion(self):
        """Test basic hms to decimal conversion."""
        assert _parse_hms_to_decimal(0, 42, 42) == pytest.approx(0.7117, abs=1e-3)

    def test_positive_hours(self):
        """Test with positive hours."""
        assert _parse_hms_to_decimal(12, 0, 0) == 12.0

    def test_negative_hours(self):
        """Test with negative hours."""
        result = _parse_hms_to_decimal(-5, 30, 0)
        assert result == pytest.approx(-5.5)

    def test_zero_values(self):
        """Test with all zero values."""
        assert _parse_hms_to_decimal(0, 0, 0) == 0.0


class TestParseDMS:
    """Tests for DMS to decimal conversion."""

    def test_basic_conversion(self):
        """Test basic dms to decimal conversion."""
        assert _parse_dms_to_decimal(41, 16, 49.4) == pytest.approx(41.2804)

    def test_positive_degrees(self):
        """Test with positive degrees."""
        assert _parse_dms_to_decimal(45, 0, 0) == 45.0

    def test_negative_degrees(self):
        """Test with negative degrees."""
        result = _parse_dms_to_decimal(-45, 30, 0)
        assert result == pytest.approx(-45.5)

    def test_zero_values(self):
        """Test with all zero values."""
        assert _parse_dms_to_decimal(0, 0, 0) == 0.0


class TestHMSToSexagesimal:
    """Tests for decimal hours to sexagesimal conversion."""

    def test_basic_conversion(self):
        """Test basic decimal hours to sexagesimal."""
        h, m, s = _hms_to_sexagesimal(0.7117)
        assert h == 0
        assert m == 42
        assert s == pytest.approx(42.12, abs=0.01)

    def test_whole_hours(self):
        """Test with whole hours."""
        h, m, s = _hms_to_sexagesimal(12.0)
        assert h == 12
        assert m == 0
        assert s == 0

    def test_wraparound(self):
        """Test that negative hours are wrapped to 0-24."""
        h, _m, _s = _hms_to_sexagesimal(-1.0)
        assert h == 23


class TestDMSToSexagesimal:
    """Tests for decimal degrees to sexagesimal conversion."""

    def test_basic_conversion(self):
        """Test basic decimal degrees to sexagesimal."""
        d, m, s = _dms_to_sexagesimal(41.2804)
        assert d == 41
        assert m == 16
        assert s == pytest.approx(49.44, abs=0.01)

    def test_negative_degrees(self):
        """Test with negative degrees."""
        d, m, s = _dms_to_sexagesimal(-45.5)
        assert d == -45
        assert m == 30
        assert s == 0


class TestFetchOpenNGC:
    """Tests for OpenNGC fetching."""

    def test_no_data_directory(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        """Test fetch when data directory doesn't exist."""
        # Create a temp data dir without any CSV files
        monkeypatch.setattr("astroplanner.fetch.DATA_DIR", tmp_path / "data")
        result = fetch_openngc(clear=False)
        assert result == 0

    def _write_openngc_csv(self, tmp_path: Path, rows: list[str]) -> None:
        data_dir = tmp_path / "openngc_database_files"
        data_dir.mkdir()
        header = "Name;Type;RA;Dec;Const;V-Mag;M;SurfBr"
        (data_dir / "NGC.csv").write_text("\n".join([header, *rows]), encoding="utf-8")

    def test_surfbr_column_parsed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """The OpenNGC SurfBr column is parsed into surface_brightness."""
        self._write_openngc_csv(
            tmp_path,
            [
                "NGC1097;G;02:46:19.05;+30:16:29.6;For;9.8;;21.35",
                "M0031;G;00:42:41.50;+41:16:09.0;And;4.5;31;",
            ],
        )
        monkeypatch.setattr("astroplanner.fetch.DATA_DIR", tmp_path)
        captured: list[dict] = []
        monkeypatch.setattr(
            "astroplanner.fetch.insert_dso_batch",
            lambda records, db_path=None: captured.extend(records) or len(records),
        )
        monkeypatch.setattr("astroplanner.fetch.init_db", lambda db_path=None: None)

        fetch_openngc(clear=False)

        by_name = {r["name"]: r for r in captured}
        assert by_name["NGC1097"]["surface_brightness"] == pytest.approx(21.35)
        # Blank SurfBr becomes None (no fabricated value)
        assert by_name["M0031"]["surface_brightness"] is None

    def test_negative_dec_preserved(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """Southern declinations keep their sign (regression: double negation)."""
        self._write_openngc_csv(
            tmp_path,
            [
                "NGC1360;PN;03:33:14.65;-25:52:18.2;For;9.4;;",
                "NGC1097;G;02:46:19.05;+30:16:29.6;For;9.8;;",
            ],
        )
        monkeypatch.setattr("astroplanner.fetch.DATA_DIR", tmp_path)
        captured: list[dict] = []
        monkeypatch.setattr(
            "astroplanner.fetch.insert_dso_batch",
            lambda records, db_path=None: captured.extend(records) or len(records),
        )
        monkeypatch.setattr("astroplanner.fetch.init_db", lambda db_path=None: None)

        fetch_openngc(clear=False)

        by_name = {r["name"]: r for r in captured}
        # -25 - 52/60 - 18.2/3600 = -25.8717
        assert by_name["NGC1360"]["dec_decimal"] == pytest.approx(-25.8717, abs=1e-3)
        assert by_name["NGC1360"]["dec_degrees"] == pytest.approx(-25.0)
        assert by_name["NGC1097"]["dec_decimal"] == pytest.approx(30.2749, abs=1e-3)


class TestParseWDSLine:
    """Tests for fixed-width WDS web-format line parsing."""

    def test_fixture_lines_are_130_chars(self):
        """Sanity check: WDS BIBLE web lines are fixed at 130 columns."""
        assert len(_WDS_LINE_POS_DEC) == 130
        assert len(_WDS_LINE_NEG_DEC) == 130
        assert len(_WDS_LINE_NON_STRUVE) == 130

    def test_parse_positive_dec(self):
        """Parse an STT line with positive declination."""
        record = _parse_wds_line(_WDS_LINE_POS_DEC)
        assert record is not None
        assert record["name"] == "STTA253"
        # Precise coords: RA 000104.51 -> 0.01791 h, Dec +69 34 32.0
        assert record["ra_decimal"] == pytest.approx(0.017919, abs=1e-4)
        assert record["dec_decimal"] == pytest.approx(69.5756, abs=1e-3)
        # Most recent measurement wins: PA last=353, sep last=101.8
        assert record["position_angle"] == pytest.approx(353.0)
        assert record["separation_arcsec"] == pytest.approx(101.8)
        assert record["mag_primary"] == pytest.approx(7.57)
        assert record["mag_secondary"] == pytest.approx(8.03)
        assert record["source"] == "Struve_from_WDS"

    def test_parse_negative_dec(self):
        """Parse an STF line with negative declination."""
        record = _parse_wds_line(_WDS_LINE_NEG_DEC)
        assert record is not None
        assert record["name"] == "STF3063"
        assert record["ra_decimal"] == pytest.approx(0.126578, abs=1e-4)
        assert record["dec_decimal"] == pytest.approx(-4.5475, abs=1e-3)
        assert record["position_angle"] == pytest.approx(190.0)
        assert record["separation_arcsec"] == pytest.approx(0.9)
        assert record["mag_primary"] == pytest.approx(9.30)

    def test_non_struve_discoverer_filtered_out(self):
        """Lines whose discoverer is not STF/STT are rejected."""
        assert _parse_wds_line(_WDS_LINE_NON_STRUVE) is None

    def test_short_line_rejected(self):
        """Lines shorter than the magnitude columns are rejected."""
        assert _parse_wds_line("00011+6935STTA") is None


class TestFetchStruveFromWDS:
    """Tests for WDS Struve fetching."""

    def test_no_wds_files(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        """Test fetch when no WDS files exist."""
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        monkeypatch.setattr("astroplanner.fetch.DATA_DIR", data_dir)
        result = fetch_struve_from_wds(clear=False)
        assert result == 0


class TestFetchCatalogs:
    """Tests for main fetch_catalogs entry point."""

    def test_fetch_with_no_data(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        """Test fetch with no source data files."""
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        monkeypatch.setattr("astroplanner.fetch.DATA_DIR", data_dir)
        # Should not raise, just return 0 counts
        fetch_catalogs(clear=False)
