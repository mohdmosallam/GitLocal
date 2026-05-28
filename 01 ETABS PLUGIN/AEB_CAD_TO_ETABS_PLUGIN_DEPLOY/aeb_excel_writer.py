# ================================================================
# AEB EXCEL WRITER
# Version  : 3.6
# Date     : 2026-05-04
# Changes  : v3.6 R2-5 follow-up: rotated-column stub generation
#              - generate_column_stubs.find_col() now does its
#                containment test in the column's LOCAL frame.
#                Rotated columns are now correctly detected as the
#                target for beam endpoints landing on their long
#                face. Axis-aligned columns: identical behaviour to
#                v3.5 (rot=0 short-circuits the rotation path).
#              - For rotated columns (|rotation_deg| > 0.05): emit a
#                single direct stub from column centerline to the
#                original beam endpoint. Parent beam unchanged. This
#                is the same shape as the existing diagonal-beam
#                fallback. Captures the off-center connection that
#                was missing in v3.5 ETABS plants.
#              - Axis-aligned columns: existing extend-then-
#                perpendicular-stub logic kept exactly as v3.3/v3.5.
#                Zero regression risk on the non-rotated case.
#            v3.5 R2-5 wall-section auto-add (closes thickness defect)
#              - _update_sections now scans all walls across all
#                floors and adds one row to tbl_Sections per unique
#                thickness_mm: "W{t}" (e.g. W300, W400). dim1_mm of
#                that row equals the thickness in mm. Mirrors the
#                column auto-add convention.
#              - Closes a latent defect: v3.4 and earlier left every
#                wall pointing at whatever default WALL section
#                existed in the template (commonly W250). Multi-floor
#                models built from those revs had under-thick walls
#                regardless of DXF input.
#              - VBA v3.6 reads thickness_mm from tbl_Walls and
#                builds sec_id = "W" & thickness_mm at draw time;
#                falls back to the template's default WALL section
#                only if the named section is missing.
#            v3.4 R2-5 rotated columns + rotated walls
#              - tbl_Columns gains rotation_deg column.
#              - tbl_Walls schema: AABB fields replaced with
#                centerline endpoints (x1_m, y1_m, x2_m, y2_m) and
#                thickness_mm.
#              - core_indices_from_walls() uses new endpoints.
#              - Canonical sec_id "C{long}x{short}".
#            v3.3 dummy line-load carrier sections
#              - Beams parsed from AEB-ST-W-D* layers carry a
#                sec_id_override ("D100", "D150", ...). Each
#                unique override seen across all floors is added
#                to tbl_Sections as a 50x50mm Beam-design section
#                with the project's default concrete grade.
#              - Beam-write loop splits parent beams by override
#                status: real beams go through the column-stub
#                extension pass, dummies bypass it (they are not
#                structural and shouldn't be extended toward
#                column centerlines).
#              - _update_sections now scans floor_results so
#                multi-floor models get every column dimension AND
#                every dummy depth they actually use, no clutter.
#              - Total dummy line count surfaced as info warning.
#            v3.2.3 extend-parent + single perpendicular stub
#            v3.2 column stubs at beam-face joints
#            v3.1 multi-floor geometry (Phase 3 of Path B Hybrid)
#              - Constructor accepts floors_data=[{name, height_m,
#                dxf_path, parse_result?}] for true per-floor mode.
#                Single-DXF path (dxf_path=...) preserved for legacy
#                callers and the typical-tower fast path.
#              - Grid clustering across floors with 50mm tolerance.
#                Cluster mean used as merged grid line. Spans > 5mm
#                produce a warning per axis ("Grid line at x≈Xm has
#                Nmm spread across floors").
#              - Column dedup across floors with 10mm xy + 10mm dim
#                tolerance. Contiguous floors in the same xy/dim
#                cluster collapse to one tbl_Columns row with
#                story_start/story_end. Discontinuities split into
#                separate rows.
#              - Beams, walls, slabs: per-floor write — each floor's
#                parse_result supplies its own geometry, story_id
#                stamped from floor index.
#            v3.0 multi-floor schema (Phase 1 of Path B Hybrid)
#              - tbl_Beams    : added story_id (Long)
#              - tbl_Columns  : added story_start, story_end (Long)
#              - tbl_Walls    : added story_id (Long)
#              - tbl_Slabs    : unchanged (already had story_id)
#              - WALL_START_COL shifted from AG to AI to avoid
#                collision with the now wider tbl_Columns
#              - tableColumns blocks rewritten surgically for the
#                four dynamic tables (beams/slabs/columns/walls)
#                so the template does not need manual editing
#              - H-6 cleanup is now key-iteration based and clears
#                rows 1+ in cols N..AZ, supporting >>200 data rows
#                (e.g. 50 walls x 30 floors = 1500 rows)
#            v2.0 closes QA/QC findings C-5, C-6, H-5, H-6, H-9, M-4, M-5, M-6, L-3
#
# REV 2 BACKLOG (deferred items, locked in chat 2026-05-02)
#   R2-1  True separate ETABS grid systems for grid offset >50 mm
#         (writer: tbl_GridSystems table, grid_sys_id columns;
#          VBA: cGridSys.SetGridSys; geometry-to-system mapping)
#   R2-2  Wall dedup across floors (story_start/story_end) like cols
#   R2-3  Slab dedup across floors when typical
#   R2-4  Beam dedup across floors (story_start/story_end) like cols
#   R2-5  Rotated column orientations (rotation angle property)
#   R2-6  Smooth column dim transitions across floors (visual flag,
#         not a new column line)
#   R2-7  Inclined columns (different XY at top vs bottom)
# ----------------------------------------------------------------
# Reads DXF via aeb_dxf_parser and writes extracted geometry
# directly into AEB_ETABS_Master_Builder_v2_5.xlsm (or later).
#
# WHAT IS AUTO-POPULATED:
#   tbl_GridX       -- X grid spacings from AEB-ST-GRID layer
#   tbl_GridY       -- Y grid spacings from AEB-ST-GRID layer
#   tbl_Sections    -- Column sections from AEB-ST-COL layer
#   tbl_Beams       -- Beam centrelines from AEB-ST-BEAM layer (NEW)
#   tbl_Slabs       -- Slab/opening vertices from AEB-ST-SLAB/OPEN (NEW)
#   tbl_ProjectSettings -- core_xi1/2/yi1/2 from AEB-ST-WALL layer
#
# WHAT ENGINEER FILLS MANUALLY:
#   tbl_Stories     -- story heights (no Z in plan DXF)
#   tbl_Materials   -- concrete/rebar grades
#   tbl_LoadPatterns, tbl_LoadCombos, tbl_ComboCases, tbl_LateralParams
#
# USAGE:
#   python aeb_excel_writer.py plan.dxf template.xlsm output.xlsm
#
# REQUIRES: aeb_dxf_parser.py in same directory
# NO external dependencies (pure Python stdlib)
# ================================================================

from __future__ import annotations
import zipfile, shutil, re, os, sys, math
from typing import Dict, Tuple, List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aeb_dxf_parser import AEBDXFParser


# ── Column helpers ───────────────────────────────────────────────
def col_letter(n: int) -> str:
    """1-based column number → Excel letter (1=A, 14=N, 26=Z)"""
    result = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        result = chr(65 + r) + result
    return result


def col_num(s: str) -> int:
    """Excel letter → 1-based column number"""
    result = 0
    for c in s.upper():
        result = result * 26 + (ord(c) - 64)
    return result


def cell_ref(col: int, row: int) -> str:
    return f"{col_letter(col)}{row}"


# ── Cell XML builders ────────────────────────────────────────────
def num_cell(col: int, row: int, val) -> str:
    ref = cell_ref(col, row)
    return f'<c r="{ref}"><v>{val}</v></c>'


def ss_cell(col: int, row: int, ss_idx: int) -> str:
    ref = cell_ref(col, row)
    return f'<c r="{ref}" t="s"><v>{ss_idx}</v></c>'


def inline_cell(col: int, row: int, text: str) -> str:
    ref = cell_ref(col, row)
    return f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>'


# ── Sheet cell parser ────────────────────────────────────────────
def parse_cells(sheet_xml: str) -> Dict[Tuple[int, int], str]:
    """
    Parse sheet XML → dict of {(row, col): raw_cell_xml}.
    Ignores row wrapper; just extracts individual <c> elements.
    """
    cells: Dict[Tuple[int, int], str] = {}
    for cell_match in re.finditer(r'<c r="([A-Z]+)(\d+)"[^/]*(?:/>|>.*?</c>)',
                                   sheet_xml, re.DOTALL):
        col_str = cell_match.group(1)
        row_num = int(cell_match.group(2))
        cells[(row_num, col_num(col_str))] = cell_match.group(0)
    return cells


def rebuild_sheet(cells: Dict[Tuple[int, int], str], original_xml: str) -> str:
    """
    Rebuild sheet XML:
    1. Remove all existing <row> elements.
    2. Insert new <row> elements built from the cells dict.
    3. Preserve everything outside the <sheetData> block.
    """
    # Find all row numbers that have cells
    row_nums = sorted(set(r for r, c in cells))

    new_rows = []
    for rn in row_nums:
        row_cells = sorted(
            [(c, cells[(rn, c)]) for r, c in cells if r == rn],
            key=lambda x: x[0]
        )
        cell_xml = "".join(v for _, v in row_cells)
        new_rows.append(f'<row r="{rn}">{cell_xml}</row>')

    new_sheet_data = "<sheetData>" + "".join(new_rows) + "</sheetData>"

    # Replace the sheetData block
    result = re.sub(r'<sheetData>.*?</sheetData>', new_sheet_data,
                    original_xml, flags=re.DOTALL)
    return result


# ── Shared string manager ────────────────────────────────────────
def _xml_escape(s: str) -> str:
    """Escape XML metacharacters (closes C-5)."""
    if s is None:
        return ""
    return (s.replace("&", "&amp;")
             .replace("<", "&lt;")
             .replace(">", "&gt;")
             .replace('"', "&quot;")
             .replace("'", "&apos;"))


class SharedStrings:
    def __init__(self, xml: str):
        self.strings: List[str] = re.findall(r'<t[^>]*>([^<]*)</t>', xml)
        self._index: Dict[str, int] = {s: i for i, s in enumerate(self.strings)}
        self._ref_count: int = 0   # total references workbook-wide (closes H-5)

    def get_or_add(self, text: str) -> int:
        if text is None:
            text = ""
        text = str(text)
        if len(text) > 255:
            text = text[:255]   # closes L-3 (length cap)
        if text not in self._index:
            self._index[text] = len(self.strings)
            self.strings.append(text)
        self._ref_count += 1
        return self._index[text]

    def to_xml(self) -> str:
        unique_count = len(self.strings)
        # Per OOXML 18.4.9: count = total references workbook-wide,
        # uniqueCount = unique strings. count must be >= uniqueCount.
        # We track new references via _ref_count. Conservative floor:
        # count >= uniqueCount.
        ref_count = max(self._ref_count + unique_count, unique_count)
        items = "".join(f"<si><t xml:space=\"preserve\">{_xml_escape(s)}</t></si>"
                        for s in self.strings)
        return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
                f' count="{ref_count}" uniqueCount="{unique_count}">{items}</sst>')


# ── Table XML builder ────────────────────────────────────────────
def make_table_xml(table_id: int, name: str, ref: str,
                   col_names: List[str], style: str = "TableStyleLight9") -> str:
    cols = "".join(f'<tableColumn id="{i+1}" name="{_xml_escape(c)}"/>'
                   for i, c in enumerate(col_names))
    af = f'<autoFilter ref="{ref}"/>'
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<table xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
            f' id="{table_id}" name="{_xml_escape(name)}" displayName="{_xml_escape(name)}" ref="{ref}"'
            f' headerRowCount="1">'
            f'{af}'
            f'<tableColumns count="{len(col_names)}">{cols}</tableColumns>'
            f'<tableStyleInfo name="{style}" showFirstColumn="0" showLastColumn="0"'
            f' showRowStripes="1" showColumnStripes="0"/>'
            f'</table>')


def update_table_ref(table_xml: str, new_ref: str) -> str:
    """Update the ref= attribute and autoFilter ref in a table XML."""
    result = re.sub(r'\bref="[A-Z]+\d+:[A-Z]+\d+"', f'ref="{new_ref}"', table_xml)
    return result


# ── Grid-to-index snapper ────────────────────────────────────────
def snap_to_grid(value: float, positions: List[float]) -> int:
    """Return 1-based index of nearest grid position to value."""
    if not positions:
        return 1
    nearest = min(range(len(positions)), key=lambda i: abs(positions[i] - value))
    return nearest + 1


def core_indices_from_walls(walls, x_pos: List[float], y_pos: List[float]):
    """
    Determine 1-based core wall grid indices from the bounding box
    of all wall centerline endpoints.
    v3.4: WallResult uses (x1_m, y1_m, x2_m, y2_m) endpoints rather
    than the old (x_min, y_min, x_max, y_max) AABB.
    Returns (xi1, xi2, yi1, yi2).
    """
    if not walls:
        return None, None, None, None

    xs = []
    ys = []
    for w in walls:
        xs.append(w.x1_m); xs.append(w.x2_m)
        ys.append(w.y1_m); ys.append(w.y2_m)

    x_min_all = min(xs); x_max_all = max(xs)
    y_min_all = min(ys); y_max_all = max(ys)

    xi1 = snap_to_grid(x_min_all, x_pos)
    xi2 = snap_to_grid(x_max_all, x_pos)
    yi1 = snap_to_grid(y_min_all, y_pos)
    yi2 = snap_to_grid(y_max_all, y_pos)

    if xi2 <= xi1 or yi2 <= yi1:
        return None, None, None, None

    return xi1, xi2, yi1, yi2


# ════════════════════════════════════════════════════════════════
#  MAIN WRITER CLASS
# ════════════════════════════════════════════════════════════════

def snap_beams_to_columns(beams, columns, tol_factor: float = 1.2):
    """
    v3.1: NO-OP passthrough. Earlier revisions snapped beam endpoints
    to column centroids, which distorted geometry when wide
    wall-columns were involved (e.g. 1100x300 columns pulled
    horizontal beams sideways into slants).

    Engineering decision (locked 2026-05-02): preserve the original
    DXF beam endpoints exactly. Where a beam frames into the face of
    a wall-column, the writer instead emits a separate column STUB
    beam from the column centerline to the original endpoint via
    generate_column_stubs(). This matches RC construction reality
    and gives ETABS a continuous load path without misrepresenting
    architectural intent.
    """
    return list(beams)


def generate_column_stubs(beams, columns,
                          face_tol_m: float = 0.025,
                          tol_factor: float = 1.2):
    """
    For each parent beam endpoint that lands inside a wall-column's
    footprint but is offset from the column center, this function
    chooses one of two strategies depending on whether the column
    is rotated:

      AXIS-ALIGNED COLUMNS (|rotation_deg| <= 0.05):
        1. EXTEND the parent beam along its OWN axis until the
           endpoint reaches the column centerline along that axis.
           (Vertical beams extend in y; horizontal beams extend in x.)
        2. Emit ONE perpendicular stub from the extended endpoint to
           the column center, only when a perpendicular offset
           actually remains after step 1.
        Diagonal parent beams within ~5.7 deg of 45 deg fall back
        to a single direct stub from column center to endpoint.

      ROTATED COLUMNS (|rotation_deg| > 0.05):
        Emit a single direct stub from the column centerline to the
        original beam endpoint. Parent beam is left unchanged. This
        avoids forcing the parent through the rotated column body
        at an awkward angle and matches the structural intent of a
        beam framing into the long face of an inclined column.

    The rotated-column path uses a containment test in the column's
    LOCAL frame: the endpoint is rotated by -rotation_deg before
    being checked against +/- d1/2 (long) and +/- d2/2 (short).
    Without this, beam endpoints sitting on the LONG face of a
    rotated column never get detected and no stub is generated.

    Behaviour shared by both strategies:
      - Endpoint within face_tol_m of column center -> no-op.
      - Both endpoints inside the same column footprint -> no
        extension, no stub (suppresses coupling-beam artefacts in
        wall columns).
      - Multiple wall-columns near one endpoint: nearest center wins.

    Returns
    -------
    (extended_beams, stubs) : tuple
        extended_beams : list of BeamResult — the parent list with
                         endpoints shifted to the column centerline
                         where the axis-aligned strategy applied.
                         For rotated-column targets, parents are
                         passed through unchanged.
        stubs          : list of BeamResult — the new stubs. Mostly
                         perpendicular for axis-aligned columns,
                         direct (slanted) for diagonal beams or
                         rotated columns.
    """
    from aeb_dxf_parser import BeamResult

    extended = []
    stubs    = []

    def find_col(px, py):
        """
        Locate the column whose footprint contains (px, py). The test
        is done in the column's LOCAL frame so rotated columns are
        handled correctly. Returns None if no column qualifies.
        """
        best, best_d = None, None
        for col in columns:
            rot = getattr(col, "rotation_deg", 0.0) or 0.0
            dx = px - col.cx_m
            dy = py - col.cy_m
            if abs(rot) > 0.05:
                theta = math.radians(rot)
                cos_t = math.cos(theta)
                sin_t = math.sin(theta)
                # Rotate (dx, dy) by -theta into the column's local frame
                # where local +X points along the column's long axis.
                lx =  dx * cos_t + dy * sin_t
                ly = -dx * sin_t + dy * cos_t
            else:
                lx, ly = dx, dy
            hx = (col.d1_mm / 2000.0) * tol_factor   # half-extent along long axis
            hy = (col.d2_mm / 2000.0) * tol_factor   # half-extent along short axis
            if abs(lx) > hx: continue
            if abs(ly) > hy: continue
            d = lx * lx + ly * ly
            if best_d is None or d < best_d:
                best_d, best = d, col
        return best

    def is_rotated(col):
        return abs(getattr(col, "rotation_deg", 0.0) or 0.0) > 0.05

    for b in beams:
        x1, y1 = b.x1_m, b.y1_m
        x2, y2 = b.x2_m, b.y2_m
        adx, ady = abs(x2 - x1), abs(y2 - y1)
        if adx == 0 and ady == 0:
            extended.append(BeamResult(x1_m=round(x1,4), y1_m=round(y1,4),
                                        x2_m=round(x2,4), y2_m=round(y2,4)))
            continue
        if ady * 10 < adx:
            mode = 'h'
        elif adx * 10 < ady:
            mode = 'v'
        else:
            mode = 'd'

        c1 = find_col(x1, y1)
        c2 = find_col(x2, y2)

        # Suppress for coupling-beam-inside-one-column case
        if c1 is not None and c2 is not None and c1 is c2:
            extended.append(BeamResult(x1_m=round(x1,4), y1_m=round(y1,4),
                                        x2_m=round(x2,4), y2_m=round(y2,4)))
            continue

        # Endpoint 1
        if c1 is not None and not (abs(x1 - c1.cx_m) <= face_tol_m and
                                    abs(y1 - c1.cy_m) <= face_tol_m):
            if is_rotated(c1):
                # v3.6 R2-5: rotated column gets a direct stub from
                # column center to original endpoint. Parent unchanged.
                stubs.append(BeamResult(
                    x1_m=round(c1.cx_m, 4), y1_m=round(c1.cy_m, 4),
                    x2_m=round(x1, 4),      y2_m=round(y1, 4)))
            elif mode == 'h':
                # Extend beam in x; stub vertical if perpendicular gap remains
                x1 = c1.cx_m
                if abs(y1 - c1.cy_m) > face_tol_m:
                    stubs.append(BeamResult(
                        x1_m=round(x1, 4),       y1_m=round(y1, 4),
                        x2_m=round(c1.cx_m, 4),  y2_m=round(c1.cy_m, 4)))
            elif mode == 'v':
                y1 = c1.cy_m
                if abs(x1 - c1.cx_m) > face_tol_m:
                    stubs.append(BeamResult(
                        x1_m=round(x1, 4),       y1_m=round(y1, 4),
                        x2_m=round(c1.cx_m, 4),  y2_m=round(c1.cy_m, 4)))
            else:  # diagonal beam onto axis-aligned col — direct stub
                stubs.append(BeamResult(
                    x1_m=round(c1.cx_m, 4), y1_m=round(c1.cy_m, 4),
                    x2_m=round(x1, 4),      y2_m=round(y1, 4)))

        # Endpoint 2
        if c2 is not None and not (abs(x2 - c2.cx_m) <= face_tol_m and
                                    abs(y2 - c2.cy_m) <= face_tol_m):
            if is_rotated(c2):
                stubs.append(BeamResult(
                    x1_m=round(c2.cx_m, 4), y1_m=round(c2.cy_m, 4),
                    x2_m=round(x2, 4),      y2_m=round(y2, 4)))
            elif mode == 'h':
                x2 = c2.cx_m
                if abs(y2 - c2.cy_m) > face_tol_m:
                    stubs.append(BeamResult(
                        x1_m=round(x2, 4),       y1_m=round(y2, 4),
                        x2_m=round(c2.cx_m, 4),  y2_m=round(c2.cy_m, 4)))
            elif mode == 'v':
                y2 = c2.cy_m
                if abs(x2 - c2.cx_m) > face_tol_m:
                    stubs.append(BeamResult(
                        x1_m=round(x2, 4),       y1_m=round(y2, 4),
                        x2_m=round(c2.cx_m, 4),  y2_m=round(c2.cy_m, 4)))
            else:
                stubs.append(BeamResult(
                    x1_m=round(c2.cx_m, 4), y1_m=round(c2.cy_m, 4),
                    x2_m=round(x2, 4),      y2_m=round(y2, 4)))

        # Skip degenerate beams produced by extension into a tiny gap
        if abs(x2 - x1) < 1e-4 and abs(y2 - y1) < 1e-4:
            continue
        extended.append(BeamResult(
            x1_m=round(x1, 4), y1_m=round(y1, 4),
            x2_m=round(x2, 4), y2_m=round(y2, 4)))

    return extended, stubs


class AEBExcelWriter:

    # Column layout for new tables on Geometry sheet
    # tbl_Beams   N..T  (14..20, 7 cols)  -- includes story_id
    # tbl_Slabs   U..Z  (21..26, 6 cols)  -- already had story_id
    # tbl_Columns AB..AH (28..34, 7 cols) -- v3.4 adds rotation_deg
    # tbl_Walls   AJ..AQ (36..43, 8 cols) -- v3.4 endpoints+thickness
    # WALL_START shifted to AJ (36) in v3.4 to leave room for the
    # widened tbl_Columns.
    DEFAULT_CONCRETE_GRADE = "C40"

    BEAM_START_COL  = 14   # N
    SLAB_START_COL  = 21   # U
    COL_START_COL   = 28   # AB
    WALL_START_COL  = 36   # AJ  (was AI=35 in v3.0..v3.3)

    BEAM_COLS  = ['beam_id', 'x1_m', 'y1_m', 'x2_m', 'y2_m',
                  'sec_id', 'story_id']
    SLAB_COLS  = ['slab_id', 'is_opening', 'story_id',
                  'vertex_index', 'x_m', 'y_m']
    # v3.4: rotation_deg added (CCW from +X, range (-90, 90])
    COL_COLS   = ['col_id', 'cx_m', 'cy_m', 'sec_id', 'rotation_deg',
                  'story_start', 'story_end']
    # v3.4: replaced AABB fields with centerline endpoints + thickness
    WALL_COLS  = ['wall_id', 'x1_m', 'y1_m', 'x2_m', 'y2_m',
                  'thickness_mm', 'sec_id', 'story_id']

    def __init__(self, template_path: str, dxf_path: str = None,
                 output_path: str = None, floors: list = None,
                 floors_data: list = None):
        """
        Two modes:

        Single-DXF (legacy / typical-tower fast path):
            Pass dxf_path. Geometry from one DXF; columns get
            story_start=1, story_end=len(floors); beams/walls/slabs
            replicated across stories.

        Per-floor (Phase 3 multi-floor):
            Pass floors_data = [
                {'name': 'GF',  'height_m': 4.0, 'dxf_path': '...', 'parse_result': pr (opt)},
                {'name': 'L01', 'height_m': 3.5, 'dxf_path': '...'},
                ...
            ]
            Grid lines clustered across floors (50mm tol). Columns
            deduped across contiguous floors (10mm xy + dim tol).
            Beams, walls, slabs: per-floor — each story uses that
            floor's geometry only.

        floors:  legacy [name, height] pair list. Used only when
                 floors_data is not provided. When floors_data IS
                 provided, this list is derived from it.
        """
        self.template    = template_path
        self.dxf_path    = dxf_path
        self.output      = output_path
        self.floors_data = floors_data or []
        if self.floors_data:
            self.floors = [(f['name'], f['height_m']) for f in self.floors_data]
        else:
            self.floors = floors or []
        self.warnings: List[str] = []

    def write(self) -> List[str]:
        """
        Main entry point. Returns list of warning messages.
        Output file is written to self.output.
        """
        # ── Parse DXF(s) ─────────────────────────────────────────
        if self.floors_data:
            # Per-floor mode: one parse per floor (skip if caller
            # already attached parse_result, e.g. for byte-identical
            # uploads where the server parsed once).
            print(f"Parsing {len(self.floors_data)} floor DXF(s)")
            floor_results = []
            for fd in self.floors_data:
                pr = fd.get('parse_result')
                if pr is None:
                    pr = AEBDXFParser(fd['dxf_path']).parse()
                floor_results.append(pr)
                self.warnings.extend(pr.warnings)
            result = floor_results[0]   # canonical for sections / project_settings
        else:
            # Legacy single-DXF mode
            print(f"Parsing DXF: {self.dxf_path}")
            result = AEBDXFParser(self.dxf_path).parse()
            self.warnings.extend(result.warnings)
            floor_results = [result]

        print(f"Loading template: {self.template}")
        shutil.copy(self.template, self.output)

        with zipfile.ZipFile(self.output, "r") as z:
            files = {n: z.read(n) for n in z.namelist()}

        # ── Shared strings ───────────────────────────────────────
        ss_key = next((k for k in files if 'sharedStrings' in k), None)
        if not ss_key:
            ss_key = "xl/sharedStrings.xml"
            files[ss_key] = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="0" uniqueCount="0"></sst>'
        ss = SharedStrings(files[ss_key].decode("utf-8"))

        # Pre-register new strings
        ss_BEAMS    = ss.get_or_add("BEAMS")
        ss_SLABS    = ss.get_or_add("SLABS")
        for col_name in self.BEAM_COLS + self.SLAB_COLS + self.COL_COLS + self.WALL_COLS:
            ss.get_or_add(col_name)

        # ── Process Geometry sheet (sheet3) ─────────────────────
        files = self._update_geometry(files, floor_results, ss)

        # ── Process Properties sheet (sheet4) — scans all floors for dummy sections ──
        files = self._update_sections(files, result, floor_results, ss)

        # ── Process Model Setup sheet (sheet2) — uses canonical floor 0 ──
        files = self._update_project_settings(files, result)

        # ── Update shared strings ────────────────────────────────
        files[ss_key] = ss.to_xml().encode("utf-8")

        # ── Add sharedStrings to Content_Types if missing ────────
        ct = files["[Content_Types].xml"].decode("utf-8")
        if "sharedStrings" not in ct:
            ct = ct.replace("</Types>",
                '<Override PartName="/xl/sharedStrings.xml"'
                ' ContentType="application/vnd.openxmlformats-officedocument'
                '.spreadsheetml.sharedStrings+xml"/></Types>')
            files["[Content_Types].xml"] = ct.encode("utf-8")

        # ── Write output zip ─────────────────────────────────────
        with zipfile.ZipFile(self.output, "w", zipfile.ZIP_DEFLATED) as zout:
            for name, data in files.items():
                zout.writestr(name, data)

        print(f"Written: {self.output}")
        if self.warnings:
            print(f"Warnings ({len(self.warnings)}):")
            for w in self.warnings:
                print(f"  ⚠  {w}")
        else:
            print("No warnings.")
        return self.warnings

    # ── Phase 3 helpers ──────────────────────────────────────────
    def _cluster_positions(self, all_positions, tol_m=0.050,
                           warn_tol_m=0.005, axis_label="x"):
        """
        Cluster a flat list of grid line positions (m). A position
        joins the current cluster if it is within tol_m of the
        cluster mean (this prevents drift across long chains).
        Returns sorted list of cluster means. Adds a warning per
        cluster whose span (max-min) exceeds warn_tol_m.
        """
        if not all_positions:
            return []
        sp = sorted(all_positions)
        clusters = [[sp[0]]]
        for v in sp[1:]:
            cur = clusters[-1]
            cur_mean = sum(cur) / len(cur)
            if abs(v - cur_mean) <= tol_m:
                cur.append(v)
            else:
                clusters.append([v])
        means = []
        for cl in clusters:
            mean = sum(cl) / len(cl)
            span = round(max(cl) - min(cl), 4)
            if span > warn_tol_m:
                self.warnings.append(
                    f"Grid line at {axis_label}≈{mean:.3f}m has "
                    f"{span*1000:.0f}mm spread across floors "
                    f"(merged via {tol_m*1000:.0f}mm clustering).")
            means.append(round(mean, 4))
        return means

    def _merge_grids(self, floor_results):
        """
        Cluster x and y grid positions across all floors into a
        single merged grid system. Returns (x_positions_m,
        y_positions_m, x_spacings_m, y_spacings_m).
        """
        all_x, all_y = [], []
        for pr in floor_results:
            all_x.extend(pr.grids.x_positions_m)
            all_y.extend(pr.grids.y_positions_m)
        x_pos = self._cluster_positions(all_x, axis_label="x")
        y_pos = self._cluster_positions(all_y, axis_label="y")
        x_sp = [round(x_pos[i+1]-x_pos[i], 4) for i in range(len(x_pos)-1)]
        y_sp = [round(y_pos[i+1]-y_pos[i], 4) for i in range(len(y_pos)-1)]
        return x_pos, y_pos, x_sp, y_sp

    def _dedup_columns(self, floor_cols, n_floors,
                       xy_tol_m=0.010, dim_tol_mm=10.0,
                       rot_tol_deg=2.0):
        """
        Group columns across floors into "column lines" by matching
        (cx, cy) within xy_tol_m, (d1, d2) within dim_tol_mm, AND
        rotation_deg within rot_tol_deg (v3.4). A column with the
        same xy/dims but different rotation is geometrically different
        and gets its own line.

        Input  : floor_cols[i] = list of Column objects on floor i (0-based)
        Returns: list of dicts {cx_m, cy_m, d1_mm, d2_mm, rotation_deg,
                                story_start, story_end}
                 (story numbers are 1-based)
        """
        active = []
        completed = []

        def _rot(c):
            return getattr(c, "rotation_deg", 0.0) or 0.0

        for fi in range(n_floors):
            cur = floor_cols[fi] if fi < len(floor_cols) else []
            used = [False] * len(cur)
            still_active = []

            for ln in active:
                last = ln['cols'][-1]
                best_j = -1
                best_d = xy_tol_m * 2 + 1
                for j, c in enumerate(cur):
                    if used[j]:
                        continue
                    if (abs(last.cx_m - c.cx_m) <= xy_tol_m and
                        abs(last.cy_m - c.cy_m) <= xy_tol_m and
                        abs(last.d1_mm - c.d1_mm) <= dim_tol_mm and
                        abs(last.d2_mm - c.d2_mm) <= dim_tol_mm and
                        abs(_rot(last) - _rot(c)) <= rot_tol_deg):
                        d = abs(last.cx_m - c.cx_m) + abs(last.cy_m - c.cy_m)
                        if d < best_d:
                            best_d, best_j = d, j
                if best_j >= 0:
                    ln['cols'].append(cur[best_j])
                    ln['end'] = fi
                    used[best_j] = True
                    still_active.append(ln)
                else:
                    completed.append(ln)

            for j, c in enumerate(cur):
                if not used[j]:
                    still_active.append({'cols': [c], 'start': fi, 'end': fi})

            active = still_active

        completed.extend(active)

        rows = []
        for ln in completed:
            n = len(ln['cols'])
            cx = sum(c.cx_m for c in ln['cols']) / n
            cy = sum(c.cy_m for c in ln['cols']) / n
            d1 = ln['cols'][0].d1_mm
            d2 = ln['cols'][0].d2_mm
            rot = _rot(ln['cols'][0])
            rows.append({
                'cx_m': round(cx, 4), 'cy_m': round(cy, 4),
                'd1_mm': d1, 'd2_mm': d2,
                'rotation_deg': round(rot, 2),
                'story_start': ln['start'] + 1,
                'story_end':   ln['end'] + 1,
            })
        return rows

    # ── Geometry sheet update ────────────────────────────────────
    def _update_geometry(self, files, floor_results, ss):
        sheet_xml = files["xl/worksheets/sheet3.xml"].decode("utf-8")
        cells = parse_cells(sheet_xml)

        # ── Decide n_stories and use_story flag ─────────────────
        if self.floors:
            n_floors = len(self.floors)
            use_story = True
        else:
            n_floors = 1
            use_story = False

        # ── Multi-floor mode if floor_results aligns with floors ──
        multi = (len(floor_results) > 1 and len(floor_results) == n_floors)

        # ── Grids: cluster across floors, or single-floor passthrough ──
        if multi:
            x_pos, y_pos, x_sp, y_sp = self._merge_grids(floor_results)
        else:
            g = floor_results[0].grids
            x_sp = list(g.x_spacings_m)
            y_sp = list(g.y_spacings_m)

        # tbl_GridX (cols A-B)
        for r in range(3, 60):
            cells.pop((r, 1), None); cells.pop((r, 2), None)
        for i, sp in enumerate(x_sp):
            r = 3 + i
            cells[(r, 1)] = num_cell(1, r, i + 1)
            cells[(r, 2)] = num_cell(2, r, sp)

        # tbl_GridY (cols D-E)
        for r in range(3, 60):
            cells.pop((r, 4), None); cells.pop((r, 5), None)
        for i, sp in enumerate(y_sp):
            r = 3 + i
            cells[(r, 4)] = num_cell(4, r, i + 1)
            cells[(r, 5)] = num_cell(5, r, sp)

        # tbl_Stories (cols G-L)
        for r in range(3, 60):
            for c in range(7, 13):
                cells.pop((r, c), None)
        if self.floors:
            ss_s200  = ss.get_or_add("S200")
            ss_rigid = ss.get_or_add("Rigid")
            for i, floor in enumerate(self.floors):
                r = 3 + i
                name   = floor[0] if len(floor) > 0 else ("F" + str(i + 1))
                height = float(floor[1]) if len(floor) > 1 else 3.0
                cells[(r, 7)]  = num_cell(7,  r, i + 1)
                cells[(r, 8)]  = ss_cell(8,   r, ss.get_or_add(str(name)))
                cells[(r, 9)]  = num_cell(9,  r, height)
                cells[(r, 10)] = ss_cell(10,  r, ss_s200)
                cells[(r, 11)] = ss_cell(11,  r, ss_rigid)
                cells[(r, 12)] = num_cell(12, r, 1)
            n_stories = len(self.floors)
        else:
            n_stories = 31

        # H-6 (v3.0): key-iteration cleanup of dynamic table cells.
        keys_to_remove = [
            (r, c) for (r, c) in cells.keys()
            if r >= 1 and 14 <= c <= 52
        ]
        for k in keys_to_remove:
            del cells[k]

        # ── tbl_Beams (cols N..T) ──────────────────────────────
        # Per-floor write: each floor contributes its own beams.
        # Real beams (sec_id_override == "") go through the stub
        # generator to extend toward column centerlines. Dummy
        # line-load carriers (AEB-ST-W-D* layers, sec_id_override
        # like "D200") bypass stubs and write their explicit
        # section ID into the sec_id column.
        bc = self.BEAM_START_COL
        cells[(1, bc)] = ss_cell(bc, 1, ss.get_or_add("BEAMS"))
        for i, col_name in enumerate(self.BEAM_COLS):
            cells[(2, bc + i)] = ss_cell(bc + i, 2, ss.get_or_add(col_name))
        beam_row = 3
        beam_id  = 1
        total_stubs = 0
        total_dummies = 0
        for story_num in range(1, n_floors + 1):
            # Pick the parse_result for this story
            if multi:
                pr = floor_results[story_num - 1]
            else:
                pr = floor_results[0]

            # Split beams by override status — only real beams go
            # through the column-stub extension pass.
            real_beams  = [b for b in pr.beams if not getattr(b, "sec_id_override", "")]
            dummy_beams = [b for b in pr.beams if getattr(b, "sec_id_override", "")]

            extended, stubs = generate_column_stubs(real_beams, pr.columns)
            beams = list(extended)
            if stubs:
                beams = beams + stubs
                total_stubs += len(stubs)
            # Append dummies AS-IS (no extension, no stubs)
            beams = beams + dummy_beams
            total_dummies += len(dummy_beams)

            sid = story_num if use_story else 0
            for b in beams:
                sec_override = getattr(b, "sec_id_override", "")
                cells[(beam_row, bc)]     = num_cell(bc,   beam_row, beam_id)
                cells[(beam_row, bc + 1)] = num_cell(bc+1, beam_row, b.x1_m)
                cells[(beam_row, bc + 2)] = num_cell(bc+2, beam_row, b.y1_m)
                cells[(beam_row, bc + 3)] = num_cell(bc+3, beam_row, b.x2_m)
                cells[(beam_row, bc + 4)] = num_cell(bc+4, beam_row, b.y2_m)
                if sec_override:
                    cells[(beam_row, bc + 5)] = ss_cell(bc+5, beam_row,
                        ss.get_or_add(sec_override))
                # else: blank -> VBA falls back to FindSection("BEAM")
                cells[(beam_row, bc + 6)] = num_cell(bc+6, beam_row, sid)
                beam_row += 1
                beam_id  += 1
        n_beam_rows = max(beam_row - 3, 1)
        if total_stubs > 0:
            self.warnings.append(
                f"Column stubs: {total_stubs} stub beam(s) auto-generated "
                f"from wide-column centers to beam-face joints "
                f"(parent beams kept as drawn).")
        if total_dummies > 0:
            self.warnings.append(
                f"Dummy lines: {total_dummies} line-load carrier(s) "
                f"written from AEB-ST-W-D* layer(s) "
                f"(50x50mm beam-design sections).")

        # ── tbl_Slabs (cols U..Z) ──────────────────────────────
        sc = self.SLAB_START_COL
        cells[(1, sc)] = ss_cell(sc, 1, ss.get_or_add("SLABS"))
        for i, col_name in enumerate(self.SLAB_COLS):
            cells[(2, sc + i)] = ss_cell(sc + i, 2, ss.get_or_add(col_name))
        slab_row = 3
        slab_id  = 1

        def _clean_verts(raw):
            verts = list(raw)
            if len(verts) > 2 and verts[-1] == verts[0]:
                verts = verts[:-1]
            deduped = [verts[0]]
            for v in verts[1:]:
                if v != deduped[-1]:
                    deduped.append(v)
            if len(deduped) > 2 and deduped[-1] == deduped[0]:
                deduped = deduped[:-1]
            seen, seen_set = [], set()
            for v in deduped:
                if v not in seen_set:
                    seen.append(v)
                    seen_set.add(v)
            return seen

        for story_num in range(1, n_floors + 1):
            if multi:
                pr = floor_results[story_num - 1]
            else:
                pr = floor_results[0]
            slab_sid = story_num if use_story else 0
            for s in pr.slabs:
                verts = _clean_verts(s.vertices)
                for vi, (x, y) in enumerate(verts):
                    cells[(slab_row, sc)]     = num_cell(sc,   slab_row, slab_id)
                    cells[(slab_row, sc + 1)] = num_cell(sc+1, slab_row, 1 if s.is_opening else 0)
                    cells[(slab_row, sc + 2)] = num_cell(sc+2, slab_row, slab_sid)
                    cells[(slab_row, sc + 3)] = num_cell(sc+3, slab_row, vi)
                    cells[(slab_row, sc + 4)] = num_cell(sc+4, slab_row, x)
                    cells[(slab_row, sc + 5)] = num_cell(sc+5, slab_row, y)
                    slab_row += 1
                slab_id += 1

        # ── tbl_Columns (cols AB..AH, 7 cols incl rotation_deg) ──
        cc = self.COL_START_COL
        cells[(1, cc)] = ss_cell(cc, 1, ss.get_or_add("COLUMNS"))
        for i, col_name in enumerate(self.COL_COLS):
            cells[(2, cc + i)] = ss_cell(cc + i, 2, ss.get_or_add(col_name))

        if multi:
            floor_cols = [pr.columns for pr in floor_results]
            col_rows = self._dedup_columns(floor_cols, n_floors)
            n_unique_cols = len(col_rows)
            self.warnings.append(
                f"Multi-floor column dedup: {sum(len(c) for c in floor_cols)} "
                f"column entries collapsed to {n_unique_cols} continuous lines.")
            for i, row in enumerate(col_rows):
                r = 3 + i
                # v3.4: canonical sec_id always uses long-then-short ordering
                long_dim  = max(int(row['d1_mm']), int(row['d2_mm']))
                short_dim = min(int(row['d1_mm']), int(row['d2_mm']))
                sec_id = f"C{long_dim}x{short_dim}"
                cells[(r, cc)]     = num_cell(cc,   r, i + 1)
                cells[(r, cc + 1)] = num_cell(cc+1, r, row['cx_m'])
                cells[(r, cc + 2)] = num_cell(cc+2, r, row['cy_m'])
                cells[(r, cc + 3)] = ss_cell(cc+3,  r, ss.get_or_add(sec_id))
                cells[(r, cc + 4)] = num_cell(cc+4, r, row['rotation_deg'])
                cells[(r, cc + 5)] = num_cell(cc+5, r, row['story_start'])
                cells[(r, cc + 6)] = num_cell(cc+6, r, row['story_end'])
            n_cols_table = max(n_unique_cols, 1)
        else:
            cols_data = floor_results[0].columns
            for i, col in enumerate(cols_data):
                r = 3 + i
                long_dim  = max(int(col.d1_mm), int(col.d2_mm))
                short_dim = min(int(col.d1_mm), int(col.d2_mm))
                sec_id = f"C{long_dim}x{short_dim}"
                rot = getattr(col, "rotation_deg", 0.0) or 0.0
                cells[(r, cc)]     = num_cell(cc,   r, i + 1)
                cells[(r, cc + 1)] = num_cell(cc+1, r, col.cx_m)
                cells[(r, cc + 2)] = num_cell(cc+2, r, col.cy_m)
                cells[(r, cc + 3)] = ss_cell(cc+3,  r, ss.get_or_add(sec_id))
                cells[(r, cc + 4)] = num_cell(cc+4, r, round(rot, 2))
                ss_val = 1 if use_story else 0
                se_val = n_floors if use_story else 0
                cells[(r, cc + 5)] = num_cell(cc+5, r, ss_val)
                cells[(r, cc + 6)] = num_cell(cc+6, r, se_val)
            n_cols_table = max(len(cols_data), 1)

        # ── tbl_Walls (cols AJ..AQ, 8 cols, v3.4 endpoints+thickness) ──
        wc = self.WALL_START_COL
        cells[(1, wc)] = ss_cell(wc, 1, ss.get_or_add("WALLS"))
        for i, col_name in enumerate(self.WALL_COLS):
            cells[(2, wc + i)] = ss_cell(wc + i, 2, ss.get_or_add(col_name))
        wall_row = 3
        wall_id  = 1
        for story_num in range(1, n_floors + 1):
            if multi:
                pr = floor_results[story_num - 1]
            else:
                pr = floor_results[0]
            wsid = story_num if use_story else 0
            for wall in pr.walls:
                cells[(wall_row, wc)]     = num_cell(wc,   wall_row, wall_id)
                cells[(wall_row, wc + 1)] = num_cell(wc+1, wall_row, wall.x1_m)
                cells[(wall_row, wc + 2)] = num_cell(wc+2, wall_row, wall.y1_m)
                cells[(wall_row, wc + 3)] = num_cell(wc+3, wall_row, wall.x2_m)
                cells[(wall_row, wc + 4)] = num_cell(wc+4, wall_row, wall.y2_m)
                cells[(wall_row, wc + 5)] = num_cell(wc+5, wall_row, int(wall.thickness_mm))
                # sec_id at wc+6 left blank -> VBA fallback FindSection("WALL")
                cells[(wall_row, wc + 7)] = num_cell(wc+7, wall_row, wsid)
                wall_row += 1
                wall_id  += 1
        n_wall_rows = max(wall_row - 3, 1)

        # Rebuild sheet XML
        files["xl/worksheets/sheet3.xml"] = rebuild_sheet(cells, sheet_xml).encode("utf-8")

        # Update existing table refs
        nx      = len(x_sp)
        ny      = len(y_sp)
        n_verts = max(slab_row - 3, 1)

        files = self._update_table_ref(files, "tbl_GridX",
            "A2:B" + str(2 + max(nx, 1)))
        files = self._update_table_ref(files, "tbl_GridY",
            "D2:E" + str(2 + max(ny, 1)))
        files = self._update_table_ref(files, "tbl_Stories",
            "G2:L" + str(2 + n_stories))
        files = self._update_table_ref(files, "tbl_Beams",
            col_letter(bc) + "2:" + col_letter(bc + len(self.BEAM_COLS) - 1) + str(2 + n_beam_rows))
        files = self._update_table_ref(files, "tbl_Slabs",
            col_letter(sc) + "2:" + col_letter(sc + len(self.SLAB_COLS) - 1) + str(2 + n_verts))
        files = self._update_table_ref(files, "tbl_Columns",
            col_letter(cc) + "2:" + col_letter(cc + len(self.COL_COLS) - 1) + str(2 + n_cols_table))
        files = self._update_table_ref(files, "tbl_Walls",
            col_letter(wc) + "2:" + col_letter(wc + len(self.WALL_COLS) - 1) + str(2 + n_wall_rows))

        # v3.0: surgically rewrite tableColumns blocks for the four
        # dynamic tables so old templates accept the schema.
        files = self._set_table_columns(files, "tbl_Beams",   self.BEAM_COLS)
        files = self._set_table_columns(files, "tbl_Slabs",   self.SLAB_COLS)
        files = self._set_table_columns(files, "tbl_Columns", self.COL_COLS)
        files = self._set_table_columns(files, "tbl_Walls",   self.WALL_COLS)

        return files
    # ── Properties sheet update (tbl_Sections) ───────────────────
    def _update_sections(self, files, result, floor_results, ss):
        """
        Build tbl_Sections rows for:
          1. Unique column sections discovered in any floor's columns,
             named "C{d1}x{d2}" (e.g. C400x800).
          2. v3.3: dummy line-load carrier sections discovered in any
             floor's beams via sec_id_override (D100, D150, D200, ...).
             All dummies are 50x50mm, sec_type "Beam", same concrete
             grade as default. Only depths actually present in the
             project DXFs are emitted — no dead clutter.
        """
        sheet_xml = files["xl/worksheets/sheet4.xml"].decode("utf-8")
        cells = parse_cells(sheet_xml)

        seen_sizes = set()
        new_sections = []

        # 1. Column sections — scan all floors so floor-2 planted
        # columns with new dimensions are added too.
        # v3.4: canonical sec_id always (long, short) so rotated
        # 1100x300 and axis-aligned 1100x300 share one section.
        for pr in floor_results:
            for col in pr.columns:
                d1 = int(col.d1_mm); d2 = int(col.d2_mm)
                long_dim, short_dim = max(d1, d2), min(d1, d2)
                key = (long_dim, short_dim)
                if key in seen_sizes:
                    continue
                seen_sizes.add(key)
                sec_id   = f"C{long_dim}x{short_dim}"
                sec_name = f"Column {long_dim}x{short_dim}"
                new_sections.append((sec_id, sec_name, "Column", long_dim, short_dim))

        # 2. Dummy line-load carrier sections (D-prefix)
        seen_dummies = set()
        for pr in floor_results:
            for b in pr.beams:
                ov = getattr(b, "sec_id_override", "")
                if not ov or ov in seen_dummies:
                    continue
                seen_dummies.add(ov)
                # 50x50mm, Beam-design, default concrete
                new_sections.append(
                    (ov, f"Dummy line {ov}", "Beam", 50, 50))

        # 3. v3.5 (R2-5): wall sections by per-wall thickness.
        # Each unique thickness_mm seen across all floors gets a row
        # named "W{thickness}" (e.g. W300, W400). Closes the "all
        # walls plant at default 250mm" defect from v3.4 and earlier.
        seen_walls = set()
        for pr in floor_results:
            for w in pr.walls:
                t = int(round(getattr(w, "thickness_mm", 0) or 0))
                if t <= 0 or t in seen_walls:
                    continue
                seen_walls.add(t)
                sec_id   = f"W{t}"
                sec_name = f"Wall {t} mm"
                # dim2_mm is unused for wall sections (SetWall takes only thickness)
                new_sections.append((sec_id, sec_name, "Wall", t, 0))

        # Read existing section rows (rows 9-13, cols A-F)
        existing_secids = set()
        for r in range(9, 20):
            cell = cells.get((r, 1))
            if cell:
                v = re.search(r'<v>(\d+)</v>', cell)
                if v:
                    try:
                        existing_secids.add(str(v.group(1)))
                    except Exception:
                        pass

        # M-5: derive last data row from tbl_Sections ref (not by cell scanning)
        last_sec_row = 13
        try:
            tbl = files.get("xl/tables/table10.xml", b"").decode("utf-8")
            ref_m = re.search(r'\bref="[A-Z]+\d+:[A-Z]+(\d+)"', tbl)
            if ref_m:
                last_sec_row = int(ref_m.group(1))
        except Exception:
            pass

        added = 0
        for sec_id, sec_name, sec_type, d1, d2 in new_sections:
            existing_names = {v for k, v in ss._index.items()
                              if v is not None}
            if sec_id in ss._index and ss._index[sec_id] in [
                    int(re.search(r'<v>(\d+)', cells.get((r, 1), '<v>-1')).group(1))
                    for r in range(9, last_sec_row + 1)
                    if cells.get((r, 1))]:
                continue  # Already in table

            r = last_sec_row + 1 + added
            cells[(r, 1)] = ss_cell(1, r, ss.get_or_add(sec_id))
            cells[(r, 2)] = ss_cell(2, r, ss.get_or_add(sec_name))
            cells[(r, 3)] = ss_cell(3, r, ss.get_or_add(sec_type))
            cells[(r, 4)] = ss_cell(4, r, ss.get_or_add(self.DEFAULT_CONCRETE_GRADE))
            cells[(r, 5)] = num_cell(5, r, d1)
            cells[(r, 6)] = num_cell(6, r, d2)
            added += 1

        if added > 0:
            new_last = last_sec_row + added
            files = self._update_table_ref(files, "tbl_Sections",
                                           f"A8:F{new_last}")

        files["xl/worksheets/sheet4.xml"] = rebuild_sheet(
            cells, sheet_xml).encode("utf-8")
        return files

    # ── Model Setup update (core indices) ────────────────────────
    def _update_project_settings(self, files, result):
        sheet_xml = files["xl/worksheets/sheet2.xml"].decode("utf-8")
        cells = parse_cells(sheet_xml)

        grids = result.grids
        xi1, xi2, yi1, yi2 = core_indices_from_walls(
            result.walls,
            grids.x_positions_m,
            grids.y_positions_m,
        )

        if xi1 is not None:
            # core_xi1=G3, core_xi2=H3, core_yi1=I3, core_yi2=J3
            cells[(3, 7)]  = num_cell(7,  3, xi1)
            cells[(3, 8)]  = num_cell(8,  3, xi2)
            cells[(3, 9)]  = num_cell(9,  3, yi1)
            cells[(3, 10)] = num_cell(10, 3, yi2)
        else:
            self.warnings.append(
                "No walls found in DXF — core indices not updated")

        files["xl/worksheets/sheet2.xml"] = rebuild_sheet(
            cells, sheet_xml).encode("utf-8")
        return files

    # ── Table helpers ────────────────────────────────────────────
    def _update_table_ref(self, files, table_name, new_ref):
        for key in files:
            if key.startswith("xl/tables/table"):
                content = files[key].decode("utf-8")
                if f'displayName="{table_name}"' in content:
                    content = re.sub(
                        r'\bref="[A-Z]+\d+:[A-Z]+\d+"',
                        f'ref="{new_ref}"', content)
                    files[key] = content.encode("utf-8")
                    return files
        self.warnings.append(f"Table {table_name} not found for ref update")
        return files

    def _set_table_columns(self, files, table_name, col_names):
        """
        v3.0+: surgically rewrite the <tableColumns> block of an
        existing table so it matches the writer's authoritative
        col_names list. Touches only the tableColumns block; the
        table's id, name, displayName, ref, autoFilter ref, and
        tableStyleInfo are preserved.

        v3.1: ALSO force the autoFilter ref to match the table ref
        (Excel auto-repairs and truncates tables when these diverge,
        which is why widened tables silently lost their new columns
        in some templates).

        This lets us add new columns (story_id, story_start,
        story_end) to existing v2.0 templates without forcing the
        engineer to edit the workbook manually.
        """
        for key in list(files.keys()):
            if not key.startswith("xl/tables/table"):
                continue
            content = files[key].decode("utf-8")
            if f'displayName="{table_name}"' not in content:
                continue

            # 1. Replace tableColumns block with our authoritative list
            cols_xml = "".join(
                f'<tableColumn id="{i+1}" name="{_xml_escape(c)}"/>'
                for i, c in enumerate(col_names)
            )
            new_block = (f'<tableColumns count="{len(col_names)}">'
                         f'{cols_xml}</tableColumns>')
            new_content, n_subs = re.subn(
                r'<tableColumns[^>]*>.*?</tableColumns>',
                new_block, content, count=1, flags=re.DOTALL
            )
            if n_subs == 0:
                self.warnings.append(
                    f"Table {table_name} has no <tableColumns> block")
                return files

            # 2. Force autoFilter ref to match the table's main ref.
            #    If the autoFilter ref is narrower than the table ref
            #    (e.g. autoFilter="N2:S" but ref="N2:T"), Excel
            #    silently truncates the table back to the autoFilter
            #    width on next save, dropping our new columns.
            m_ref = re.search(r'\bref="([A-Z]+\d+:[A-Z]+\d+)"', new_content)
            if m_ref:
                table_ref = m_ref.group(1)
                # Replace any subsequent autoFilter ref attribute
                new_content = re.sub(
                    r'(<autoFilter[^>]*\bref=")[^"]+(")',
                    r'\1' + table_ref + r'\2',
                    new_content, count=1
                )

            files[key] = new_content.encode("utf-8")
            return files
        self.warnings.append(
            f"Table {table_name} not found for schema update")
        return files

    def _add_table(self, files, rels_key, table_id, name, ref, col_names):
        """Add a new table XML and register it in the sheet rels."""
        tbl_key = f"xl/tables/table{table_id}.xml"
        files[tbl_key] = make_table_xml(
            table_id, name, ref, col_names).encode("utf-8")

        # Add to Content_Types
        ct = files["[Content_Types].xml"].decode("utf-8")
        ct_entry = (f'<Override PartName="/xl/tables/table{table_id}.xml"'
                    f' ContentType="application/vnd.openxmlformats-officedocument'
                    f'.spreadsheetml.table+xml"/>')
        if f"table{table_id}.xml" not in ct:
            ct = ct.replace("</Types>", ct_entry + "</Types>")
            files["[Content_Types].xml"] = ct.encode("utf-8")

        # Add to sheet rels
        rels = files[rels_key].decode("utf-8")
        rel_entry = (f'<Relationship Id="rId{table_id}"'
                     f' Type="http://schemas.openxmlformats.org/officeDocument'
                     f'/2006/relationships/table"'
                     f' Target="../tables/table{table_id}.xml"/>')
        if f"table{table_id}.xml" not in rels:
            rels = rels.replace("</Relationships>", rel_entry + "</Relationships>")
            files[rels_key] = rels.encode("utf-8")

        # Add <tablePart> reference to the worksheet XML
        ws_key = rels_key.replace("worksheets/_rels/", "worksheets/").replace(".rels", "")
        ws_xml = files[ws_key].decode("utf-8")
        new_part = f'<tablePart r:id="rId{table_id}"/>'
        if f'rId{table_id}' not in ws_xml:
            if '<tableParts' in ws_xml:
                ws_xml = re.sub(
                    r'<tableParts count="(\d+)"',
                    lambda m: f'<tableParts count="{int(m.group(1)) + 1}"',
                    ws_xml)
                ws_xml = ws_xml.replace('</tableParts>', new_part + '</tableParts>')
            else:
                ws_xml = ws_xml.replace('</worksheet>',
                    f'<tableParts count="1">{new_part}</tableParts></worksheet>')
            files[ws_key] = ws_xml.encode("utf-8")

        return files


# ── CLI entry point ──────────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("Usage: python aeb_excel_writer.py <dxf> <template.xlsm> <output.xlsm>")
        sys.exit(1)

    dxf_path, template, output = sys.argv[1], sys.argv[2], sys.argv[3]
    writer = AEBExcelWriter(template, dxf_path, output)
    warnings = writer.write()
    sys.exit(0 if not warnings else 1)
