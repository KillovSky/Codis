"""``doctor.py`` usa o catálogo de dependências e não importa pacotes opcionais."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load():
    spec = importlib.util.spec_from_file_location("codis_doctor", ROOT / "doctor.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # o @dataclass consulta sys.modules
    spec.loader.exec_module(module)
    return module


def test_doctor_lists_pyinstaller_and_media_libraries(monkeypatch):
    doctor = _load()
    report = doctor.Report()
    imported = []
    real_import = __import__

    def spy(name, *a, **k):
        if name in ("mpv", "vlc"):
            imported.append(name)
        return real_import(name, *a, **k)

    monkeypatch.setattr("builtins.__import__", spy)
    doctor.check_dependencies(report)
    names = {c.name for c in report.checks}
    assert {"pyinstaller", "python-mpv", "python-vlc", "Pillow"} <= names
    assert imported == []


def test_pip_hints_are_quoted_for_the_shell():
    doctor = _load()
    report = doctor.Report()
    doctor.check_dependencies(report)
    hints = [c.fix for c in report.checks if c.fix and c.fix.startswith("pip install")]
    assert hints and all('"' in h and ">=" in h for h in hints)


def test_doctor_does_not_leave_the_repo_on_sys_path():
    doctor = _load()
    before = list(sys.path)
    doctor.check_dependencies(doctor.Report())
    assert sys.path == before
