"""Span generation from Stage 2E support lines.

Same algorithm as Stage 2D but with defaults raised so the minimum
realistic PT span is 3.0 m (was 2.0 m), the preferred upper span is
15.0 m (was 12.0 m), and the maximum permitted zone width is 20.0 m
(was 12.0 m). These reflect typical tower bays where wall-to-wall
centerline-to-centerline span exceeds 12 m.
"""

from __future__ import annotations

from typing import Any


def generate_spans(
    support_lines: list[dict[str, Any]],
    minimum_zone_width_m: float = 1.0,
    maximum_zone_width_m: float = 20.0,
    minimum_valid_span_m: float = 3.0,
    preferred_min_span_m: float = 4.0,
    preferred_max_span_m: float = 15.0,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for direction in ("X", "Y"):
        lines = sorted(
            [line for line in support_lines if line.get("Direction") == direction],
            key=lambda line: float(line.get("Coordinate_m") or 0.0),
        )
        for idx, (start, end) in enumerate(zip(lines, lines[1:]), start=1):
            length = float(end["Coordinate_m"]) - float(start["Coordinate_m"])
            if length <= 0:
                continue
            confidence, status, notes = _span_confidence(
                length,
                minimum_zone_width_m,
                maximum_zone_width_m,
                minimum_valid_span_m,
                preferred_min_span_m,
                preferred_max_span_m,
            )
            rows.append(
                {
                    "Span_ID": f"SPAN-{direction}-{idx:02d}",
                    "Direction": direction,
                    "Start_Support_Line": start["Support_Line_ID"],
                    "End_Support_Line": end["Support_Line_ID"],
                    "Start_Coordinate_m": start["Coordinate_m"],
                    "End_Coordinate_m": end["Coordinate_m"],
                    "Span_Length_m": round(length, 4),
                    "Confidence": confidence,
                    "Span_Status": status,
                    "Notes": notes,
                }
            )
    return rows


def _span_confidence(
    length: float,
    minimum_zone_width_m: float,
    maximum_zone_width_m: float,
    minimum_valid_span_m: float,
    preferred_min_span_m: float,
    preferred_max_span_m: float,
) -> tuple[str, str, str]:
    if length < minimum_valid_span_m:
        return (
            "LOW",
            "REJECTED_TOO_SHORT",
            "Span is below the minimum realistic PT span; it is not used for zone generation.",
        )
    if length < minimum_zone_width_m:
        return (
            "LOW",
            "WARN",
            "Span is below the configured minimum zone width; engineer review required.",
        )
    if length > maximum_zone_width_m:
        return (
            "LOW",
            "WARN",
            "Span exceeds the configured maximum zone width; engineer review required.",
        )
    if length < preferred_min_span_m or length > preferred_max_span_m:
        return (
            "MEDIUM",
            "WARN",
            "Span is outside the preferred preliminary range but within hard settings.",
        )
    return "HIGH", "OK", "Span length is within the preferred preliminary range."
