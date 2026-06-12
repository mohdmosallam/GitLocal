# AEB PT Slab Assistant — Orchestrated Multi-Model Review Report

**Workflow:** Dynamic orchestration — Fable (orchestrator) delegating reasoning-heavy
review phases to Opus running the project's `pt-slab-engineer` agent.
**Date:** 2026-06-12
**Status:** Phase 1B complete · Phase 1A in progress · Phase 2 (verification) pending

## Workflow structure

| Phase | Model / Agent | Scope | Status |
|-------|---------------|-------|--------|
| 1A | Opus · pt-slab-engineer | Stage 2a–g pipeline vs architecture lock | running |
| 1B | Opus · pt-slab-engineer | Stage 1 + SAFE OAPI layer + safety guards | done |
| 2 | decided dynamically from Phase 1 results | verification of top findings | pending |
| 3 | Fable | triage, synthesis, this report | pending |

---

## Phase 1B — Stage 1 / SAFE OAPI layer (11 findings)

**Tally:** 1 CRITICAL · 2 HIGH · 4 MEDIUM · 4 LOW

### S1-1 — CRITICAL — `get_return_code` can misread a real CSI error code as success
`src/safe_oapi/safe_connector.py:163-178` · confidence: high

The first-element branch returns the code only `if len(result) == 1 or first == 0`. A
tuple whose first element is a *nonzero* error code (e.g. `(1, ...)`) matches neither
branch, so the function returns `None`, and `try_call_oapi` computes
`ok = ret in (None, 0)` → `True`. A genuine OAPI failure is reported as success,
undermining every safety/QA decision built on `ok` (violates safety rule 5). The
`range(-1000, 1001)` magnitude heuristic is also fragile; CSI's convention (return code
is the last tuple element) should be read positionally.

### S1-3 — HIGH — Pattern-name override lets a caller point Stage 1 at a non-test pattern
`src/main_stage1.py:110` + `src/safe_oapi/safe_load_writer.py:20-23` · confidence: high

`pattern_name` comes from the workbook (`test_load_pattern_name`) and is passed straight
to `create_or_replace_stage1_test_load`, which unlocks the model, clears, deletes, and
replaces loads under that name. Nothing enforces `pattern_name == "PT_EQ_STAGE1_TEST"`
before the destructive writes; the S1-20 validator flags the mismatch only *after* the
damage. If the workbook field named a real project pattern (e.g. `SDL`), Stage 1 would
overwrite real project loads — violating safety rules 2 and 3. A hard assert is needed
before any unlock/clear/write.

### S1-7 — HIGH — No verification or coercion of SAFE present units before writing loads
`src/safe_oapi/safe_load_writer.py` (apply path) + `src/main_stage1.py:111` · confidence: high

The dummy load (0.1, intended kN/m²) is passed to `SetLoadUniform` without calling
`SetPresentUnits` or asserting the live model's present units. A model open in kip-in or
kN-mm receives a load orders of magnitude off. Low consequence for the Stage 1 dummy,
but this units-blind write path is what Stage 2's real `wp` / `P` / `P·e` writes would
inherit.

### S1-4 — MEDIUM — Clear-loads step records hard-coded success
`src/safe_oapi/safe_load_writer.py:202-222` · confidence: high

`_clear_existing_stage1_area_loads` appends a synthetic QA record with
`{"ok": True, "return_code": 0}` regardless of the per-area delete return codes, softly
swallowing failures (safety rule 5). Mitigated somewhat by `Replace=True` on the
subsequent `SetLoadUniform`.

### S1-5 — MEDIUM — Selected-area filter may not match SAFE's marshalled object type
`src/safe_oapi/safe_load_writer.py:377-380` · confidence: medium

The filter accepts `str(object_type).lower() in {"5", "area", ...}`; a COM-marshalled
`5.0` produces `"5.0"`, dropping every selection and silently falling back to *all*
slab areas — applying the test load more broadly than the engineer selected.

### S1-6 — MEDIUM — Upward-load sign convention never genuinely verified
`src/safe_oapi/safe_load_writer.py:225-259` · confidence: medium

Four direction/sign fallbacks return on the first "success", but with S1-1 a `None`
return code counts as success, so the first attempt always wins and the sign convention
is never verified against `GetLoadUniform` (which checks pattern name only, not
value/direction). The architecture lock requires sign verification before Stage 2 builds
`wp` on this path.

### S1-8 — MEDIUM — Result-table parser zips arrays positionally after filtering
`src/safe_oapi/safe_result_extractor.py:155-178` · confidence: medium

`_parse_csi_result_table` strips scalars and zips remaining lists against field names by
position. If the marshalled layout differs (extra leading scalar, a `None` array,
scalar `StepNum`), columns silently misalign — values land under wrong field names while
QA still passes.

### S1-2 — LOW — `--dry-run` is safe but not "fully read-only" as documented
`src/main_stage1.py:86-96` · confidence: high — dry-run still attaches to and reads the
live model; behaviour is safe, docs overstate.

### S1-9 — LOW — Fy=500 governing check uses exact numeric equality
`src/input_reader/pt_input_reader.py:122-133` · confidence: high — `"500 MPa"` or other
string-tagged cells flip the governing-Fy QA check to a false FAIL.

### S1-10 — LOW — README safety claims stronger than code enforces
`README.md:48-52` · confidence: high — see S1-2 and S1-3.

### S1-11 — LOW — "Method not available" degrades silently to empty summaries
`src/safe_oapi/safe_connector.py:132-160` · confidence: medium — partial OAPI interface
drift reads as "0 detected" instead of "could not query".

**Confirmed clean (1B):** readers/extractor perform no model mutation; Stage 1 correctly
defers anchor-end `P` / `P·e` to Stage 2; the dry-run path is non-destructive.

---

## Phase 1A — Stage 2a–g pipeline

*(pending — will be appended when the Phase 1A agent reports)*

## Phase 2 — Verification

*(pending — scope decided from Phase 1 results)*
