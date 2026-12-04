"""Recuperação de alterações não salvas com Tkinter real: cópias, queda simulada e restauração."""

from __future__ import annotations

import os
import time
import tkinter as tk
from pathlib import Path

import pytest

from src import _app_recovery as ar
from src import recovery as rc
from src.theme.base import _define_themes
from src.theme.manager import ThemeManager
from src.ui.recovery_dialog import RecoveryDialog

pytestmark = pytest.mark.usefixtures("tk_root")


class Cfg(dict):
    def get(self, key, default=None):
        return dict.get(self, key, default)


class FakeEditor:
    def __init__(self, root, text="", path=None, modified=True):
        self.text = tk.Text(root)
        self.text.insert("1.0", text)
        self.path = Path(path) if path else None
        self.modified = modified


class Status:
    def __init__(self):
        self.messages = []

    def notify(self, msg, level="info"):
        self.messages.append(msg)


class Tabs:
    def __init__(self):
        self.titles = {}

    def update_tab(self, idx, title, modified=False):
        self.titles[idx] = (title, modified)


class Host(ar._AppRecoveryMixin):
    def __init__(self, root, cfg=None):
        _define_themes()
        self._root = root
        self._cfg = cfg if cfg is not None else Cfg()
        self._editors: list[FakeEditor] = []
        self._tabbar = Tabs()
        self._status = Status()
        self._tmgr = ThemeManager("fluent_dark")
        self.opened = []

    def _create_editor(self, path=None):
        editor = FakeEditor(self._root, "", path, modified=False)
        self._editors.append(editor)
        return editor

    def _open_file(self, path):
        existing = self._find_editor_for_path(path)
        if existing is None:
            editor = self._create_editor(path)
            editor.text.insert("1.0", Path(path).read_text(encoding="utf-8"))
        self.opened.append(path)

    def _find_editor_for_path(self, path):
        for i, e in enumerate(self._editors):
            if e.path and e.path.resolve() == Path(path).resolve():
                return i
        return None


@pytest.fixture
def env(tk_root, tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "RECOVERY_DIR", tmp_path / "recovery")
    monkeypatch.setattr(rc, "pid_alive", lambda _pid: False)
    hosts = []

    def make(cfg=None):
        host = Host(tk_root, cfg)
        hosts.append(host)
        return host

    yield make, tmp_path
    for host in hosts:
        host._recovery_end() if host._recovery else None
        for e in host._editors:
            e.text.destroy()


def _wait_writer(host):
    if host._recovery_writer:
        host._recovery_writer.join(timeout=5)


def test_only_modified_buffers_are_collected(env, tk_root):
    make, tmp = env
    host = make()
    saved = tmp / "saved.py"
    saved.write_text("x")
    host._editors = [
        FakeEditor(tk_root, "limpo", saved, modified=False),
        FakeEditor(tk_root, "mudou", saved),
        FakeEditor(tk_root, "   \n", None),
        FakeEditor(tk_root, "rascunho", None),
    ]
    snaps = host._recovery_collect()
    assert [s.text for s in snaps] == ["mudou", "rascunho"]
    assert snaps[0].disk_mtime is not None and snaps[0].path == str(saved)
    assert snaps[1].path is None and snaps[1].key.startswith("untitled:")


def test_a_crash_is_recovered_on_the_next_start(env, tk_root):
    make, tmp = env
    doc = tmp / "doc.py"
    doc.write_text("original")
    first = make()
    first._recovery_start()
    first._editors = [FakeEditor(tk_root, "editado e nunca salvo", doc), FakeEditor(tk_root, "nota rápida", None)]
    first._recovery_tick()
    _wait_writer(first)
    # Simula a queda: a sessão fica no disco, sem chamar _recovery_end.
    first._root.after_cancel(first._recovery_job)
    first._recovery = None

    second = make()
    second._recovery_start()
    assert len(second._recovery_orphans) == 1
    snaps = list(second._recovery_orphans[0].snapshots)
    assert second._recovery_restore(snaps) == 2
    texts = {(e.path.name if e.path else None): e.text.get("1.0", "end-1c") for e in second._editors}
    assert texts == {"doc.py": "editado e nunca salvo", None: "nota rápida"}
    assert all(e.modified for e in second._editors)
    assert doc.read_text() == "original"  # o arquivo em disco só muda quando o usuário salvar


def test_a_file_changed_on_disk_opens_as_a_copy(env, tk_root):
    make, tmp = env
    doc = tmp / "doc.py"
    doc.write_text("v1")
    snap = rc.Snapshot("doc", "doc.py", "minha versão", str(doc), disk_mtime=doc.stat().st_mtime)
    doc.write_text("v2 de outra ferramenta")
    os.utime(doc, (time.time() + 120, time.time() + 120))
    host = make()
    host._recovery_start()
    assert host._recovery_restore([snap]) == 1
    (editor,) = host._editors
    assert editor.path is None  # não tocou no arquivo existente
    assert editor.text.get("1.0", "end-1c") == "minha versão"
    assert host._tabbar.titles[0][0] == "doc.py (recuperado)"
    assert doc.read_text() == "v2 de outra ferramenta"


def test_a_deleted_file_opens_as_a_copy(env):
    make, tmp = env
    snap = rc.Snapshot("gone", "gone.py", "conteudo", str(tmp / "gone.py"), disk_mtime=1.0)
    host = make()
    assert host._recovery_restore([snap]) == 1
    assert host._editors[0].path is None


def test_clean_exit_removes_the_session(env, tk_root):
    make, tmp = env
    host = make()
    host._recovery_start()
    host._editors = [FakeEditor(tk_root, "texto", None)]
    host._recovery_tick()
    _wait_writer(host)
    session = host._recovery.session_dir
    assert session.exists()
    host._recovery_end()
    assert not session.exists()
    assert host._recovery is None
    host._recovery_tick()  # depois de encerrar, o laço para sozinho
    assert host._recovery_job is None


def test_saving_a_file_drops_its_copy(env, tk_root):
    make, tmp = env
    host = make()
    host._recovery_start()
    editor = FakeEditor(tk_root, "pendente", tmp / "a.py")
    host._editors = [editor]
    host._recovery_tick()
    _wait_writer(host)
    assert len(list(host._recovery.session_dir.glob("*.json"))) == 2  # sessão + 1 cópia
    editor.modified = False
    host._recovery_tick()
    _wait_writer(host)
    assert len(list(host._recovery.session_dir.glob("*.json"))) == 1


def test_disabled_in_settings_creates_nothing(env):
    make, tmp = env
    host = make(Cfg(recovery_enabled=False))
    host._recovery_start()
    assert host._recovery is None and not (tmp / "recovery").exists()
    host._recovery_tick()
    host._recovery_end()


def test_interval_has_a_floor(env):
    make, _ = env
    host = make(Cfg(recovery_interval=0))
    scheduled = []
    host._root = type("R", (), {"after": lambda s, ms, fn: scheduled.append(ms) or "id", "after_cancel": lambda s, j: None})()
    host._recovery_start()
    assert scheduled == [20_000]  # 0 cai no padrão; valores baixos nunca passam de 5 s
    host._cfg["recovery_interval"] = 1
    host._schedule_recovery_tick()
    assert scheduled[-1] == 5_000
    host._recovery_end()


def _dialog(tk_root, orphans, **cbs):
    _define_themes()
    return RecoveryDialog(tk_root, ThemeManager("fluent_dark"), orphans, cbs.get("restore", lambda s: None), cbs.get("discard", lambda: None))


def _orphan(*snaps):
    return rc.Orphan("1-1", 1_700_000_000.0, tuple(snaps))


def _buttons(win):
    found = {}

    def walk(w):
        for c in w.winfo_children():
            if isinstance(c, tk.Button):
                found[c.cget("text")] = c
            walk(c)

    walk(win)
    return found


def test_dialog_restores_only_the_checked_files(tk_root):
    got = []
    snaps = (rc.Snapshot("a", "a.py", "A"), rc.Snapshot("b", "b.py", "B"))
    win = _dialog(tk_root, [_orphan(*snaps)], restore=got.append)
    win._checks[1][0].set(False)
    win.update()
    _buttons(win)["Restaurar selecionados"].invoke()
    assert [s.key for s in got[0]] == ["a"]


def test_dialog_discard_and_later(tk_root):
    calls = []
    snap = rc.Snapshot("a", "a.py", "A")
    win = _dialog(tk_root, [_orphan(snap)], discard=lambda: calls.append("discard"))
    win.update()
    _buttons(win)["Descartar tudo"].invoke()
    assert calls == ["discard"]
    later = _dialog(tk_root, [_orphan(snap)], discard=lambda: calls.append("wrong"))
    later.update()
    _buttons(later)["Agora não"].invoke()
    assert calls == ["discard"]


def test_offer_flow_restores_and_forgets_the_old_session(env, tk_root):
    make, tmp = env
    crashed = rc.RecoveryStore(tmp / "recovery", pid=7777, alive=lambda _p: False)
    crashed.begin()
    crashed.sync([rc.Snapshot("untitled:1", "sem nome", "texto salvo pelo recovery")])
    host = make()
    host._recovery_start()
    host._recovery_offer()
    dialogs = [w for w in tk_root.winfo_children() if isinstance(w, RecoveryDialog)]
    assert len(dialogs) == 1
    dialogs[0].update()
    _buttons(dialogs[0])["Restaurar selecionados"].invoke()
    assert host._editors[0].text.get("1.0", "end-1c") == "texto salvo pelo recovery"
    assert "1" in host._status.messages[0]
    assert not crashed.session_dir.exists()
    assert host._recovery_orphans == []


def test_leaving_after_a_failed_save_keeps_the_copies(env, tk_root):
    make, tmp = env
    host = make()
    host._recovery_start()
    host._editors = [FakeEditor(tk_root, "ultima palavra", tmp / "a.py")]
    session = host._recovery.session_dir
    host._recovery_end(keep=True)  # nenhuma rodada de cópia tinha ocorrido ainda
    assert host._recovery is None and session.exists()
    later = make()
    later._recovery_start()
    (orphan,) = later._recovery_orphans
    assert orphan.snapshots[0].text == "ultima palavra"
