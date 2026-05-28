# SAFE Machine Test Package

Purpose: run Stage 2D SAFE read-only automatic tendon zoning on a machine with SAFE installed and the target model open.

## Before Running

1. Open the target SAFE `.FDB` model in SAFE.
2. Save a backup copy of the SAFE model manually.
3. Confirm Python 3.12 has the required packages:
   - `comtypes`
   - `pandas`
   - `openpyxl`
   - `numpy`
4. Open Command Prompt or PowerShell in this folder.

## Live SAFE Read-Only Stage 2D Command

```powershell
python src/stage2/main_stage2d.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx --dry-run --no-safe-write
```

Expected Stage 2D outputs are written to `output/`, including:

- `stage2d_auto_support_lines.xlsx`
- `stage2d_auto_spans.xlsx`
- `stage2d_auto_tendon_zones.xlsx`
- `stage2d_auto_tendon_profiles.xlsx`
- `stage2d_auto_load_targets.xlsx`
- `stage2d_auto_equivalent_loads.xlsx`
- `stage2d_engineering_sanity_check.xlsx`
- `stage2d_qaqc_log.xlsx`
- `stage2d_metadata.json`

## Optional Local Tests

```powershell
python tests/test_stage1_mock.py
python src/stage2/main_stage2a.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx
python src/stage2/main_stage2b.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx
python src/stage2/main_stage2c.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx
python tests/test_stage2d_mock.py
```

## Safety Confirmation

Stage 2D is read-only:

- no SAFE model save,
- no SAFE analysis run,
- no load pattern add/delete,
- no `PT_EQ_STAGE2` load application,
- no PT design acceptance check.
