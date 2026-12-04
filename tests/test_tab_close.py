"""Fechar abas sem perder texto nem travar, e reativar a aba certa ao restaurar a sessão."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src import _app_editor as ae
from src import _app_tools as at


class Pane:
    def __init__(self, path=None, modified=False, save_ok=True):
        self.path = Path(path) if path else None
        self.modified = modified
        self.save_ok = save_ok
        self.saved = 0

    def save(self):
        self.saved += 1
        return self.save_ok

    def pack_forget(self):
        pass

    def destroy(self):
        pass


def _host(*panes):
    host = MagicMock()
    host._editors = list(panes)
    host._active_idx = 0
    host._closed_tabs = []
    host._lsp_mgr = None
    host._kui = None
    host._tabbar.remove_tab.side_effect = lambda i: None
    host._close_tab = lambda idx: ae._AppEditorMixin._close_tab(host, idx)
    return host


def _answer(monkeypatch, value):
    monkeypatch.setattr(ae.messagebox, "askyesnocancel", lambda *a, **k: value, raising=False)


def test_cancelled_save_as_keeps_the_tab_and_its_text(monkeypatch):
    pane = Pane(None, modified=True, save_ok=False)  # "Salvar como" cancelado
    host = _host(pane)
    _answer(monkeypatch, True)
    assert ae._AppEditorMixin._close_tab(host, 0) is False
    assert host._editors == [pane] and pane.saved == 1


def test_failed_write_keeps_the_tab(monkeypatch):
    pane = Pane("/p/a.py", modified=True, save_ok=False)
    host = _host(pane)
    _answer(monkeypatch, True)
    assert ae._AppEditorMixin._close_tab(host, 0) is False
    assert host._editors == [pane]


def test_save_then_close(monkeypatch):
    pane = Pane("/p/a.py", modified=True)
    host = _host(pane)
    _answer(monkeypatch, True)
    assert ae._AppEditorMixin._close_tab(host, 0) is True
    assert host._editors == [] and pane.saved == 1


def test_discard_closes_without_saving(monkeypatch):
    pane = Pane("/p/a.py", modified=True)
    host = _host(pane)
    _answer(monkeypatch, False)
    assert ae._AppEditorMixin._close_tab(host, 0) is True
    assert pane.saved == 0 and host._editors == []


def test_cancel_keeps_the_tab(monkeypatch):
    pane = Pane("/p/a.py", modified=True)
    host = _host(pane)
    _answer(monkeypatch, None)
    assert ae._AppEditorMixin._close_tab(host, 0) is False
    assert host._editors == [pane]


def test_unmodified_tab_closes_without_asking(monkeypatch):
    host = _host(Pane("/p/a.py"))
    monkeypatch.setattr(ae.messagebox, "askyesnocancel", lambda *a, **k: pytest.fail("não deveria perguntar"), raising=False)
    assert ae._AppEditorMixin._close_tab(host, 0) is True


def test_invalid_index_is_not_a_close():
    assert ae._AppEditorMixin._close_tab(_host(Pane()), 5) is False


def test_close_all_stops_when_the_user_cancels(monkeypatch):
    clean, dirty, other = Pane("/p/a.py"), Pane("/p/b.py", modified=True), Pane("/p/c.py")
    host = _host(clean, dirty, other)
    asked = []

    def ask(*_a, **_k):
        asked.append(1)
        return None

    monkeypatch.setattr(ae.messagebox, "askyesnocancel", ask, raising=False)
    ae._AppEditorMixin._close_all_tabs(host)  # antes: perguntava para sempre
    assert asked == [1]
    assert host._editors == [dirty, other]


def test_close_all_closes_everything_when_nothing_blocks():
    host = _host(Pane("/p/a.py"), Pane("/p/b.py"))
    ae._AppEditorMixin._close_all_tabs(host)
    assert host._editors == []


def _session_host(files, active_idx=0):
    host = MagicMock()
    host._editors = [Pane(f) for f in files]
    host._active_idx = active_idx
    host._find_editor_for_path = lambda p: next(
        (i for i, e in enumerate(host._editors) if e.path and e.path == Path(p)), None
    )
    host._active_session_file = lambda: at._AppToolsMixin._active_session_file(host)
    return host


def test_session_remembers_the_active_file_by_name():
    host = _session_host(["/p/a.py", None, "/p/c.py"], active_idx=2)
    assert at._AppToolsMixin._active_session_file(host) == str(Path("/p/c.py"))
    host._active_idx = 1  # aba sem nome
    assert at._AppToolsMixin._active_session_file(host) is None


def test_restore_picks_the_saved_file_even_if_positions_shifted():
    host = _session_host(["/p/b.py", "/p/c.py"])  # a.py sumiu, as posições deslocaram
    session = {"files": ["/p/a.py", "/p/b.py", "/p/c.py"], "active_tab": 2, "active_file": "/p/c.py"}
    assert at._AppToolsMixin._session_active_index(host, session) == 1


def test_restore_falls_back_to_the_first_tab_when_the_active_file_is_gone():
    host = _session_host(["/p/b.py"])
    session = {"active_tab": 1, "active_file": "/p/sumiu.py"}
    assert at._AppToolsMixin._session_active_index(host, session) == 0


def test_old_sessions_without_active_file_still_use_the_index():
    host = _session_host(["/p/a.py", "/p/b.py", "/p/c.py"])
    assert at._AppToolsMixin._session_active_index(host, {"active_tab": 2}) == 2
    assert at._AppToolsMixin._session_active_index(host, {"active_tab": 9}) == 0
    assert at._AppToolsMixin._session_active_index(_session_host([]), {"active_tab": 0}) is None


def _exit_host(*panes, mode="save"):
    host = MagicMock()
    host._editors = list(panes)
    host._cfg.get = lambda key, default=None: mode if key == "exit_save_mode" else default
    return host


def test_exit_after_a_failed_save_asks_and_remembers_to_keep_the_copies(monkeypatch):
    host = _exit_host(Pane("/p/a.py", modified=True, save_ok=False))
    monkeypatch.setattr(at.messagebox, "askyesno", lambda *a, **k: True)
    assert at._AppToolsMixin._resolve_unsaved(host) is True
    assert host._keep_recovery_on_exit is True


def test_exit_can_be_called_off_after_a_failed_save(monkeypatch):
    host = _exit_host(Pane("/p/a.py", modified=True, save_ok=False))
    monkeypatch.setattr(at.messagebox, "askyesno", lambda *a, **k: False)
    assert at._AppToolsMixin._resolve_unsaved(host) is False
    assert host._keep_recovery_on_exit is False


def test_exit_after_a_good_save_needs_no_special_handling():
    host = _exit_host(Pane("/p/a.py", modified=True))
    assert at._AppToolsMixin._resolve_unsaved(host) is True
