# ================================================================
# AEB DXF PARSER
# Version  : 2.3
# Date     : 2026-05-04
# Firm     : AEB Engineering, Doha, Qatar
# ----------------------------------------------------------------
# Parses structural GA plan DXF files using AEB-ST-* layer standard.
#
# v2.3 changes (R2-5: rotated columns + rotated walls)
#   - ColumnResult gains a rotation_deg field (CCW from +X, range
#     (-90, 90]). Computed from the polyline's two consecutive
#     edges using the simple 4-vertex orthogonal-rectangle path,
#     with a rotating-calipers minimum-area OBB fallback for
#     non-orthogonal or >4-vertex closed polylines.
#   - d1_mm and d2_mm are now ALWAYS in (long, short) order so that
#     a 1100x300 column yields the same sec_id whether drawn at 0
#     or 90 degrees (closes prior QA finding H-8).
#   - WallResult schema changed. Old AABB fields (x_min_m, y_min_m,
#     x_max_m, y_max_m) replaced with centerline endpoints
#     (x1_m, y1_m, x2_m, y2_m) and thickness_mm. For axis-aligned
#     walls the new fields describe the same geometry; for rotated
#     walls the rotation is now preserved.
#   - Wall extraction picks the longer pair of opposite edges as
#     the centerline axis; the shorter dimension becomes thickness.
#   - For columns and walls, non-rectangular closed polylines (>4
#     vertices or non-orthogonal 4-vertex shapes) emit a warning
#     and use the rotating-calipers OBB.
#
# v2.2 changes (2026-05-02):
#   - Dummy-line layers AEB-ST-W-D<depth> recognised.
#
# v2.1 changes (2026-05-02):
#   - Layer-name prefix renamed from AER-ST-* to AEB-ST-*.
#
# v2.0 changes:
#   - Reads $INSUNITS HEADER variable
#   - Layer matching is case-insensitive
#   - INSERT block, POLYLINE/VERTEX/SEQEND, bulge handled
#   - Relative grid tolerance, FileNotFoundError, Z elevation
#
# REQUIRED LAYERS IN DXF (case-insensitive):
#   AEB-ST-GRID  : Grid lines
#   AEB-ST-COL   : Columns (closed polyline OR INSERT block)
#   AEB-ST-BEAM  : Beams
#   AEB-ST-WALL  : Walls (closed polyline)
#   AEB-ST-SLAB  : Slab outer boundary
#   AEB-ST-OPEN  : Slab openings
#
# All output coordinates returned in METRES.
# ================================================================

from __future__ import annotations
import math
from dataclasses import dataclass, field
from typing import List, Tuple, Optional, Dict


# ── Layer names (canonical) ─────────────────────────────────────
LAYER_GRID  = "AEB-ST-GRID"
LAYER_COL   = "AEB-ST-COL"
LAYER_BEAM  = "AEB-ST-BEAM"
LAYER_WALL  = "AEB-ST-WALL"
LAYER_SLAB  = "AEB-ST-SLAB"
LAYER_OPEN  = "AEB-ST-OPEN"

LAYER_DUMMY_PREFIX = "AEB-ST-W-D"

AEB_LAYERS  = {LAYER_GRID, LAYER_COL, LAYER_BEAM,
               LAYER_WALL, LAYER_SLAB, LAYER_OPEN}
AEB_LAYERS_LOWER = {l.lower(): l for l in AEB_LAYERS}

DXF_KEYWORDS = {"SECTION", "ENDSEC", "EOF", "TABLE", "ENDTAB",
                "HEADER", "TABLES", "BLOCKS", "ENTITIES", "OBJECTS",
                "CLASSES", "BLOCK", "ENDBLK", "SEQEND"}

GRID_TOL_REL  = 1.0 / 5000.0
GRID_DEDUP_MM = 5.0

DEFAULT_COL_DIM_MM = 400.0

# Tolerance used to decide whether a 4-vertex polyline is orthogonal
# (rectangular). |dot product| / (|a| |b|) below this is treated as
# perpendicular. 1e-3 ≈ 0.06 degrees.
ORTHO_TOL = 1.0e-3

INSUNITS_TO_MM = {
    0: 1.0,        # unitless: assume mm
    1: 25.4,       # inches
    2: 304.8,      # feet
    4: 1.0,        # millimetres
    5: 10.0,       # centimetres
    6: 1000.0,     # metres
}
INSUNITS_NAME = {
    0: "unitless (assumed mm)", 1: "inches", 2: "feet",
    4: "mm", 5: "cm", 6: "metres",
}


# ── Data classes ────────────────────────────────────────────────
@dataclass
class GridResult:
    x_spacings_m:   List[float]
    y_spacings_m:   List[float]
    x_positions_m:  List[float]
    y_positions_m:  List[float]


@dataclass
class ColumnResult:
    cx_m: float
    cy_m: float
    d1_mm: float            # long dimension (always >= d2_mm)
    d2_mm: float            # short dimension
    rotation_deg: float = 0.0   # CCW from +X, range (-90, 90]


@dataclass
class BeamResult:
    x1_m: float
    y1_m: float
    x2_m: float
    y2_m: float
    sec_id_override: str = ""


@dataclass
class WallResult:
    """
    Wall geometry as centerline + thickness.
    (x1_m, y1_m) and (x2_m, y2_m) are the two endpoints of the wall
    centerline at the base of the story, in metres. thickness_mm is
    the wall short dimension. rotation_deg is implicit in the
    endpoint coordinates and is exposed for convenience (CCW from +X).
    """
    x1_m: float
    y1_m: float
    x2_m: float
    y2_m: float
    thickness_mm: float
    rotation_deg: float = 0.0


@dataclass
class SlabResult:
    is_opening:  bool
    vertices:    List[Tuple[float, float]]
    vertex_count: int


@dataclass
class ParseResult:
    grids:   GridResult
    columns: List[ColumnResult]
    beams:   List[BeamResult]
    walls:   List[WallResult]
    slabs:   List[SlabResult]
    source_file: str = ""
    units_factor_to_mm: float = 1.0
    units_name: str = "mm"
    warnings: List[str] = field(default_factory=list)


# ════════════════════════════════════════════════════════════════
#  OBB HELPERS  (used by column and wall extraction)
# ════════════════════════════════════════════════════════════════

def _obb_4vertex_rectangle(verts):
    """
    For a 4-vertex closed polyline that IS a rectangle (orthogonal
    edges, equal opposite sides), return:
        (cx, cy, long_len, short_len, rotation_deg)
    where rotation_deg is the angle CCW from +X of the LONG axis,
    normalised to (-90, 90]. All inputs and outputs are in DXF
    coordinate units (no conversion).

    Returns None if the polyline is NOT a rectangle (within ORTHO_TOL).
    """
    if len(verts) != 4:
        return None
    p0, p1, p2, p3 = verts
    e01 = (p1[0] - p0[0], p1[1] - p0[1])
    e12 = (p2[0] - p1[0], p2[1] - p1[1])
    e23 = (p3[0] - p2[0], p3[1] - p2[1])
    e30 = (p0[0] - p3[0], p0[1] - p3[1])

    len_a = math.hypot(*e01)
    len_b = math.hypot(*e12)
    len_c = math.hypot(*e23)
    len_d = math.hypot(*e30)
    if len_a <= 0 or len_b <= 0:
        return None

    # Opposite-edge equality (rectangle requirement)
    if abs(len_a - len_c) > 0.01 * max(len_a, 1.0):  return None
    if abs(len_b - len_d) > 0.01 * max(len_b, 1.0):  return None

    # Orthogonality of consecutive edges
    dot_ab = (e01[0] * e12[0] + e01[1] * e12[1]) / (len_a * len_b)
    if abs(dot_ab) > ORTHO_TOL:
        return None

    cx = (p0[0] + p1[0] + p2[0] + p3[0]) / 4.0
    cy = (p0[1] + p1[1] + p2[1] + p3[1]) / 4.0

    # Long axis is the longer of the two edge vectors
    if len_a >= len_b:
        long_vec = e01;  long_len = len_a;  short_len = len_b
    else:
        long_vec = e12;  long_len = len_b;  short_len = len_a

    rot = math.degrees(math.atan2(long_vec[1], long_vec[0]))
    # Normalise to (-90, 90]
    while rot >  90.0: rot -= 180.0
    while rot <= -90.0: rot += 180.0

    return cx, cy, long_len, short_len, rot


def _convex_hull(points):
    """Andrew's monotone chain, returns hull in CCW order. O(n log n)."""
    pts = sorted(set(points))
    if len(pts) <= 2:
        return list(pts)
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _obb_rotating_calipers(verts):
    """
    Minimum-area enclosing OBB via rotating calipers on the convex hull.
    Returns (cx, cy, long_len, short_len, rotation_deg) in input units.
    Used for non-rectangular closed polylines (irregular column or
    wall cross-sections, e.g. L-shapes, T-shapes).
    """
    hull = _convex_hull(verts)
    if len(hull) < 3:
        # Degenerate fallback — bounding box
        xs = [v[0] for v in verts]; ys = [v[1] for v in verts]
        cx = (min(xs) + max(xs)) / 2.0
        cy = (min(ys) + max(ys)) / 2.0
        d1 = max(xs) - min(xs); d2 = max(ys) - min(ys)
        if d1 < d2: d1, d2 = d2, d1
        return cx, cy, d1, d2, 0.0

    best = None
    n = len(hull)
    for i in range(n):
        x1, y1 = hull[i]
        x2, y2 = hull[(i + 1) % n]
        edge_len = math.hypot(x2 - x1, y2 - y1)
        if edge_len < 1e-9:
            continue
        ux = (x2 - x1) / edge_len
        uy = (y2 - y1) / edge_len
        # Project all hull points onto edge (u) and perpendicular (v)
        u_min = u_max = (hull[0][0] - x1) * ux + (hull[0][1] - y1) * uy
        v_min = v_max = -(hull[0][0] - x1) * uy + (hull[0][1] - y1) * ux
        for h in hull[1:]:
            u = (h[0] - x1) * ux + (h[1] - y1) * uy
            v = -(h[0] - x1) * uy + (h[1] - y1) * ux
            if u < u_min: u_min = u
            if u > u_max: u_max = u
            if v < v_min: v_min = v
            if v > v_max: v_max = v
        w = u_max - u_min
        h_ = v_max - v_min
        area = w * h_
        if best is None or area < best[0]:
            # Centre in hull-edge frame, then rotate back
            cu = (u_min + u_max) / 2.0
            cv = (v_min + v_max) / 2.0
            cx_world = x1 + cu * ux - cv * uy
            cy_world = y1 + cu * uy + cv * ux
            if w >= h_:
                long_len, short_len = w, h_
                rot = math.degrees(math.atan2(uy, ux))
            else:
                long_len, short_len = h_, w
                # Long axis is perpendicular to the edge
                rot = math.degrees(math.atan2(ux, -uy))
            while rot >  90.0:  rot -= 180.0
            while rot <= -90.0: rot += 180.0
            best = (area, cx_world, cy_world, long_len, short_len, rot)

    if best is None:
        xs = [v[0] for v in verts]; ys = [v[1] for v in verts]
        return ((min(xs)+max(xs))/2.0, (min(ys)+max(ys))/2.0,
                max(xs)-min(xs), max(ys)-min(ys), 0.0)
    _, cx, cy, d1, d2, rot = best
    return cx, cy, d1, d2, rot


def compute_obb(verts):
    """
    Public OBB entry point. Returns (cx, cy, long_len, short_len,
    rotation_deg) using the fast 4-vertex-rectangle path when
    applicable, falling back to rotating calipers.
    Second return value is True if the simple path was taken.
    """
    if len(verts) == 4:
        r = _obb_4vertex_rectangle(verts)
        if r is not None:
            return r, True
    return _obb_rotating_calipers(verts), False


# ════════════════════════════════════════════════════════════════
#  PARSER
# ════════════════════════════════════════════════════════════════
class AEBDXFParser:
    """
    Pure-stdlib ASCII DXF parser for AEB structural GA plans.
    Output coordinates always in METRES.
    """

    def __init__(self, filepath: str):
        self.filepath = filepath
        self._entities: list = []
        self._blocks:   Dict[str, list] = {}
        self._units:    int = 4
        self._unit_factor_to_mm: float = 1.0
        self._warnings: list = []

    def parse(self) -> ParseResult:
        import os
        if not os.path.exists(self.filepath):
            raise FileNotFoundError(
                f"DXF file not found: {self.filepath}")

        self._read_file()

        grids   = self._extract_grids()
        columns = self._extract_columns()
        beams   = self._extract_beams()
        walls   = self._extract_walls()
        slabs   = self._extract_slabs()

        return ParseResult(
            grids=grids,
            columns=columns,
            beams=beams,
            walls=walls,
            slabs=slabs,
            source_file=self.filepath,
            units_factor_to_mm=self._unit_factor_to_mm,
            units_name=INSUNITS_NAME.get(self._units, str(self._units)),
            warnings=self._warnings,
        )

    # ── DXF reader ──────────────────────────────────────────────
    def _read_file(self) -> None:
        with open(self.filepath, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()

        self._units = self._scan_header_insunits(lines)
        self._unit_factor_to_mm = INSUNITS_TO_MM.get(self._units, 1.0)
        if self._units == 0:
            self._warnings.append(
                "DXF $INSUNITS = 0 (unitless); assuming millimetres")
        elif self._units not in INSUNITS_TO_MM:
            self._warnings.append(
                f"DXF $INSUNITS = {self._units} not recognised; assuming mm")

        self._blocks = self._scan_blocks(lines)
        self._entities = self._scan_entities(lines)

    def _scan_header_insunits(self, lines) -> int:
        try:
            hdr_start = next(i for i, l in enumerate(lines) if l.strip() == "HEADER")
            hdr_end   = next(i for i in range(hdr_start, len(lines))
                             if lines[i].strip() == "ENDSEC")
        except StopIteration:
            return 4
        i = hdr_start
        while i < hdr_end - 1:
            if lines[i].strip() == "9" and lines[i+1].strip() == "$INSUNITS":
                for j in range(i + 2, min(i + 8, hdr_end)):
                    if lines[j].strip() == "70" and j + 1 < hdr_end:
                        try:    return int(lines[j+1].strip())
                        except ValueError:  return 4
                return 4
            i += 1
        return 4

    def _scan_blocks(self, lines) -> Dict[str, list]:
        blocks: Dict[str, list] = {}
        try:
            blk_section_starts = [i for i, l in enumerate(lines)
                                  if l.strip() == "BLOCKS"]
            if not blk_section_starts:
                return blocks
            sec_start = blk_section_starts[0]
            sec_end   = next(i for i in range(sec_start, len(lines))
                             if lines[i].strip() == "ENDSEC")
        except StopIteration:
            return blocks
        i = sec_start
        while i < sec_end:
            if lines[i].strip() == "BLOCK":
                name = None
                end_blk = i
                for j in range(i + 1, sec_end):
                    if lines[j].strip() == "2" and j + 1 < sec_end and name is None:
                        name = lines[j+1].strip()
                    if lines[j].strip() == "ENDBLK":
                        end_blk = j
                        break
                if name:
                    ents = self._parse_entity_stream(lines, i, end_blk)
                    blocks[name.upper()] = ents
                i = end_blk + 1
            else:
                i += 1
        return blocks

    def _scan_entities(self, lines) -> list:
        try:
            ent_section_starts = [i for i, l in enumerate(lines)
                                  if l.strip() == "ENTITIES"]
            if not ent_section_starts:
                return []
            sec_start = ent_section_starts[0]
            sec_end   = next(i for i in range(sec_start, len(lines))
                             if lines[i].strip() == "ENDSEC")
        except StopIteration:
            return []
        return self._parse_entity_stream(lines, sec_start, sec_end)

    def _parse_entity_stream(self, lines, start, end) -> list:
        entities: list = []
        current  = None
        in_polyline_parent = False
        polyline_parent    = None

        i = start + 1
        while i < end - 1:
            code_str = lines[i].strip()
            value    = lines[i + 1].strip()
            try:
                code = int(code_str)
            except ValueError:
                i += 2
                continue

            if code == 0:
                if current is not None:
                    if current["type"] == "POLYLINE":
                        polyline_parent = current
                        in_polyline_parent = True
                    elif current["type"] == "VERTEX" and in_polyline_parent and polyline_parent is not None:
                        if current["x"] and current["y"]:
                            polyline_parent["x"].append(current["x"][0])
                            polyline_parent["y"].append(current["y"][0])
                            polyline_parent["z"].append(
                                current["z"][0] if current["z"] else 0.0)
                            polyline_parent["bulge"].append(
                                current["bulge"][0] if current["bulge"] else 0.0)
                    elif current["type"] == "SEQEND" and in_polyline_parent:
                        entities.append(polyline_parent)
                        polyline_parent = None
                        in_polyline_parent = False
                    elif current["type"] in DXF_KEYWORDS:
                        pass
                    else:
                        entities.append(current)

                if value in DXF_KEYWORDS:
                    current = None
                else:
                    current = {
                        "type":      value,
                        "layer":     "",
                        "x":         [], "y": [], "z": [],
                        "bulge":     [],
                        "x1":        None, "y1": None,
                        "block_name": None,
                        "insert_x":  None, "insert_y": None,
                        "scale_x":   1.0, "scale_y": 1.0,
                        "rotation":  0.0,
                        "flags":     0,
                    }
            elif current is not None:
                try:
                    if   code == 8:    current["layer"] = value
                    elif code == 2:    current["block_name"] = value
                    elif code == 10:
                        v = float(value)
                        if current["type"] == "INSERT":
                            current["insert_x"] = v
                        else:
                            current["x"].append(v)
                    elif code == 20:
                        v = float(value)
                        if current["type"] == "INSERT":
                            current["insert_y"] = v
                        else:
                            current["y"].append(v)
                    elif code == 30:
                        try:    current["z"].append(float(value))
                        except: pass
                    elif code == 11:   current["x1"] = float(value)
                    elif code == 21:   current["y1"] = float(value)
                    elif code == 41:
                        if current["type"] == "INSERT":
                            current["scale_x"] = float(value)
                    elif code == 42:
                        if current["type"] == "INSERT":
                            current["scale_y"] = float(value)
                        else:
                            try:    current["bulge"].append(float(value))
                            except: pass
                    elif code == 50:   current["rotation"] = float(value)
                    elif code == 70:
                        try:    current["flags"] = int(value)
                        except: pass
                except ValueError:
                    pass
            i += 2

        if current is not None and current["type"] not in DXF_KEYWORDS:
            entities.append(current)
        if polyline_parent is not None and not in_polyline_parent:
            entities.append(polyline_parent)
        return entities

    # ── Layer matching ──────────────────────────────────────────
    def _layer_match(self, entity_layer: str) -> Optional[str]:
        if not entity_layer:
            return None
        canonical = AEB_LAYERS_LOWER.get(entity_layer.strip().lower())
        if canonical and canonical != entity_layer.strip():
            self._warn_once(
                f"Layer name '{entity_layer}' matched '{canonical}' "
                f"(case-insensitive)")
        return canonical

    def _warn_once(self, msg: str) -> None:
        if msg not in self._warnings:
            self._warnings.append(msg)

    # ── Coordinate conversion ───────────────────────────────────
    def _to_m(self, value_in_dxf_units: float) -> float:
        return round(value_in_dxf_units * self._unit_factor_to_mm / 1000.0, 4)

    def _to_mm(self, value_in_dxf_units: float) -> float:
        return round(value_in_dxf_units * self._unit_factor_to_mm)

    # ── Grid extraction (unchanged from v2.2) ───────────────────
    def _extract_grids(self) -> GridResult:
        x_lines: list = []
        y_lines: list = []
        for e in self._entities:
            if self._layer_match(e.get("layer", "")) != LAYER_GRID:
                continue
            pts = self._two_points(e)
            if not pts:
                self._warnings.append(
                    f"GRID entity ({e['type']}) could not be parsed")
                continue
            (x1, y1), (x2, y2) = pts
            length = math.hypot(x2 - x1, y2 - y1)
            if length <= 0:  continue
            tol = max(length * GRID_TOL_REL, 1.0)
            if abs(x2 - x1) < tol:
                x_lines.append((x1 + x2) / 2.0)
            elif abs(y2 - y1) < tol:
                y_lines.append((y1 + y2) / 2.0)
            else:
                self._warnings.append(
                    f"GRID line is neither vertical nor horizontal "
                    f"(dx={abs(x2-x1):.1f}, dy={abs(y2-y1):.1f}) — skipped")

        def dedup(values):
            mm_vals = [v * self._unit_factor_to_mm for v in values]
            mm_vals.sort()
            out = []
            for v in mm_vals:
                if not out or abs(v - out[-1]) > GRID_DEDUP_MM:
                    out.append(v)
            return out

        x_mm = dedup(x_lines)
        y_mm = dedup(y_lines)
        x_m = [round(v / 1000.0, 4) for v in x_mm]
        y_m = [round(v / 1000.0, 4) for v in y_mm]
        x_sp = [round(x_m[i+1] - x_m[i], 4) for i in range(len(x_m) - 1)]
        y_sp = [round(y_m[i+1] - y_m[i], 4) for i in range(len(y_m) - 1)]
        return GridResult(
            x_spacings_m=x_sp, y_spacings_m=y_sp,
            x_positions_m=x_m, y_positions_m=y_m,
        )

    # ── Column extraction (R2-5: OBB) ───────────────────────────
    def _extract_columns(self) -> List[ColumnResult]:
        cols = []
        for e in self._entities:
            if self._layer_match(e.get("layer", "")) != LAYER_COL:
                continue

            etype = e["type"]
            verts_dxf = None  # list of (x, y) in DXF units, will go through OBB

            if etype in ("LWPOLYLINE", "POLYLINE"):
                if len(e["x"]) < 3:
                    self._warnings.append(
                        f"COL {etype} has < 3 vertices — skipped")
                    continue
                self._warn_bulge(e, "COL")
                verts_dxf = list(zip(e["x"], e["y"]))
                # Strip duplicate closing vertex if present
                if len(verts_dxf) >= 2 and verts_dxf[-1] == verts_dxf[0]:
                    verts_dxf = verts_dxf[:-1]
            elif etype == "INSERT":
                xs, ys = self._insert_extents(e)
                if xs is None:
                    self._warnings.append(
                        f"COL INSERT block '{e.get('block_name','?')}' has "
                        f"no resolvable extents — using default "
                        f"{DEFAULT_COL_DIM_MM:.0f}x{DEFAULT_COL_DIM_MM:.0f} mm")
                    cx = (e.get("insert_x") or 0.0)
                    cy = (e.get("insert_y") or 0.0)
                    half = DEFAULT_COL_DIM_MM / self._unit_factor_to_mm / 2.0
                    verts_dxf = [(cx-half, cy-half), (cx+half, cy-half),
                                 (cx+half, cy+half), (cx-half, cy+half)]
                else:
                    verts_dxf = list(zip(xs, ys))
            else:
                self._warnings.append(
                    f"COL entity type {etype} not supported — skipped")
                continue

            (cx, cy, d_long, d_short, rot), simple = compute_obb(verts_dxf)
            if not simple:
                self._warn_once(
                    "Non-rectangular COL polyline detected; OBB used "
                    "(rotating calipers fallback)")

            cols.append(ColumnResult(
                cx_m=self._to_m(cx),
                cy_m=self._to_m(cy),
                d1_mm=self._to_mm(d_long),     # always long
                d2_mm=self._to_mm(d_short),    # always short
                rotation_deg=round(rot, 2),
            ))

        # Dedup: same xy + dims + rotation
        unique = []
        seen   = set()
        for c in cols:
            key = (round(c.cx_m, 3), round(c.cy_m, 3),
                   round(c.d1_mm),   round(c.d2_mm),
                   round(c.rotation_deg, 1))
            if key in seen:
                self._warn_once(
                    f"Duplicate COL at ({c.cx_m}, {c.cy_m}) m — merged")
                continue
            seen.add(key)
            unique.append(c)
        return unique

    def _insert_extents(self, e):
        bname = (e.get("block_name") or "").upper()
        if bname not in self._blocks:
            return None, None
        for sub in self._blocks[bname]:
            if sub["type"] in ("LWPOLYLINE", "POLYLINE") and len(sub["x"]) >= 3:
                ix = e.get("insert_x") or 0.0
                iy = e.get("insert_y") or 0.0
                sx = e.get("scale_x") or 1.0
                sy = e.get("scale_y") or 1.0
                xs = [ix + x * sx for x in sub["x"]]
                ys = [iy + y * sy for y in sub["y"]]
                return xs, ys
        return None, None

    # ── Beam extraction (unchanged from v2.2) ───────────────────
    def _extract_beams(self) -> List[BeamResult]:
        beams = []
        prefix_lower = LAYER_DUMMY_PREFIX.lower()

        for e in self._entities:
            raw_layer = (e.get("layer", "") or "").strip()
            raw_lower = raw_layer.lower()
            sec_override = ""

            canonical = self._layer_match(raw_layer)
            if canonical == LAYER_BEAM:
                pass
            elif raw_lower.startswith(prefix_lower):
                suffix = raw_layer[len(LAYER_DUMMY_PREFIX):].strip()
                if not suffix:
                    self._warnings.append(
                        f"Dummy-line layer '{raw_layer}' has no depth "
                        f"suffix — entity skipped")
                    continue
                sec_override = "D" + suffix
            else:
                continue

            etype = e["type"]
            if etype == "LINE":
                pts = self._two_points(e)
                if not pts: continue
                (x1, y1), (x2, y2) = pts
            elif etype in ("LWPOLYLINE", "POLYLINE"):
                if len(e["x"]) < 2:
                    self._warnings.append(
                        f"BEAM/DUMMY {etype} on '{raw_layer}' has fewer "
                        f"than 2 points — skipped")
                    continue
                self._warn_bulge(e, "BEAM" if not sec_override else "DUMMY")
                x1, y1 = e["x"][0],  e["y"][0]
                x2, y2 = e["x"][-1], e["y"][-1]
            else:
                self._warnings.append(
                    f"BEAM/DUMMY entity type {etype} on '{raw_layer}' "
                    f"not supported — skipped")
                continue

            beams.append(BeamResult(
                x1_m=self._to_m(x1), y1_m=self._to_m(y1),
                x2_m=self._to_m(x2), y2_m=self._to_m(y2),
                sec_id_override=sec_override,
            ))
        return beams

    # ── Wall extraction (R2-5: centerline + thickness) ──────────
    def _extract_walls(self) -> List[WallResult]:
        walls = []
        for e in self._entities:
            if self._layer_match(e.get("layer", "")) != LAYER_WALL:
                continue

            etype = e["type"]
            verts_dxf = None
            if etype in ("LWPOLYLINE", "POLYLINE"):
                if len(e["x"]) < 3:
                    self._warnings.append(
                        f"WALL {etype} has < 3 vertices — skipped")
                    continue
                self._warn_bulge(e, "WALL")
                verts_dxf = list(zip(e["x"], e["y"]))
                if len(verts_dxf) >= 2 and verts_dxf[-1] == verts_dxf[0]:
                    verts_dxf = verts_dxf[:-1]
            elif etype == "INSERT":
                xs, ys = self._insert_extents(e)
                if xs is None:
                    self._warnings.append(
                        f"WALL INSERT block '{e.get('block_name','?')}' has "
                        f"no resolvable extents — skipped")
                    continue
                verts_dxf = list(zip(xs, ys))
            else:
                self._warnings.append(
                    f"WALL entity type {etype} not supported — skipped")
                continue

            (cx, cy, d_long, d_short, rot), simple = compute_obb(verts_dxf)
            if not simple:
                self._warn_once(
                    "Non-rectangular WALL polyline detected; OBB used "
                    "(rotating calipers fallback)")

            # Endpoints of the wall centerline at base of story.
            # Long axis direction unit vector (in DXF units, doesn't matter
            # for direction).
            theta = math.radians(rot)
            ux = math.cos(theta);  uy = math.sin(theta)
            half = d_long / 2.0
            x1 = cx - half * ux;  y1 = cy - half * uy
            x2 = cx + half * ux;  y2 = cy + half * uy

            walls.append(WallResult(
                x1_m=self._to_m(x1), y1_m=self._to_m(y1),
                x2_m=self._to_m(x2), y2_m=self._to_m(y2),
                thickness_mm=self._to_mm(d_short),
                rotation_deg=round(rot, 2),
            ))

        # Dedup (same endpoints to 5 mm + same thickness)
        unique, seen = [], set()
        for w in walls:
            key = (round(w.x1_m, 3), round(w.y1_m, 3),
                   round(w.x2_m, 3), round(w.y2_m, 3),
                   round(w.thickness_mm))
            # Also accept the swapped-endpoint form as a duplicate
            key_swapped = (round(w.x2_m, 3), round(w.y2_m, 3),
                           round(w.x1_m, 3), round(w.y1_m, 3),
                           round(w.thickness_mm))
            if key in seen or key_swapped in seen:
                self._warn_once(f"Duplicate WALL at ({w.x1_m}, {w.y1_m}) m — merged")
                continue
            seen.add(key)
            unique.append(w)
        return unique

    # ── Slab/opening extraction (unchanged) ─────────────────────
    def _extract_slabs(self) -> List[SlabResult]:
        slabs = []
        for layer, is_opening in [(LAYER_SLAB, False), (LAYER_OPEN, True)]:
            for e in self._entities:
                if self._layer_match(e.get("layer", "")) != layer:
                    continue
                etype = e["type"]
                if etype not in ("LWPOLYLINE", "POLYLINE"):
                    self._warnings.append(
                        f"{'OPEN' if is_opening else 'SLAB'} entity type "
                        f"{etype} not supported — skipped")
                    continue
                if len(e["x"]) < 3:
                    self._warnings.append(
                        f"{'OPEN' if is_opening else 'SLAB'} {etype} has "
                        f"< 3 vertices — skipped")
                    continue
                self._warn_bulge(e, "SLAB" if not is_opening else "OPEN")
                verts = [
                    (self._to_m(x), self._to_m(y))
                    for x, y in zip(e["x"], e["y"])
                ]
                slabs.append(SlabResult(
                    is_opening=is_opening,
                    vertices=verts,
                    vertex_count=len(verts),
                ))
        return slabs

    # ── Helpers ──────────────────────────────────────────────────
    def _warn_bulge(self, e, kind):
        if any(abs(b) > 1e-6 for b in e.get("bulge", [])):
            self._warn_once(
                f"{kind} {e['type']} contains arc segments (bulge); "
                f"flattened to chords")

    def _two_points(self, e: dict):
        if e["type"] == "LINE":
            if len(e["x"]) >= 1 and e["x1"] is not None:
                return (e["x"][0], e["y"][0]), (e["x1"], e["y1"])
            elif len(e["x"]) >= 2:
                return (e["x"][0], e["y"][0]), (e["x"][1], e["y"][1])
        elif e["type"] in ("LWPOLYLINE", "POLYLINE") and len(e["x"]) >= 2:
            return (e["x"][0], e["y"][0]), (e["x"][-1], e["y"][-1])
        return None


# ── CLI test ─────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else "GH_DXF.dxf"

    parser = AEBDXFParser(path)
    result = parser.parse()

    g = result.grids
    print(f"\n=== UNITS ===  {result.units_name}  (factor to mm = {result.units_factor_to_mm})")
    print(f"\n=== GRIDS ===")
    print(f"  X positions (m): {g.x_positions_m}")
    print(f"  X spacings  (m): {g.x_spacings_m}")
    print(f"  Y positions (m): {g.y_positions_m}")
    print(f"  Y spacings  (m): {g.y_spacings_m}")

    print(f"\n=== COLUMNS ({len(result.columns)}) ===")
    for c in result.columns:
        rot_tag = f"  rot={c.rotation_deg:+.1f} deg" if abs(c.rotation_deg) > 0.05 else ""
        print(f"  ({c.cx_m}, {c.cy_m}) m  |  {c.d1_mm}x{c.d2_mm} mm{rot_tag}")

    print(f"\n=== BEAMS ({len(result.beams)}) ===")
    for b in result.beams:
        ov = f"  [{b.sec_id_override}]" if b.sec_id_override else ""
        print(f"  ({b.x1_m},{b.y1_m}) -> ({b.x2_m},{b.y2_m}) m{ov}")

    print(f"\n=== WALLS ({len(result.walls)}) ===")
    for w in result.walls:
        rot_tag = f"  rot={w.rotation_deg:+.1f} deg" if abs(w.rotation_deg) > 0.05 else ""
        print(f"  ({w.x1_m},{w.y1_m}) -> ({w.x2_m},{w.y2_m}) m  | t={w.thickness_mm} mm{rot_tag}")

    print(f"\n=== SLABS ({len(result.slabs)}) ===")
    for s in result.slabs:
        tag = "OPENING" if s.is_opening else "BOUNDARY"
        print(f"  [{tag}] {s.vertex_count} pts")

    if result.warnings:
        print(f"\n=== WARNINGS ({len(result.warnings)}) ===")
        for w in result.warnings:
            print(f"  ! {w}")
    else:
        print(f"\nNo warnings.")
