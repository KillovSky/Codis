"""Salvar pelo EditorPane real: modo do arquivo, finais de linha e links simbólicos."""

from __future__ import annotations

import os
import stat
import sys

import pytest

from src.config import ConfigManager
from src.editor.pane import EditorPane
from src.editor.snippets import SnippetEngine
from src.lint.manager import LintManager
from src.theme.base import _define_themes
from src.theme.manager import ThemeManager

pytestmark = pytest.mark.usefixtures("tk_root")


@pytest.fixture
def make_pane(tk_root, tmp_path, monkeypatch):
    _define_themes()
    monkeypatch.setattr("src.ui.file_timeline.BACKUP_DIR", tmp_path / "backups")
    panes = []

    def build(path):
        cfg = ConfigManager()
        cfg.set("trim_trailing_whitespace", False)
        cfg.set("insert_final_newline", False)
        pane = EditorPane(
            tk_root, ThemeManager("fluent_dark"), cfg, LintManager(cfg), SnippetEngine(),
            on_change=lambda: None, on_cursor=lambda *_a: None, on_title=lambda *_a: None,
            on_copy=lambda *_a: None, idx=0,
        )
        pane.pack()
        assert pane.load(path)
        tk_root.update()
        panes.append(pane)
        return pane

    yield build
    for pane in panes:
        pane.destroy()


@pytest.mark.skipif(sys.platform == "win32", reason="modo POSIX")
def test_saving_a_script_keeps_it_executable(make_pane, tmp_path):
    script = tmp_path / "run.sh"
    script.write_bytes(b"#!/bin/sh\necho 1\n")
    script.chmod(0o755)
    pane = make_pane(script)
    pane.text.insert("end", "echo 2")
    assert pane.save()
    assert stat.S_IMODE(script.stat().st_mode) == 0o755
    assert b"echo 2" in script.read_bytes()


def test_crlf_files_are_saved_with_crlf_and_nothing_else(make_pane, tmp_path):
    doc = tmp_path / "win.txt"
    doc.write_bytes(b"a\r\nb\r\n")
    pane = make_pane(doc)
    pane.text.insert("end", "c")
    assert pane.save()
    assert doc.read_bytes() == b"a\r\nb\r\nc"


def test_lf_files_stay_lf(make_pane, tmp_path):
    doc = tmp_path / "unix.txt"
    doc.write_bytes(b"a\nb\n")
    pane = make_pane(doc)
    pane.text.insert("end", "c")
    assert pane.save()
    assert doc.read_bytes() == b"a\nb\nc"


@pytest.mark.skipif(sys.platform == "win32", reason="links POSIX")
def test_saving_through_a_symlink_keeps_the_link(make_pane, tmp_path):
    real = tmp_path / "real.txt"
    real.write_bytes(b"x\n")
    link = tmp_path / "link.txt"
    os.symlink(real, link)
    pane = make_pane(link)
    pane.text.insert("end", "y")
    assert pane.save()
    assert link.is_symlink() and real.read_bytes() == b"x\ny"
