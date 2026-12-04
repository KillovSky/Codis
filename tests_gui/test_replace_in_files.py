"""Substituir em arquivos: bytes, finais de linha, codificação, texto literal e desfazer."""

from __future__ import annotations

import os
import stat
import sys

import pytest

from src.config import ConfigManager
from src.theme.base import _define_themes
from src.theme.manager import ThemeManager
from src.ui import find_in_files as fif

pytestmark = pytest.mark.usefixtures("tk_root")


@pytest.fixture
def panel(tk_root, tmp_path, monkeypatch):
    _define_themes()
    widget = fif.FindInFilesPanel(
        tk_root, ThemeManager("fluent_dark"), ConfigManager(),
        get_root=lambda: tmp_path, get_editor=lambda: None, on_open=lambda *_a: None,
    )
    widget.pack()
    captured = {}
    monkeypatch.setattr(widget, "_show_replace_preview", lambda previews, pat, repl: captured.update(previews=previews))
    monkeypatch.setattr(widget, "_start", lambda: None)
    widget._captured = captured
    yield widget
    widget.destroy()


def _run(panel, files, query, repl, regex=False):
    panel._q_var.set(query)
    panel._r_var.set(repl)
    panel._re_var.set(regex)
    panel._case_var.set(True)
    panel._result_map = {str(i): (f, 1) for i, f in enumerate(files)}
    panel._captured.clear()
    panel._replace_all()
    return panel._captured.get("previews", [])


def _apply(panel, previews):
    undo, total, errors = panel._apply_replacements(previews)
    panel._replace_undo_stack.append(undo)
    return total, errors


def test_crlf_files_keep_crlf(panel, tmp_path):
    f = tmp_path / "w.txt"
    f.write_bytes(b"foo\r\nbar foo\r\n")
    previews = _run(panel, [f], "foo", "baz")
    _apply(panel, previews)
    assert f.read_bytes() == b"baz\r\nbar baz\r\n"


def test_lf_files_stay_lf(panel, tmp_path):
    f = tmp_path / "u.txt"
    f.write_bytes(b"foo\nfoo\n")
    _apply(panel, _run(panel, [f], "foo", "x"))
    assert f.read_bytes() == b"x\nx\n"


def test_latin1_files_are_skipped_not_corrupted(panel, tmp_path):
    legacy = tmp_path / "legado.txt"
    legacy.write_bytes("foo caf\u00e9\n".encode("latin-1"))
    good = tmp_path / "ok.txt"
    good.write_text("foo\n", encoding="utf-8")
    previews = _run(panel, [legacy, good], "foo", "bar")
    assert [p["path"] for p in previews] == [good]
    assert legacy.read_bytes() == "foo caf\u00e9\n".encode("latin-1")  # intacto
    assert "1" in panel._status_var.get() if hasattr(panel, "_status_var") else True


def test_binary_files_are_skipped(panel, tmp_path):
    binary = tmp_path / "b.bin"
    binary.write_bytes(b"\x00foo\x00\xff")
    assert _run(panel, [binary], "foo", "bar") == []
    assert binary.read_bytes() == b"\x00foo\x00\xff"


def test_plain_text_replacement_is_literal(panel, tmp_path):
    f = tmp_path / "p.txt"
    f.write_text("caminho=X\n", encoding="utf-8")
    _apply(panel, _run(panel, [f], "X", "C:\\temp\\new\\1"))
    assert f.read_text(encoding="utf-8") == "caminho=C:\\temp\\new\\1\n"


def test_regex_mode_still_expands_groups(panel, tmp_path):
    f = tmp_path / "r.txt"
    f.write_text("nome: ana\n", encoding="utf-8")
    _apply(panel, _run(panel, [f], r"nome: (\w+)", r"user=\1", regex=True))
    assert f.read_text(encoding="utf-8") == "user=ana\n"


def test_invalid_regex_template_is_reported_not_raised(panel, tmp_path):
    f = tmp_path / "r.txt"
    f.write_text("abc\n", encoding="utf-8")
    assert _run(panel, [f], "abc", r"\9", regex=True) == []
    assert f.read_text(encoding="utf-8") == "abc\n"


def test_undo_restores_the_exact_bytes(panel, tmp_path):
    f = tmp_path / "w.txt"
    original = b"\xef\xbb\xbffoo\r\nbar\r\n"
    f.write_bytes(original)
    _apply(panel, _run(panel, [f], "foo", "baz"))
    assert f.read_bytes() != original
    panel._undo_last_replace()
    assert f.read_bytes() == original


@pytest.mark.skipif(sys.platform == "win32", reason="modo POSIX")
def test_replacing_keeps_the_executable_bit(panel, tmp_path):
    script = tmp_path / "run.sh"
    script.write_bytes(b"#!/bin/sh\necho foo\n")
    script.chmod(0o755)
    _apply(panel, _run(panel, [script], "foo", "bar"))
    assert stat.S_IMODE(os.stat(script).st_mode) == 0o755
    panel._undo_last_replace()
    assert stat.S_IMODE(os.stat(script).st_mode) == 0o755


def test_files_without_real_changes_are_not_offered(panel, tmp_path):
    f = tmp_path / "same.txt"
    f.write_text("foo\n", encoding="utf-8")
    assert _run(panel, [f], "foo", "foo") == []
