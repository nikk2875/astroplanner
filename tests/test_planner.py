"""End-to-end tests for the session planning pipeline.

The database layer is stubbed out (no SQLite file is touched); the real
config loading, magnitude filtering, visibility calculations, and markdown
output are exercised.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

import astroplanner.planner as planner_module

BASE_CONFIG: dict[str, Any] = {
    "latitude": 40.0,
    "longitude": -74.0,
    "start_time": "2025-01-15T21:00:00",
    "end_time": "2025-01-16T03:00:00",
    "direction": "south",
    "min_altitude": 20.0,
    "max_altitude": 90.0,
    "telescope_diameter_mm": 200.0,
    "sqm": 21.0,
    "catalog_type": "dso",
}


def _make_target(**overrides: Any) -> dict[str, Any]:
    # dec 0 (vs observer lat +40) so the target culminates due south at
    # alt ~50 deg, safely inside the south azimuth sector.
    target: dict[str, Any] = {
        "name": "TEST_TARGET",
        "constellation": "Testus",
        "ra_hours": 2,
        "ra_minutes": 0,
        "ra_seconds": 0.0,
        "dec_degrees": 0,
        "dec_minutes": 0,
        "dec_seconds": 0,
        "magnitude": 8.0,
        "ra_decimal": 2.0,
        "dec_decimal": 0.0,
        "obj_type": "galaxy",
        "angular_size": "10 x 5 arcmin",
    }
    target.update(overrides)
    return target


@pytest.fixture
def stub_catalog(monkeypatch):
    """Stub out DB access; returns (dso_rows, ds_rows) lists to populate."""
    dso_rows: list[dict[str, Any]] = []
    ds_rows: list[dict[str, Any]] = []
    monkeypatch.setattr(planner_module, "init_db", lambda: None)
    monkeypatch.setattr(planner_module, "get_all_dso", lambda: list(dso_rows))
    monkeypatch.setattr(planner_module, "get_all_double_stars", lambda: list(ds_rows))
    return dso_rows, ds_rows


def _write_config(tmp_path: Path, **overrides: Any) -> str:
    data = dict(BASE_CONFIG)
    data.update(overrides)
    config_path = tmp_path / "input.yaml"
    config_path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return str(config_path)


class TestPlanSession:
    def test_writes_output_for_visible_target(self, stub_catalog, tmp_path):
        dso_rows, _ = stub_catalog
        dso_rows.append(_make_target())
        config_path = _write_config(tmp_path)
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        assert output_path.exists()
        content = output_path.read_text(encoding="utf-8")
        assert "TEST_TARGET" in content

    def test_faint_target_filtered_by_limiting_magnitude(self, stub_catalog, tmp_path):
        """A target far fainter than the limiting magnitude is dropped."""
        dso_rows, _ = stub_catalog
        dso_rows.append(_make_target(magnitude=25.0))
        config_path = _write_config(tmp_path)
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        # No observable targets remain, so no output file is written
        assert not output_path.exists()

    def test_brightest_magnitude_filter(self, stub_catalog, tmp_path):
        dso_rows, _ = stub_catalog
        dso_rows.append(_make_target(magnitude=3.0))
        config_path = _write_config(tmp_path, brightest_magnitude=5.0)
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        # mag 3.0 is brighter than the brightest_magnitude=5 bound -> dropped
        assert not output_path.exists()

    def test_faintest_magnitude_filter(self, stub_catalog, tmp_path):
        dso_rows, _ = stub_catalog
        dso_rows.append(_make_target(magnitude=8.0))
        config_path = _write_config(tmp_path, faintest_magnitude=6.0)
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        # mag 8.0 is fainter than the faintest_magnitude=6 bound -> dropped
        assert not output_path.exists()

    def test_surface_brightness_mode_rejects_diffuse(self, stub_catalog, tmp_path):
        """In SB mode, objects fainter than SQM + 2 mag/arcsec² are dropped."""
        dso_rows, _ = stub_catalog
        # sqm=21.0 -> ceiling is 23.0; SB 25.0 is too diffuse even though the
        # total magnitude (8.0) would pass every magnitude filter.
        dso_rows.append(_make_target(surface_brightness=25.0))
        config_path = _write_config(tmp_path, filter_mode="surface_brightness")
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        assert not output_path.exists()

    def test_surface_brightness_mode_keeps_compact(self, stub_catalog, tmp_path):
        """In SB mode, objects at or above the SQM + 2 ceiling are kept."""
        dso_rows, _ = stub_catalog
        dso_rows.append(_make_target(surface_brightness=22.5))
        config_path = _write_config(tmp_path, filter_mode="surface_brightness")
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        assert output_path.exists()
        content = output_path.read_text(encoding="utf-8")
        assert "TEST_TARGET" in content

    def test_surface_brightness_mode_falls_back_to_magnitude(
        self, stub_catalog, tmp_path
    ):
        """Objects without an SB value are filtered on magnitude in SB mode."""
        dso_rows, _ = stub_catalog
        # No surface_brightness key -> magnitude path applies.
        dso_rows.append(_make_target(surface_brightness=None))
        dso_rows.append(
            _make_target(name="TOO_DIFFUSE", surface_brightness=None, magnitude=25.0)
        )
        config_path = _write_config(tmp_path, filter_mode="surface_brightness")
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        content = output_path.read_text(encoding="utf-8")
        assert "TEST_TARGET" in content
        assert "TOO_DIFFUSE" not in content

    def test_default_mode_ignores_surface_brightness(self, stub_catalog, tmp_path):
        """In the default magnitude mode, SB values never filter anything."""
        dso_rows, _ = stub_catalog
        dso_rows.append(_make_target(surface_brightness=28.0))
        config_path = _write_config(tmp_path)  # filter_mode defaults to magnitude
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        assert output_path.exists()
        content = output_path.read_text(encoding="utf-8")
        assert "TEST_TARGET" in content

    def test_never_rising_target_not_visible(self, stub_catalog, tmp_path):
        dso_rows, _ = stub_catalog
        # dec -80 never rises for a +40 latitude observer
        dso_rows.append(_make_target(dec_decimal=-80.0, dec_degrees=-80))
        config_path = _write_config(tmp_path)
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        assert not output_path.exists()

    def test_double_stars_catalog_type(self, stub_catalog, tmp_path):
        _, ds_rows = stub_catalog
        ds_rows.append(
            _make_target(
                name="STF_TEST",
                magnitude=None,
                mag_primary=8.0,
                mag_secondary=None,
            )
        )
        config_path = _write_config(tmp_path, catalog_type="double_stars")
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        assert output_path.exists()
        content = output_path.read_text(encoding="utf-8")
        assert "STF_TEST" in content

    def test_double_star_filter_uses_fainter_component(self, stub_catalog, tmp_path):
        """A pair whose secondary is fainter than the limiting mag is dropped."""
        _, ds_rows = stub_catalog
        ds_rows.append(
            _make_target(
                name="FAINT_SECONDARY",
                magnitude=None,
                mag_primary=8.0,
                mag_secondary=25.0,
            )
        )
        config_path = _write_config(tmp_path, catalog_type="double_stars")
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        # The secondary (mag 25) exceeds any plausible limiting magnitude
        assert not output_path.exists()

    def test_double_star_separation_min_filter(self, stub_catalog, tmp_path):
        _, ds_rows = stub_catalog
        ds_rows.append(
            _make_target(
                name="TOO_CLOSE",
                magnitude=None,
                mag_primary=8.0,
                mag_secondary=10.0,
                separation_arcsec=0.5,
            )
        )
        config_path = _write_config(
            tmp_path, catalog_type="double_stars", min_separation_arcsec=1.0
        )
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        assert not output_path.exists()

    def test_double_star_separation_max_filter(self, stub_catalog, tmp_path):
        _, ds_rows = stub_catalog
        ds_rows.append(
            _make_target(
                name="TOO_WIDE",
                magnitude=None,
                mag_primary=8.0,
                mag_secondary=10.0,
                separation_arcsec=120.0,
            )
        )
        config_path = _write_config(
            tmp_path, catalog_type="double_stars", max_separation_arcsec=30.0
        )
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        assert not output_path.exists()

    def test_double_star_separation_in_bounds_kept(self, stub_catalog, tmp_path):
        _, ds_rows = stub_catalog
        ds_rows.append(
            _make_target(
                name="WELL_SPLIT",
                magnitude=None,
                mag_primary=8.0,
                mag_secondary=10.0,
                separation_arcsec=10.0,
            )
        )
        config_path = _write_config(
            tmp_path,
            catalog_type="double_stars",
            min_separation_arcsec=1.0,
            max_separation_arcsec=30.0,
        )
        output_path = tmp_path / "output.md"

        planner_module.plan_session(config_path, str(output_path))

        assert output_path.exists()
        content = output_path.read_text(encoding="utf-8")
        assert "WELL_SPLIT" in content
