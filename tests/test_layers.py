"""T-13: 계층 경계 검사. 각 계층이 금지된 모듈을 import하지 않는지 확인한다."""
import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "agv_gui"

FORBIDDEN = {
    "domain": ("PySide6", "paho", "firebase_admin", "agv_gui.ui", "agv_gui.app", "agv_gui.services"),
    "ui": ("paho", "firebase_admin", "agv_gui.services"),
    "app": ("PySide6.QtWidgets", "paho", "firebase_admin", "agv_gui.ui"),
    "services": ("agv_gui.ui", "agv_gui.app"),
}


def imported_modules(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def violations(folder: Path, forbidden: tuple[str, ...]) -> list[str]:
    found = []
    for path in sorted(folder.rglob("*.py")):
        for name in sorted(imported_modules(path)):
            if any(name == bad or name.startswith(bad + ".") for bad in forbidden):
                found.append(f"{path.name}: {name}")
    return found


@pytest.mark.parametrize("layer", FORBIDDEN)
def test_layer_does_not_import_forbidden(layer):
    assert violations(SRC / layer, FORBIDDEN[layer]) == []


def test_checker_detects_violation(tmp_path):
    (tmp_path / "bad.py").write_text("from PySide6 import QtCore\n", encoding="utf-8")
    assert violations(tmp_path, FORBIDDEN["domain"]) == ["bad.py: PySide6", "bad.py: PySide6.QtCore"]
