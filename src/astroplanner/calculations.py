"""Limiting magnitude, coordinate transforms, and visibility calculations."""

from __future__ import annotations

import logging
import math
from typing import Any

from astropy import units as u
from astropy.coordinates import AltAz, EarthLocation, SkyCoord
from astropy.time import Time, TimeDelta

logger = logging.getLogger(__name__)

# Reference points for SQM → NELM interpolation
_REF_POINTS: list[tuple[float, float]] = [
    (22.0, 7.0),  # SQM 22.0 → NELM 7.0
    (21.0, 6.4),  # SQM 21.0 → NELM 6.4
    (20.0, 5.7),  # SQM 20.0 → NELM 5.7
    (19.0, 4.9),  # SQM 19.0 → NELM 4.9
]


def interpolate_sqm_to_nelm(sqm: float, ref_points: list[tuple[float, float]]) -> float:
    """Linearly interpolate NELM from SQM using reference points.

    Args:
        sqm: Sky Quality Meter reading.
        ref_points: List of (sqm, nelm) reference pairs.

    Returns:
        Interpolated NELM value.
    """
    ref_points_sorted = sorted(ref_points, key=lambda p: p[0], reverse=True)
    if sqm >= ref_points_sorted[0][0]:
        return ref_points_sorted[0][1]
    if sqm <= ref_points_sorted[-1][0]:
        return ref_points_sorted[-1][1]
    for i in range(len(ref_points_sorted) - 1):
        sqm_low, nelm_low = ref_points_sorted[i]
        sqm_high, nelm_high = ref_points_sorted[i + 1]
        if sqm_low >= sqm >= sqm_high:
            fraction = (sqm - sqm_high) / (sqm_low - sqm_high)
            return nelm_high + fraction * (nelm_low - nelm_high)
    return ref_points_sorted[-1][1]


def calculate_limiting_magnitude(telescope_diameter_mm: float, sqm: float) -> float:
    """Calculate the limiting magnitude for given equipment and sky conditions.

    Uses Bradley Schaefer's formula adapted for SQM input:
        lm = nelm + 5 · log10(D / pupil)

    Args:
        telescope_diameter_mm: Telescope aperture in millimeters.
        sqm: Sky Quality Meter reading (mag/arcsec²).

    Returns:
        Calculated limiting magnitude (higher = can see fainter objects).
    """
    nelm = interpolate_sqm_to_nelm(sqm, _REF_POINTS)
    pupil_mm = 7.0  # Average dark-adapted human pupil diameter
    lm = nelm + 5 * math.log10(telescope_diameter_mm / pupil_mm)
    logger.info(
        "NELM=%.2f, limiting magnitude=%.1f (D=%.1fmm, SQM=%.1f)",
        nelm,
        lm,
        telescope_diameter_mm,
        sqm,
    )
    return lm


def apply_hard_filters(
    magnitude: float,
    brightest_magnitude: float | None,
    faintest_magnitude: float | None,
) -> bool:
    """Check if an object passes hard magnitude filters.

    On the magnitude scale, smaller numbers are brighter objects.

    Args:
        magnitude: Object's apparent visual magnitude.
        brightest_magnitude: Optional bright end of the range; objects
            numerically smaller (brighter) than this are rejected.
        faintest_magnitude: Optional faint end of the range; objects
            numerically larger (fainter) than this are rejected.

    Returns:
        True if the object passes all filters (or no filters set).
    """
    too_bright = brightest_magnitude is not None and magnitude < brightest_magnitude
    too_faint = faintest_magnitude is not None and magnitude > faintest_magnitude
    return not (too_bright or too_faint)


def passes_separation_filter(
    separation_arcsec: float,
    min_separation_arcsec: float | None,
    max_separation_arcsec: float | None,
) -> bool:
    """Check if a double star's angular separation is within bounds.

    Args:
        separation_arcsec: Measured angular separation of the pair (arcsec).
        min_separation_arcsec: Optional lower bound (inclusive).
        max_separation_arcsec: Optional upper bound (inclusive).

    Returns:
        True if the separation passes all filters (or no filters set).
    """
    too_close = (
        min_separation_arcsec is not None and separation_arcsec < min_separation_arcsec
    )
    too_wide = (
        max_separation_arcsec is not None and separation_arcsec > max_separation_arcsec
    )
    return not (too_close or too_wide)


# Margin (mag/arcsec²) above the observer's SQM before an object's mean
# surface brightness is considered washed out (rejected in surface_brightness
# filter mode). OpenNGC SurfBr values are B-band mag/arcsec² within the
# 25 mag/arcsec² isophote; SQM readings are V-band mag/arcsec².
SURFACE_BRIGHTNESS_MARGIN: float = 2.0


def passes_surface_brightness_filter(
    surface_brightness: float,
    sqm: float,
    margin: float = SURFACE_BRIGHTNESS_MARGIN,
) -> bool:
    """Check whether an object's surface brightness is acceptable.

    On the surface brightness scale (mag/arcsec²), larger numbers are
    fainter per unit area. Objects fainter than the observer's sky plus
    the margin are washed out through any aperture and rejected.

    Args:
        surface_brightness: Object mean surface brightness (mag/arcsec²).
        sqm: Observer's SQM reading (mag/arcsec²).
        margin: Allowed margin above the SQM reading.

    Returns:
        True if the object passes the filter.
    """
    return surface_brightness <= sqm + margin


def get_target_alt_az(
    ra_decimal: float,
    dec_decimal: float,
    observer_location: dict[str, float],
    time_utc: Time,
) -> dict[str, float]:
    """Calculate altitude and azimuth for a target at a given time.

    Args:
        ra_decimal: Right Ascension in decimal hours.
        dec_decimal: Declination in decimal degrees.
        observer_location: Dict with 'lat' and 'lon' keys (degrees).
        time_utc: Observation time as astropy Time object.

    Returns:
        Dict with 'altitude' and 'azimuth' keys (degrees).
    """
    target = SkyCoord(
        ra=ra_decimal * u.hourangle, dec=dec_decimal * u.deg, frame="icrs"
    )
    observer = EarthLocation(
        lat=observer_location["lat"] * u.deg, lon=observer_location["lon"] * u.deg
    )
    altaz_frame = AltAz(obstime=time_utc, location=observer)
    altaz = target.transform_to(altaz_frame)
    return {"altitude": float(altaz.alt.deg), "azimuth": float(altaz.az.deg)}


# Azimuth centers for cardinal directions (degrees, 0° = North, 90° = East)
_DIRECTION_CENTERS: dict[str, float] = {
    "north": 0.0,
    "east": 90.0,
    "south": 180.0,
    "west": 270.0,
}

# Half-width of the direction sector (degrees)
SECTOR_HALF_WIDTH_DEG: float = 60.0


def azimuth_within_sector(
    azimuth: float, direction: str, half_width: float = SECTOR_HALF_WIDTH_DEG
) -> bool:
    """Check if an azimuth falls within the sector around a cardinal direction.

    Handles the 0°/360° wraparound (relevant for the north sector).

    Args:
        azimuth: Azimuth in degrees (0-360).
        direction: Cardinal direction ('north', 'south', 'east', 'west').
        half_width: Half-width of the sector in degrees.

    Returns:
        True if the azimuth is within ±half_width of the direction center.
    """
    center = _DIRECTION_CENTERS[direction]
    delta = abs((azimuth - center + 180.0) % 360.0 - 180.0)
    return delta <= half_width


def classify_object_lifecycle(dec_decimal: float, observer_lat: float) -> str:
    """Classify object based on declination and observer latitude.

    Args:
        dec_decimal: Declination in decimal degrees.
        observer_lat: Observer latitude in degrees.

    Returns:
        One of 'circumpolar', 'never_rises', or 'rises_sets'.
    """
    limit = 90.0 - abs(observer_lat)
    if abs(dec_decimal) > limit:
        # Beyond the circumpolar/never-rising limit; same-sign declination
        # never sets, opposite-sign declination never rises.
        if dec_decimal * observer_lat >= 0:
            return "circumpolar"
        return "never_rises"
    return "rises_sets"


# Ratio of solar time to sidereal time (sidereal runs ~1.00274x faster)
_SIDEREAL_RATE: float = 1.00273790935


def find_transit_time(
    ra: float,
    dec: float,
    observer_location: dict[str, float],
    start_time: Time,
    end_time: Time,
) -> Time | None:
    """Find the time when a target crosses the local meridian during a session.

    Meridian transit occurs when local sidereal time equals the target's RA.
    Since LST advances at a constant rate, the transit time is computed
    analytically from the sidereal time at session start.

    Args:
        ra: Right Ascension in decimal hours.
        dec: Declination in decimal degrees.
        observer_location: Dict with 'lat' and 'lon' keys.
        start_time: Session start.
        end_time: Session end.

    Returns:
        Astropy Time of transit, or None if no transit occurs in the window.
    """
    lon = observer_location["lon"] * u.deg
    lst_start = start_time.sidereal_time("apparent", longitude=lon)
    # Sidereal hours until LST reaches RA
    delta_sidereal_h = (ra - lst_start.hour) % 24.0
    delta_solar_h = delta_sidereal_h / _SIDEREAL_RATE
    transit = start_time + TimeDelta(delta_solar_h * 3600.0, format="sec")
    if start_time <= transit <= end_time:
        return transit
    return None


def check_target_visibility(
    target_ra: float,
    target_dec: float,
    start_time: Time,
    end_time: Time,
    observer_location: dict[str, float],
    direction: str,
    min_alt: float,
    max_alt: float,
) -> dict[str, Any]:
    """Check if a target is visible during an observation session.

    Samples the target altitude at intervals during the session.

    Args:
        target_ra: Right Ascension in decimal hours.
        target_dec: Declination in decimal degrees.
        start_time: Session start as astropy Time.
        end_time: Session end as astropy Time.
        observer_location: Dict with 'lat' and 'lon' keys.
        direction: Cardinal direction string.
        min_alt: Minimum acceptable altitude (degrees).
        max_alt: Maximum acceptable altitude (degrees).

    Returns:
        Dict with visibility info: visible, max_altitude, transits,
        transit_time, lifecycle.
    """
    lifecycle = classify_object_lifecycle(target_dec, observer_location["lat"])

    if lifecycle == "never_rises":
        return {
            "visible": False,
            "max_altitude": -999.0,
            "transits": False,
            "transit_time": None,
            "lifecycle": lifecycle,
        }

    # Sample at 15-minute intervals
    duration_days = (end_time - start_time).to_value(u.day)
    num_samples = max(2, int(duration_days * 24 * 4))  # ~15 min intervals
    step = TimeDelta(duration_days * 86400.0 / num_samples, format="sec")
    times = [start_time + i * step for i in range(num_samples + 1)]

    max_altitude = -999.0
    in_sector = False

    for t in times:
        altaz = get_target_alt_az(target_ra, target_dec, observer_location, t)
        alt = altaz["altitude"]
        max_altitude = max(max_altitude, alt)

        # Target is observable if it is within the altitude band and in the
        # requested azimuth sector at some point during the session.
        if min_alt <= alt <= max_alt and azimuth_within_sector(
            altaz["azimuth"], direction
        ):
            in_sector = True

    transit_time = find_transit_time(
        target_ra, target_dec, observer_location, start_time, end_time
    )

    return {
        "visible": in_sector,
        "max_altitude": max_altitude,
        "transits": transit_time is not None,
        "transit_time": transit_time,
        "lifecycle": lifecycle,
    }
