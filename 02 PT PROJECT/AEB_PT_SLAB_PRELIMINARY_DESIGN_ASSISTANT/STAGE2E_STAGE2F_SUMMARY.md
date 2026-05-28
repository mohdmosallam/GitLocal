# Stage 2E and Stage 2F Summary

Project: AEB PT Slab Preliminary Design Assistant
Panel: 1565-25 MICBP Tower typical floor (floors 2 to 10)
Live SAFE model: `1565-25 MICBP Tower -TYPICAL ULS.FDB`

No PT design has been performed. The whole Stage 2 chain is preparation only. Safety boundary preserved at every step: SAFE OAPI READ_ONLY, `.FDB` not modified, no `PT_EQ_STAGE2` applied, no PT design acceptance.

---

## Stage 2D status (closed for the MICBP panel)

Stage 2D was the first end-to-end auto zoning attempt against the live SAFE model. It returned 22 PASS, 1 WARN, 2 FAIL and `ready_for_engineer_review = false`. Root cause: shear walls in SAFE are meshed into long lines of small restraint nodes, and the Stage 2D detector treated every mesh node as a separate support line. That produced 23 phantom support lines, 21 spans with 9 of them below 2.0 m, and 8 of 12 zones flagged LOW confidence. Stage 2D is preserved in the repository for revision history but is superseded for the MICBP panel.

---

## Stage 2E — what was built

Stage 2E adds an explicit **wall-mesh collapse step** between the raw clustering and the span generation. Engineering basis: PTI DC80.3 section 4.5 (tendon support lines defined at structural-element centerlines) and ACI 318M-19 section 8.4.1.5 (column-strip width referenced to support centerlines).

**New modules under `src/stage2/`**

- `stage2e_support_line_detector.py` — post-merge step. Any two adjacent same-direction raw lines whose perpendicular gap is below `minimum_bay_m` (3.0 m) are merged into a single structural support line carrying the support-count-weighted centroid. Lines whose source raw clusters carry at least `wall_signature_count` supports (12) are promoted to HIGH confidence.
- `stage2e_span_generator.py` — bumped thresholds: `minimum_valid_span_m` 2 → 3 m; `preferred_max_span_m` 12 → 15 m; `maximum_zone_width_m` 12 → 20 m.
- `stage2e_auto_zone_generator.py` — wraps the Stage 2D zone generator with Stage 2E defaults and tags every row `Source = AUTO_FROM_SAFE_GEOMETRY_READ_ONLY_STAGE2E`.
- `stage2e_validator.py` — adds two new checks: `S2E-25` PASSes when no adjacent same-direction support lines remain within 3.0 m; `S2E-26` PASSes when no emitted support line is LOW confidence.
- `stage2e_exporter.py` — adds the `Merged_From` traceability column to the support-lines workbook.
- `main_stage2e.py` — entry point. Reuses Stage 2D SAFE reader, profile generator, and load-target generator unchanged.

**Input workbook updated (`PT_INPUT_STAGE1_CCL_UPDATED.xlsx`)**

The `AUTO_ZONING_SETTINGS` sheet was synced to the Stage 2E thresholds. Backup of the pre-edit workbook saved as `PT_INPUT_STAGE1_CCL_UPDATED_PRE_STAGE2E.xlsx`.

| Parameter | Stage 2D value | Stage 2E value |
|---|---|---|
| `maximum_zone_width_m` | 12 | 20 |
| `preferred_max_span_m` | 12 | 15 |
| `minimum_valid_span_m` | 2 | 3 |
| `minimum_bay_m` | (not present) | 3 |
| `wall_signature_count` | (not present) | 12 |

All other sheets in the workbook were left untouched.

**Live SAFE run result — first Stage 2E run (before workbook sync)**

- 12 emitted support lines (down from 23 in Stage 2D), 6 of them merged from wall-mesh clusters
- 10 spans (down from 21)
- 10 zones (down from 12)
- 24 PASS, 1 WARN, 1 FAIL
- `S2E-25` PASS — no adjacent lines within 3.0 m
- `S2E-26` PASS — no LOW-confidence support lines
- Wall-mesh fragmentation eliminated

**The remaining 1 WARN and 1 FAIL** were both caused by the workbook still carrying Stage 2D thresholds. The real perimeter-to-core spans (13.16 m, 12.94 m, 13.57 m) were being flagged LOW because they exceeded the stale 12 m cap. This is fixed by the workbook update above.

**Expected result on the next Stage 2E run (post-workbook-sync)**

- LOW-confidence zone share drops from 5/10 to roughly 2/10
- The four real PT bays (13.16, 12.94, 13.57, 11.85 m) emerge as HIGH confidence
- The remaining LOW/MEDIUM zones (3.17 m, 3.20 m, plus 4 short shaft-interior spans) become the targets for Stage 2F

**Stage 2E acceptance gate (still open)**

Stage 2E will be closed once a run returns:
- 4 HIGH-confidence real-bay zones identified on the typical floor
- 0 FAIL in the QA/QC log
- `S2E-25` and `S2E-26` PASS (already achieved)
- `ready_for_engineer_review = true` after Stage 2F removes the inside-core "spans"

---

## Stage 2F — what needs to be built

Stage 2F is the slab-opening filter. Stage 2E correctly identifies that the two cores have two parallel walls each (twin-core tower), but it cannot tell which gaps between those walls are real slab strips and which are the lift-shaft / stair-shaft interiors. Those interiors are openings in the slab — there is nothing to post-tension there.

**Engineering basis**

ACI 318M-19 section 8.4.1.6 and PTI DC80.3 section 4.3 both define the tendon zone in terms of the slab area between supports. An "opening" is not a slab area. Auto-generated zones spanning openings are wrong by definition and must be rejected before they propagate to equivalent loads.

**Algorithmic approach**

For each candidate span:
1. Compute the midpoint `(x_mid, y_mid)` between the two bounding support lines.
2. Query SAFE `AreaObj` / `AreaObjByPoint` (read-only) for any area that contains `(x_mid, y_mid)` and lies within the typical-floor elevation band.
3. If no area is returned, OR the returned area has zero thickness, OR the area is tagged as `OPENING` in the property assignment, tag the span `INSIDE_OPENING`.
4. Exclude `INSIDE_OPENING` spans from zone generation. Keep them in the spans workbook with the tag so the engineer can audit the filter.

**New modules planned**

- `stage2f_slab_area_reader.py` — read-only AreaObj iteration with point-in-polygon test. Reuses the Stage 2D `read_safe_model_readonly` SAFE reader and extends it with `read_slab_polygons()`.
- `stage2f_opening_filter.py` — runs the midpoint test on every Stage 2E span; emits the `Span_Status` column with values `OK`, `INSIDE_OPENING`, or `AMBIGUOUS`.
- `stage2f_auto_zone_generator.py` — wraps Stage 2E. Filters out `INSIDE_OPENING` spans before zone generation. Emits zones only for `OK` spans.
- `stage2f_validator.py` — adds `S2F-27` (no zone emitted whose midpoint falls inside a slab opening), `S2F-28` (LOW-confidence zone share at most 15% across the filtered set), and `S2F-29` (real PT bay count matches the engineer-expected count for the floor).
- `stage2f_exporter.py` — adds `Span_Status` column to the spans workbook and the `Inside_Opening_Count` row to the engineering sanity report.
- `main_stage2f.py` — entry point.

**Stage 2F safety boundary**

Same as Stage 2D and 2E: SAFE OAPI READ_ONLY, no `.FDB` write, no `PT_EQ_STAGE2` applied, no PT design acceptance.

**Expected Stage 2F result on the MICBP typical floor**

- 4 HIGH-confidence real PT bay zones (the 13.16, 12.94, 13.57, 11.85 m spans)
- 0 emitted zones for the lift-shaft / stair-shaft interiors
- 0 FAIL in QA/QC
- `ready_for_engineer_review = true`

Once Stage 2F lands, the engineer-review handover for the MICBP typical floor is complete and the next milestone is Stage 3 — write the engineer-confirmed PT zones back to SAFE as `PT_EQ_STAGE2` load patterns and run the PT acceptance checks (service stress ACI 318M-19 §24.5.2, transfer stress §24.5.3, two-way shear with `fpc` §22.6.5.4, minimum bonded reinforcement §8.6.2/§24.4, and hyperstatic strength combinations §5.3.11). Stage 3 will be the first stage that actually modifies the SAFE model.

---

## Action items now

1. Re-run Stage 2E on the corporate SAFE machine (model still open) with the updated workbook:
   ```
   python src\stage2\main_stage2e.py --input input\PT_INPUT_STAGE1_CCL_UPDATED.xlsx --dry-run --no-safe-write
   ```
2. Send back (or I'll read directly) `stage2e_metadata.json`, `stage2e_auto_support_lines.xlsx`, `stage2e_auto_spans.xlsx`, `stage2e_engineering_sanity_check.xlsx`, `stage2e_qaqc_log.xlsx`.
3. I will confirm the real PT bays are now HIGH confidence and quantify the residual inside-core ambiguity.
4. I will then build Stage 2F (slab-opening filter) and document it the same way Stage 2E was documented (`STAGE2F_CHANGES.md`, README section, `TEST_LOG.md` entry).
