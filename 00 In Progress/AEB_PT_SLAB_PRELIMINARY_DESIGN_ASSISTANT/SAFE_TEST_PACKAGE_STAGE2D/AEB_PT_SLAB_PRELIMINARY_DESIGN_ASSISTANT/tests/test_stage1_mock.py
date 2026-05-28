"""Mock end-to-end test for Stage 1 without SAFE installed."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC = PROJECT_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from exporters.excel_exporter import export_model_summary, export_qaqc_log, export_test_results
from exporters.json_exporter import export_json
from openpyxl import load_workbook
from input_reader.pt_input_reader import read_pt_input_workbook
from safe_oapi.safe_analysis_runner import run_safe_analysis
from safe_oapi.safe_load_writer import create_or_replace_stage1_test_load
from safe_oapi.safe_model_reader import read_safe_model
from safe_oapi.safe_result_extractor import extract_basic_results
from validation.stage1_validator import (
    ensure_all_catalog_checks,
    new_qaqc_log,
    validate_analysis,
    validate_exports,
    validate_input_workbook,
    validate_load_write,
    validate_results,
    validate_safe_model_summary,
    validate_workbook_model_compatibility,
)


class MockSapModel:
    def __init__(self) -> None:
        self.PropMaterial = MockPropMaterial()
        self.AreaObj = MockAreaObj()
        self.PointObj = MockPointObj()
        self.LineObj = MockLineObj()
        self.PropArea = MockPropArea()
        self.LoadPatterns = MockLoadPatterns()
        self.LoadCases = MockLoadCases()
        self.RespCombo = MockRespCombo()
        self.Analyze = MockAnalyze()
        self.Results = MockResults()
        self.SelectObj = MockSelectObj()

    def GetModelFilename(self) -> tuple[str, int]:
        return (str(PROJECT_ROOT.parent / "1565-25 MICBP Tower -TYPICAL ULS.FDB"), 0)

    def GetPresentUnits(self) -> tuple[int, int]:
        return (6, 0)

    def GetDatabaseUnits(self) -> tuple[int, int]:
        return (6, 0)

    def SetModelIsLocked(self, locked: bool) -> int:
        return 0


class MockPropMaterial:
    def GetNameList(self) -> tuple[int, list[str], int]:
        return (2, ["C40", "Rebar500"], 0)

    def GetTypeOAPI(self, name: str) -> tuple[int, int]:
        return (2 if name == "C40" else 6, 0)

    def GetWeightAndMass(self, name: str) -> tuple[float, float, int]:
        return (24.5, 2.5, 0)

    def GetMPIsotropic(self, name: str) -> tuple[float, float, float, int]:
        return (27810, 0.2, 1e-5, 0)


class MockAreaObj:
    def __init__(self) -> None:
        self.loads: list[dict[str, Any]] = []

    def GetNameList(self) -> tuple[int, list[str], int]:
        return (2, ["A1", "A2"], 0)

    def GetProperty(self, name: str) -> tuple[str, int]:
        return ("SLAB200", 0)

    def GetPoints(self, name: str) -> tuple[int, list[str], int]:
        points = ["P1", "P2", "P3", "P4"] if name == "A1" else ["P2", "P5", "P6", "P3"]
        return (4, points, 0)

    def GetLabelFromName(self, name: str) -> tuple[str, str, int]:
        return (name, "Story1", 0)

    def GetOpening(self, name: str) -> tuple[bool, int]:
        return (False, 0)

    def DeleteLoadUniform(self, name: str, pattern: str) -> int:
        self.loads = [load for load in self.loads if not (load["area"] == name and load["pattern"] == pattern)]
        return 0

    def DeleteLoadSurfacePressure(self, name: str, pattern: str) -> int:
        return 0

    def SetLoadUniform(self, *args: Any) -> int:
        area, pattern, value = args[:3]
        self.loads.append({"area": area, "pattern": pattern, "value": value})
        return 0

    def GetLoadUniform(self, name: str) -> tuple[int, list[str], list[float], int]:
        loads = [load for load in self.loads if load["area"] == name]
        return (len(loads), [load["pattern"] for load in loads], [load["value"] for load in loads], 0)


class MockPointObj:
    def GetNameList(self) -> tuple[int, list[str], int]:
        return (6, ["P1", "P2", "P3", "P4", "P5", "P6"], 0)

    def GetCoordCartesian(self, name: str) -> tuple[float, float, float, int]:
        idx = int(name[1:])
        return (float(idx), float(idx % 3), 0.0, 0)

    def GetRestraint(self, name: str) -> tuple[list[bool], int]:
        return ([True, True, True, False, False, False] if name in {"P1", "P4"} else [False] * 6, 0)

    def GetLoadForce(self, name: str) -> tuple[int, list[str], list[float], int]:
        return (0, [], [], 0)


class MockLineObj:
    def GetNameList(self) -> tuple[int, list[str], int]:
        return (1, ["L1"], 0)

    def GetProperty(self, name: str) -> tuple[str, int]:
        return ("EDGE", 0)


class MockPropArea:
    def GetNameList(self) -> tuple[int, list[str], int]:
        return (1, ["SLAB200"], 0)

    def GetSlabNameList(self) -> tuple[int, list[str], int]:
        return (1, ["SLAB200"], 0)

    def GetSlab(self, name: str) -> tuple[int, str, float, int]:
        return (0, "C40", 200.0, 0)


class MockLoadPatterns:
    def __init__(self) -> None:
        self.names = ["DEAD", "LIVE"]

    def GetNameList(self) -> tuple[int, list[str], int]:
        return (len(self.names), list(self.names), 0)

    def Add(self, name: str, *_args: Any) -> int:
        if name not in self.names:
            self.names.append(name)
        return 0

    def Delete(self, name: str) -> int:
        if name in self.names:
            self.names.remove(name)
        return 0

    def GetLoadType(self, name: str) -> tuple[int, int]:
        return (1 if name == "DEAD" else 8, 0)


class MockStaticLinear:
    def __init__(self, names: list[str]) -> None:
        self.names = names
        self.loads: dict[str, Any] = {}

    def GetNameList(self) -> tuple[int, list[str], int]:
        return (len(self.names), list(self.names), 0)

    def SetCase(self, name: str) -> int:
        if name not in self.names:
            self.names.append(name)
        return 0

    def SetLoads(self, name: str, *_args: Any) -> int:
        self.loads[name] = _args
        return 0

    def GetLoads(self, name: str) -> tuple[int, list[str], list[str], list[float], int]:
        return (1, ["Load"], [name], [1.0], 0)


class MockLoadCases:
    def __init__(self) -> None:
        self.names = ["DEAD", "LIVE"]
        self.StaticLinear = MockStaticLinear(self.names)

    def GetNameList(self) -> tuple[int, list[str], int]:
        return (len(self.names), list(self.names), 0)

    def GetTypeOAPI(self, name: str) -> tuple[int, int]:
        return (1, 0)


class MockRespCombo:
    def GetNameList(self) -> tuple[int, list[str], int]:
        return (1, ["SVC"], 0)

    def GetCaseList(self, name: str) -> tuple[int, list[int], list[str], list[float], int]:
        return (2, [0, 0], ["DEAD", "LIVE"], [1.0, 1.0], 0)


class MockAnalyze:
    def SetRunCaseFlag(self, name: str, run: bool) -> int:
        return 0

    def RunAnalysis(self) -> int:
        return 0


class MockResultSetup:
    def DeselectAllCasesAndCombosForOutput(self) -> int:
        return 0

    def SetCaseSelectedForOutput(self, name: str) -> int:
        return 0


class MockResults:
    def __init__(self) -> None:
        self.Setup = MockResultSetup()

    def JointDispl(self, *_args: Any) -> tuple[Any, ...]:
        return (
            2,
            ["P1", "P2"],
            ["P1", "P2"],
            ["DEAD", "DEAD"],
            ["Max", "Max"],
            [0.0, 0.0],
            [0.0, 0.0],
            [0.0, 0.0],
            [-0.01, -0.02],
            [0.0, 0.0],
            [0.0, 0.0],
            [0.0, 0.0],
            0,
        )

    def JointReact(self, *_args: Any) -> tuple[Any, ...]:
        return (
            1,
            ["P1"],
            ["P1"],
            ["DEAD"],
            ["Max"],
            [0.0],
            [0.0],
            [0.0],
            [50.0],
            [0.0],
            [0.0],
            [0.0],
            0,
        )

    def AreaForceShell(self, *_args: Any) -> tuple[Any, ...]:
        return (
            1,
            ["A1"],
            ["A1"],
            ["P1"],
            ["DEAD"],
            ["Max"],
            [0.0],
            [1.0],
            [1.0],
            [0.0],
            [1.0],
            [1.0],
            [0.0],
            [1.0],
            [2.0],
            [2.0],
            [0.0],
            [2.0],
            [2.0],
            [0.0],
            [0.1],
            [0.1],
            [0.1],
            [0.0],
            0,
        )


class MockSelectObj:
    def GetSelected(self) -> tuple[int, list[int], list[str], int]:
        return (0, [], [], 0)


def run_mock_pipeline(output_dir: Path) -> dict[str, Path]:
    sap_model = MockSapModel()
    input_data = read_pt_input_workbook(PROJECT_ROOT / "input" / "PT_INPUT_STAGE1_CCL_UPDATED.xlsx")
    qaqc = new_qaqc_log()
    validate_input_workbook(input_data, qaqc)
    model_summary = read_safe_model(sap_model)
    model_summary["run_mode"] = "MOCK_VERIFICATION_ONLY"
    validate_safe_model_summary(model_summary, qaqc, connection_ok=True)
    validate_workbook_model_compatibility(input_data, model_summary, qaqc)
    area_names = [row["name"] for row in model_summary["slab_area_objects"]]
    load_summary = create_or_replace_stage1_test_load(
        sap_model,
        area_names=area_names,
        pattern_name=input_data["stage1_inputs"]["test_load_pattern_name"],
        dummy_upward_kn_m2=input_data["stage1_inputs"]["dummy_uniform_load_kn_m2_upward"],
    )
    validate_load_write(load_summary, qaqc)
    analysis = run_safe_analysis(sap_model)
    validate_analysis(analysis, qaqc)
    results = extract_basic_results(sap_model)
    results["run_mode"] = "MOCK_VERIFICATION_ONLY"
    validate_results(results, qaqc)

    output_dir.mkdir(parents=True, exist_ok=True)
    model_xlsx = export_model_summary(model_summary, output_dir / "safe_model_summary.xlsx")
    results_xlsx = export_test_results(results, output_dir / "stage1_test_results.xlsx")
    json_path = export_json(
        {
            "stage_note": "Stage 1 proof-of-concept only. No PT design has been performed.",
            "run_mode": "MOCK_VERIFICATION_ONLY",
            "safe_model_summary": model_summary,
            "pt_input_workbook": input_data,
            "stage1_test_load": load_summary,
            "analysis": analysis,
            "results_summary": {
                "selected_case": results.get("selected_case"),
                "selected_output_type": results.get("selected_output_type"),
                "joint_displacement_rows": len(results["joint_displacements"]),
                "support_reaction_rows": len(results["support_reactions"]),
                "slab_force_rows": len(results["slab_forces"]),
                "api_calls": results.get("api_calls", []),
            },
            "qaqc_log": qaqc,
        },
        output_dir / "safe_model_summary.json",
    )
    validate_exports(qaqc, [model_xlsx, results_xlsx], [json_path])
    ensure_all_catalog_checks(qaqc)
    qaqc_xlsx = export_qaqc_log(qaqc, output_dir / "stage1_qaqc_log.xlsx")
    return {
        "model_xlsx": model_xlsx,
        "results_xlsx": results_xlsx,
        "json": json_path,
        "qaqc_xlsx": qaqc_xlsx,
    }


class Stage1MockTest(unittest.TestCase):
    def test_mock_pipeline_writes_outputs(self) -> None:
        paths = run_mock_pipeline(PROJECT_ROOT / "output")
        for path in paths.values():
            self.assertTrue(path.exists(), path)
            self.assertGreater(path.stat().st_size, 0, path)

        wb = load_workbook(paths["qaqc_xlsx"], read_only=True, data_only=True)
        rows = list(wb["QAQC Log"].iter_rows(min_row=2, values_only=True))
        by_id = {row[0]: row for row in rows}
        self.assertEqual(by_id["S1-14"][2], "PASS")
        self.assertEqual(by_id["S1-15"][2], "PASS")
        self.assertEqual(by_id["S1-17"][2], "PASS")
        self.assertEqual(by_id["S1-20"][2], "PASS")
        self.assertIn(by_id["S1-14"][3], {"High", "Medium", "Low"})


if __name__ == "__main__":
    if "--write-project-output" in sys.argv:
        sys.argv.remove("--write-project-output")
        paths = run_mock_pipeline(PROJECT_ROOT / "output")
        for key, path in paths.items():
            print(f"{key}: {path}")
        sys.exit(0)
    unittest.main()
