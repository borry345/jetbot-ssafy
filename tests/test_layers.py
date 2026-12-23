"""T-13: 계층 경계 검사. 각 계층이 금지된 모듈을 import하지 않는지 확인한다."""
import ast
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "agv_gui"

FORBIDDEN = {
    "domain": ("PySide6", "paho", "firebase_admin", "agv_gui.ui", "agv_gui.app", "agv_gui.services"),
    "ui": ("paho", "firebase_admin", "agv_gui.services"),
    "app": ("PySide6.QtWidgets", "paho", "firebase_admin", "agv_gui.ui"),
    "services": ("agv_gui.ui", "agv_gui.app"),
}


def imported_modules(path: Path, package: str = "") -> set[str]:
    """path가 import하는 모듈 이름. package는 그 파일이 속한 패키지(상대 import 해석용)."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:  # from . import x / from ..services import y
                parts = package.split(".")
                base = ".".join(parts[: len(parts) - (node.level - 1)])
                module = ".".join(part for part in (base, module) if part)
            if module:
                names.add(module)
                names.update(f"{module}.{alias.name}" for alias in node.names)
    return names


def package_of(path: Path) -> str:
    try:
        return ".".join(("agv_gui", *path.relative_to(SRC).parts[:-1]))
    except ValueError:  # src 밖의 파일 (테스트용 임시 파일)
        return ""


def violations(folder: Path, forbidden: tuple[str, ...]) -> list[str]:
    found = []
    for path in sorted(folder.rglob("*.py")):
        for name in sorted(imported_modules(path, package_of(path))):
            if any(name == bad or name.startswith(bad + ".") for bad in forbidden):
                found.append(f"{path.name}: {name}")
    return found


@pytest.mark.parametrize("layer", FORBIDDEN)
def test_layer_does_not_import_forbidden(layer):
    assert list((SRC / layer).glob("*.py")), f"{layer} 폴더에 검사할 파일이 없습니다"
    assert violations(SRC / layer, FORBIDDEN[layer]) == []


def test_checker_detects_violation(tmp_path):
    (tmp_path / "bad.py").write_text("from PySide6 import QtCore\n", encoding="utf-8")
    assert violations(tmp_path, FORBIDDEN["domain"]) == ["bad.py: PySide6", "bad.py: PySide6.QtCore"]


def test_checker_resolves_relative_imports(tmp_path, monkeypatch):
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "bad.py").write_text("from ..services import mock_agv_link\nfrom .. import services\n", encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "SRC", tmp_path)
    assert violations(ui, FORBIDDEN["ui"]) == [
        "bad.py: agv_gui.services",
        "bad.py: agv_gui.services.mock_agv_link",
    ]


def test_link_and_uploader_do_not_reference_each_other():  # 명세서 3.2
    services = SRC / "services"
    found = []
    for path in sorted(services.glob("*.py")):
        other = "uploader" if "agv_link" in path.name else "agv_link" if "uploader" in path.name else None
        if other is None:
            continue
        found += [f"{path.name}: {name}" for name in sorted(imported_modules(path, "agv_gui.services"))
                  if name.startswith("agv_gui.services") and other in name]
    assert found == []


def test_firebase_is_imported_only_by_the_firebase_uploader():
    found = {
        path.name
        for path in SRC.rglob("*.py")
        for name in imported_modules(path, package_of(path))
        if name.split(".")[0] in ("firebase_admin", "google", "grpc")
    }
    assert found == {"firebase_uploader.py"}
