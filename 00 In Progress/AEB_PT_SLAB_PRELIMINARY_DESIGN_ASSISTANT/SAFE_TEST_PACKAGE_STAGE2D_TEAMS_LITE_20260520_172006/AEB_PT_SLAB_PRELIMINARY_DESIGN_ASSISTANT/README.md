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
