"""Renomear símbolo (F6), quick fixes e edições do servidor com o EditorPane real."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from src import _app_lsp as al
from src.config import ConfigManager
from src.editor.pane import EditorPane
from src.editor.snippets import SnippetEngine
from src.lint.manager import LintManager
from src.lsp.protocol import Position, Range, TextEdit, WorkspaceEdit
from src.theme.base import _define_themes
from src.theme.manager import ThemeManager
from src.ui import thread_safe_tk as bridge

pytestmark = pytest.mark.usefixtures("tk_root")


@pytest.fixture(autouse=True)
def _thread_bridge(tk_root):
    """Como no app: chamadas de Tk vindas da thread do LSP são levadas à thread principal."""
    bridge.install(tk_root)
    yield
    bridge.uninstall()


def _d(sl, sc, el, ec, text):
    return {"range": {"start": {"line": sl, "character": sc}, "end": {"line": el, "character": ec}}, "newText": text}


def _uri(path: Path) -> str:
    return path.resolve().as_uri()


@pytest.fixture
def make_pane(tk_root, tmp_path, monkeypatch):
    _define_themes()
    monkeypatch.setattr("src.ui.file_timeline.BACKUP_DIR", tmp_path / "backups")
    made = []

    def build(name="a.py", content="foo(foo)\nbar = foo\n"):
        path = tmp_path / name
        path.write_text(content, encoding="utf-8")
        cfg = ConfigManager()
        pane = EditorPane(
            tk_root, ThemeManager("fluent_dark"), cfg, LintManager(cfg), SnippetEngine(),
            on_change=lambda: None, on_cursor=lambda *_a: None, on_title=lambda *_a: None,
            on_copy=lambda *_a: None, idx=0,
        )
        pane.pack()
        assert pane.load(path)
        made.append(pane)
        return pane

    yield build
    for pane in made:
        pane.destroy()


def _text(pane):
    return pane.text.get("1.0", "end-1c")


def test_two_edits_on_one_line_both_land_correctly(make_pane):
    pane = make_pane()
    pane.apply_lsp_edits([_d(0, 0, 0, 3, "renamed"), _d(0, 4, 0, 7, "renamed")])
    assert _text(pane).splitlines()[0] == "renamed(renamed)"


def test_edits_across_lines(make_pane):
    pane = make_pane()
    pane.apply_lsp_edits([_d(0, 0, 0, 3, "x"), _d(1, 6, 1, 9, "x")])
    assert _text(pane) == "x(foo)\nbar = x\n"


def test_edits_accept_protocol_objects(make_pane):
    pane = make_pane()
    pane.apply_lsp_edits([TextEdit(Range(Position(1, 6), Position(1, 9)), "valor")])
    assert _text(pane).splitlines()[1] == "bar = valor"


def test_columns_are_utf16_units(make_pane):
    pane = make_pane(content="s = '\U0001f600' + foo\n")
    # O emoji ocupa 2 unidades UTF-16 no LSP e 1 caractere no Tk: "foo" ocupa as colunas 11 a 14.
    pane.apply_lsp_edits([_d(0, 11, 0, 14, "bar")])
    assert _text(pane) == "s = '\U0001f600' + bar\n"


def test_a_whole_rename_is_one_undo_step(make_pane):
    pane = make_pane()
    before = _text(pane)
    pane.apply_lsp_edits([_d(0, 0, 0, 3, "novo"), _d(0, 4, 0, 7, "novo"), _d(1, 6, 1, 9, "novo")])
    assert _text(pane) != before
    pane.text.edit_undo()
    assert _text(pane) == before


def test_edit_past_the_end_of_the_file_does_not_raise(make_pane):
    pane = make_pane(content="x\n")
    pane.apply_lsp_edits([_d(0, 0, 99, 5, "ok")])
    assert _text(pane).startswith("ok")


def test_changes_mark_the_buffer_as_modified(make_pane, tk_root):
    pane = make_pane()
    assert not pane.modified
    pane.apply_lsp_edits([_d(0, 0, 0, 3, "x")])
    tk_root.update()
    assert pane.modified


def test_workspace_edit_applies_here_and_delegates_other_files(make_pane, tmp_path):
    pane = make_pane()
    other = tmp_path / "outro.py"
    other.write_text("foo\n")
    delegated = []
    pane.set_workspace_edit_callback(lambda path, edits: delegated.append((path, edits)) or True)
    changed = pane.apply_workspace_edit(
        {"changes": {_uri(pane.path): [_d(0, 0, 0, 3, "novo")], _uri(other): [_d(0, 0, 0, 3, "novo")]}}
    )
    assert changed == 2
    assert _text(pane).startswith("novo(foo)")
    assert [p for p, _e in delegated] == [other.resolve()]


def test_uri_with_spaces_and_accents_is_matched(make_pane, tmp_path):
    pane = make_pane(name="meu arquivo ação.py", content="foo\n")
    changed = pane.apply_workspace_edit({"changes": {_uri(pane.path): [_d(0, 0, 0, 3, "ok")]}})
    assert changed == 1 and _text(pane) == "ok\n"


def test_without_the_app_callback_only_this_file_changes(make_pane, tmp_path):
    pane = make_pane()
    assert pane.apply_workspace_edit({"changes": {_uri(tmp_path / "x.py"): [_d(0, 0, 0, 1, "z")]}}) == 0


def test_code_action_edit_is_applied(make_pane):
    pane = make_pane()
    action = type("A", (), {"edit": WorkspaceEdit(changes={_uri(pane.path): [TextEdit(Range(Position(0, 0), Position(0, 3)), "ok")]}), "command": None})()
    pane._apply_code_action(action)
    assert _text(pane).startswith("ok(foo)")


class FakeLsp:
    """Responde ao rename de outra thread, como o cliente LSP real faz."""

    def __init__(self, edit_for):
        self.edit_for = edit_for
        self.calls = []

    def rename(self, path, lang, line, col, new_name, callback):
        self.calls.append((path, line, col, new_name))
        threading.Thread(target=lambda: callback(self.edit_for(new_name)), daemon=True).start()


def _pump(root, cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        root.update()
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def test_f6_rename_applies_the_servers_workspace_edit(make_pane, tk_root, monkeypatch):
    from src.editor import _pane_lsp

    pane = make_pane()
    monkeypatch.setattr(_pane_lsp.simpledialog, "askstring", lambda *a, **k: "novo")
    mgr = FakeLsp(lambda name: WorkspaceEdit(changes={_uri(pane.path): [
        TextEdit(Range(Position(0, 0), Position(0, 3)), name),
        TextEdit(Range(Position(0, 4), Position(0, 7)), name),
        TextEdit(Range(Position(1, 6), Position(1, 9)), name),
    ]}))
    pane._lsp_mgr = mgr
    pane.text.mark_set("insert", "1.1")
    pane.lsp_rename_symbol()
    assert _pump(tk_root, lambda: _text(pane).startswith("novo(novo)"))
    assert _text(pane) == "novo(novo)\nbar = novo\n"
    assert mgr.calls and mgr.calls[0][3] == "novo"


def test_f6_with_no_result_changes_nothing(make_pane, tk_root, monkeypatch):
    from src.editor import _pane_lsp

    pane = make_pane()
    monkeypatch.setattr(_pane_lsp.simpledialog, "askstring", lambda *a, **k: "novo")
    pane._lsp_mgr = FakeLsp(lambda _n: None)
    before = _text(pane)
    pane.lsp_rename_symbol()
    tk_root.update()
    time.sleep(0.1)
    tk_root.update()
    assert _text(pane) == before


class AppHost(al._AppLspMixin):
    def __init__(self, root, editors):
        self._root = root
        self._editors = editors
        self.opened = []

        class Status:
            messages = []

            def notify(self, msg, level="info"):
                self.messages.append(msg)

        self._status = Status()

    def _find_editor_for_path(self, path):
        for i, e in enumerate(self._editors):
            if e.path and e.path.resolve() == Path(path).resolve():
                return i
        return None

    def _open_file(self, path):
        self.opened.append(path)


def test_app_opens_unopened_files_instead_of_skipping_them(make_pane, tmp_path, tk_root):
    pane = make_pane()
    other = tmp_path / "outro.py"
    other.write_text("foo\n")
    extra = make_pane(name="outro.py", content="foo\n")  # simula a aba que o app abriria
    host = AppHost(tk_root, [pane])

    def open_file(path):
        host._editors.append(extra)

    host._open_file = open_file
    edit = {"changes": {_uri(pane.path): [_d(0, 0, 0, 3, "novo")], _uri(other): [_d(0, 0, 0, 3, "novo")]}}
    assert host._apply_workspace_edit(edit) == 2
    assert _text(pane).startswith("novo") and _text(extra) == "novo\n"
    assert host._status.messages and "2" in host._status.messages[0]
    assert other.read_text() == "foo\n"  # nada vai ao disco até o usuário salvar


def test_app_does_not_open_huge_or_missing_files(make_pane, tmp_path, tk_root, monkeypatch):
    host = AppHost(tk_root, [])
    assert host._apply_edits_to_path(tmp_path / "nao_existe.py", [_d(0, 0, 0, 1, "x")]) is False
    big = tmp_path / "grande.txt"
    big.write_text("x")
    monkeypatch.setattr(al, "_MAX_EDIT_OPEN_BYTES", 0)
    assert host._apply_edits_to_path(big, [_d(0, 0, 0, 1, "x")]) is False
    assert host.opened == []


def test_server_initiated_edit_is_applied_on_the_ui_thread(make_pane, tk_root):
    pane = make_pane()
    host = AppHost(tk_root, [pane])
    edit = WorkspaceEdit(changes={_uri(pane.path): [TextEdit(Range(Position(0, 0), Position(0, 3)), "ok")]})
    threading.Thread(target=lambda: host._on_lsp_apply_edit(edit), daemon=True).start()
    assert _pump(tk_root, lambda: _text(pane).startswith("ok(foo)"))


def test_column_conversion_covers_both_tk_builds(make_pane):
    pane = make_pane(content="a\U0001f600b\n")
    # Build que conta o emoji como 2 posições de índice: o índice é a própria coluna UTF-16.
    assert pane._lsp_col(1, 3, True) == 3
    # Build que conta 1 posição: converte descontando a unidade extra do emoji.
    assert pane._lsp_col(1, 3, False) == 2
    assert pane._lsp_col(1, -5, True) == 0
    assert isinstance(pane._tk_indexes_in_utf16(), bool)
