"""Lógica da ferramenta que procura chamadas self.metodo() sem definição."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import check_self_calls as tool  # noqa: E402


def class_node(source: str) -> ast.ClassDef:
    return next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef))


def test_own_self_calls_lists_calls_in_methods():
    node = class_node("class A:\n    def f(self):\n        self.a()\n        self.b(1)\n        x.c()\n")
    assert [name for name, _ in tool.own_self_calls(node)] == ["a", "b"]


def test_nested_classes_are_not_attributed_to_the_outer_class():
    node = class_node(
        "class A:\n    def f(self):\n        class H:\n            def g(self):\n                self.format()\n        self.real()\n"
    )
    assert [name for name, _ in tool.own_self_calls(node)] == ["real"]


def test_subclasses_are_found_transitively():
    class A: ...
    class B(A): ...
    class C(B): ...

    assert tool.subclasses(A) >= {B, C}


def test_assigned_attributes_collects_attribute_targets(tmp_path):
    f = tmp_path / "m.py"
    f.write_text("obj.callback = print\nself._x: int = 1\nname = 2\n", encoding="utf-8")
    assert tool.assigned_attributes([f]) == {"callback", "_x"}


def _real_tkinter_available() -> bool:
    result = subprocess.run([sys.executable, "-c", "import tkinter"], capture_output=True)
    return result.returncode == 0


@pytest.mark.skipif(not _real_tkinter_available(), reason="precisa do tkinter real (o conftest o substitui)")
def test_the_project_has_no_dangling_self_calls():
    """Impede a volta de bugs como PluginPanel._on_cards_configure e GitPanel._set_status.

    Roda em outro processo: dentro do pytest o tkinter é um dublê e ``hasattr`` não vale.
    """
    script = Path(tool.__file__)
    result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout
