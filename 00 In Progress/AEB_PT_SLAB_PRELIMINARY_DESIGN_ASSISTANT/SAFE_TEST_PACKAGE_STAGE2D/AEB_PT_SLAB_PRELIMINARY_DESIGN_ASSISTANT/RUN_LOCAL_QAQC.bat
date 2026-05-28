@echo off
echo Running local QA/QC checks...
python tests\test_stage1_mock.py
python src\stage2\main_stage2a.py --input input\PT_INPUT_STAGE1_CCL_UPDATED.xlsx
python src\stage2\main_stage2b.py --input input\PT_INPUT_STAGE1_CCL_UPDATED.xlsx
python src\stage2\main_stage2c.py --input input\PT_INPUT_STAGE1_CCL_UPDATED.xlsx
python tests\test_stage2d_mock.py
echo.
echo Finished local QA/QC checks.
pause
