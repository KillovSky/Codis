"""Aba "Codis Deps" do gerenciador pip, com Tkinter real."""

from __future__ import annotations

import contextlib
import time

import pytest

from src import dep_catalog as dc
from src.theme.base import _define_themes
from src.theme.manager import ThemeManager
from src.ui import pip_manager as pm

pytestmark = pytest.mark.usefixtures("tk_root")


class Cfg(dict):
    def get(self, key, default=None):
        return dict.get(self, key, default)


def _statuses(**states):
    out = []
    for dep in dc.CATALOG:
        if not dc.applies(dep, "linux"):
            continue
        out.append(dc.DepStatus(dep, states.get(dep.pkg, dc.OK), "9.9"))
    return out


@pytest.fixture
def panel(tk_root, monkeypatch):
    _define_themes()
    monkeypatch.setattr(pm, "_list_installed", lambda *_a, **_k: [])
    monkeypatch.setattr(pm, "_list_outdated", lambda *_a, **_k: [])
    monkeypatch.setattr(pm.PipManagerPanel, "_scan_venvs", lambda self: None)
    state = {"value": _statuses(pyinstaller=dc.MISSING, Pillow=dc.OUTDATED, **{"python-mpv": dc.BLOCKED})}
    monkeypatch.setattr(dc, "check_all", lambda *a, **k: state["value"])
    win = pm.PipManagerPanel(tk_root, ThemeManager("fluent_dark"), Cfg())
    win.pack()
    win._states = state
    yield win
    win.destroy()


def _wait(win, cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        win.update()
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def _texts(win):
    out = []

    def walk(widget):
        for child in widget.winfo_children():
            with contextlib.suppress(Exception):
                out.append(str(child.cget("text")))
            walk(child)

    walk(win._dep_inner)
    return out


def test_tab_lists_build_tools_with_their_state(panel):
    assert _wait(panel, lambda: any(t == "pyinstaller" for t in _texts(panel)))
    texts = _texts(panel)
    titles = [t.strip() for t in texts]
    assert "Compilar o Codis" in titles and "Desenvolver no Codis" in titles
    assert "Instalar" in texts and "Atualizar" in texts


def test_missing_native_library_explains_instead_of_offering_install(panel):
    assert _wait(panel, lambda: any("libmpv" in t for t in _texts(panel)))
    texts = _texts(panel)
    assert any(t.startswith("libmpv não encontrada") for t in texts)
    assert texts.count("Falta a biblioteca do sistema") >= 1


def test_summary_counts_only_ready_packages(panel):
    assert _wait(panel, lambda: "prontas" in panel._dep_summary.cget("text") and "Verificando" not in panel._dep_summary.cget("text"))
    ready, total = dc.summary(panel._dep_statuses)
    assert f"{ready} de {total} prontas" in panel._dep_summary.cget("text")


def test_common_install_never_includes_media_or_build_tools(panel, monkeypatch):
    _wait(panel, lambda: bool(panel._dep_statuses))
    captured = []
    monkeypatch.setattr(pm.messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(panel, "_install_packages", lambda specs: captured.append(specs))
    panel._states["value"] = _statuses(**{"python-mpv": dc.MISSING, "python-vlc": dc.MISSING, "pyinstaller": dc.MISSING, "Pillow": dc.MISSING})
    panel._dep_statuses = panel._states["value"]
    panel._install_common_missing()
    assert captured == [["Pillow>=10.0.0"]]


def test_build_profile_installs_pyinstaller(panel, monkeypatch):
    _wait(panel, lambda: bool(panel._dep_statuses))
    captured = []
    monkeypatch.setattr(pm.messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(panel, "_install_packages", lambda specs: captured.append(specs))
    panel._dep_statuses = _statuses(pyinstaller=dc.MISSING)
    panel._install_profile("build")
    assert captured == [["pyinstaller>=6.0"]]


def test_declining_the_confirmation_installs_nothing(panel, monkeypatch):
    _wait(panel, lambda: bool(panel._dep_statuses))
    called = []
    monkeypatch.setattr(pm.messagebox, "askyesno", lambda *a, **k: False)
    monkeypatch.setattr(panel, "_install_packages", lambda specs: called.append(specs))
    panel._install_profile("build")
    assert called == []


def test_nothing_to_install_is_reported_without_a_dialog(panel, monkeypatch):
    _wait(panel, lambda: bool(panel._dep_statuses))
    panel._dep_statuses = _statuses()
    monkeypatch.setattr(pm.messagebox, "askyesno", lambda *a, **k: pytest.fail("não deveria perguntar"))
    panel._install_profile("build")


def test_copy_report_puts_the_diagnosis_on_the_clipboard(panel):
    _wait(panel, lambda: bool(panel._dep_statuses))
    panel._copy_dep_report()
    text = panel.clipboard_get()
    assert "[Compilar o Codis]" in text and "pyinstaller" in text


def test_a_failing_check_does_not_break_the_tab(panel, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("falhou")

    monkeypatch.setattr(dc, "check_all", boom)
    panel._refresh_codis_deps()
    ok = _wait(panel, lambda: "0 de 0" in panel._dep_summary.cget("text"))
    assert ok, panel._dep_summary.cget("text")


def test_stale_results_are_discarded(panel):
    _wait(panel, lambda: bool(panel._dep_statuses))
    panel._refresh_codis_deps()
    first = panel._dep_generation
    panel._refresh_codis_deps()
    assert panel._dep_generation == first + 1
    assert _wait(panel, lambda: "Verificando" not in panel._dep_summary.cget("text"))
