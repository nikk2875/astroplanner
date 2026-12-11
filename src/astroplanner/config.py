"""YAML config parsing and Pydantic validation."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Literal

import yaml
from astropy.time import Time
from pydantic import BaseModel, Field, field_validator, model_validator

logger = logging.getLogger(__name__)


def _parse_datetime(value: str) -> Time:
    """Parse an ISO 8601 datetime string into an astropy Time.

    astropy's Time does not accept ISO strings with a +HH:MM offset
    (e.g. "2025-01-15T21:00:00+01:00"), so fall back to
    datetime.fromisoformat for those.
    """
    try:
        return Time(value)
    except (ValueError, TypeError):
        try:
            return Time(datetime.fromisoformat(value))
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Invalid ISO 8601 datetime: {value!r}") from exc


class SessionConfig(BaseModel):
    """Configuration for an observation session."""

    latitude: float = Field(..., ge=-90, le=90, description="Observer latitude")
    longitude: float = Field(..., ge=-180, le=180, description="Observer longitude")
    start_time: str = Field(..., description="Session start (ISO 8601 with TZ)")
    end_time: str = Field(..., description="Session end (ISO 8601 with TZ)")
    direction: Literal["north", "south", "east", "west"]
    min_altitude: float = Field(
        ..., ge=0, le=90, description="Min altitude above horizon (degrees)"
    )
    max_altitude: float = Field(
        ..., ge=0, le=90, description="Max altitude above horizon (degrees)"
    )
    telescope_diameter_mm: float = Field(
        ..., gt=0, description="Telescope aperture in mm"
    )
    sqm: float = Field(..., ge=18.0, le=23.0, description="SQM reading from your meter")
    # Hard magnitude range as numeric bounds on the magnitude scale:
    # smaller number = brighter. Both optional.
    brightest_magnitude: float | None = None
    faintest_magnitude: float | None = None
    catalog_type: Literal["dso", "double_stars"]
    # Which criterion filters DSOs: total magnitude (default) or surface
    # brightness. In "surface_brightness" mode, objects with a SurfBr value
    # are filtered on it (rejected when fainter than SQM + margin); objects
    # without one (clusters, nebulae) fall back to the magnitude filters.
    filter_mode: Literal["magnitude", "surface_brightness"] = "magnitude"
    # Optional angular separation range (arcsec) for double stars. Both
    # optional; bounds are inclusive. Only double_stars rows have separations.
    min_separation_arcsec: float | None = None
    max_separation_arcsec: float | None = None

    @field_validator("start_time", "end_time", mode="before")
    @classmethod
    def parse_datetime(cls, v: str) -> str:
        """Validate that the string is parseable as ISO 8601."""
        _parse_datetime(v)
        return v

    @model_validator(mode="after")
    def check_time_order(self) -> SessionConfig:
        """Ensure start_time is before end_time.

        Must be a model-level validator: field validators for start_time
        run before end_time is populated in the model data.
        """
        if self.start_time_obj >= self.end_time_obj:
            raise ValueError("start_time must be before end_time")
        return self

    @property
    def start_time_obj(self) -> Time:
        """Return start_time as an astropy Time object."""
        return _parse_datetime(self.start_time)

    @property
    def end_time_obj(self) -> Time:
        """Return end_time as an astropy Time object."""
        return _parse_datetime(self.end_time)


def load_config(config_path: str = "input.yaml") -> SessionConfig:
    """Load and validate a session config from a YAML file.

    Args:
        config_path: Path to the YAML config file.

    Returns:
        Validated SessionConfig.

    Raises:
        FileNotFoundError: If the config file does not exist.
        yaml.YAMLError: If the file is not valid YAML.
        ValueError: If validation fails.
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    logger.info("Loading config from %s", config_path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data is None:
        raise ValueError(f"Config file is empty: {config_path}")

    config = SessionConfig(**data)
    logger.info(
        "Config validated: lat=%.4f, lon=%.4f, %s to %s",
        config.latitude,
        config.longitude,
        config.start_time,
        config.end_time,
    )
    return config
