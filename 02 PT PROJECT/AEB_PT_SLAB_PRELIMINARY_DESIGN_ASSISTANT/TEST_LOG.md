# TEST_LOG

## STAGE2F-MIDPOINT-FILTER-REV1

No PT design has been performed at this stage.

- Stage 2F creates a SAFE slab-area midpoint filter for Stage 2E candidate spans.
- Stage 2F command added: `python src/stage2/main_stage2f.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx --dry-run --no-safe-write`.
- Stage 2F workbook sheet added: `STAGE2F_QAQC_CHECKS`.
- Stage 2F classifies span midpoints as `INSIDE_SLAB`, `INSIDE_OPENING`, `OUTSIDE_SLAB`, or `UNKNOWN`.
- Stage 2F excludes opening/outside-slab candidates and keeps only real slab bays for engineer review.
- Local mock test added: `python tests/test_stage2f_mock.py`.
- Stage 2F live SAFE read-only run must be performed by user on the corporate SAFE machine.
- No SAFE model was modified by this revision.
- No SAFE write/save/run-analysis OAPI function was used.
- No `PT_EQ_STAGE2` load was applied to SAFE.
- No PT design acceptance was performed.

## STAGE2F-MIDPOINT-FILTER-REV2

No PT design has been performed at this stage.

- Stage 2F Rev 2 adds workbook-controlled known-core exclusion rules.
- Workbook sheet added: `STAGE2F_EXCLUSION_RULES`.
- Active MICBP known-core exclusions: `X_002`, `Y_005`, `Y_006`, `Y_007`, `Y_008`, `Y_009`.
- Classification output now keeps original midpoint classification and final classification after rule application.
- Output added: `output/stage2f_exclusion_rules_applied.xlsx`.
- Known core spans are excluded from final tendon-zone candidates even if SAFE contains small internal slab area objects at their midpoints.
- No SAFE model was modified by this revision.
- No SAFE write/save/run-analysis OAPI function was used.
- No `PT_EQ_STAGE2` load was applied to SAFE.
- No PT design acceptance was performed.

## STAGE2G-REFINED-REVIEW-PACKAGE-REV1

No PT design has been performed at this stage.

- Stage 2G converts the accepted four Stage 2F retained PT bays into refined engineer-review tables.
- Stage 2G command added: `python src/stage2/main_stage2g.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx`.
- Stage 2G workbook sheet added: `STAGE2G_QAQC_CHECKS`.
- Stage 2G outputs refined tendon zones, profiles, load targets, equivalent load review rows, combined engineer review workbook, QA/QC log, and metadata.
- Stage 2G uses no SAFE OAPI and performs no SAFE write.
- No SAFE model was modified by this revision.
- No SAFE write/save/run-analysis OAPI function was used.
- No `PT_EQ_STAGE2` load was applied to SAFE.
- No PT design acceptance was performed.

## STAGE2G-REFINED-REVIEW-PACKAGE-REV2

No PT design has been performed at this stage.

- Stage 2G Rev 2 adds S2G-26 source metadata validation.
- Stage 2G now fails S2G-26 if Stage 2F source metadata is mock unless `--allow-mock-source` is explicitly used for local format testing.
- Stage 2G equivalent-load output now includes preliminary tendon quantity sizing to reach the selected balanced-load target.
- Added fields include `target_wp_kN_per_m`, `Pe_required_kN`, `Required_Strands_Total`, `Required_Ducts`, proposed strand/duct counts, proposed uplift, and proposed balance ratio.
- Added QA/QC checks S2G-27, S2G-28, and S2G-29 for balance sanity, sizing completion, and proposed quantity target.
- No SAFE OAPI is used by Stage 2G.
- No SAFE model was modified by this revision.
- No SAFE write/save/run-analysis OAPI function was used.
- No `PT_EQ_STAGE2` load was applied to SAFE.
- No PT design acceptance was performed.

## STAGE1-CLOSE-REV1

No PT design has been performed at this stage.

- Stage 1 SAFE OAPI live route accepted by corporate SAFE run.
- Close-out revision updates workbook traceability and Stage 2 preparation catalog only.
- Live SAFE dry-run to be performed by user on corporate SAFE machine.
- No SAFE .FDB model was modified by this close-out revision.
- PT_EQ_STAGE2 loads were not applied to SAFE.

## STAGE2A-PREP-REV1

No PT design has been performed at this stage.

- Stage 2A workbook schemas added for tendon zones, profile rules, equivalent-load assumptions, and QA/QC checks.
- Stage 2A preparation command added: `python src/stage2/main_stage2a.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx`.
- Stage 2A calculates review-table values only: `wp`, `P`, and `P·e`.
- Live SAFE dry-run is not required for Stage 2A because SAFE OAPI is not used.
- No SAFE .FDB model was modified.
- PT_EQ_STAGE2 loads were not applied to SAFE.
- No PT design acceptance checks were performed.
- QA/QC run completed: Stage 1 mock test PASS, Stage 2A script PASS, Python syntax scan PASS across 19 files.
- Workbook required Stage 2A sheets confirmed present.
- Stage 2A output files confirmed present.
- S2A-15, S2A-16, and S2A-17 confirmed PASS.

## STAGE2B-ZONING-REV1

No PT design has been performed at this stage.

- Stage 2B creates real tendon zoning and equivalent PT load preparation tables only.
- Stage 2B command added: `python src/stage2/main_stage2b.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx`.
- Stage 2B workbook sheets added/expanded: `TENDON_ZONES`, `TENDON_PROFILE_RULES`, `ZONE_LOAD_TARGETS`, `STAGE2B_QAQC_CHECKS`.
- Stage 2B calculates review-table values only: total strands, `Pe`, `wp`, anchor `P`, anchor `P·e`, and balance target preparation values.
- No SAFE model was modified.
- No SAFE OAPI was used.
- No PT_EQ_STAGE2 load was applied.
- No PT design acceptance was performed.
- QA/QC run completed: Stage 1 mock test PASS, Stage 2A script PASS, Stage 2B script PASS, Stage 2C script PASS, Python syntax scan PASS across 31 files.
- Stage 2C required workbook sheets confirmed present.
- Stage 2C output files confirmed present.
- Stage 2C QA/QC completed with 25 PASS, 3 WARN, 0 FAIL.
- S2C-23, S2C-24, S2C-25, and S2C-26 confirmed PASS.

## STAGE2D-AUTO-ZONING-REV1

No PT design has been performed at this stage.

- Stage 2D creates automatic tendon zoning proposal tables using SAFE read-only geometry when run on the corporate SAFE machine.
- Stage 2D command added: `python src/stage2/main_stage2d.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx --dry-run --no-safe-write`.
- Stage 2D workbook sheets added: `AUTO_ZONING_SETTINGS`, `AUTO_SUPPORT_LINES`, `AUTO_SPANS`, `AUTO_TENDON_ZONES`, `AUTO_TENDON_PROFILES`, `AUTO_ZONE_LOAD_TARGETS`, `STAGE2D_QAQC_CHECKS`.
- Stage 2D mock geometry test added: `python tests/test_stage2d_mock.py`.
- Local Codex machine does not have `comtypes`; live SAFE read-only run was not performed locally.
- Stage 2D live SAFE read-only run must be performed by user on corporate SAFE machine.
- Mock Stage 2D output files were generated for format and pipeline verification only.
- Stage 2D engineering sanity report added: `output/stage2d_engineering_sanity_check.xlsx`.
- Stage 2D fix adds slab thickness validation, self-weight validation, realistic drape validation, support-line filtering, tiny-span rejection, and low-confidence zone gating.
- QA/QC run completed: Stage 1 mock test PASS, Stage 2A script PASS, Stage 2B script PASS, Stage 2C script PASS, Stage 2D mock geometry test PASS, Python syntax scan PASS across 41 files.
- Stage 2D workbook sheets confirmed present.
- Stage 2D mock output files confirmed present.
- Stage 2D mock QA/QC completed with 23 PASS, 1 WARN, 0 FAIL.
- Stage 2D mock WARN is S2D-01 because live SAFE OAPI read-only connection was not performed on the local Codex machine.
- S2D-18, S2D-19, and S2D-20 confirmed PASS.
- No SAFE model was modified.
- No SAFE write/save/run-analysis function was used.
- No PT_EQ_STAGE2 load was applied.
- No PT design acceptance was performed.
- QA/QC run completed: Stage 1 mock test PASS, Stage 2A script PASS, Stage 2B script PASS, Python syntax scan PASS across 25 files.
- Stage 2B required workbook sheets confirmed present.
- Stage 2B output files confirmed present.
- S2B-19, S2B-20, S2B-21, and S2B-22 confirmed PASS.

## STAGE2E-AUTO-ZONING-INIT-REV1

No PT design has been performed at this stage.

- Stage 2E supersedes Stage 2D for the MICBP typical floor automatic zoning proposal.
- Stage 2E command added: `python src/stage2/main_stage2e.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx --dry-run --no-safe-write`.
- Stage 2E adds new support-line post-merge step to collapse SAFE wall-mesh footprints into single structural support lines per PTI DC80.3 section 4.5 and ACI 318M-19 section 8.4.1.5.
- Stage 2E new modules added under `src/stage2/`:
  - `stage2e_support_line_detector.py`
  - `stage2e_span_generator.py`
  - `stage2e_auto_zone_generator.py`
  - `stage2e_validator.py`
  - `stage2e_exporter.py`
  - `main_stage2e.py`
- Stage 2E reuses Stage 2D modules unchanged: `stage2d_safe_readonly_reader.py`, `stage2d_auto_profile_generator.py`, `stage2d_auto_load_target_generator.py`, `stage2d_auto_zone_generator.py` (wrapped, not modified).
- Stage 2E thresholds raised: `minimum_valid_span_m` 2.0 to 3.0 m, `preferred_max_span_m` 12.0 to 15.0 m, `maximum_zone_width_m` 12.0 to 20.0 m.
- Stage 2E new settings: `minimum_bay_m = 3.0`, `wall_signature_count = 12`.
- Stage 2E new QA/QC checks: `S2E-25` (no adjacent same-direction support lines within 3.0 m), `S2E-26` (no LOW confidence support lines).
- Stage 2E `Merged_From` column added to support-lines worksheet for traceability.
- Stage 2D files preserved untouched for revision history.
- Stage 2D live dry-run had returned 2 FAIL items (`S2D-08` 9 spans below 2.0 m, `S2D-24` 8 of 12 zones at LOW confidence) and `ready_for_engineer_review = false`. Root cause confirmed as wall-mesh node clustering.
- Expected Stage 2E result on MICBP typical floor: 7 support lines (3 in X, 4 in Y), 5 spans, all at least 3.0 m, all zones at HIGH or MEDIUM confidence.
- Expected X centroids approximately 79.96, 95.94, 111.86 m.
- Expected Y centroids approximately 8.11, 24.82, 38.35, 55.01 m.
- Stage 2E live SAFE read-only run must be performed by user on corporate SAFE machine.
- No SAFE model was modified by this revision.
- No SAFE write/save/run-analysis OAPI function was used.
- No `PT_EQ_STAGE2` load was applied to SAFE.
- No PT design acceptance was performed.
- Safety boundary unchanged: `safe_oapi_mode = READ_ONLY`, `safe_fdb_modified = false`, `pt_eq_stage2_applied = false`, `pt_design_acceptance_performed = false`.
- Stage 2E change note added: `STAGE2E_CHANGES.md`.
- README.md updated with Stage 2E section.

## STAGE2C-REAL-ZONING-REV1

No PT design has been performed at this stage.

- Stage 2C creates real tendon zoning input structure and real equivalent PT load review tables only.
- Stage 2C command added: `python src/stage2/main_stage2c.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx`.
- Stage 2C workbook sheets added: `REAL_TENDON_ZONES`, `REAL_TENDON_PROFILES`, `REAL_ZONE_LOAD_TARGETS`, `STAGE2C_QAQC_CHECKS`.
- Stage 2C calculates review-table values only: total strands, `Pe`, `wp`, anchor `P`, anchor `P.e`, target balance load, and provisional balance ratio where inputs are available.
- No SAFE model was modified.
- No SAFE OAPI was used.
- No PT_EQ_STAGE2 load was applied.
- No PT design acceptance was performed.
