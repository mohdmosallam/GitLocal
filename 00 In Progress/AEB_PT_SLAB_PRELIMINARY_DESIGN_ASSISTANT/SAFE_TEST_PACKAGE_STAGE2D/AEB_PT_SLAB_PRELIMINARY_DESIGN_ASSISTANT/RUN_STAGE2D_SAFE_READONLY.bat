@echo off
echo Running Stage 2D SAFE read-only automatic zoning...
echo Make sure the target SAFE .FDB model is already open in SAFE.
python src\stage2\main_stage2d.py --input input\PT_INPUT_STAGE1_CCL_UPDATED.xlsx --dry-run --no-safe-write
echo.
echo Finished. Check the output folder for Stage 2D files.
pause
