"""Renomear um arquivo aberto atualiza a aba, e o próximo salvamento vai ao caminho novo."""

from __future__ import annotations

from pathlib import Path

import pytest

from src import _app_editor as ae
from src.config import ConfigManager
from src.editor.pane import EditorPane
from src.editor.snippets import SnippetEngine
from src.lint.manager import LintManager
from src.theme.base import _define_themes
from src.theme.manager import ThemeManager

pytestmark = pytest.mark.usefixtures("tk_root")


class Tabs:
    def __init__(self):
        self.calls = []

    def update_tab(self, idx, title, modified=False):
        self.calls.append((idx, title, modified))


class Host(ae._AppEditorMixin):
    def __init__(self, editors):
        self._editors = editors
        self._tabbar = Tabs()
        self.title_updates = 0

    def _update_title(self):
        self.title_updates += 1


@pytest.fixture
def panes(tk_root, tmp_path, monkeypatch):
    _define_themes()
    monkeypatch.setattr("src.ui.file_timeline.BACKUP_DIR", tmp_path / "backups")
    made = []

    def build(path):
        cfg = ConfigManager()
        cfg.set("insert_final_newline", False)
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


def test_save_after_rename_does_not_recreate_the_old_file(panes, tmp_path):
    old = tmp_path / "a.py"
    old.write_text("print(1)\n")
    pane = panes(old)
    new = tmp_path / "b.py"
    old.rename(new)
    host = Host([pane])
    host._on_tree_path_renamed(old, new)
    assert pane.path == new and host._tabbar.calls == [(0, "b.py", False)]
    pane.text.insert("end", "print(2)")
    assert pane.save()
    assert not old.exists()
    assert new.read_text().endswith("print(2)")


def test_renaming_the_extension_updates_the_language(panes, tmp_path):
    old = tmp_path / "a.py"
    old.write_text("x = 1\n")
    pane = panes(old)
    assert pane.lang == "python"
    new = tmp_path / "a.md"
    old.rename(new)
    Host([pane])._on_tree_path_renamed(old, new)
    assert pane.lang == "markdown"


def test_renaming_a_folder_moves_every_tab_inside_it(panes, tmp_path):
    folder = tmp_path / "src"
    folder.mkdir()
    (folder / "m.py").write_text("x")
    (tmp_path / "other.py").write_text("y")
    inside, outside = panes(folder / "m.py"), panes(tmp_path / "other.py")
    folder.rename(tmp_path / "lib")
    host = Host([inside, outside])
    host._on_tree_path_renamed(folder, tmp_path / "lib")
    assert inside.path == tmp_path / "lib" / "m.py"
    assert outside.path == tmp_path / "other.py"
    assert host._tabbar.calls == [(0, "m.py", False)]


def test_untitled_tabs_are_left_alone(panes, tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x")
    pane = panes(f)
    pane.path = None
    host = Host([pane])
    host._on_tree_path_renamed(Path(f), tmp_path / "b.py")
    assert pane.path is None and host._tabbar.calls == []
