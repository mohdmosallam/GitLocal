# SAFE Machine Lite Package

This package excludes the large CCL PDF and BAT files to improve Teams upload compatibility.

Run on the SAFE machine from this folder:

```powershell
python src/stage2/main_stage2d.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx --dry-run --no-safe-write
```

Optional local QA/QC:

```powershell
python tests/test_stage1_mock.py
python src/stage2/main_stage2a.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx
python src/stage2/main_stage2b.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx
python src/stage2/main_stage2c.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx
python tests/test_stage2d_mock.py
```

Safety: Stage 2D is SAFE read-only. It does not save the model, run analysis, apply `PT_EQ_STAGE2`, or perform PT design acceptance.
