"""Mock Stage 2F midpoint-filter test without SAFE installed."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC = PROJECT_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from stage2.main_stage2f import run_stage2f_pipeline
from stage2.stage2d_safe_readonly_reader import Stage2DSafeReadResult
from stage2.stage2f_area_polygon_reader import build_mock_area_polygon_payload
from stage2.stage2f_midpoint_classifier import (
    CLASS_INSIDE_CORE_EXCLUDED,
    CLASS_INSIDE_OPENING,
    CLASS_INSIDE_SLAB,
    point_in_polygon,
)


class Stage2FMockTest(unittest.TestCase):
    def test_mock_polygons_filter_inside_core_spans_without_safe_write(self) -> None:
        area_payload = build_mock_area_polygon_payload()
        opening_polygon = area_payload["opening_polygons"][0]["Polygon"]
        self.assertTrue(point_in_polygon(96.0, 31.558, opening_polygon))

        safe_read = Stage2DSafeReadResult(
            connected=True,
            safe_model_filename=r"D:\16 Codex\02 PT PROJECT\1565-25 MICBP Tower -TYPICAL ULS.FDB",
            summary={"model": {"filename": "1565-25 MICBP Tower -TYPICAL ULS.FDB"}},
            geometry={"areas": [], "openings": []},
            safe_oapi_used=False,
            safe_oapi_mode="MOCK_READ_ONLY",
            warnings=["Mock Stage 2F area polygons used for local test."],
        )
        output_dir = PROJECT_ROOT / "output" / "stage2f_mock_test"
        paths, qaqc, metadata = run_stage2f_pipeline(
            safe_read=safe_read,
            input_workbook=PROJECT_ROOT / "input" / "PT_INPUT_STAGE1_CCL_UPDATED.xlsx",
            output_dir=output_dir,
            stage2e_output_dir=PROJECT_ROOT / "output",
            area_payload=area_payload,
        )

        for path in paths.values():
            self.assertTrue(path.exists(), path)
            self.assertGreater(path.stat().st_size, 0, path)

        metadata_from_file = json.loads(paths["metadata"].read_text(encoding="utf-8"))
        self.assertEqual(metadata_from_file["stage2e_span_count"], 10)
        self.assertEqual(metadata_from_file["retained_span_count"], 4)
        self.assertEqual(metadata_from_file["excluded_inside_opening_count"], 6)
        self.assertEqual(metadata_from_file["excluded_core_span_count"], 6)
        self.assertEqual(metadata_from_file["excluded_outside_slab_count"], 0)
        self.assertEqual(metadata_from_file["final_tendon_zone_count"], 4)
        self.assertEqual(metadata_from_file["exclusion_rule_applied_count"], 6)
        self.assertEqual(metadata_from_file["known_inside_core_excluded_count"], 6)
        self.assertFalse(metadata_from_file["safe_oapi_used"])
        self.assertEqual(metadata_from_file["safe_oapi_mode"], "MOCK_READ_ONLY")
        self.assertFalse(metadata_from_file["safe_fdb_modified"])
        self.assertFalse(metadata_from_file["pt_eq_stage2_applied"])
        self.assertFalse(metadata_from_file["pt_design_acceptance_performed"])
        self.assertFalse(metadata_from_file["ready_for_safe_write"])

        self.assertEqual(metadata["retained_span_count"], 4)
        by_id = {row["Check_ID"]: row for row in qaqc}
        self.assertEqual(by_id["S2F-01"]["Status"], "WARN")
        self.assertEqual(by_id["S2F-07"]["Status"], "PASS")
        self.assertEqual(by_id["S2F-09"]["Status"], "PASS")
        self.assertEqual(by_id["S2F-10"]["Status"], "PASS")
        self.assertEqual(by_id["S2F-11"]["Status"], "PASS")
        self.assertEqual(by_id["S2F-13"]["Status"], "PASS")
        self.assertEqual(by_id["S2F-14"]["Status"], "PASS")
        self.assertEqual(by_id["S2F-15"]["Status"], "PASS")
        self.assertEqual(by_id["S2F-18"]["Status"], "PASS")
        self.assertEqual(by_id["S2F-19"]["Status"], "PASS")
        self.assertEqual(by_id["S2F-20"]["Status"], "PASS")
        self.assertFalse(any(row["Status"] == "FAIL" for row in qaqc))

        class_rows = __import__("pandas").read_excel(paths["span_midpoint_classification"]).to_dict("records")
        classes = {row["Classification"] for row in class_rows}
        original_classes = {row["Original_Midpoint_Classification"] for row in class_rows}
        self.assertIn(CLASS_INSIDE_SLAB, classes)
        self.assertIn(CLASS_INSIDE_CORE_EXCLUDED, classes)
        self.assertIn(CLASS_INSIDE_OPENING, original_classes)


if __name__ == "__main__":
    unittest.main()
