"""Data fetcher: downloads astronomical catalogs and populates SQLite database."""

from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import Any

from astroplanner.catalog import (
    DB_PATH,
    clear_table,
    init_db,
    insert_ds_batch,
    insert_dso_batch,
)

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"


def _parse_hms_to_decimal(hours: float, minutes: float, seconds: float) -> float:
    """Convert hours/minutes/seconds to decimal hours."""
    sign = 1 if hours >= 0 else -1
    return sign * (abs(hours) + abs(minutes) / 60 + abs(seconds) / 3600)


def _parse_dms_to_decimal(degrees: float, minutes: float, seconds: float) -> float:
    """Convert degrees/minutes/seconds to decimal degrees."""
    sign = 1 if degrees >= 0 else -1
    return sign * (abs(degrees) + abs(minutes) / 60 + abs(seconds) / 3600)


def _hms_to_sexagesimal(hours_decimal: float) -> tuple[float, float, float]:
    """Convert decimal hours to (hours, minutes, seconds)."""
    if hours_decimal < 0:
        hours_decimal += 24
    hours = int(hours_decimal)
    remainder = (hours_decimal - hours) * 60
    minutes = int(remainder)
    seconds = (remainder - minutes) * 60
    return float(hours), float(minutes), float(round(seconds, 3))


def _dms_to_sexagesimal(deg_decimal: float) -> tuple[float, float, float]:
    """Convert decimal degrees to (degrees, minutes, seconds)."""
    sign = 1 if deg_decimal >= 0 else -1
    abs_deg = abs(deg_decimal)
    degrees = int(abs_deg)
    remainder = (abs_deg - degrees) * 60
    minutes = int(remainder)
    seconds = (remainder - minutes) * 60
    return sign * float(degrees), float(minutes), float(round(seconds, 3))


def fetch_openngc(clear: bool = False) -> int:
    """Fetch and parse OpenNGC CSV files.

    Args:
        clear: If True, clear the DSO table before inserting.

    Returns:
        Number of objects inserted.
    """
    data_dir = DATA_DIR / "openngc_database_files"
    if not data_dir.exists():
        logger.warning("OpenNGC data directory not found: %s", data_dir)
        return 0

    csv_files = sorted(data_dir.glob("*.csv"))
    if not csv_files:
        logger.warning("No CSV files found in %s", data_dir)
        return 0

    records: list[dict[str, Any]] = []
    for csv_file in csv_files:
        logger.info("Parsing OpenNGC file: %s", csv_file.name)
        with csv_file.open(encoding="utf-8", newline="") as f:
            # OpenNGC files are semicolon-delimited with a header row.
            # Relevant columns: Name, Type, RA (HH:MM:SS.ss), Dec (+/-DD:MM:SS.s),
            # Const, V-Mag, M (Messier cross-reference), MajAx, MinAx (arcmin).
            reader = csv.DictReader(f, delimiter=";")
            for row in reader:
                try:
                    name = (row.get("Name") or "").strip()
                    if not name:
                        continue

                    # Parse RA (HH:MM:SS.ss)
                    ra_parts = (row.get("RA") or "").strip().split(":")
                    ra_hours = float(ra_parts[0]) if len(ra_parts) > 0 else 0
                    ra_minutes = float(ra_parts[1]) if len(ra_parts) > 1 else 0
                    ra_seconds = float(ra_parts[2]) if len(ra_parts) > 2 else 0
                    ra_decimal = _parse_hms_to_decimal(ra_hours, ra_minutes, ra_seconds)

                    # Parse Dec (+/-DD:MM:SS.s). The leading degree component
                    # keeps its sign character after lstrip("+"), so float()
                    # on it yields the signed degrees directly — negating again
                    # would flip southern declinations back to positive.
                    dec_str = (row.get("Dec") or "").strip()
                    dec_parts = dec_str.lstrip("+").split(":")
                    dec_degrees = float(dec_parts[0]) if len(dec_parts) > 0 else 0
                    dec_minutes = float(dec_parts[1]) if len(dec_parts) > 1 else 0
                    dec_seconds = float(dec_parts[2]) if len(dec_parts) > 2 else 0
                    dec_decimal = _parse_dms_to_decimal(
                        dec_degrees, dec_minutes, dec_seconds
                    )

                    # Parse magnitude (V-Mag column)
                    mag_str = (row.get("V-Mag") or "").strip()
                    try:
                        magnitude = float(mag_str)
                    except (ValueError, TypeError):
                        magnitude = 20.0  # Default: too faint

                    # Filter out objects too faint for amateur use
                    if magnitude > 15:
                        continue

                    obj_type = (row.get("Type") or "Unknown").strip() or "Unknown"
                    constellation = (row.get("Const") or "Unknown").strip() or "Unknown"

                    # Angular size from major/minor axes (arcmin)
                    maj_ax = (row.get("MajAx") or "").strip()
                    min_ax = (row.get("MinAx") or "").strip()
                    if maj_ax and min_ax:
                        angular_size = f"{maj_ax} x {min_ax}"
                    else:
                        angular_size = "Unknown"

                    # Messier cross-reference: OpenNGC 'M' column (e.g. "031")
                    m_ref = (row.get("M") or "").strip()
                    cross_ref = f"M{int(m_ref)}" if m_ref else None

                    # Surface brightness: OpenNGC 'SurfBr' column (galaxies only;
                    # mean B-band mag/arcsec² within the 25 mag/arcsec² isophote)
                    sb_str = (row.get("SurfBr") or "").strip()
                    try:
                        surface_brightness: float | None = float(sb_str)
                    except (ValueError, TypeError):
                        surface_brightness = None

                    ra_h, ra_m, ra_s = _hms_to_sexagesimal(ra_decimal)
                    dec_d, dec_m, dec_s = _dms_to_sexagesimal(dec_decimal)

                    records.append(
                        {
                            "name": name,
                            "constellation": constellation,
                            "ra_hours": ra_h,
                            "ra_minutes": ra_m,
                            "ra_seconds": ra_s,
                            "dec_degrees": dec_d,
                            "dec_minutes": dec_m,
                            "dec_seconds": dec_s,
                            "ra_decimal": ra_decimal,
                            "dec_decimal": dec_decimal,
                            "magnitude": magnitude,
                            "obj_type": obj_type,
                            "angular_size": angular_size if angular_size else "Unknown",
                            "cross_ref_messier": cross_ref,
                            "surface_brightness": surface_brightness,
                            "source": "OpenNGC",
                        }
                    )
                except (IndexError, ValueError) as exc:
                    logger.debug("Skipping malformed row in %s: %s", csv_file.name, exc)
                    continue

    if clear:
        clear_table("deep_sky_objects")
    else:
        init_db()

    if records:
        inserted = insert_dso_batch(records)
        logger.info("OpenNGC: %d records parsed, %d inserted", len(records), inserted)
    else:
        logger.info("OpenNGC: no valid records found")

    return len(records)


# Fixed-width column layout of USNO WDS web files, per the "WDS BIBLE"
# (https://crf.usno.navy.mil/data_products/WDS/Webtextfiles/wdsweb_format.txt).
# All slices are 0-indexed [start:end] on the raw 130-char lines.
_WDS_DISCOVERER_SLICE = slice(10, 17)  # Cols 11-17: Discoverer & number
_WDS_PRECISE_COORDS_SLICE = slice(112, 130)  # Cols 113-130: HHMMSS.ss+/-DDMMSS.s
_WDS_PA_FIRST_SLICE = slice(38, 41)  # Cols 39-41
_WDS_PA_LAST_SLICE = slice(42, 45)  # Cols 43-45
_WDS_SEP_FIRST_SLICE = slice(46, 51)  # Cols 47-51
_WDS_SEP_LAST_SLICE = slice(52, 57)  # Cols 53-57
_WDS_MAG_PRIMARY_SLICE = slice(58, 63)  # Cols 59-63
_WDS_MAG_SECONDARY_SLICE = slice(64, 69)  # Cols 65-69


def _parse_wds_line(line: str) -> dict[str, Any] | None:
    """Parse one fixed-width WDS web file line (USNO "WDS BIBLE" layout).

    Only Struve (STF) and Struve-Theodorescu (STT) discoverer entries are
    kept. Coordinates come from the precise-coordinate column when present;
    otherwise the coarse identifier coordinates (cols 1-10) are used.

    Args:
        line: Raw line from a wds*.txt web file (unstripped; columns matter).

    Returns:
        Parsed record dict, or None if the line is not an STF/STT entry.
    """
    if len(line) < 69:
        return None

    discoverer = line[_WDS_DISCOVERER_SLICE].strip()
    if not discoverer.startswith(("STF", "STT")):
        return None

    ra_decimal: float | None = None
    dec_decimal: float | None = None

    # Precise coordinates: HHMMSS.ss + sign DDMMSS.s (18 chars)
    if len(line) >= 130:
        precise = line[_WDS_PRECISE_COORDS_SLICE].strip()
        # The dec sign separates the RA and Dec halves; its index varies
        # with the width of the RA seconds field (e.g. "04.5" vs "04.51"),
        # so locate it dynamically instead of assuming a fixed position.
        sign_idx = max(precise.find("+"), precise.find("-"))
        if sign_idx > 0:
            try:
                ra_part = precise[:sign_idx]
                dec_part = precise[sign_idx + 1 :]
                ra_decimal = _parse_hms_to_decimal(
                    float(ra_part[0:2]), float(ra_part[2:4]), float(ra_part[4:])
                )
                dec_sign = -1.0 if precise[sign_idx] == "-" else 1.0
                dec_decimal = _parse_dms_to_decimal(
                    dec_sign * float(dec_part[0:2]),
                    float(dec_part[2:4]),
                    float(dec_part[4:]),
                )
            except ValueError:
                ra_decimal = None
                dec_decimal = None

    if ra_decimal is None or dec_decimal is None:
        # Fall back to the coarse identifier coordinates (cols 1-10):
        # RA "hhmm" + tenths of a minute, then Dec sign "ddmm".
        id_coords = line[0:10]
        sign_idx = id_coords.find("+", 1)
        if sign_idx < 0:
            sign_idx = id_coords.find("-", 1)
        if sign_idx != 5:
            return None
        try:
            ra_decimal = _parse_hms_to_decimal(
                float(id_coords[0:2]),
                float(id_coords[2:4]),
                float(id_coords[4:5]) * 6.0,
            )
            dec_sign = -1.0 if id_coords[5] == "-" else 1.0
            dec_decimal = _parse_dms_to_decimal(
                dec_sign * float(id_coords[6:8]), float(id_coords[8:10]), 0.0
            )
        except ValueError:
            return None

    def _float_or_none(text: str) -> float | None:
        text = text.strip()
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            return None

    # Prefer the most recent ("last") measurement; fall back to "first".
    pa = _float_or_none(line[_WDS_PA_LAST_SLICE])
    if pa is None:
        pa = _float_or_none(line[_WDS_PA_FIRST_SLICE])
    sep = _float_or_none(line[_WDS_SEP_LAST_SLICE])
    if sep is None:
        sep = _float_or_none(line[_WDS_SEP_FIRST_SLICE])

    ra_h, ra_m, ra_s = _hms_to_sexagesimal(ra_decimal)
    dec_d, dec_m, dec_s = _dms_to_sexagesimal(dec_decimal)

    return {
        "name": discoverer,
        "constellation": "Unknown",  # WDS web files don't include constellation
        "ra_hours": ra_h,
        "ra_minutes": ra_m,
        "ra_seconds": ra_s,
        "dec_degrees": dec_d,
        "dec_minutes": dec_m,
        "dec_seconds": dec_s,
        "ra_decimal": ra_decimal,
        "dec_decimal": dec_decimal,
        "mag_primary": _float_or_none(line[_WDS_MAG_PRIMARY_SLICE]),
        "mag_secondary": _float_or_none(line[_WDS_MAG_SECONDARY_SLICE]),
        "separation_arcsec": sep,
        "position_angle": pa,
        "source": "Struve_from_WDS",
    }


def fetch_struve_from_wds(clear: bool = False) -> int:
    """Fetch and parse WDS files, filtering for Struve (STF/STT) double stars.

    Expects USNO WDS web-format files (wdsnewerweb1.txt etc.) in DATA_DIR,
    in fixed-width layout per the USNO "WDS BIBLE"
    (https://crf.usno.navy.mil/data_products/WDS/Webtextfiles/wdsweb_format.txt).

    Args:
        clear: If True, clear the double_stars table before inserting.

    Returns:
        Number of Struve entries inserted.
    """
    wds_dir = DATA_DIR
    wds_files = sorted(wds_dir.glob("wds*.txt"))

    if not wds_files:
        logger.warning("No WDS files found in %s", wds_dir)
        return 0

    records: list[dict[str, Any]] = []

    for wds_file in wds_files:
        logger.info("Parsing WDS file: %s", wds_file.name)
        count = 0
        with wds_file.open(encoding="utf-8") as f:
            for line in f:
                # Keep the line unstripped: the fixed-width layout requires
                # exact column positions.
                raw = line.rstrip("\r\n")
                if not raw.strip() or raw.lstrip().startswith(("<", "#")):
                    continue
                record = _parse_wds_line(raw)
                if record is not None:
                    records.append(record)
                    count += 1

        logger.info("WDS %s: %d Struve entries found", wds_file.name, count)

    if clear:
        clear_table("double_stars")
    else:
        init_db()

    if records:
        inserted = insert_ds_batch(records)
        logger.info(
            "Struve (WDS): %d records parsed, %d inserted", len(records), inserted
        )

    return len(records)


def fetch_catalogs(clear: bool = False, catalog_type: str | None = None) -> None:
    """Main fetch entry point. Downloads and populates catalogs.

    Args:
        clear: If True, drop existing tables before inserting.
        catalog_type: Optional filter — 'dso', 'double_stars', or None for both.
    """
    logger.info("Starting catalog fetch (clear=%s, type=%s)", clear, catalog_type)
    init_db()

    dso_count = 0
    ds_count = 0

    if catalog_type in (None, "dso"):
        dso_count += fetch_openngc(clear=clear)

    if catalog_type in (None, "double_stars"):
        ds_count = fetch_struve_from_wds(clear=clear)

    logger.info(
        "Fetch complete: DSO=%d, Double Stars=%d, Database: %s",
        dso_count,
        ds_count,
        DB_PATH,
    )
