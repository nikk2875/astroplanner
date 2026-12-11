"""Markdown table generation for observation lists."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from astroplanner.calculations import SECTOR_HALF_WIDTH_DEG

logger = logging.getLogger(__name__)

# Placeholder for values that are optional or missing in catalog rows
_UNAVAILABLE = "—"


def _format_ra_sexagesimal(
    ra_hours: float, ra_minutes: float, ra_seconds: float
) -> str:
    """Format RA as h:m:s string."""
    return f"{int(ra_hours):02d}h {int(ra_minutes):02d}m {ra_seconds:06.3f}s"


def _format_dec_sexagesimal(
    dec_degrees: float, dec_minutes: float, dec_seconds: float
) -> str:
    """Format Dec as d:m:s string."""
    sign = "+" if dec_degrees >= 0 else "-"
    abs_deg = abs(dec_degrees)
    return f"{sign}{int(abs_deg):02d}d {int(dec_minutes):02d}m {dec_seconds:06.3f}s"


def _format_altitude(alt: float) -> str:
    """Format altitude angle."""
    return f"{alt:.1f}°"


def _format_magnitude(magnitude: float | None) -> str:
    """Format an apparent magnitude, tolerating missing values."""
    if magnitude is None:
        return _UNAVAILABLE
    return f"{magnitude:.1f}"


def generate_markdown(
    targets: list[dict[str, Any]], catalog_type: str, config: Any
) -> str:
    """Generate a markdown observation list.

    Args:
        targets: List of target dicts with visibility info.
        catalog_type: 'dso' or 'double_stars'.
        config: Validated SessionConfig instance.

    Returns:
        Markdown string.
    """
    lines: list[str] = []

    # Header
    lines.append("# AstroPlanner Observation List")
    lines.append("")

    # Session Details
    lines.append("## Session Details")
    lines.append("| Parameter | Value |")
    lines.append("|-----------|-------|")
    lines.append(f"| Date | {config.start_time} to {config.end_time} |")
    lines.append(f"| Location | {config.latitude}°, {config.longitude}° |")
    lines.append(
        f"| Direction | {config.direction} (±{SECTOR_HALF_WIDTH_DEG:.0f}° sector) |"
    )
    lines.append(f"| Telescope | {config.telescope_diameter_mm:.0f}mm aperture |")
    lines.append(f"| SQM | {config.sqm} mag/arcsec² |")
    limiting_mag = targets[0].get("limiting_mag", 0) if targets else 0
    lines.append(f"| Limiting Magnitude | {limiting_mag:.1f} |")
    lines.append(f"| Min Altitude | {config.min_altitude}° |")
    lines.append(f"| Max Altitude | {config.max_altitude}° |")
    lines.append("")

    # Observable Targets
    lines.append("## Observable Targets")
    lines.append("")

    if catalog_type == "dso":
        lines.append(
            "| Name | Constellation | RA (h:m:s) | Dec (d:m:s) | Mag | SB | Type | Angular Size | Max Alt | Transits |"
        )
        lines.append(
            "|------|--------------|------------|-------------|-----|----|------|-------------|---------|----------|"
        )
        for target in targets:
            name = target.get("name", "Unknown")
            constellation = target.get("constellation", "Unknown")
            ra_str = _format_ra_sexagesimal(
                target.get("ra_hours", 0),
                target.get("ra_minutes", 0),
                target.get("ra_seconds", 0),
            )
            dec_str = _format_dec_sexagesimal(
                target.get("dec_degrees", 0),
                target.get("dec_minutes", 0),
                target.get("dec_seconds", 0),
            )
            mag = _format_magnitude(target.get("magnitude"))
            sb = _format_magnitude(target.get("surface_brightness"))
            obj_type = target.get("obj_type", "Unknown")
            angular_size = target.get("angular_size", "Unknown")
            max_alt = _format_altitude(target.get("max_altitude", 0))
            transits = "✓" if target.get("transits") else "—"
            lines.append(
                f"| {name} | {constellation} | {ra_str} | {dec_str} | {mag} | {sb} | {obj_type} | {angular_size} | {max_alt} | {transits} |"
            )

    elif catalog_type == "double_stars":
        lines.append(
            "| Name | Constellation | RA (h:m:s) | Dec (d:m:s) | Mag (P/S) | Separation | Max Alt | Transits |"
        )
        lines.append(
            "|------|--------------|------------|-------------|-----------|------------|---------|----------|"
        )
        for target in targets:
            name = target.get("name", "Unknown")
            constellation = target.get("constellation", "Unknown")
            ra_str = _format_ra_sexagesimal(
                target.get("ra_hours", 0),
                target.get("ra_minutes", 0),
                target.get("ra_seconds", 0),
            )
            dec_str = _format_dec_sexagesimal(
                target.get("dec_degrees", 0),
                target.get("dec_minutes", 0),
                target.get("dec_seconds", 0),
            )
            mag_p = _format_magnitude(target.get("mag_primary"))
            mag_s = _format_magnitude(target.get("mag_secondary"))
            mag_str = f"{mag_p}/{mag_s}"
            sep = target.get("separation_arcsec")
            pa = target.get("position_angle")
            if sep is None or pa is None:
                separation = _UNAVAILABLE
            else:
                separation = f"{sep:.1f}″, {pa:.1f}°"
            max_alt = _format_altitude(target.get("max_altitude", 0))
            transits = "✓" if target.get("transits") else "—"
            lines.append(
                f"| {name} | {constellation} | {ra_str} | {dec_str} | {mag_str} | {separation} | {max_alt} | {transits} |"
            )

    # Footer
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("- Limiting magnitude calculated using Bradley Schaefer's formula")
    lines.append(
        "- Targets are sorted by maximum altitude during session (highest first)"
    )
    lines.append(
        '- "Transits" indicates if target crosses meridian during your session'
    )
    lines.append("- SQM measured with Sky Quality Meter at observation site")
    lines.append("- RA/Dec coordinates are J2000.0 epoch")
    lines.append("")
    lines.append(
        f"Generated by AstroPlanner on {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    )
    lines.append("")

    return "\n".join(lines)


def save_markdown(content: str, output_path: str = "output.md") -> None:
    """Save markdown content to a file.

    Args:
        content: Markdown string to write.
        output_path: Path for the output file.
    """
    path = Path(output_path)
    path.write_text(content, encoding="utf-8")
    logger.info("Markdown saved to %s (%d bytes)", path, len(content))
