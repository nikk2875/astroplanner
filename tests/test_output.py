"""Tests for markdown observation-list generation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from astroplanner.config import SessionConfig
from astroplanner.output import (
    _format_dec_sexagesimal,
    _format_ra_sexagesimal,
    generate_markdown,
    save_markdown,
)


def _make_config() -> SessionConfig:
    return SessionConfig(
        latitude=40.0,
        longitude=-74.0,
        start_time="2025-01-15T21:00:00",
        end_time="2025-01-16T03:00:00",
        direction="south",
        min_altitude=20.0,
        max_altitude=90.0,
        telescope_diameter_mm=200.0,
        sqm=21.0,
        catalog_type="dso",
    )


def _make_dso_target(**overrides: Any) -> dict[str, Any]:
    target: dict[str, Any] = {
        "name": "M42",
        "constellation": "Orion",
        "ra_hours": 5,
        "ra_minutes": 30,
        "ra_seconds": 0.0,
        "dec_degrees": 0,
        "dec_minutes": 0,
        "dec_seconds": 0,
        "magnitude": 3.5,
        "obj_type": "nebula",
        "angular_size": "85 x 60 arcmin",
        "max_altitude": 25.0,
        "transits": True,
        "limiting_mag": 13.7,
    }
    target.update(overrides)
    return target


class TestFormatHelpers:
    def test_format_ra_sexagesimal(self):
        assert _format_ra_sexagesimal(1, 2, 3.456) == "01h 02m 03.456s"

    def test_format_dec_negative(self):
        assert _format_dec_sexagesimal(-12, 30, 0.0) == "-12d 30m 00.000s"

    def test_format_dec_positive(self):
        assert _format_dec_sexagesimal(12, 30, 0.0) == "+12d 30m 00.000s"


class TestGenerateMarkdownDSO:
    def test_contains_session_details_and_target(self):
        content = generate_markdown([_make_dso_target()], "dso", _make_config())
        assert "# AstroPlanner Observation List" in content
        assert "| Limiting Magnitude | 13.7 |" in content
        assert "M42" in content
        assert "3.5" in content

    def test_missing_magnitude_shows_placeholder(self):
        """A None magnitude must not raise and renders as an em dash."""
        content = generate_markdown(
            [_make_dso_target(magnitude=None)], "dso", _make_config()
        )
        assert "— | nebula" in content

    def test_surface_brightness_rendered(self):
        """The DSO table gains an SB column showing surface brightness."""
        content = generate_markdown(
            [_make_dso_target(surface_brightness=21.5)], "dso", _make_config()
        )
        assert "| Mag | SB |" in content
        assert "| 21.5 |" in content

    def test_missing_surface_brightness_shows_placeholder(self):
        """Non-galaxies (no SB value) render an em dash in the SB column."""
        content = generate_markdown(
            [_make_dso_target(surface_brightness=None)], "dso", _make_config()
        )
        assert "| 3.5 | — |" in content

    def test_direction_sector_uses_constant(self):
        content = generate_markdown([], "dso", _make_config())
        assert "south (±60° sector)" in content


class TestGenerateMarkdownDoubleStars:
    def _ds_target(self, **overrides: Any) -> dict[str, Any]:
        target: dict[str, Any] = {
            "name": "STF3053",
            "constellation": "Unknown",
            "ra_hours": 0,
            "ra_minutes": 2,
            "ra_seconds": 36.08,
            "dec_degrees": 66,
            "dec_minutes": 5,
            "dec_seconds": 56.3,
            "mag_primary": 5.96,
            "mag_secondary": 7.17,
            "separation_arcsec": 18.0,
            "position_angle": 69.0,
            "max_altitude": 80.0,
            "transits": True,
            "limiting_mag": 13.7,
        }
        target.update(overrides)
        return target

    def test_magnitudes_rendered(self):
        content = generate_markdown([self._ds_target()], "double_stars", _make_config())
        assert "6.0/7.2" in content  # magnitudes formatted to 1 decimal
        assert "STF3053" in content

    def test_missing_secondary_magnitude(self):
        content = generate_markdown(
            [self._ds_target(mag_secondary=None)],
            "double_stars",
            _make_config(),
        )
        assert "6.0/—" in content

    def test_missing_separation_and_pa(self):
        content = generate_markdown(
            [self._ds_target(separation_arcsec=None, position_angle=None)],
            "double_stars",
            _make_config(),
        )
        # Row must still be produced without raising
        assert "STF3053" in content


class TestSaveMarkdown:
    def test_writes_file(self, tmp_path: Path):
        out = tmp_path / "out.md"
        save_markdown("# hello\n", str(out))
        assert out.read_text(encoding="utf-8") == "# hello\n"
