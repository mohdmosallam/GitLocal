"""JSON output writer for Stage 1."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from safe_oapi.safe_connector import json_safe


def export_json(data: dict[str, Any], output_path: str | Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(json_safe(data), indent=2, ensure_ascii=True), encoding="utf-8")
    return output_path
