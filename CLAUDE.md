# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repository is

`GitLocal` is the working monorepo for **AEB Engineering (Doha, Qatar)** structural-design
tooling. It is not a single application — it holds two independent engineering tools plus
working snapshots of in-progress work. Most non-`.py` files (`.xlsx`, `.xlsm`, `.FDB`,
`.pdf`, `.zip`, `.dll`, `.pdb`) are engineering inputs, model files, deploy bundles, and
generated review outputs, not source.

### Top-level layout reflects workflow status, not modules

- `00 In Progress/` — an **older snapshot** of the PT Slab Assistant (Stage 1 through Stage 2D only). Treat as historical/WIP; do not develop new work here.
- `01 ETABS PLUGIN/` — the CAD-to-ETABS plugin (see below).
- `02 PT PROJECT/` — the **current, authoritative** copy of the PT Slab Assistant (Stage 1 through Stage 2G). New PT-assistant work goes here.

When asked to change the PT assistant, work in `02 PT PROJECT/...` unless the user explicitly
means the `00 In Progress` snapshot. The two trees share most filenames; confirm which one
you are editing.

> The runtime targets are Windows-only (CSI SAFE/ETABS, PowerShell, `.bat` launchers). Commands below are written for PowerShell as used on the engineering machines.

---

## Tool 1 — AEB CAD-to-ETABS Plugin (`01 ETABS PLUGIN/`)

A C# .NET 8 Windows Forms plugin wrapper (`AEB_CAD_TO_ETABS_PLUGIN`, implements
`CSiAPIv1.cPluginContract` with the ETABS-required class name `cPlugin`) that launches a
**Python web app**. The Python app is the part that lives in this repo as editable source.

- `AEB_PLUGIN_DEV/` — development source: `app.py`, `aeb_dxf_parser.py`, `aeb_excel_writer.py`, the `AEB_ETABS_Master_Builder_v2_6.xlsm` template, and `START_APP.bat`.
- `AEB_CAD_TO_ETABS_PLUGIN_DEPLOY/` — published plugin bundle (compiled `.dll`/`.pdb`, runtime config, copied Python files). This is build output; the C# source is **not** checked into this repo.

The web app is intentionally **Python standard library only** — no `pip install`. It parses
uploaded DXF floor plans into grids/columns/walls/slabs, renders an SVG preview, and writes
the ETABS master-builder Excel workbook.

Run the web app:

```powershell
python "01 ETABS PLUGIN/AEB_PLUGIN_DEV/app.py"
# then open http://localhost:8000
```

Or via the launchers: `START_APP.bat` (dev) / `run_aeb_cad_to_etabs.bat` (deploy). Per the
deploy README, the C# build (`.\build_deploy.ps1`) references `CSiAPIv1.dll` for compilation
only and **excludes it from the deployment folder**.

---

## Tool 2 — PT Slab Preliminary Design Assistant (`02 PT PROJECT/.../AEB_PT_SLAB_PRELIMINARY_DESIGN_ASSISTANT/`)

A Python 3.12 pipeline that connects to a running **CSI SAFE** model via the SAFE OAPI,
reads a PT input workbook, and produces Excel + JSON review tables for a post-tensioned slab.

### The hard safety boundary (read before changing anything here)

This tool is **preparation/review only — it does not perform PT design**. The constraints in
`src/stage2_architecture.md` and the README are project rules, not suggestions:

- **Never** use SAFE tendon objects or depend on the SAFE PT design module. Equivalent prestress is modeled as uniform upward area load `wp = 8·P·a/L²` plus anchor joint forces `P` and moments `P·e`.
- **Never** overwrite the Stage 1 test load pattern `PT_EQ_STAGE1_TEST`; Stage 2 uses `PT_EQ_STAGE2`.
- **Never** modify real project load patterns, combinations, materials, geometry, or supports.
- The live Stage 1 script refuses to modify the model without `--confirm-saved-copy`. SAFE-reading Stage 2 stages run read-only with `--dry-run --no-safe-write`.
- Governing code is **ACI 318M-19**; every code citation must name its edition explicitly. Reinforcement `Fy = 500 MPa` governs (RAM Concept 420 MPa is non-governing reference only).

Fixed tendon-system constants (CCL bonded 12.7 mm strand: XF10 = 3 strands/duct, XF20 = 5
strands/duct, `fpu = 1860 MPa`, `Aps = 98.7 mm²`, `fse = 1100 MPa`, etc.) are documented in
`src/stage2_architecture.md`. Treat that file as the spec lock.

### Staged pipeline architecture

The work is split into sequential stages, each a `main_stageNX.py` entry point under `src/`
(`main_stage1.py`) or `src/stage2/` (`main_stage2a.py` … `main_stage2g.py`). Each stage:

1. reads the PT input workbook (`input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx`),
2. runs its calculation/validation,
3. writes a set of `output/stageNX_*.xlsx` tables, a `output/stageNX_qaqc_log.xlsx`, and `output/stageNX_metadata.json`.

Later stages can **supersede** earlier ones rather than just extend them — e.g. Stage 2E
supersedes Stage 2D (it collapses wall-mesh phantom support lines), and Stage 2F/2G build on
2E's accepted output. When changing behavior, check whether a downstream stage consumes the
prior stage's metadata (e.g. Stage 2G requires live read-only Stage 2F metadata and FAILs
check `S2G-26` unless run with `--allow-mock-source`). Per-stage change notes live in
`STAGE2E_CHANGES.md`, `STAGE2F_CHANGES.md`, etc.

Within `src/` the layering is: `input_reader/` (workbook readers) → `stage2/` (zone builders,
span/support-line detectors, profile & equivalent-load generators, validators) → `exporters/`
(`excel_exporter.py`, `json_exporter.py`) and `safe_oapi/` (SAFE connection, model reader,
load writer, analysis runner, result extractor). `validation/stage2_qaqc_catalog.py` is the
canonical list of acceptance checks (`S2-01`, `S2-02`, …) — catalog only, no design logic.

### QA/QC conventions

- Checks have IDs (`S1-*`, `S2-*`, `S2E-*`, `S2G-*`) and statuses **PASS / WARN / FAIL / Pending**. WARN does not block; FAIL does.
- Generated proposal rows default to `Engineer_Confirmed = NO` and stay WARN until an engineer confirms them. Do not auto-flip these to confirmed.
- Stages add new check IDs as they evolve (e.g. `S2E-25`, `S2E-26`); keep IDs unique and traceable.

### Running the PT assistant

From the project folder (`02 PT PROJECT/AEB_PT_SLAB_PRELIMINARY_DESIGN_ASSISTANT/`):

```powershell
# Stage 1 — live against an open SAFE model (mutates test load only)
python src/main_stage1.py --confirm-saved-copy
python src/main_stage1.py --dry-run            # read-only, no test load / no analysis

# Stage 2A–2C, 2G — workbook-only, no SAFE connection
python src/stage2/main_stage2a.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx
python src/stage2/main_stage2g.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx

# Stage 2D–2F — read the open SAFE model, read-only
python src/stage2/main_stage2e.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx --dry-run --no-safe-write
```

### Tests

Mock tests run **without SAFE installed** (they stub the SAP model) and are plain
`unittest` modules under `tests/`:

```powershell
python tests/test_stage1_mock.py
python tests/test_stage1_mock.py --write-project-output   # also writes mock output/ files
python tests/test_stage2d_mock.py
python tests/test_stage2f_mock.py
```

Mock outputs are clearly marked as mock data and are overwritten by a real SAFE run. There is
no test runner config or single aggregating command — run the relevant `test_*_mock.py`
directly.

### Python stack

Python 3.12 with `comtypes` (SAFE OAPI / COM), `pandas`, `openpyxl`, `numpy`. There is no
`requirements.txt` or packaging file; dependencies are documented in the project README.

---

## Conventions that apply across both tools

- Stage/version history is tracked **in the README and in dated `*_CHANGES.md` / `TEST_LOG.md` files**, and via version banners in module docstrings (e.g. `app.py` carries a `v2.2` changelog header). Keep these updated when you change behavior rather than relying on git history alone.
- Entry-point scripts add their own `src/` (or project) root to `sys.path` before importing siblings — preserve this pattern when adding new `main_*` scripts so they remain runnable directly.
- Filenames encode stage and artifact role (`stage2f_filtered_spans.xlsx`, `stage2g_metadata.json`); follow the `stageNX_<role>` convention for new outputs.
- Many directories are deploy bundles or extracted `SAFE_TEST_PACKAGE_*` snapshots containing duplicated source. Edit the canonical source under `02 PT PROJECT/.../src` or `01 ETABS PLUGIN/AEB_PLUGIN_DEV`, not the copies inside zips/test packages.
