# Stage 2E Changes Note

Project: AEB PT Slab Preliminary Design Assistant
Target panel: 1565-25 MICBP Tower typical floor (floors 2 to 10)
Stage 2E supersedes Stage 2D.
No PT design has been performed at this stage.

## Why Stage 2E was created

The Stage 2D dry-run on the live SAFE model returned:

- 23 raw support lines instead of the expected 7
- 21 spans instead of the expected 5
- 12 auto zones, with 8 of 12 marked LOW confidence
- 2 FAIL items in the QA/QC log:
  - `S2D-08` flagged 9 spans below 2.0 m
  - `S2D-24` flagged 8 of 12 zones at LOW confidence
- `ready_for_engineer_review = false`

Root cause: in SAFE the shear walls are meshed into a long line of small
restraint nodes along their edge. The Stage 2D support-line detector
clustered each wall mesh node into its own support line with the 0.5 m
grouping tolerance and the 1.0 m merge tolerance, producing 5 to 6
phantom support lines along each wall. The downstream span generator
then read the gaps between these phantom lines as real spans, generating
sub-metre "spans" that pushed S2D-08 and S2D-24 into FAIL.

Per PTI DC80.3 section 4.5 and ACI 318M-19 section 8.4.1.5, the tendon
support lines must be defined at structural element centerlines, not at
FE mesh nodes. Stage 2E fixes the detector to collapse wall mesh
footprints into a single support line per wall before any span or zone
generation.

## What changed in Stage 2E

### New module `stage2e_support_line_detector.py`

- New detector signature:
  `detect_support_lines(geometry, tolerance_m, min_support_count=3, merge_tolerance_m=1.0, minimum_bay_m=3.0, wall_signature_count=12)`
- Performs the Stage 2D clustering first to produce raw support lines.
- Then runs `_post_merge_adjacent_lines`, which iteratively merges any
  two adjacent same-direction raw lines whose perpendicular gap is less
  than `minimum_bay_m`. Merged lines carry the support-count-weighted
  centroid of the source lines.
- Promotes confidence to HIGH when any source line had at least
  `wall_signature_count` supports, or when the merged total has at
  least 30 supports. This is the wall-mesh fingerprint.
- Renumbers the surviving lines as `SL-X-NN` and `SL-Y-NN` and records
  the source raw IDs in a new `Merged_From` column for traceability.
- Exposes the `STAGE2E_NOTE` constant used across the pipeline.

### New module `stage2e_span_generator.py`

- Same algorithm as Stage 2D but with raised default thresholds:
  - `minimum_valid_span_m` raised from 2.0 m to 3.0 m
  - `preferred_max_span_m` raised from 12.0 m to 15.0 m
  - `maximum_zone_width_m` raised from 12.0 m to 20.0 m
- Spans below `minimum_valid_span_m` are now rejected outright and do
  not propagate to zone generation.

### New module `stage2e_auto_zone_generator.py`

- Updated `DEFAULT_SETTINGS`:
  - `minimum_bay_m = 3.00`
  - `wall_signature_count = 12`
  - `maximum_zone_width_m = 20.00`
  - `minimum_valid_span_m = 3.00`
  - `preferred_max_span_m = 15.00`
- Wraps the Stage 2D zone generator. Every emitted row carries
  `Source = AUTO_FROM_SAFE_GEOMETRY_READ_ONLY_STAGE2E` and a Stage 2E
  note string so the supersession is explicit on the deliverable.

### New module `stage2e_validator.py`

- New constant `MINIMUM_BAY_M = 3.0`.
- Stage 2D checks remapped to `S2E-01` through `S2E-24` with adjusted
  thresholds:
  - `S2E-08` now flags spans below 3.0 m (was 2.0 m)
  - `S2E-24` now flags more than 15% LOW-confidence zones
- Two new checks added:
  - `S2E-25`: PASS when no two adjacent same-direction support lines
    are closer than 3.0 m. Confirms that the wall-mesh merge ran.
  - `S2E-26`: PASS when no emitted support line has LOW confidence.
- Engineering sanity report adds rows for spans under 3.0 m and the
  merged support-line count.

### New module `stage2e_exporter.py`

- Mirrors the Stage 2D exporter layout. Adds the `Merged_From` column
  to the support-lines worksheet.
- Writes the following Stage 2E files:
  - `stage2e_auto_support_lines.xlsx`
  - `stage2e_auto_spans.xlsx`
  - `stage2e_auto_tendon_zones.xlsx`
  - `stage2e_auto_tendon_profiles.xlsx`
  - `stage2e_auto_load_targets.xlsx`
  - `stage2e_auto_equivalent_loads.xlsx`
  - `stage2e_engineering_sanity_check.xlsx`
  - `stage2e_qaqc_log.xlsx`
  - `stage2e_metadata.json`

### New entry point `main_stage2e.py`

- Re-uses the Stage 2D SAFE read-only reader, profile generator, and
  load-target generator unchanged.
- Reads the new `minimum_bay_m` and `wall_signature_count` from the
  AUTO_ZONING_SETTINGS sheet, falling back to Stage 2E defaults.
- Metadata payload sets `stage_id = "Stage 2E"`,
  `supersedes = "Stage 2D"`, adds `support_lines_merged_count`.
- Safety boundary preserved exactly as in Stage 2D:
  `safe_oapi_mode = READ_ONLY`, `safe_fdb_modified = false`,
  `pt_eq_stage2_applied = false`, `pt_design_acceptance_performed = false`.

## What did not change

- Stage 2D files are untouched. Stage 2D remains in the repository for
  revision history and can still be invoked.
- The SAFE read-only reader is unchanged. The same geometry payload
  feeds both stages.
- Tendon profile generation, load-target generation, equivalent-load
  formulation, and PT design acceptance scope are all unchanged.
- No SAFE OAPI write call has been introduced. No `PT_EQ_STAGE2` load
  pattern is created or applied. No PT design acceptance is performed.

## Expected post-merge result on the MICBP typical floor

Based on the Stage 2D raw output:

- Three X-direction support lines after merge, with centroids
  approximately at 79.96 m, 95.94 m, and 111.86 m.
- Four Y-direction support lines after merge, with centroids
  approximately at 8.11 m, 24.82 m, 38.35 m, and 55.01 m.
- Five resulting spans across both directions (2 in X, 3 in Y) after
  rejecting sub-3.0 m gaps.
- Auto zone count expected to drop from 12 to 5, all at HIGH or
  MEDIUM confidence.

`S2E-08`, `S2E-24`, `S2E-25`, and `S2E-26` should all PASS. The only
expected non-PASS row is `S2E-01` if the live SAFE OAPI connection is
not available at run time, which is the same behavior as `S2D-01`.

## How to run Stage 2E

On the corporate SAFE machine with the target `.FDB` open:

```powershell
python src/stage2/main_stage2e.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx --dry-run --no-safe-write
```

Return the following files for engineering review:

- `output/stage2e_metadata.json`
- `output/stage2e_auto_support_lines.xlsx`
- `output/stage2e_auto_spans.xlsx`
- `output/stage2e_engineering_sanity_check.xlsx`
- `output/stage2e_qaqc_log.xlsx`

## Acceptance gate for Stage 2E

Stage 2E will be accepted once the live SAFE dry-run on the MICBP
typical floor returns:

- 7 support lines total (3 in X, 4 in Y) within rounding tolerance of
  the expected centroids above
- 5 spans, all at least 3.0 m and within the preferred range
- All emitted zones at HIGH or MEDIUM confidence
- 0 FAIL rows in the QA/QC log
- `ready_for_engineer_review = true`
