"""Renomear, mover e copiar no explorador de arquivos, com Tkinter real."""

from __future__ import annotations

import pytest

from src.config import ConfigManager
from src.theme.base import _define_themes
from src.theme.manager import ThemeManager
from src.ui import file_tree as ft

pytestmark = pytest.mark.usefixtures("tk_root")


class Msgs:
    def __init__(self):
        self.errors = []
        self.answer = False
        self.asked = 0

    def showerror(self, title, message, **_kw):
        self.errors.append(message)

    def askyesno(self, *_a, **_kw):
        self.asked += 1
        return self.answer


@pytest.fixture
def tree(tk_root, tmp_path, monkeypatch):
    _define_themes()
    msgs = Msgs()
    monkeypatch.setattr(ft.messagebox, "showerror", msgs.showerror)
    monkeypatch.setattr(ft.messagebox, "askyesno", msgs.askyesno)
    renamed = []
    cfg = ConfigManager()
    widget = ft.FileTree(
        tk_root, ThemeManager("fluent_dark"), cfg, on_open=lambda _p: None,
        on_renamed=lambda old, new: renamed.append((old, new)),
    )
    widget.pack()
    widget.set_root(tmp_path)
    tk_root.update()
    yield widget, tmp_path, msgs, renamed
    widget.destroy()


def _ask(monkeypatch, value):
    monkeypatch.setattr(ft.simpledialog, "askstring", lambda *a, **k: value)


def test_rename_moves_the_file_and_reports_it(tree, monkeypatch):
    widget, tmp, _msgs, renamed = tree
    f = tmp / "a.py"
    f.write_text("x")
    _ask(monkeypatch, "b.py")
    widget._rename(f)
    assert not f.exists() and (tmp / "b.py").read_text() == "x"
    assert renamed == [(f, tmp / "b.py")]


def test_rename_never_overwrites_an_existing_file(tree, monkeypatch):
    widget, tmp, msgs, renamed = tree
    (tmp / "a.py").write_text("a")
    (tmp / "b.py").write_text("b")
    _ask(monkeypatch, "b.py")
    widget._rename(tmp / "a.py")
    assert (tmp / "a.py").read_text() == "a" and (tmp / "b.py").read_text() == "b"
    assert renamed == [] and len(msgs.errors) == 1 and "b.py" in msgs.errors[0]


@pytest.mark.parametrize("bad", ["../fora.py", "sub/x.py", "..", ""])
def test_rename_rejects_names_that_escape_the_folder(tree, monkeypatch, bad):
    widget, tmp, msgs, renamed = tree
    f = tmp / "a.py"
    f.write_text("x")
    _ask(monkeypatch, bad)
    widget._rename(f)
    assert f.exists() and renamed == []
    assert not (tmp.parent / "fora.py").exists()


def test_cancelled_rename_does_nothing(tree, monkeypatch):
    widget, tmp, msgs, renamed = tree
    f = tmp / "a.py"
    f.write_text("x")
    _ask(monkeypatch, None)
    widget._rename(f)
    assert f.exists() and renamed == [] and msgs.errors == []


def test_rename_a_folder_reports_the_folder(tree, monkeypatch):
    widget, tmp, _m, renamed = tree
    d = tmp / "src"
    d.mkdir()
    (d / "m.py").write_text("x")
    _ask(monkeypatch, "lib")
    widget._rename(d)
    assert (tmp / "lib" / "m.py").exists() and renamed == [(d, tmp / "lib")]


def _paste(widget, mode, src, dest_dir):
    widget._clipboard_data = (mode, [src])
    widget._get_target_directory = lambda: dest_dir
    widget._paste()


def test_move_does_not_replace_without_asking(tree):
    widget, tmp, msgs, renamed = tree
    (tmp / "dest").mkdir()
    (tmp / "a.txt").write_text("novo")
    (tmp / "dest" / "a.txt").write_text("antigo")
    _paste(widget, "cut", tmp / "a.txt", tmp / "dest")
    assert msgs.asked == 1 and (tmp / "dest" / "a.txt").read_text() == "antigo" and (tmp / "a.txt").exists()
    assert renamed == []


def test_move_replaces_after_confirmation(tree):
    widget, tmp, msgs, renamed = tree
    msgs.answer = True
    (tmp / "dest").mkdir()
    (tmp / "a.txt").write_text("novo")
    (tmp / "dest" / "a.txt").write_text("antigo")
    _paste(widget, "cut", tmp / "a.txt", tmp / "dest")
    assert (tmp / "dest" / "a.txt").read_text() == "novo" and not (tmp / "a.txt").exists()
    assert renamed == [(tmp / "a.txt", tmp / "dest" / "a.txt")]


def test_a_moved_item_cannot_be_pasted_twice(tree):
    widget, tmp, msgs, _r = tree
    (tmp / "dest").mkdir()
    (tmp / "a.txt").write_text("x")
    _paste(widget, "cut", tmp / "a.txt", tmp / "dest")
    assert widget._clipboard_data is None
    widget._paste()
    assert msgs.errors == []


def test_copy_into_the_same_folder_creates_a_copy(tree):
    widget, tmp, msgs, _r = tree
    (tmp / "a.py").write_text("x")
    _paste(widget, "copy", tmp / "a.py", tmp)
    assert (tmp / "a copy.py").read_text() == "x" and msgs.errors == []
    _paste(widget, "copy", tmp / "a.py", tmp)
    assert (tmp / "a copy 2.py").exists()


def test_copy_onto_an_existing_file_asks_first(tree):
    widget, tmp, msgs, _r = tree
    (tmp / "dest").mkdir()
    (tmp / "a.txt").write_text("novo")
    (tmp / "dest" / "a.txt").write_text("antigo")
    _paste(widget, "copy", tmp / "a.txt", tmp / "dest")
    assert (tmp / "dest" / "a.txt").read_text() == "antigo" and msgs.asked == 1
    msgs.answer = True
    _paste(widget, "copy", tmp / "a.txt", tmp / "dest")
    assert (tmp / "dest" / "a.txt").read_text() == "novo"


def test_moving_a_folder_onto_an_existing_one_is_refused(tree):
    widget, tmp, msgs, renamed = tree
    (tmp / "a").mkdir()
    (tmp / "dest" / "a").mkdir(parents=True)
    _paste(widget, "cut", tmp / "a", tmp / "dest")
    assert (tmp / "a").exists() and renamed == [] and len(msgs.errors) == 1
