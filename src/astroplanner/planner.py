"""Core planning logic: filters and presents observable targets."""

from __future__ import annotations

import logging
from typing import Any

from astroplanner.calculations import (
    SURFACE_BRIGHTNESS_MARGIN,
    apply_hard_filters,
    calculate_limiting_magnitude,
    check_target_visibility,
    passes_separation_filter,
    passes_surface_brightness_filter,
)
from astroplanner.catalog import (
    get_all_double_stars,
    get_all_dso,
    init_db,
)
from astroplanner.config import load_config
from astroplanner.output import generate_markdown, save_markdown

logger = logging.getLogger(__name__)


def plan_session(
    config_path: str = "input.yaml", output_path: str = "output.md"
) -> None:
    """Plan an observation session and generate a markdown target list.

    Args:
        config_path: Path to the YAML config file.
        output_path: Path for the output markdown file.
    """
    logger.info("Starting observation planning session")

    # Load and validate config
    config = load_config(config_path)
    logger.info(
        "Config loaded: catalog_type=%s, direction=%s",
        config.catalog_type,
        config.direction,
    )

    # Initialize database
    init_db()

    # Query targets from database
    if config.catalog_type == "dso":
        targets = get_all_dso()
        logger.info("Loaded %d DSOs from database", len(targets))
    else:
        targets = get_all_double_stars()
        logger.info("Loaded %d double stars from database", len(targets))

    # Calculate limiting magnitude
    lm = calculate_limiting_magnitude(config.telescope_diameter_mm, config.sqm)
    logger.info("Calculated limiting magnitude: %.1f", lm)

    # Observer location dict
    observer: dict[str, float] = {
        "lat": config.latitude,
        "lon": config.longitude,
    }

    # Filter and check visibility for each target
    observable_targets: list[dict[str, Any]] = []

    # In surface_brightness filter mode, DSOs with a SurfBr value are
    # filtered on surface brightness instead of total magnitude.
    use_sb_filter = config.filter_mode == "surface_brightness"

    for target in targets:
        # double_stars rows store mag_primary/mag_secondary instead of
        # magnitude; the filters apply to the *fainter* component so that a
        # pair is only listed when both stars are within reach.
        magnitude: float | None = target.get("magnitude")
        if magnitude is None:
            components = [
                m
                for m in (target.get("mag_primary"), target.get("mag_secondary"))
                if m is not None
            ]
            magnitude = max(components) if components else None

        surface_brightness: float | None = target.get("surface_brightness")

        # Separation filter (double_stars only; DSO rows lack the field)
        separation: float | None = target.get("separation_arcsec")
        if separation is not None and not passes_separation_filter(
            separation, config.min_separation_arcsec, config.max_separation_arcsec
        ):
            logger.debug(
                "Target %s filtered by separation (%.2f arcsec out of range)",
                target["name"],
                separation,
            )
            continue

        # 0. Surface brightness filter (SB mode, object has an SB value).
        # Objects without one fall through to the magnitude filters below.
        if use_sb_filter and surface_brightness is not None:
            if not passes_surface_brightness_filter(surface_brightness, config.sqm):
                logger.debug(
                    "Target %s filtered by surface brightness (SB=%.1f > SQM+%.1f)",
                    target["name"],
                    surface_brightness,
                    config.sqm + SURFACE_BRIGHTNESS_MARGIN,
                )
                continue
            # SB-filtered objects skip the magnitude filters (either/or mode)
        else:
            # 1. Apply hard magnitude filters first (if set)
            if magnitude is not None and not apply_hard_filters(
                magnitude, config.brightest_magnitude, config.faintest_magnitude
            ):
                logger.debug(
                    "Target %s filtered by hard magnitude limits", target["name"]
                )
                continue

            # 2. Calculate limiting magnitude filter
            if magnitude is not None and magnitude > lm:
                logger.debug(
                    "Target %s too faint (mag=%.1f > limiting=%.1f)",
                    target["name"],
                    magnitude,
                    lm,
                )
                continue

        # 3. Check visibility during session
        visibility = check_target_visibility(
            target["ra_decimal"],
            target["dec_decimal"],
            config.start_time_obj,
            config.end_time_obj,
            observer,
            config.direction,
            config.min_altitude,
            config.max_altitude,
        )

        if visibility["visible"]:
            # Add extra info to target dict
            target["max_altitude"] = visibility["max_altitude"]
            target["transits"] = visibility["transits"]
            target["transit_time"] = visibility["transit_time"]
            target["lifecycle"] = visibility["lifecycle"]
            target["limiting_mag"] = lm
            observable_targets.append(target)

    # Sort by max altitude (highest first = best viewing)
    observable_targets.sort(key=lambda x: x["max_altitude"], reverse=True)

    if not observable_targets:
        logger.warning("No observable targets found for the given conditions.")
        return

    logger.info("Found %d observable targets", len(observable_targets))

    # Generate and save markdown output
    content = generate_markdown(observable_targets, config.catalog_type, config)
    save_markdown(content, output_path)
    logger.info("Output saved to %s", output_path)
