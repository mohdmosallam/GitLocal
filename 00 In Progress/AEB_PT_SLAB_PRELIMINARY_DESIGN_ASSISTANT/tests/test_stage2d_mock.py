"""Mock Stage 2D automatic zoning test without SAFE installed."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC = PROJECT_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from stage2.main_stage2d import run_stage2d_pipeline
from stage2.stage2d_safe_readonly_reader import build_mock_safe_read_result


class Stage2DMockTest(unittest.TestCase):
    def test_mock_geometry_generates_stage2d_tables_without_safe_write(self) -> None:
        safe_read = build_mock_safe_read_result()
        output_dir = PROJECT_ROOT / "output"
        output_dir.mkdir(parents=True, exist_ok=True)
        paths, qaqc = run_stage2d_pipeline(
            safe_read,
            PROJECT_ROOT / "input" / "PT_INPUT_STAGE1_CCL_UPDATED.xlsx",
            output_dir,
        )

        for path in paths.values():
            self.assertTrue(path.exists(), path)
            self.assertGreater(path.stat().st_size, 0, path)

        metadata = json.loads(paths["metadata"].read_text(encoding="utf-8"))
        self.assertEqual(metadata["support_line_count"], 6)
        self.assertEqual(metadata["span_count"], 4)
        self.assertEqual(metadata["auto_zone_count"], 4)
        self.assertEqual(metadata["auto_profile_count"], 4)
        self.assertEqual(metadata["equivalent_load_row_count"], 4)
        self.assertFalse(metadata["safe_oapi_used"])
        self.assertEqual(metadata["safe_oapi_mode"], "MOCK_READ_ONLY")
        self.assertFalse(metadata["safe_fdb_modified"])
        self.assertFalse(metadata["pt_eq_stage2_applied"])
        self.assertFalse(metadata["pt_design_acceptance_performed"])
        self.assertFalse(metadata["ready_for_safe_write"])

        by_id = {row["Check_ID"]: row for row in qaqc}
        self.assertEqual(by_id["S2D-07"]["Status"], "PASS")
        self.assertEqual(by_id["S2D-08"]["Status"], "PASS")
        self.assertEqual(by_id["S2D-09"]["Status"], "PASS")
        self.assertEqual(by_id["S2D-10"]["Status"], "PASS")
        self.assertEqual(by_id["S2D-18"]["Status"], "PASS")
        self.assertEqual(by_id["S2D-19"]["Status"], "PASS")
        self.assertEqual(by_id["S2D-20"]["Status"], "PASS")
        self.assertFalse(any(row["Status"] == "FAIL" for row in qaqc))


if __name__ == "__main__":
    unittest.main()
