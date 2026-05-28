# Stage 1 Inputs

Stage 1 proof-of-concept only. No PT design has been performed.

## Files

- `PT_INPUT_STAGE1_CCL_UPDATED.xlsx` is the controlling Stage 1 workbook.
- `CCL_PT_SAMPLE.pdf` is a reference copy of the CCL PT calculation sample.
- The SAFE `.FDB` model is not duplicated here. Open the target `.FDB` directly in SAFE before running the Stage 1 script.

## SAFE Model Safety

Before running the live Stage 1 script, save a copy of the SAFE model. The automation is limited to the test load pattern named `PT_EQ_STAGE1_TEST` and its dummy Stage 1 test loads.

The script must not use SAFE tendon objects, SAFE PT design, or SAFE PT reports.
