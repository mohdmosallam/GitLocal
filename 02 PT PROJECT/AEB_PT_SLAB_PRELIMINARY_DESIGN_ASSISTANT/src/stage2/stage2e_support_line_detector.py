"""Support-line detection for Stage 2E automatic zoning.

Stage 2E supersedes Stage 2D. The only behavioural difference vs Stage 2D
is a post-clustering merge pass that collapses adjacent support lines
whose centre-to-centre spacing is below the minimum-bay threshold. This
fixes the Stage 2D over-fragmentation symptom where walls meshed into
many slab-edge restraints produced one false support line per mesh node.

Engineering basis:
- PTI DC80.3 section 4.5: tendon support lines defined at structural
  element centerlines (columns, walls), not at FE mesh nodes.
- ACI 318M-19 section 8.4.1.5: column-strip width defined relative to
  support centerlines.
"""

from __future__ import annotations

from typing import Any


STAGE2E_NOTE = (
    "Stage 2E automatic tendon zoning proposal only. SAFE read-only. "
    "No PT load applied and no PT design acceptance performed. "
    "Wall-mesh footprints are merged into single support lines per "
    "PTI DC80.3 section 4.5 and ACI 318M-19 section 8.4.1.5."
)


def detect_support_lines(
    geometry: dict[str, Any],
    tolerance_m: float,
    min_support_count: int = 3,
    merge_tolerance_m: float = 1.0,
    minimum_bay_m: float = 3.0,
    wall_signature_count: int = 12,
) -> list[dict[str, Any]]:
    """Detect support lines from SAFE point restraints.

    The initial pass clusters restrained points by coordinate using the
    existing tolerance behaviour. The post-merge pass collapses adjacent
    clusters whose centre-to-centre gap is below minimum_bay_m into a
    single support line at the support-count-weighted centroid. This is
    the Stage 2E fix for wall-mesh over-fragmentation.
    """

    supports = geometry.get("support_points", [])
    rows: list[dict[str, Any]] = []
    rows.extend(
        _support_lines_for_axis(
            supports,
            "X",
            "x",
            tolerance_m,
            min_support_count,
            merge_tolerance_m,
        )
    )
    rows.extend(
        _support_lines_for_axis(
            supports,
            "Y",
            "y",
            tolerance_m,
            min_support_count,
            merge_tolerance_m,
        )
    )
    merged_rows = _post_merge_adjacent_lines(rows, minimum_bay_m, wall_signature_count)
    return _renumber_lines(merged_rows)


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
        structural_clusters = sorted(
            structural_clusters,
            key=lambda cluster: sum(float(point[axis_key]) for point in cluster) / len(cluster),
        )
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
                "Support_Line_ID": f"SL-{direction}-RAW-{idx:02d}",
                "Direction": direction,
                "Coordinate_m": round(coordinate, 4),
                "Support_Count": len(cluster),
                "Source": "SAFE PointObj.GetRestraint + PointObj.GetCoordCartesian",
                "Confidence": confidence,
                "Merged_From": "",
                "Notes": (
                    f"Grouped with tolerance {tolerance_m:.2f} m, merge tolerance {merge_tolerance_m:.2f} m, "
                    f"minimum support count {min_support_count}."
                    + (" Fallback used because too few structural support lines survived filtering." if fallback_used else "")
                ),
            }
        )
    return rows


def _post_merge_adjacent_lines(
    rows: list[dict[str, Any]],
    minimum_bay_m: float,
    wall_signature_count: int,
) -> list[dict[str, Any]]:
    """Collapse adjacent support lines whose gap is below minimum_bay_m.

    This is the Stage 2E fix. A wall plan footprint produces several
    high-count restraint clusters separated by 1 m to 2.5 m, which are
    structurally a single support and must be represented as one line.
    """

    result: list[dict[str, Any]] = []
    for direction in ("X", "Y"):
        per_dir = sorted(
            [row for row in rows if row.get("Direction") == direction],
            key=lambda row: float(row.get("Coordinate_m") or 0.0),
        )
        changed = True
        while changed and len(per_dir) >= 2:
            changed = False
            for i in range(len(per_dir) - 1):
                a = per_dir[i]
                b = per_dir[i + 1]
                gap = float(b["Coordinate_m"]) - float(a["Coordinate_m"])
                if gap < minimum_bay_m:
                    merged = _merge_two_lines(a, b, wall_signature_count, minimum_bay_m)
                    per_dir = per_dir[:i] + [merged] + per_dir[i + 2:]
                    changed = True
                    break
        result.extend(per_dir)
    return result


def _merge_two_lines(
    a: dict[str, Any],
    b: dict[str, Any],
    wall_signature_count: int,
    minimum_bay_m: float,
) -> dict[str, Any]:
    """Merge two adjacent support lines into one weighted-centroid line."""

    count_a = int(a.get("Support_Count") or 0)
    count_b = int(b.get("Support_Count") or 0)
    total_count = count_a + count_b
    if total_count <= 0:
        centroid = (float(a["Coordinate_m"]) + float(b["Coordinate_m"])) / 2.0
    else:
        centroid = (
            float(a["Coordinate_m"]) * count_a + float(b["Coordinate_m"]) * count_b
        ) / total_count

    is_wall_signature = (
        count_a >= wall_signature_count or count_b >= wall_signature_count or total_count >= 30
    )
    confidence = "HIGH" if is_wall_signature else "MEDIUM"

    merged_from_a = _split_merged_from(a.get("Merged_From", ""))
    merged_from_b = _split_merged_from(b.get("Merged_From", ""))
    sources = merged_from_a or [str(a.get("Support_Line_ID", ""))]
    sources_b = merged_from_b or [str(b.get("Support_Line_ID", ""))]
    merged_from = ", ".join(sources + sources_b)

    gap = float(b["Coordinate_m"]) - float(a["Coordinate_m"])
    note = (
        f"Adjacent clusters at {a['Coordinate_m']} and {b['Coordinate_m']} "
        f"with gap {gap:.3f} m (< minimum_bay_m {minimum_bay_m:.2f} m) "
        f"merged to a single structural support line per PTI DC80.3 section 4.5 "
        f"and ACI 318M-19 section 8.4.1.5."
    )
    if is_wall_signature:
        note += " Combined support count indicates a wall plan footprint."

    return {
        "Support_Line_ID": "SL-MERGED-PENDING",
        "Direction": a["Direction"],
        "Coordinate_m": round(centroid, 4),
        "Support_Count": total_count,
        "Source": str(a.get("Source", "")) + " [post-merged]",
        "Confidence": confidence,
        "Merged_From": merged_from,
        "Notes": note,
    }


def _split_merged_from(value: Any) -> list[str]:
    if not value:
        return []
    text = str(value).strip()
    if not text:
        return []
    return [token.strip() for token in text.split(",") if token.strip()]


def _renumber_lines(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Assign sequential SL-X-NN and SL-Y-NN IDs after merging."""

    renumbered: list[dict[str, Any]] = []
    for direction in ("X", "Y"):
        per_dir = sorted(
            [row for row in rows if row.get("Direction") == direction],
            key=lambda row: float(row.get("Coordinate_m") or 0.0),
        )
        for idx, row in enumerate(per_dir, start=1):
            row = dict(row)
            row["Support_Line_ID"] = f"SL-{direction}-{idx:02d}"
            renumbered.append(row)
    return renumbered


def _cluster_by_coordinate(
    points: list[dict[str, Any]], axis_key: str, tolerance_m: float
) -> list[list[dict[str, Any]]]:
    sorted_points = sorted(
        (point for point in points if axis_key in point),
        key=lambda point: float(point[axis_key]),
    )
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
