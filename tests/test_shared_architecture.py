"""Consumer and workflow dependencies cannot flow into extracted library modules."""

import ast
from pathlib import Path

SCOPED = [
    "__init__.py",
    "fixed.py",
    "comparison.py",
    "scoring/ap.py",
    "scoring/__init__.py",
    "reporting/dashboard.py",
    "reporting/__init__.py",
]


def assert_library_boundary(source: str) -> None:
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imports = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imports = [node.module or ""]
        else:
            continue
        for name in imports:
            assert name.split(".")[0] not in {"clearml_yolo", "hydra", "clearml"}, name


def test_extracted_modules_remain_library_owned() -> None:
    root = Path(__file__).parents[1] / "src/digital_metrics"
    for path in SCOPED:
        assert_library_boundary((root / path).read_text())
