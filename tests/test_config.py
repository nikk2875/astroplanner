"""Tests for config.py."""

import pytest
from pydantic import ValidationError

from astroplanner.config import SessionConfig, load_config


class TestSessionConfig:
    """Tests for SessionConfig Pydantic model."""

    def test_valid_config(self):
        """Test creating a valid config."""
        config = SessionConfig(
            latitude=40.7128,
            longitude=-74.0060,
            start_time="2025-01-15T21:00:00+01:00",
            end_time="2025-01-16T03:00:00+01:00",
            direction="south",
            min_altitude=20,
            max_altitude=80,
            telescope_diameter_mm=200,
            sqm=21.5,
            catalog_type="dso",
        )
        assert config.latitude == 40.7128
        assert config.longitude == -74.0060
        assert config.direction == "south"
        assert config.catalog_type == "dso"

    def test_invalid_latitude(self):
        """Test that latitude outside -90 to 90 is rejected."""
        with pytest.raises(ValidationError):
            SessionConfig(
                latitude=91,
                longitude=0,
                start_time="2025-01-15T21:00:00+01:00",
                end_time="2025-01-16T03:00:00+01:00",
                direction="south",
                min_altitude=20,
                max_altitude=80,
                telescope_diameter_mm=200,
                sqm=21.5,
                catalog_type="dso",
            )

    def test_invalid_longitude(self):
        """Test that longitude outside -180 to 180 is rejected."""
        with pytest.raises(ValidationError):
            SessionConfig(
                latitude=0,
                longitude=181,
                start_time="2025-01-15T21:00:00+01:00",
                end_time="2025-01-16T03:00:00+01:00",
                direction="south",
                min_altitude=20,
                max_altitude=80,
                telescope_diameter_mm=200,
                sqm=21.5,
                catalog_type="dso",
            )

    def test_invalid_direction(self):
        """Test that invalid direction is rejected."""
        with pytest.raises(ValidationError):
            SessionConfig(
                latitude=0,
                longitude=0,
                start_time="2025-01-15T21:00:00+01:00",
                end_time="2025-01-16T03:00:00+01:00",
                direction="up",
                min_altitude=20,
                max_altitude=80,
                telescope_diameter_mm=200,
                sqm=21.5,
                catalog_type="dso",
            )

    def test_invalid_sqm_range(self):
        """Test that SQM outside 18-23 is rejected."""
        with pytest.raises(ValidationError):
            SessionConfig(
                latitude=0,
                longitude=0,
                start_time="2025-01-15T21:00:00+01:00",
                end_time="2025-01-16T03:00:00+01:00",
                direction="south",
                min_altitude=20,
                max_altitude=80,
                telescope_diameter_mm=200,
                sqm=24.0,
                catalog_type="dso",
            )

    def test_invalid_telescope_diameter(self):
        """Test that non-positive telescope diameter is rejected."""
        with pytest.raises(ValidationError):
            SessionConfig(
                latitude=0,
                longitude=0,
                start_time="2025-01-15T21:00:00+01:00",
                end_time="2025-01-16T03:00:00+01:00",
                direction="south",
                min_altitude=20,
                max_altitude=80,
                telescope_diameter_mm=0,
                sqm=21.5,
                catalog_type="dso",
            )

    def test_optional_magnitude_filters(self):
        """Test optional magnitude filters."""
        config = SessionConfig(
            latitude=0,
            longitude=0,
            start_time="2025-01-15T21:00:00+01:00",
            end_time="2025-01-16T03:00:00+01:00",
            direction="south",
            min_altitude=20,
            max_altitude=80,
            telescope_diameter_mm=200,
            sqm=21.5,
            brightest_magnitude=3,
            faintest_magnitude=14,
            catalog_type="dso",
        )
        assert config.brightest_magnitude == 3
        assert config.faintest_magnitude == 14

    def test_filter_mode_default(self):
        """filter_mode defaults to 'magnitude' when absent."""
        config = SessionConfig(
            latitude=0,
            longitude=0,
            start_time="2025-01-15T21:00:00+01:00",
            end_time="2025-01-16T03:00:00+01:00",
            direction="south",
            min_altitude=20,
            max_altitude=80,
            telescope_diameter_mm=200,
            sqm=21.5,
            catalog_type="dso",
        )
        assert config.filter_mode == "magnitude"

    def test_separation_bounds_default_none(self):
        """Separation bounds are optional and default to None."""
        config = SessionConfig(
            latitude=0,
            longitude=0,
            start_time="2025-01-15T21:00:00+01:00",
            end_time="2025-01-16T03:00:00+01:00",
            direction="south",
            min_altitude=20,
            max_altitude=80,
            telescope_diameter_mm=200,
            sqm=21.5,
            catalog_type="double_stars",
        )
        assert config.min_separation_arcsec is None
        assert config.max_separation_arcsec is None

    def test_separation_bounds_parsed(self):
        config = SessionConfig(
            latitude=0,
            longitude=0,
            start_time="2025-01-15T21:00:00+01:00",
            end_time="2025-01-16T03:00:00+01:00",
            direction="south",
            min_altitude=20,
            max_altitude=80,
            telescope_diameter_mm=200,
            sqm=21.5,
            catalog_type="double_stars",
            min_separation_arcsec=1.0,
            max_separation_arcsec=30.0,
        )
        assert config.min_separation_arcsec == 1.0
        assert config.max_separation_arcsec == 30.0

    def test_filter_mode_surface_brightness(self):
        config = SessionConfig(
            latitude=0,
            longitude=0,
            start_time="2025-01-15T21:00:00+01:00",
            end_time="2025-01-16T03:00:00+01:00",
            direction="south",
            min_altitude=20,
            max_altitude=80,
            telescope_diameter_mm=200,
            sqm=21.5,
            catalog_type="dso",
            filter_mode="surface_brightness",
        )
        assert config.filter_mode == "surface_brightness"

    def test_time_order_validation(self):
        """Test that start_time must be before end_time."""
        with pytest.raises(ValidationError):
            SessionConfig(
                latitude=0,
                longitude=0,
                start_time="2025-01-16T03:00:00+01:00",
                end_time="2025-01-15T21:00:00+01:00",
                direction="south",
                min_altitude=20,
                max_altitude=80,
                telescope_diameter_mm=200,
                sqm=21.5,
                catalog_type="dso",
            )

    def test_start_equals_end_time(self):
        """Test that equal start and end times are rejected."""
        with pytest.raises(ValidationError):
            SessionConfig(
                latitude=0,
                longitude=0,
                start_time="2025-01-15T21:00:00+01:00",
                end_time="2025-01-15T21:00:00+01:00",
                direction="south",
                min_altitude=20,
                max_altitude=80,
                telescope_diameter_mm=200,
                sqm=21.5,
                catalog_type="dso",
            )


class TestLoadConfig:
    """Tests for load_config function."""

    def test_load_config_file_not_found(self, tmp_path):
        """Test that missing config file raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            load_config(str(tmp_path / "nonexistent.yaml"))

    def test_load_config_empty_file(self, tmp_path):
        """Test that empty config file raises ValueError."""
        config_file = tmp_path / "empty.yaml"
        config_file.write_text("")
        with pytest.raises(ValueError):
            load_config(str(config_file))

    def test_load_config_valid_file(self, tmp_path):
        """Test loading a valid config file."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
latitude: 40.7128
longitude: -74.0060
start_time: "2025-01-15T21:00:00+01:00"
end_time: "2025-01-16T03:00:00+01:00"
direction: south
min_altitude: 20
max_altitude: 80
telescope_diameter_mm: 200
sqm: 21.5
catalog_type: dso
""")
        config = load_config(str(config_file))
        assert config.latitude == 40.7128
        assert config.direction == "south"
        assert config.catalog_type == "dso"
