"""Support-line detection for Stage 2D automatic zoning."""

from __future__ import annotations

from typing import Any


def detect_support_lines(
    geometry: dict[str, Any],
    tolerance_m: float,
    min_support_count: int = 3,
    merge_tolerance_m: float = 1.0,
) -> list[dict[str, Any]]:
    supports = geometry.get("support_points", [])
    rows: list[dict[str, Any]] = []
    rows.extend(_support_lines_for_axis(supports, "X", "x", tolerance_m, min_support_count, merge_tolerance_m))
    rows.extend(_support_lines_for_axis(supports, "Y", "y", tolerance_m, min_support_count, merge_tolerance_m))
    return rows


def _support_lines_for_axis(
    supports: list[dict[str, Any]],
    direction: str,
    axis_key: str,
    tolerance_m: float,
    min_support_count: int,
    merge_tolerance_m: float,
) -> list[dict[str, Any]]:
    clusters = _cluster_by_coordinate(supports, axis_key, max(tolerance_m, merge_tolerance_m))
    structural_clusters = [cluster for cluster in clusters if len(cluster) >= min_support_count]
    fallback_used = False
    if len(structural_clusters) < 2 and clusters:
        structural_clusters = sorted(clusters, key=len, reverse=True)[:2]
        structural_clusters = sorted(structural_clusters, key=lambda cluster: sum(float(point[axis_key]) for point in cluster) / len(cluster))
        fallback_used = True
    rows: list[dict[str, Any]] = []
    for idx, cluster in enumerate(structural_clusters, start=1):
        coordinate = sum(float(point[axis_key]) for point in cluster) / len(cluster)
        if fallback_used or len(cluster) < min_support_count:
            confidence = "LOW"
        else:
            confidence = "HIGH" if len(cluster) >= min_support_count + 2 else "MEDIUM"
        rows.append(
            {
                "Support_Line_ID": f"SL-{direction}-{idx:02d}",
                "Direction": direction,
                "Coordinate_m": round(coordinate, 4),
                "Support_Count": len(cluster),
                "Source": "SAFE PointObj.GetRestraint + PointObj.GetCoordCartesian",
                "Confidence": confidence,
                "Notes": (
                    f"Grouped with tolerance {tolerance_m:.2f} m, merge tolerance {merge_tolerance_m:.2f} m, "
                    f"minimum support count {min_support_count}."
                    + (" Fallback used because too few structural support lines survived filtering." if fallback_used else "")
                ),
            }
        )
    return rows


def _cluster_by_coordinate(points: list[dict[str, Any]], axis_key: str, tolerance_m: float) -> list[list[dict[str, Any]]]:
    sorted_points = sorted((point for point in points if axis_key in point), key=lambda point: float(point[axis_key]))
    clusters: list[list[dict[str, Any]]] = []
    for point in sorted_points:
        if not clusters:
            clusters.append([point])
            continue
        current = clusters[-1]
        current_mean = sum(float(item[axis_key]) for item in current) / len(current)
        if abs(float(point[axis_key]) - current_mean) <= tolerance_m:
            current.append(point)
        else:
            clusters.append([point])
    return clusters
