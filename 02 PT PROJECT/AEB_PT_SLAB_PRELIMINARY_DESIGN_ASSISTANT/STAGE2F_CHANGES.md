# Stage 2F Changes Note

Project: AEB PT Slab Preliminary Design Assistant
Target panel: 1565-25 MICBP Tower typical floor (floors 2 to 10)

No PT design has been performed at this stage.

## Purpose

Stage 2F filters Stage 2E candidate spans using SAFE slab-area polygons. Stage 2E
collapsed wall-mesh fragmentation but still emitted inside-core spans. Stage 2F
classifies each candidate midpoint as `INSIDE_SLAB`, `INSIDE_OPENING`,
`OUTSIDE_SLAB`, or `UNKNOWN`, then keeps only `INSIDE_SLAB` rows for final
engineer-review tendon zones.

## Safety Boundary

- SAFE OAPI is read-only.
- No SAFE model save/write call is made.
- No SAFE analysis is run.
- No `PT_EQ_STAGE2` load pattern is created or applied.
- No SAFE tendon objects are used.
- No PT design acceptance checks are performed.

## New Stage 2F Modules

- `src/stage2/stage2f_area_polygon_reader.py`
- `src/stage2/stage2f_midpoint_classifier.py`
- `src/stage2/stage2f_span_filter.py`
- `src/stage2/stage2f_validator.py`
- `src/stage2/stage2f_exporter.py`
- `src/stage2/main_stage2f.py`

## Outputs

- `output/stage2f_area_polygons.xlsx`
- `output/stage2f_span_midpoint_classification.xlsx`
- `output/stage2f_filtered_spans.xlsx`
- `output/stage2f_excluded_inside_opening_spans.xlsx`
- `output/stage2f_final_tendon_zones.xlsx`
- `output/stage2f_qaqc_log.xlsx`
- `output/stage2f_metadata.json`

## Run Command

On the corporate SAFE machine with the target model open:

```powershell
python src/stage2/main_stage2f.py --input input/PT_INPUT_STAGE1_CCL_UPDATED.xlsx --dry-run --no-safe-write
```

The local mock test uses deterministic polygons to verify that the six known
inside-core labels `X_002`, `Y_005`, `Y_006`, `Y_007`, `Y_008`, and `Y_009`
are excluded, leaving four real PT bay candidates.

## Rev 2 Known-Core Suppression

The live Stage 2F run showed that some inside-core regions are still modeled
as small SAFE slab area objects. A midpoint-only slab polygon test can
therefore retain an inside-core span as `INSIDE_SLAB`.

Rev 2 adds workbook-controlled exclusion rules in `STAGE2F_EXCLUSION_RULES`.
The active known-core labels `X_002`, `Y_005`, `Y_006`, `Y_007`, `Y_008`, and
`Y_009` are excluded after polygon classification, with:

- `Final_Classification = INSIDE_CORE_EXCLUDED`
- `Final_Reason_Code = KNOWN_CORE_SPAN_EXCLUSION`
- `Exclusion_Rule_Applied = YES`

The classification workbook keeps both the original midpoint classification
and the final rule-adjusted classification for audit traceability.
