"""Tests for the parser service."""
import io
from pathlib import Path

import pytest

from app.services.parser import parse_csv, parse_file, parse_xlsx


FIXTURES = Path(__file__).parent / "fixtures"
ACTIVITY_DATE = "2026-06-10"


class TestSimpleLapCSV:
    def test_lap_count(self):
        result = parse_file("lap_simple.csv",
                             (FIXTURES / "lap_simple.csv").read_bytes(),
                             ACTIVITY_DATE)
        assert result.get("format") == "simple_lap"
        assert len(result["laps"]) == 4  # Total row excluded

    def test_distances(self):
        result = parse_file("lap_simple.csv",
                             (FIXTURES / "lap_simple.csv").read_bytes(),
                             ACTIVITY_DATE)
        for lap in result["laps"]:
            assert lap["distance_km"] == pytest.approx(1.0, abs=0.01)

    def test_avg_pace(self):
        result = parse_file("lap_simple.csv",
                             (FIXTURES / "lap_simple.csv").read_bytes(),
                             ACTIVITY_DATE)
        # 4:40 = 280 s/km
        for lap in result["laps"]:
            assert lap["pace_sec_per_km"] == pytest.approx(280.0, abs=1.0)

    def test_rollup(self):
        result = parse_file("lap_simple.csv",
                             (FIXTURES / "lap_simple.csv").read_bytes(),
                             ACTIVITY_DATE)
        act = result["activity"]
        assert act["distance_km"] == pytest.approx(4.0, abs=0.01)
        assert act["duration_sec"] == pytest.approx(18 * 60 + 40, abs=1)


class TestStructuredWorkoutCSV:
    def _parse(self):
        return parse_file("structured_workout.csv",
                          (FIXTURES / "structured_workout.csv").read_bytes(),
                          ACTIVITY_DATE)

    def test_format_detected(self):
        assert self._parse()["format"] == "structured_workout"

    def test_step_types(self):
        laps = self._parse()["laps"]
        step_types = [l["step_type"] for l in laps]
        assert "WarmUp" in step_types
        assert "Run" in step_types
        assert "Rest" in step_types
        assert "CoolDown" in step_types

    def test_lap_count(self):
        laps = self._parse()["laps"]
        assert len(laps) == 8

    def test_rollup_from_laps(self):
        result = self._parse()
        act = result["activity"]
        # 3 Run (1.0 each) + 3 Rest (0.4 each) + WarmUp (2.0) + CoolDown (1.6) = 7.8
        assert act["distance_km"] == pytest.approx(7.8, abs=0.05)


class TestXLSXVariants:
    def test_simple_lap_xlsx_lap_count(self):
        result = parse_file("lap_simple.xlsx",
                             (FIXTURES / "lap_simple.xlsx").read_bytes(),
                             ACTIVITY_DATE)
        assert len(result["laps"]) == 4

    def test_structured_xlsx_step_types(self):
        result = parse_file("structured_workout.xlsx",
                             (FIXTURES / "structured_workout.xlsx").read_bytes(),
                             ACTIVITY_DATE)
        step_types = {l["step_type"] for l in result["laps"]}
        assert {"WarmUp", "Run", "Rest", "CoolDown"} == step_types


class TestValueParsing:
    def test_null_marker(self):
        csv_content = b"Laps,Time,Distance,Avg HR\n1,4:40,1.0,--\n"
        result = parse_csv(csv_content, ACTIVITY_DATE)
        assert result["laps"][0]["avg_hr"] is None

    def test_h_mm_ss_duration(self):
        csv_content = b"Laps,Time,Distance\n1,1:05:30,10.0\n"
        result = parse_csv(csv_content, ACTIVITY_DATE)
        assert result["laps"][0]["duration_sec"] == 3930  # 1*3600+5*60+30

    def test_mm_ss_duration(self):
        csv_content = b"Laps,Time,Distance\n1,45:00,9.0\n"
        result = parse_csv(csv_content, ACTIVITY_DATE)
        assert result["laps"][0]["duration_sec"] == 2700  # 45*60

    def test_comma_decimal(self):
        csv_content = b"Laps,Time,Distance\n1,10:00,12,5\n"
        # This won't parse as comma decimal since CSV sees it as two fields
        # Test via direct string
        csv_content2 = "Laps,Time,Distance\n1,10:00,\"12,5\"\n".encode()
        result = parse_csv(csv_content2, ACTIVITY_DATE)
        # 12,5 in European notation → 12.5
        assert result["laps"][0]["distance_km"] == pytest.approx(12.5, abs=0.01)

    def test_miles_header_converts(self):
        csv_content = b"Laps,Time,Distance (mi)\n1,10:00,1.0\n"
        result = parse_csv(csv_content, ACTIVITY_DATE)
        # 1 mile → ~1.60934 km
        assert result["laps"][0]["distance_km"] == pytest.approx(1.60934, abs=0.01)

    def test_summary_row_ignored(self):
        csv_content = b"Laps,Time,Distance\n1,5:00,1.0\n2,5:00,1.0\nTotal,10:00,2.0\n"
        result = parse_csv(csv_content, ACTIVITY_DATE)
        assert len(result["laps"]) == 2

    def test_totals_row_ignored(self):
        csv_content = b"Laps,Time,Distance\n1,5:00,1.0\nTotals,5:00,1.0\n"
        result = parse_csv(csv_content, ACTIVITY_DATE)
        assert len(result["laps"]) == 1


class TestDedupe:
    """Dedupe logic is in the upload route; parser itself doesn't deduplicate."""

    def test_parse_returns_activity(self):
        result = parse_csv(
            b"Laps,Time,Distance\n1,10:00,2.0\n2,10:00,2.0\n",
            ACTIVITY_DATE,
        )
        assert result["activity"]["distance_km"] == pytest.approx(4.0, abs=0.05)


class TestUnmatchedHeaders:
    def test_unrecognized_headers(self):
        csv_content = b"FooBar,Baz\n1,2\n"
        result = parse_csv(csv_content, ACTIVITY_DATE)
        assert result.get("error") == "VALIDATION"
        assert "unmatched_headers" in result


class TestNoDate:
    def test_no_date_error(self):
        csv_content = b"Laps,Time,Distance\n1,5:00,1.0\n"
        result = parse_csv(csv_content, activity_date=None)
        assert result.get("error") == "VALIDATION"
