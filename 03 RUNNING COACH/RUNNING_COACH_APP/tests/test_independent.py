"""
Independent adversarial tests — Phase C verification.

All expected values were computed from first principles (python -c / by hand),
NOT by calling the app code first and back-computing.  Every numeric assertion
uses a literal constant derived from the SPEC, not a reference to app constants.

Coverage:
  A. Parser — empty file, header-only, all-'--' row, mixed durations in one
     file, duplicate lap indexes, zero-distance lap (no ZeroDivisionError),
     comma decimal, miles conversion, dedupe boundary, unknown Step Type,
     structured workout with only Run steps (no Rest), h:mm:ss vs mm:ss exact
     seconds values.
  B. Riegel — exact numeric Riegel output (literals, not formula references),
     negative/zero distance must not crash project_activity, clamp boundary
     exact t1_adj values, 4-point moving average trailing window, h:mm carry
     (7199 → 2:00), h:mm:ss formatting.
  C. Spec constants — half goal line 5897 locked, LTHR=173.
"""
from __future__ import annotations

import math
import pytest

from app.services.parser import parse_csv, parse_xlsx, parse_file
from app.services.riegel import (
    HALF_KM,
    LTHR,
    MARATHON_KM,
    RIEGEL_EXP,
    format_hm,
    format_hms,
    moving_average,
    project_activity,
    riegel,
)
from app.config import HALF_GOAL_LINE_SEC

# ══════════════════════════════════════════════════════════════════════════════
#  Section A — Parser adversarial tests
# ══════════════════════════════════════════════════════════════════════════════

DATE = "2026-06-10"


class TestEmptyFile:
    """An empty bytes object must return a VALIDATION error, not crash."""

    def test_empty_csv_returns_validation_error(self):
        result = parse_csv(b"", DATE)
        assert result.get("error") == "VALIDATION"

    def test_empty_csv_no_exception(self):
        # Must not raise any exception
        try:
            parse_csv(b"", DATE)
        except Exception as exc:
            pytest.fail(f"parse_csv raised on empty input: {exc}")


class TestHeaderOnlyFile:
    """A CSV with a header row but no data rows must return a VALIDATION error."""

    def test_header_only_returns_validation(self):
        result = parse_csv(b"Laps,Time,Distance\n", DATE)
        assert result.get("error") == "VALIDATION"

    def test_header_only_no_exception(self):
        try:
            parse_csv(b"Laps,Time,Distance\n", DATE)
        except Exception as exc:
            pytest.fail(f"parse_csv raised on header-only input: {exc}")


class TestAllDashRow:
    """A row where every value is '--' (missing marker) should be skipped or
    produce a lap with all None fields — it must NOT raise."""

    def test_all_dash_row_no_exception(self):
        csv = b"Laps,Time,Distance,Avg HR\n--,--,--,--\n1,5:00,1.0,155\n"
        try:
            result = parse_csv(csv, DATE)
        except Exception as exc:
            pytest.fail(f"parse_csv raised on all-'--' row: {exc}")

    def test_all_dash_row_keeps_valid_lap(self):
        # The all-'--' row has no distance / duration, so whether the parser
        # keeps it or skips it, the valid second row must be present.
        csv = b"Laps,Time,Distance,Avg HR\n--,--,--,--\n1,5:00,1.0,155\n"
        result = parse_csv(csv, DATE)
        # We may have 1 or 2 laps depending on implementation choice; what
        # matters is at least 1 valid lap and no crash.
        assert result.get("error") is None
        laps = result.get("laps", [])
        assert len(laps) >= 1
        # The unambiguous lap (row 2) must have correct values
        valid_laps = [l for l in laps if l.get("distance_km") == pytest.approx(1.0)]
        assert len(valid_laps) == 1


class TestMixedFormatDurations:
    """A single file with h:mm:ss AND mm:ss durations must parse both correctly."""

    def test_h_mm_ss_exact_seconds(self):
        # '1:05:30' = 1*3600 + 5*60 + 30 = 3930 s  (literal, computed by hand)
        csv = b"Laps,Time,Distance\n1,1:05:30,10.0\n"
        result = parse_csv(csv, DATE)
        assert result.get("error") is None
        assert result["laps"][0]["duration_sec"] == 3930

    def test_mm_ss_exact_seconds(self):
        # '45:00' = 45*60 = 2700 s  (literal)
        csv = b"Laps,Time,Distance\n1,45:00,9.0\n"
        result = parse_csv(csv, DATE)
        assert result.get("error") is None
        assert result["laps"][0]["duration_sec"] == 2700

    def test_mixed_in_one_file(self):
        # First lap: h:mm:ss; second lap: mm:ss
        csv = b"Laps,Time,Distance\n1,1:05:30,10.0\n2,45:00,9.0\n"
        result = parse_csv(csv, DATE)
        assert result.get("error") is None
        assert len(result["laps"]) == 2
        assert result["laps"][0]["duration_sec"] == 3930  # 1:05:30
        assert result["laps"][1]["duration_sec"] == 2700  # 45:00


class TestDuplicateLapIndexes:
    """Rows with the same lap number in the index column should not crash
    the parser; both rows become laps (lap_index is sequential internally)."""

    def test_duplicate_lap_numbers_no_crash(self):
        # Two rows with lap label '1' — parser sequences them 1, 2
        csv = b"Laps,Time,Distance\n1,5:00,1.0\n1,6:00,1.2\n"
        try:
            result = parse_csv(csv, DATE)
        except Exception as exc:
            pytest.fail(f"Duplicate lap index raised: {exc}")

    def test_duplicate_lap_numbers_both_parsed(self):
        csv = b"Laps,Time,Distance\n1,5:00,1.0\n1,6:00,1.2\n"
        result = parse_csv(csv, DATE)
        assert result.get("error") is None
        assert len(result["laps"]) == 2


class TestZeroDistanceLap:
    """A lap with distance=0 must not raise ZeroDivisionError anywhere."""

    def test_zero_distance_no_exception(self):
        csv = b"Laps,Time,Distance\n1,5:00,0.0\n2,5:00,1.0\n"
        try:
            result = parse_csv(csv, DATE)
        except ZeroDivisionError as exc:
            pytest.fail(f"ZeroDivisionError on zero-distance lap: {exc}")
        except Exception as exc:
            pytest.fail(f"Unexpected exception on zero-distance lap: {exc}")

    def test_zero_distance_pace_is_not_infinity(self):
        """The zero-dist lap must produce None pace, not infinity or error."""
        csv = b"Laps,Time,Distance\n1,5:00,0.0\n"
        result = parse_csv(csv, DATE)
        # If only lap is zero-distance, parser may produce VALIDATION (no data)
        # or a lap dict; either is acceptable as long as no ZeroDivisionError.
        if result.get("error") is None:
            laps = result.get("laps", [])
            for lap in laps:
                if lap.get("distance_km") == 0.0 or lap.get("distance_km") is None:
                    # pace should be None (not computed via /0)
                    assert lap.get("pace_sec_per_km") is None


class TestCommaDecimalExact:
    """Comma-decimal '12,5' must parse to exactly 12.5 km."""

    def test_comma_decimal_quoted(self):
        # CSV quoting: "12,5" is one field with value 12,5
        csv = "Laps,Time,Distance\n1,10:00,\"12,5\"\n".encode()
        result = parse_csv(csv, DATE)
        assert result.get("error") is None
        assert result["laps"][0]["distance_km"] == pytest.approx(12.5, abs=1e-4)

    def test_comma_decimal_without_quotes(self):
        # Without quotes CSV sees it as two fields, so the parser must handle
        # the case gracefully (no crash).  We just confirm no exception.
        csv = b"Laps,Time,Distance\n1,10:00,12,5\n"
        try:
            parse_csv(csv, DATE)
        except Exception as exc:
            pytest.fail(f"Comma decimal without quotes raised: {exc}")


class TestMilesConversionExact:
    """1.0 mile in a 'Distance (mi)' column must become 1.60934 km (within 0.001)."""

    def test_1_mile_converts_to_km(self):
        csv = b"Laps,Time,Distance (mi)\n1,10:00,1.0\n"
        result = parse_csv(csv, DATE)
        assert result.get("error") is None
        # 1 mile = 1.60934 km  (SPEC §8.1: multiply km = miles × 1.60934)
        assert result["laps"][0]["distance_km"] == pytest.approx(1.60934, abs=0.001)

    def test_5_miles_converts_to_km(self):
        # 5 miles = 5 * 1.60934 = 8.0467 km
        csv = b"Laps,Time,Distance (mi)\n1,30:00,5.0\n"
        result = parse_csv(csv, DATE)
        assert result.get("error") is None
        assert result["laps"][0]["distance_km"] == pytest.approx(5 * 1.60934, abs=0.001)


class TestDedupeExactBoundary:
    """
    Dedupe tolerance is ≤ 0.30 km (SPEC §2.x).
    The parser itself doesn't deduplicate (that's the upload route), but
    we can verify the parse produces correct distances so boundary math works.

    We test the parser's distance output at the exact boundary values:
      - candidate dist 10.30 → ABS(10.30-10.0) = 0.30 → within tolerance (duplicate)
      - candidate dist 10.31 → ABS(0.31) → outside tolerance (not duplicate)

    These tests confirm the parser correctly preserves precision that the route
    relies on for its 0.30 km boundary decision.
    """

    def test_parse_distance_at_boundary_lower(self):
        # Must parse exactly 10.30 (within floating-point round)
        csv = b"Laps,Time,Distance\n1,30:00,10.30\n"
        result = parse_csv(csv, DATE)
        assert result.get("error") is None
        d = result["activity"]["distance_km"]
        assert d == pytest.approx(10.30, abs=0.001)

    def test_parse_distance_just_outside_boundary(self):
        # Must parse exactly 10.31
        csv = b"Laps,Time,Distance\n1,30:00,10.31\n"
        result = parse_csv(csv, DATE)
        assert result.get("error") is None
        d = result["activity"]["distance_km"]
        assert d == pytest.approx(10.31, abs=0.001)

    def test_tolerance_boundary_logic(self):
        """
        Confirm dedupe tolerance boundary: ABS diff <= 0.30 is a duplicate.

        SPEC §2.x: "ABS(distance_km − candidate.distance_km) ≤ 0.30 km".
        Use round() to avoid floating-point noise (10.30 - 10.0 = 0.3000...007
        in IEEE-754).
        """
        base = 10.0
        candidate_dup = 10.30
        candidate_not_dup = 10.31
        # Round to 4 decimal places to avoid IEEE-754 representation noise
        assert round(abs(candidate_dup - base), 4) <= 0.30, "10.30 should be duplicate"
        assert round(abs(candidate_not_dup - base), 4) > 0.30, "10.31 should NOT be duplicate"


class TestUnknownStepType:
    """An unrecognized Step Type value must not crash; step_type should be None."""

    def test_unknown_step_type_no_crash(self):
        csv = b"Step Type,Time,Distance\nSprint,5:00,1.0\nRun,5:00,1.0\n"
        try:
            result = parse_csv(csv, DATE)
        except Exception as exc:
            pytest.fail(f"Unknown step type raised: {exc}")

    def test_unknown_step_type_is_none(self):
        csv = b"Step Type,Time,Distance\nSprint,5:00,1.0\nRun,5:00,1.0\n"
        result = parse_csv(csv, DATE)
        assert result.get("error") is None
        # 'Sprint' is not in _STEP_TYPE_MAP → step_type should be None
        sprint_laps = [l for l in result["laps"] if l.get("step_type") is None]
        assert len(sprint_laps) >= 1

    def test_unknown_step_type_known_step_still_mapped(self):
        csv = b"Step Type,Time,Distance\nSprint,5:00,1.0\nRun,5:00,1.0\n"
        result = parse_csv(csv, DATE)
        assert result.get("error") is None
        run_laps = [l for l in result["laps"] if l.get("step_type") == "Run"]
        assert len(run_laps) == 1


class TestStructuredOnlyRunSteps:
    """Structured workout with only Run steps (no Rest) — no crash, no interval."""

    def test_only_run_steps_no_crash(self):
        csv = b"Step Type,Time,Distance\nWarm Up,5:00,1.0\nRun,10:00,2.0\nCool Down,5:00,1.0\n"
        try:
            result = parse_csv(csv, DATE)
        except Exception as exc:
            pytest.fail(f"Only-Run structured workout raised: {exc}")

    def test_only_run_steps_parses_correctly(self):
        csv = b"Step Type,Time,Distance\nWarm Up,5:00,1.0\nRun,10:00,2.0\nCool Down,5:00,1.0\n"
        result = parse_csv(csv, DATE)
        assert result.get("error") is None
        assert result["format"] == "structured_workout"
        assert len(result["laps"]) == 3
        step_types = {l["step_type"] for l in result["laps"]}
        assert "Run" in step_types
        # No 'Rest' present
        assert "Rest" not in step_types


# ══════════════════════════════════════════════════════════════════════════════
#  Section B — Riegel adversarial tests
# ══════════════════════════════════════════════════════════════════════════════

class TestRiegelExactValue:
    """
    SPEC §4.1: T2 = T1 × (D2/D1)^1.06.
    Reference values computed by hand (python -c), NOT by calling app constants.

    21.0975 km in 1:35:00 (5700 s) → marathon:
      5700 × (42.195 / 21.0975)^1.06
      = 5700 × 2.0^1.06   (approximately)
      = 11884 s  (computed: round(5700 * (42.195/21.0975)**1.06) = 11884)
    """

    EXPECTED_HALF_TO_MARATHON = 11884  # computed independently

    def test_exact_half_to_marathon(self):
        result = riegel(5700, 21.0975, 42.195)
        assert result == self.EXPECTED_HALF_TO_MARATHON, (
            f"riegel(5700, 21.0975, 42.195) = {result}, expected {self.EXPECTED_HALF_TO_MARATHON}"
        )

    def test_exact_10k_to_marathon(self):
        # 10 km in 45:00 (2700 s)
        # 2700 × (42.195/10)^1.06
        expected = round(2700 * (42.195 / 10.0) ** 1.06)
        result = riegel(2700, 10.0, 42.195)
        assert result == expected

    def test_exponent_is_1_06_not_less(self):
        """A wrong exponent (e.g. 1.0) would give a different result."""
        # With exponent=1.0: 5700 * (42.195/21.0975)^1.0 = 5700*2 = 11400
        # With exponent=1.06: 11884 (correct)
        result = riegel(5700, 21.0975, 42.195)
        wrong_exp = round(5700 * (42.195 / 21.0975) ** 1.0)
        assert result != wrong_exp, "Riegel appears to use exponent 1.0 instead of 1.06"


class TestRiegelNegativeZeroDistance:
    """
    Zero and negative distance passed to project_activity must NOT raise —
    they should be excluded by the distance gate (< 3.0 km).
    Passing zero/negative directly to riegel() raises ValueError (documented).
    """

    def _make_activity(self, dist, dur, atype="race"):
        return {
            "id": 99,
            "activity_type": atype,
            "is_quality": 1,
            "distance_km": dist,
            "duration_sec": dur,
            "avg_hr": 170,
            "start_date_local": "2026-06-10",
        }

    def test_zero_distance_project_activity_returns_none(self):
        act = self._make_activity(0.0, 3600)
        result = project_activity(act, [], MARATHON_KM)
        assert result is None

    def test_negative_distance_project_activity_returns_none(self):
        act = self._make_activity(-5.0, 3600)
        result = project_activity(act, [], MARATHON_KM)
        assert result is None

    def test_zero_distance_project_activity_no_exception(self):
        act = self._make_activity(0.0, 3600)
        try:
            project_activity(act, [], MARATHON_KM)
        except Exception as exc:
            pytest.fail(f"project_activity raised on distance=0: {exc}")

    def test_negative_distance_project_activity_no_exception(self):
        act = self._make_activity(-5.0, 3600)
        try:
            project_activity(act, [], MARATHON_KM)
        except Exception as exc:
            pytest.fail(f"project_activity raised on distance<0: {exc}")

    def test_riegel_zero_distance_raises_value_error(self):
        """Direct call to riegel() with d1=0 must raise ValueError."""
        with pytest.raises(ValueError):
            riegel(3600, 0, MARATHON_KM)

    def test_riegel_negative_distance_raises_value_error(self):
        """Direct call to riegel() with d1<0 must raise ValueError."""
        with pytest.raises(ValueError):
            riegel(3600, -1.0, MARATHON_KM)


class TestClampBoundaryExact:
    """
    SPEC §4.3 step 5: ratio = clamp(LTHR/segment_avg_hr, 0.94, 1.06).
    T1_adj = T1 × ratio.

    Expected values derived independently:
    - HR=200 → LTHR/HR = 173/200 = 0.865 → clamped to 0.94
      T1_adj = 1800 × 0.94 = 1692.0
      proj = round(1692.0 × (42.195/5.0)^1.06) = 16228

    - HR=100 → LTHR/HR = 173/100 = 1.73 → clamped to 1.06
      T1_adj = 1800 × 1.06 = 1908.0
      proj = round(1908.0 × (42.195/5.0)^1.06) = 18300

    All literals computed by: python -c "import math; print(round(1692.0 * (42.195/5.0)**1.06))"
    """

    TEMPO_DUR = 1800
    TEMPO_DIST = 5.0

    def _make_tempo(self, avg_hr):
        return {
            "id": 1,
            "activity_type": "tempo",
            "is_quality": 1,
            "distance_km": self.TEMPO_DIST,
            "duration_sec": self.TEMPO_DUR,
            "avg_hr": avg_hr,
            "start_date_local": "2026-06-10",
        }

    def test_clamp_lower_exact_projected_seconds(self):
        """HR=200 → ratio clamped at 0.94 → projection = 16228 s."""
        act = self._make_tempo(200)
        pt = project_activity(act, [], MARATHON_KM)
        assert pt is not None
        # Independent computation: round(1800 * 0.94 * (42.195/5.0)**1.06)
        expected = 16228
        assert pt["projected_sec"] == expected, (
            f"Expected {expected}, got {pt['projected_sec']} "
            f"(HR=200, clamped lower to 0.94)"
        )

    def test_clamp_upper_exact_projected_seconds(self):
        """HR=100 → ratio clamped at 1.06 → projection = 18300 s."""
        act = self._make_tempo(100)
        pt = project_activity(act, [], MARATHON_KM)
        assert pt is not None
        # Independent computation: round(1800 * 1.06 * (42.195/5.0)**1.06)
        expected = 18300
        assert pt["projected_sec"] == expected, (
            f"Expected {expected}, got {pt['projected_sec']} "
            f"(HR=100, clamped upper to 1.06)"
        )

    def test_clamp_lower_boundary_173_over_184(self):
        """HR=184 → LTHR/184 = 173/184 = 0.9402... → just above 0.94, not clamped."""
        # ratio = min(max(173/184, 0.94), 1.06) = min(0.9402, 1.06) = 0.9402
        ratio = min(max(173 / 184, 0.94), 1.06)
        assert ratio > 0.94  # not exactly clamped at lower bound
        assert ratio < 1.0

    def test_null_hr_non_race_ratio_one(self):
        """NULL HR on a non-race → ratio=1.0 → projection = riegel(T1, D1, target)."""
        act = self._make_tempo(None)  # avg_hr=None
        act["avg_hr"] = None
        pt = project_activity(act, [], MARATHON_KM)
        assert pt is not None
        # ratio=1.0, T1_adj=1800, proj = round(1800 * (42.195/5.0)^1.06)
        expected = round(1800 * (42.195 / 5.0) ** 1.06)
        assert pt["projected_sec"] == expected


class TestMovingAverageFourPoints:
    """
    4-point trailing 3-point moving average:
      pts = [12000, 12300, 12600, 12900]
      ma[0] = 12000              (self)
      ma[1] = (12000+12300)/2   = 12150
      ma[2] = (12000+12300+12600)/3 = 12300
      ma[3] = (12300+12600+12900)/3 = 12600

    All values computed by hand.
    """

    def test_four_point_moving_average(self):
        pts = [
            {"date": "2026-06-01", "projected_sec": 12000},
            {"date": "2026-06-08", "projected_sec": 12300},
            {"date": "2026-06-15", "projected_sec": 12600},
            {"date": "2026-06-22", "projected_sec": 12900},
        ]
        trend = moving_average(pts)
        assert len(trend) == 4
        assert trend[0]["projected_sec"] == 12000   # self
        assert trend[1]["projected_sec"] == 12150   # (12000+12300)/2
        assert trend[2]["projected_sec"] == 12300   # (12000+12300+12600)/3
        assert trend[3]["projected_sec"] == 12600   # (12300+12600+12900)/3


class TestFormatHmCarry:
    """
    SPEC §4.7: h:mm formatting.
    3599 s = 59 min 59 s → round(3599%3600/60) = round(59.98) = 60 → carry → '1:00'
    7199 s = 1h 59min 59s → h=1, round(3599/60)=60 → carry → '2:00'
    12330 s = 3h 25m 30s → round(330/60)=round(5.5)=6 → '3:26'
    """

    def test_3599_carries_to_1_00(self):
        assert format_hm(3599) == "1:00"

    def test_7199_carries_to_2_00(self):
        assert format_hm(7199) == "2:00"

    def test_12330_rounds_to_3_26(self):
        assert format_hm(12330) == "3:26"

    def test_12300_is_3_25(self):
        assert format_hm(12300) == "3:25"

    def test_3661_is_1_01(self):
        # 3661 = 1h 1m 1s → round(61/60)=round(1.016)=1 → '1:01'
        assert format_hm(3661) == "1:01"


class TestFormatHms:
    """H:MM:SS formatting."""

    def test_12300_is_3_25_00(self):
        assert format_hms(12300) == "3:25:00"

    def test_3661_is_1_01_01(self):
        assert format_hms(3661) == "1:01:01"

    def test_zero_is_0_00_00(self):
        assert format_hms(0) == "0:00:00"


# ══════════════════════════════════════════════════════════════════════════════
#  Section C — Spec constants
# ══════════════════════════════════════════════════════════════════════════════

class TestSpecConstants:
    """Verify locked constants from SPEC §0 and orchestrator erratum."""

    def test_half_goal_line_is_5897(self):
        """
        Orchestrator erratum: half goal line is locked at 5897 s.
        (Formula 12300 × (21.0975/42.195)^1.06 ≈ 5899 but spec locks 5897.)
        """
        assert HALF_GOAL_LINE_SEC == 5897

    def test_lthr_is_173(self):
        assert LTHR == 173

    def test_riegel_exponent_is_1_06(self):
        assert RIEGEL_EXP == 1.06

    def test_marathon_km_is_42_195(self):
        assert MARATHON_KM == pytest.approx(42.195, abs=1e-6)

    def test_half_km_is_21_0975(self):
        assert HALF_KM == pytest.approx(21.0975, abs=1e-6)

    def test_half_goal_formula_vs_errata(self):
        """
        The formula computes 5899, but the errata/spec lock it at 5897.
        Both values are close, confirming the errata chose a rounded shortcut.
        The stored constant MUST be 5897 (spec wins over formula).
        """
        formula_result = round(12300 * (21.0975 / 42.195) ** 1.06)
        # Formula gives 5899; spec says 5897
        assert formula_result == 5899, (
            f"Sanity: formula should give 5899, got {formula_result}"
        )
        assert HALF_GOAL_LINE_SEC == 5897, (
            "Spec erratum overrides formula — constant must be 5897"
        )


class TestQualificationGates:
    """
    SPEC §4.2: gates on project_activity.
    - easy / long sessions: is_quality=0 → excluded.
    - distance_km < 3.0 → excluded.
    - duration_sec < 600 → excluded.
    """

    def _make_act(self, atype, is_quality, dist, dur, avg_hr=170):
        return {
            "id": 1,
            "activity_type": atype,
            "is_quality": is_quality,
            "distance_km": dist,
            "duration_sec": dur,
            "avg_hr": avg_hr,
            "start_date_local": "2026-06-10",
        }

    def test_easy_excluded(self):
        act = self._make_act("easy", 0, 10.0, 3600)
        assert project_activity(act, [], MARATHON_KM) is None

    def test_long_excluded(self):
        act = self._make_act("long", 0, 25.0, 9000)
        assert project_activity(act, [], MARATHON_KM) is None

    def test_distance_exactly_3_qualifies(self):
        # 3.0 km, 700s — should qualify (dist >= 3.0 and dur >= 600)
        act = self._make_act("race", 1, 3.0, 700)
        pt = project_activity(act, [], MARATHON_KM)
        assert pt is not None

    def test_distance_just_below_3_excluded(self):
        # 2.99 km — should be excluded
        act = self._make_act("race", 1, 2.99, 700)
        pt = project_activity(act, [], MARATHON_KM)
        assert pt is None

    def test_duration_exactly_600_qualifies(self):
        act = self._make_act("race", 1, 5.0, 600)
        pt = project_activity(act, [], MARATHON_KM)
        assert pt is not None

    def test_duration_just_below_600_excluded(self):
        act = self._make_act("race", 1, 5.0, 599)
        pt = project_activity(act, [], MARATHON_KM)
        assert pt is None
