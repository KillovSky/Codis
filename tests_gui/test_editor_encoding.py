"""Detecção e gravação de codificação no EditorPane: o arquivo volta ao disco como era."""

from __future__ import annotations

import pytest

from src.config import ConfigManager
from src.editor import pane as pane_module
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
    made = []

    def build(name=None, raw=None, **cfg_values):
        cfg = ConfigManager()
        cfg.set("insert_final_newline", False)
        cfg.set("trim_trailing_whitespace", False)
        for key, value in cfg_values.items():
            cfg.set(key, value)
        pane = EditorPane(
            tk_root, ThemeManager("fluent_dark"), cfg, LintManager(cfg), SnippetEngine(),
            on_change=lambda: None, on_cursor=lambda *_a: None, on_title=lambda *_a: None,
            on_copy=lambda *_a: None, idx=0,
        )
        pane.pack()
        made.append(pane)
        if name:
            path = tmp_path / name
            path.write_bytes(raw)
            assert pane.load(path)
        return pane

    yield build
    for pane in made:
        pane.destroy()


def _text(pane):
    return pane.text.get("1.0", "end-1c")


@pytest.mark.parametrize(
    "sample", ["s = '\U0001f600' + foo\n", "x = '\U0001f680'\n", "# \u00e7\u00e3o\nx = 1\n", "\u4e2d\u6587\n", "print('ok')\n"]
)
def test_short_utf8_files_are_never_mistaken_for_another_encoding(make_pane, sample):
    pane = make_pane("a.py", sample.encode("utf-8"))
    assert pane.encoding == "UTF-8" and _text(pane) == sample.rstrip("\n") + ("\n" if sample.endswith("\n") else "")


def test_utf8_with_emoji_round_trips_byte_for_byte(make_pane, tmp_path):
    raw = "s = '\U0001f600' + foo\n".encode()
    pane = make_pane("a.py", raw)
    pane.text.insert("end", "x")
    assert pane.save()
    assert (tmp_path / "a.py").read_bytes() == raw + b"x"


def test_windows_1252_file_is_saved_back_as_windows_1252(make_pane, tmp_path):
    raw = "caf\u00e9 a\u00e7\u00e3o \u2013 teste\n".encode("cp1252")
    pane = make_pane("legado.txt", raw)
    assert pane.encoding.replace("_", "-") in ("CP1252", "WINDOWS-1252", "ISO-8859-1", "LATIN-1") or pane._file_codec
    pane.text.insert("end", "fim")
    assert pane.save()
    saved = (tmp_path / "legado.txt").read_bytes()
    assert saved.startswith(raw.rstrip(b"\n")[:4])  # os acentos continuam em 1 byte
    assert b"\xc3" not in saved  # não virou UTF-8


def test_utf8_bom_is_kept(make_pane, tmp_path):
    raw = b"\xef\xbb\xbfprint(1)\n"
    pane = make_pane("bom.ps1", raw)
    assert pane.encoding == "UTF-8 BOM" and not _text(pane).startswith("\ufeff")
    pane.text.insert("end", "x")
    assert pane.save()
    assert (tmp_path / "bom.ps1").read_bytes() == raw + b"x"


def test_utf16_with_bom_round_trips(make_pane, tmp_path):
    raw = b"\xff\xfe" + "ol\u00e1 mundo\n".encode("utf-16-le")
    pane = make_pane("u16.txt", raw)
    assert _text(pane).startswith("ol\u00e1 mundo")
    pane.text.insert("end", "!")
    assert pane.save()
    assert (tmp_path / "u16.txt").read_bytes() == raw + "!".encode("utf-16-le")


def test_typing_an_unencodable_character_asks_before_converting(make_pane, tmp_path, monkeypatch):
    raw = "caf\u00e9\n".encode("cp1252")
    pane = make_pane("legado.txt", raw)
    asked = []
    monkeypatch.setattr(pane_module.messagebox, "askyesno", lambda *a, **k: asked.append(1) or False)
    pane.text.insert("end", "\U0001f600")
    assert pane.save() is False and asked == [1]
    assert (tmp_path / "legado.txt").read_bytes() == raw  # nada foi gravado
    monkeypatch.setattr(pane_module.messagebox, "askyesno", lambda *a, **k: True)
    assert pane.save() is True
    assert (tmp_path / "legado.txt").read_bytes().decode("utf-8").endswith("\U0001f600")
    assert pane.encoding == "UTF-8"


def test_new_file_uses_the_configured_default(make_pane, tmp_path):
    pane = make_pane(encoding="latin-1")
    pane.text.insert("1.0", "ol\u00e1")
    assert pane._encode_for_save("ol\u00e1") == "ol\u00e1".encode("latin-1")


def test_utf8_bom_option_in_settings_no_longer_breaks_saving(make_pane):
    pane = make_pane(encoding="utf-8-bom")
    assert pane._encode_for_save("ol\u00e1") == b"\xef\xbb\xbf" + "ol\u00e1".encode()


def test_unknown_configured_codec_is_a_clean_error(make_pane):
    pane = make_pane(encoding="codec-que-nao-existe")
    with pytest.raises(UnicodeError):
        pane._encode_for_save("x")


def test_binary_garbage_still_opens_without_raising(make_pane):
    pane = make_pane("lixo.bin", bytes(range(128, 256)) * 3)
    assert pane._file_codec  # alguma codificação foi escolhida


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("UTF-8", b"ol\xc3\xa1"),
        ("UTF-8-BOM", b"\xef\xbb\xbfol\xc3\xa1"),
        ("UTF-16", b"\xff\xfeo\x00l\x00\xe1\x00"),
        ("UTF-16-LE", b"o\x00l\x00\xe1\x00"),
        ("UTF-16-BE", b"\x00o\x00l\x00\xe1"),
        ("LATIN-1", b"ol\xe1"),
        ("CP1252", b"ol\xe1"),
    ],
)
def test_encoding_picker_really_changes_how_the_file_is_saved(make_pane, tmp_path, label, expected):
    pane = make_pane("a.txt", b"ola")
    pane.text.delete("1.0", "end")
    pane.text.insert("1.0", "ol\u00e1")
    assert pane.set_save_encoding(label)
    assert pane.save()
    assert (tmp_path / "a.txt").read_bytes() == expected


def test_encoding_picker_rejects_unknown_names(make_pane):
    pane = make_pane("a.txt", b"x")
    assert pane.set_save_encoding("KLINGON-9") is False
    assert pane.encoding == "UTF-8"


def test_choosing_a_codec_that_cannot_hold_the_text_asks_first(make_pane, tmp_path, monkeypatch):
    pane = make_pane("a.txt", "\u4e2d\u6587".encode())
    monkeypatch.setattr(pane_module.messagebox, "askyesno", lambda *a, **k: False)
    assert pane.set_save_encoding("LATIN-1")
    pane.text.insert("end", "!")
    assert pane.save() is False
    assert (tmp_path / "a.txt").read_bytes() == "\u4e2d\u6587".encode()
