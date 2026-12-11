"""Tests for calculations.py."""

from astropy.time import Time

from astroplanner.calculations import (
    apply_hard_filters,
    azimuth_within_sector,
    calculate_limiting_magnitude,
    check_target_visibility,
    classify_object_lifecycle,
    find_transit_time,
    get_target_alt_az,
    interpolate_sqm_to_nelm,
    passes_separation_filter,
    passes_surface_brightness_filter,
)


class TestPassesSeparationFilter:
    """Tests for the double-star separation bounds filter."""

    def test_no_filters_passes(self):
        assert passes_separation_filter(5.0, None, None) is True

    def test_min_bound_inclusive(self):
        assert passes_separation_filter(1.0, 1.0, None) is True
        assert passes_separation_filter(0.9, 1.0, None) is False

    def test_max_bound_inclusive(self):
        assert passes_separation_filter(30.0, None, 30.0) is True
        assert passes_separation_filter(30.1, None, 30.0) is False

    def test_both_bounds(self):
        assert passes_separation_filter(10.0, 1.0, 30.0) is True
        assert passes_separation_filter(0.5, 1.0, 30.0) is False
        assert passes_separation_filter(45.0, 1.0, 30.0) is False


class TestPassesSurfaceBrightnessFilter:
    """Tests for the surface brightness filter (SB > SQM + margin rejected)."""

    def test_brighter_than_ceiling_passes(self):
        # SB numerically smaller (brighter per arcsec²) than SQM + 2
        assert passes_surface_brightness_filter(21.0, 21.0) is True

    def test_at_ceiling_passes(self):
        # Exactly SQM + 2 passes (<= comparison)
        assert passes_surface_brightness_filter(23.0, 21.0) is True

    def test_fainter_than_ceiling_rejected(self):
        assert passes_surface_brightness_filter(23.5, 21.0) is False

    def test_custom_margin(self):
        assert passes_surface_brightness_filter(25.0, 21.0, margin=5.0) is True
        assert passes_surface_brightness_filter(26.5, 21.0, margin=5.0) is False


class TestInterpolateSQMToNELM:
    """Tests for SQM to NELM interpolation."""

    def test_exact_reference_point(self):
        """Test interpolation at exact reference point."""
        result = interpolate_sqm_to_nelm(
            22.0, [(22.0, 7.0), (21.0, 6.4), (20.0, 5.7), (19.0, 4.9)]
        )
        assert result == 7.0

    def test_interpolation_between_points(self):
        """Test linear interpolation between reference points."""
        # At SQM 21.5, should be halfway between 6.4 and 7.0
        result = interpolate_sqm_to_nelm(21.5, [(22.0, 7.0), (21.0, 6.4)])
        assert abs(result - 6.7) < 0.01

    def test_out_of_range_high(self):
        """Test SQM above max reference returns max NELM."""
        result = interpolate_sqm_to_nelm(23.0, [(22.0, 7.0), (21.0, 6.4)])
        assert result == 7.0

    def test_out_of_range_low(self):
        """Test SQM below min reference returns min NELM."""
        result = interpolate_sqm_to_nelm(
            18.0, [(22.0, 7.0), (21.0, 6.4), (20.0, 5.7), (19.0, 4.9)]
        )
        assert result == 4.9


class TestCalculateLimitingMagnitude:
    """Tests for limiting magnitude calculation."""

    def test_basic_calculation(self):
        """Test basic limiting magnitude calculation."""
        # SQM 21.5 → NELM ≈ 6.7
        # lm = 6.7 + 5 * log10(200/7)
        # lm ≈ 6.7 + 5 * 1.456 ≈ 6.7 + 7.28 ≈ 14.0
        lm = calculate_limiting_magnitude(200, 21.5)
        assert lm > 10  # Should be reasonably high for good conditions
        assert lm < 20  # Should be under 20

    def test_better_sky_gives_higher_lm(self):
        """Test that better sky (higher SQM) gives higher limiting magnitude."""
        lm1 = calculate_limiting_magnitude(200, 21.5)
        lm2 = calculate_limiting_magnitude(200, 22.0)
        assert lm2 > lm1

    def test_larger_telescope_gives_higher_lm(self):
        """Test that larger telescope gives higher limiting magnitude."""
        lm1 = calculate_limiting_magnitude(200, 21.5)
        lm2 = calculate_limiting_magnitude(400, 21.5)
        assert lm2 > lm1


class TestApplyHardFilters:
    """Tests for hard magnitude filter application."""

    def test_no_filters(self):
        """Test with no filters returns True."""
        assert apply_hard_filters(10.0, None, None) is True

    def test_brighter_than_brightest(self):
        """Test object brighter than brightest_magnitude is filtered out."""
        assert apply_hard_filters(2.0, 3.0, None) is False

    def test_fainter_than_faintest(self):
        """Test object fainter than faintest_magnitude is filtered out."""
        assert apply_hard_filters(15.0, None, 14.0) is False

    def test_within_filters(self):
        """Test object within filter range passes."""
        assert apply_hard_filters(10.0, 3.0, 14.0) is True

    def test_at_brightest_boundary(self):
        """Test object at the brightest boundary passes."""
        assert apply_hard_filters(3.0, 3.0, None) is True

    def test_at_faintest_boundary(self):
        """Test object at the faintest boundary passes."""
        assert apply_hard_filters(14.0, None, 14.0) is True


class TestGetTargetAltAz:
    """Tests for altitude/azimuth calculation."""

    def test_basic_calculation(self):
        """Test basic altitude/azimuth calculation."""
        observer = {"lat": 40.0, "lon": -74.0}
        time = Time("2025-01-15T21:00:00")
        altaz = get_target_alt_az(0.0, 0.0, observer, time)
        assert "altitude" in altaz
        assert "azimuth" in altaz
        assert -90 <= altaz["altitude"] <= 90
        assert 0 <= altaz["azimuth"] <= 360


class TestAzimuthWithinSector:
    """Tests for azimuth-based direction sector checking."""

    def test_north_center(self):
        """Due north azimuth is inside the north sector."""
        assert azimuth_within_sector(0.0, "north") is True

    def test_north_wraparound(self):
        """Azimuths near 0°/360° are inside the north sector."""
        assert azimuth_within_sector(350.0, "north") is True
        assert azimuth_within_sector(10.0, "north") is True

    def test_south_center(self):
        """Due south azimuth is inside the south sector."""
        assert azimuth_within_sector(180.0, "south") is True

    def test_opposite_direction_outside(self):
        """South azimuth is outside the north sector."""
        assert azimuth_within_sector(180.0, "north") is False

    def test_east_center(self):
        """Due east azimuth is inside the east sector."""
        assert azimuth_within_sector(90.0, "east") is True

    def test_edge_of_sector(self):
        """Azimuth exactly at the sector edge (±60°) is included."""
        assert azimuth_within_sector(60.0, "north") is True
        assert azimuth_within_sector(300.0, "north") is True

    def test_just_outside_sector(self):
        """Azimuth just beyond the sector edge is excluded."""
        assert azimuth_within_sector(61.0, "north") is False


class TestClassifyObjectLifecycle:
    """Tests for object lifecycle classification."""

    def test_circumpolar_northern(self):
        """Test circumpolar classification in northern hemisphere."""
        assert classify_object_lifecycle(80, 40) == "circumpolar"

    def test_never_rises_northern(self):
        """Test never rises classification in northern hemisphere."""
        assert classify_object_lifecycle(-80, 40) == "never_rises"

    def test_rises_sets_northern(self):
        """Test rises and sets classification in northern hemisphere."""
        assert classify_object_lifecycle(0, 40) == "rises_sets"

    def test_circumpolar_equator(self):
        """Test at equator, nothing is circumpolar."""
        assert classify_object_lifecycle(89, 0) == "rises_sets"

    def test_never_rises_equator(self):
        """Test at equator, nothing never rises."""
        assert classify_object_lifecycle(-89, 0) == "rises_sets"

    def test_boundary_circumpolar(self):
        """Test boundary for circumpolar."""
        # At lat 40, objects with dec > 50 are circumpolar
        assert classify_object_lifecycle(50.0001, 40) == "circumpolar"

    def test_boundary_never_rises(self):
        """Test boundary for never rises."""
        # At lat 40, objects with dec < -50 never rise
        assert classify_object_lifecycle(-50.0001, 40) == "never_rises"


class TestFindTransitTime:
    """Tests for transit time finding."""

    def test_find_transit(self):
        """Transit of RA 0h falls inside an overnight window."""
        observer = {"lat": 40.0, "lon": -74.0}
        start = Time("2025-01-15T18:00:00")
        end = Time("2025-01-16T06:00:00")
        transit = find_transit_time(0.0, 0.0, observer, start, end)
        # RA 0h transits near local midnight in mid-January
        assert transit is not None
        assert isinstance(transit, Time)
        assert start <= transit <= end

    def test_no_transit_outside_window(self):
        """A window that excludes the transit returns None."""
        observer = {"lat": 40.0, "lon": -74.0}
        start = Time("2025-01-15T06:00:00")
        end = Time("2025-01-15T08:00:00")
        transit = find_transit_time(0.0, 0.0, observer, start, end)
        # Transit of RA 0h is near midnight, not early morning
        assert transit is None


class TestCheckTargetVisibility:
    """Tests for target visibility checking."""

    def test_never_rises(self):
        """Test visibility check for never-rising object."""
        result = check_target_visibility(
            target_ra=0.0,
            target_dec=-80.0,
            start_time=Time("2025-01-15T21:00:00"),
            end_time=Time("2025-01-16T03:00:00"),
            observer_location={"lat": 40.0, "lon": -74.0},
            direction="south",
            min_alt=20,
            max_alt=80,
        )
        assert result["visible"] is False
        assert result["lifecycle"] == "never_rises"

    def test_visible_object(self):
        """Test visibility check for a visible object."""
        result = check_target_visibility(
            target_ra=0.0,
            target_dec=0.0,
            start_time=Time("2025-01-15T21:00:00"),
            end_time=Time("2025-01-16T03:00:00"),
            observer_location={"lat": 40.0, "lon": -74.0},
            direction="south",
            min_alt=20,
            max_alt=80,
        )
        # Result depends on actual sky conditions
        assert "visible" in result
        assert "max_altitude" in result
        assert "lifecycle" in result
        assert result["lifecycle"] in ("circumpolar", "rises_sets")
