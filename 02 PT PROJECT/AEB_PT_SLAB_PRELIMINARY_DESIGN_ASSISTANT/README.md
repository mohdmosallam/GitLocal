# AEB PT Slab Preliminary Design Assistant

Stage 1 proof-of-concept only. No PT design has been performed.

## What Stage 1 Does

This stage proves the SAFE OAPI live workflow end to end:

- attaches to the currently running SAFE model using `CSI.SAFE.API.ETABSObject`
- uses the unified helper `CSiAPIv1.Helper`
- reads basic SAFE model data
- reads `input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx`
- validates the key CCL bonded 12.7 mm PT reference values
- creates or reuses only `PT_EQ_STAGE1_TEST`
- applies a very small dummy upward area load for testing only
- runs SAFE analysis
- extracts basic displacements, reactions, and slab/area forces where available
- exports Excel and JSON QA/QC files

It does not perform PT design, tendon quantity calculation, tendon layout, tendon profiles, stress checks, deflection checks, punching checks, or flexural checks.

## Safety Rules

Before running the live script, save a copy of the SAFE model. The live command requires `--confirm-saved-copy` before it will modify the model.

Only Stage 1 test data named `PT_EQ_STAGE1_TEST` is created, cleared, deleted, or replaced. Existing project loads, combinations, materials, slab geometry, supports, slab properties, and model objects are not intentionally edited.

## Required Python Stack

- Python 3.12
- `comtypes`
- `pandas`
- `openpyxl`
- `numpy`

No new packages are required for Stage 1.

## How To Run Live Against SAFE

1. Open the target `.FDB` model in SAFE.
2. Save a copy of the SAFE model.
3. From this folder, run:

```powershell
python src/main_stage1.py --confirm-saved-copy
```

For a read-only check that does not create the test load or run analysis:

```powershell
python src/main_stage1.py --dry-run
```

## Output Files

The script writes these files under `output/`:

- `safe_model_summary.xlsx`
- `safe_model_summary.json`
- `stage1_qaqc_log.xlsx`
- `stage1_test_results.xlsx`

## Mock Test

The mock test runs without SAFE installed:

```powershell
python tests/test_stage1_mock.py
```

To generate mock verification outputs in `output/`:

```powershell
python tests/test_stage1_mock.py --write-project-output
```

Mock outputs are clearly marked as mock verification data. A live SAFE run overwrites them with real model data.

## Stage 1 Closure

Stage 1 SAFE OAPI live route is accepted for the 1565-25 MICBP Tower typical floors 2 to 10 reference panel.

Critical PASS items achieved:

- SAFE connection through OAPI
- SAFE RC model reading
- PT input workbook reading
- `PT_EQ_STAGE1_TEST` creation/reuse
- dummy Stage 1 test load application
- SAFE analysis run
- basic result extraction
- Excel, JSON, and QA/QC exports

Non-blocking WARN items addressed in this close-out revision:

- `S1-COMPAT` reference model name added to `SAFE_MODEL_FILES`
- RAM Concept 420 MPa rebar reference clarified against governing project Fy = 500 MPa
- balanced-load target set to a provisional 70%-90% range because no explicit CCL percentage was found in the PDF

No PT design has been performed.

## Recommended Stage 2 Scope

Stage 2 should remain independent of SAFE PT design and tendon objects. Recommended next scope:

- map SAFE slab areas into preliminary PT design zones
- convert user-defined PT zones into equivalent load regions
- establish sign convention verification for upward equivalent PT load
- build load-case/combo mapping rules
- add preliminary equivalent PT load generation only
- add checks for missing openings, columns, transfer beams, and support metadata
- expand QA/QC reporting before any real PT design checks are introduced

## Stage 2A Preparation

Stage 2A builds equivalent PT load preparation tables only. It does not connect to SAFE, does not create `PT_EQ_STAGE2`, and does not modify any `.FDB` model.

Run:

```powershell
python src/stage2/main_stage2a.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx
```

Stage 2A outputs:

- `output/stage2a_zone_summary.xlsx`
- `output/stage2a_equivalent_loads.xlsx`
- `output/stage2a_qaqc_log.xlsx`
- `output/stage2a_metadata.json`

Stage 2A calculations are preparation values only:

- preliminary span length and drape geometry
- preliminary equivalent uplift `wp`
- anchor force `P`
- anchor moment `P·e`

Stage 2A does not perform service stress, transfer stress, punching shear, flexural design, final tendon quantity, final tendon layout, or final tendon profile acceptance.

## Stage 2B Zoning Preparation

Stage 2B builds the real tendon zoning input system and equivalent PT load preparation tables for engineer review. It does not connect to SAFE, does not create or apply `PT_EQ_STAGE2`, and does not modify any `.FDB` model.

Run:

```powershell
python src/stage2/main_stage2b.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx
```

Stage 2B outputs:

- `output/stage2b_zone_summary.xlsx`
- `output/stage2b_equivalent_loads.xlsx`
- `output/stage2b_balance_targets.xlsx`
- `output/stage2b_qaqc_log.xlsx`
- `output/stage2b_metadata.json`

Stage 2B calculations are review-table values only:

- total strand count from zone band inputs
- preliminary `Pe`
- preliminary equivalent uplift `wp`
- anchor force `P`
- anchor moment `P·e`
- provisional balance-target table where sustained-load inputs are available

Stage 2B does not perform service stress, transfer stress, punching shear, flexural strength, deflection, or final PT design acceptance checks.

## Stage 2C Real Zoning Preparation

Stage 2C creates real tendon zoning input sheets and real equivalent PT load review tables for the MICBP typical floor. It does not connect to SAFE, does not create or apply `PT_EQ_STAGE2`, and does not modify any `.FDB` model.

Run:

```powershell
python src/stage2/main_stage2c.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx
```

Stage 2C outputs:

- `output/stage2c_real_zone_summary.xlsx`
- `output/stage2c_real_equivalent_loads.xlsx`
- `output/stage2c_real_balance_targets.xlsx`
- `output/stage2c_qaqc_log.xlsx`
- `output/stage2c_metadata.json`

Stage 2C calculations are review-table values only:

- real-zone total strand count from band and duct inputs
- preliminary `Pe`
- preliminary equivalent uplift `wp`
- anchor force `P`
- anchor moment `P.e`
- provisional balance-target values where sustained-load inputs are available

Stage 2C does not perform service stress, transfer stress, punching shear, flexural strength, deflection, or final PT design acceptance checks. Rows without engineer confirmation or sustained loads remain WARN until the engineer confirms them.

## Stage 2D Automatic Zoning Proposal

Stage 2D reads the currently open SAFE model in read-only mode and proposes automatic tendon zoning for engineer review. It does not create `PT_EQ_STAGE2`, does not apply loads, does not save the SAFE model, and does not run PT design acceptance checks.

Run on the corporate SAFE machine with the target model open:

```powershell
python src/stage2/main_stage2d.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx --dry-run --no-safe-write
```

Stage 2D outputs:

- `output/stage2d_auto_support_lines.xlsx`
- `output/stage2d_auto_spans.xlsx`
- `output/stage2d_auto_tendon_zones.xlsx`
- `output/stage2d_auto_tendon_profiles.xlsx`
- `output/stage2d_auto_load_targets.xlsx`
- `output/stage2d_auto_equivalent_loads.xlsx`
- `output/stage2d_engineering_sanity_check.xlsx`
- `output/stage2d_qaqc_log.xlsx`
- `output/stage2d_metadata.json`

Stage 2D automation includes support-line grouping, span generation, automatic zone/profile proposal, self-weight and SDL-based sustained load targeting where readable, equivalent load review values, confidence flags, and engineer-review status. All generated rows keep `Engineer_Confirmed = NO`.

Stage 2D rejects or flags physically unreasonable inputs before they can drive equivalent loads: slab thickness must be 100-1000 mm, self-weight must be 2-30 kPa, profile drape must fit within slab cover and duct limits, and spans below 2.0 m are not used for zone generation.

## Stage 2E Automatic Zoning Proposal (Supersedes Stage 2D)

Stage 2E replaces Stage 2D for the MICBP typical floor because the Stage 2D dry-run produced phantom support lines along the shear walls. Each wall is meshed in SAFE into a long line of restraint nodes, and Stage 2D clustered each node as its own support line. Stage 2E adds a post-merge step that collapses these wall-mesh footprints into a single structural support line per wall, per PTI DC80.3 section 4.5 and ACI 318M-19 section 8.4.1.5.

Run on the corporate SAFE machine with the target model open:

```powershell
python src/stage2/main_stage2e.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx --dry-run --no-safe-write
```

Stage 2E outputs:

- `output/stage2e_auto_support_lines.xlsx`
- `output/stage2e_auto_spans.xlsx`
- `output/stage2e_auto_tendon_zones.xlsx`
- `output/stage2e_auto_tendon_profiles.xlsx`
- `output/stage2e_auto_load_targets.xlsx`
- `output/stage2e_auto_equivalent_loads.xlsx`
- `output/stage2e_engineering_sanity_check.xlsx`
- `output/stage2e_qaqc_log.xlsx`
- `output/stage2e_metadata.json`

Key Stage 2E changes vs Stage 2D:

- New support-line post-merge collapses adjacent same-direction raw lines whose gap is below `minimum_bay_m` (default 3.0 m), with a wall-signature threshold (default 12 supports) that promotes the merged line to HIGH confidence.
- `Merged_From` column added to the support-lines worksheet for full traceability.
- `minimum_valid_span_m` raised from 2.0 m to 3.0 m. Sub-3.0 m gaps are rejected before zone generation.
- `preferred_max_span_m` raised from 12.0 m to 15.0 m. `maximum_zone_width_m` raised from 12.0 m to 20.0 m. This reflects typical tower bays where wall-to-wall centerline span exceeds 12 m.
- New QA/QC check `S2E-25` confirms no two adjacent same-direction support lines remain within 3.0 m of each other after merge.
- New QA/QC check `S2E-26` confirms no emitted support line has LOW confidence.

Stage 2E safety boundary is identical to Stage 2D. The SAFE OAPI is used in read-only mode. No `.FDB` model is modified, no `PT_EQ_STAGE2` load pattern is created or applied, and no PT design acceptance is performed. See `STAGE2E_CHANGES.md` for the full change note.

## Stage 2F Slab-Area Midpoint Filter

Stage 2F reads SAFE slab-area polygons in read-only mode and filters the Stage 2E candidate spans by midpoint location. Candidate spans are classified as `INSIDE_SLAB`, `INSIDE_OPENING`, `OUTSIDE_SLAB`, or `UNKNOWN`. Only `INSIDE_SLAB` spans are retained as final tendon-zone candidates for engineer review.

Run on the corporate SAFE machine with the target model open:

```powershell
python src/stage2/main_stage2f.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx --dry-run --no-safe-write
```

Stage 2F outputs:

- `output/stage2f_area_polygons.xlsx`
- `output/stage2f_span_midpoint_classification.xlsx`
- `output/stage2f_filtered_spans.xlsx`
- `output/stage2f_excluded_inside_opening_spans.xlsx`
- `output/stage2f_exclusion_rules_applied.xlsx`
- `output/stage2f_final_tendon_zones.xlsx`
- `output/stage2f_qaqc_log.xlsx`
- `output/stage2f_metadata.json`

Stage 2F Rev 2 adds workbook-controlled known-core exclusions in `STAGE2F_EXCLUSION_RULES`. The MICBP inside-core labels `X_002`, `Y_005`, `Y_006`, `Y_007`, `Y_008`, and `Y_009` are excluded even if SAFE still has small internal slab area objects at those midpoints. Stage 2F is still preparation only. It does not modify the SAFE model, does not create or apply `PT_EQ_STAGE2`, does not run SAFE analysis, and does not perform PT design acceptance checks.

## Stage 2G Refined Engineer-Review Package

Stage 2G converts the four accepted Stage 2F retained PT bays into refined tendon-zone, tendon-profile, load-target, and equivalent PT load review tables. It does not connect to SAFE and does not perform PT design acceptance checks.

Run:

```powershell
python src/stage2/main_stage2g.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx
```

Stage 2G outputs:

- `output/stage2g_refined_tendon_zones.xlsx`
- `output/stage2g_refined_tendon_profiles.xlsx`
- `output/stage2g_load_targets.xlsx`
- `output/stage2g_equivalent_loads.xlsx`
- `output/stage2g_engineer_review.xlsx`
- `output/stage2g_qaqc_log.xlsx`
- `output/stage2g_metadata.json`

Stage 2G requires live accepted Stage 2F metadata by default. If `stage2f_metadata.json` shows `safe_oapi_used = false` or `safe_oapi_mode = MOCK_READ_ONLY`, S2G-26 is marked FAIL unless the script is run with `--allow-mock-source` for local format testing only. Stage 2G also sizes preliminary tendon quantity for review: it reports the initial one-duct balance result, required strands/ducts to hit the target uplift, and a proposed tendon quantity. Stage 2G is preparation only. It does not modify the SAFE model, does not create or apply `PT_EQ_STAGE2`, does not run SAFE analysis, and does not perform service stress, transfer stress, punching shear, flexural strength, or deflection acceptance checks.
