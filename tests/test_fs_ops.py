"""Nomes e caminhos do explorador: validação, remapeamento de abas e cópias na mesma pasta."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from src import fs_ops


def test_valid_name(tmp_path):
    assert fs_ops.check_new_name("novo.py", tmp_path) == fs_ops.OK


@pytest.mark.parametrize("name", ["", "   ", ".", "..", "a/b", "../fora", "a\\b", "x\x00y"])
def test_rejected_names(tmp_path, name):
    assert fs_ops.check_new_name(name, tmp_path) in (fs_ops.EMPTY, fs_ops.INVALID)


def test_existing_name_is_refused(tmp_path):
    (tmp_path / "a.py").write_text("x")
    (tmp_path / "b.py").write_text("y")
    assert fs_ops.check_new_name("a.py", tmp_path, current="b.py") == fs_ops.EXISTS


def test_dangling_symlink_counts_as_existing(tmp_path):
    if sys.platform == "win32":
        pytest.skip("links POSIX")
    (tmp_path / "ref").symlink_to(tmp_path / "nao_existe")
    assert fs_ops.check_new_name("ref", tmp_path, current="outro") == fs_ops.EXISTS


def test_changing_only_the_case_is_allowed_on_case_insensitive_filesystems(tmp_path):
    (tmp_path / "Readme.md").write_text("x")
    if not (tmp_path / "README.MD").exists():
        pytest.skip("sistema de arquivos diferencia maiúsculas")
    assert fs_ops.check_new_name("README.MD", tmp_path, current="Readme.md") == fs_ops.OK


@pytest.mark.skipif(sys.platform != "win32", reason="regras do Windows")
@pytest.mark.parametrize("name", ["a:b", "con", "aux.txt", "fim.", "fim ", "a?b"])
def test_windows_forbidden_names(tmp_path, name):
    assert fs_ops.check_new_name(name, tmp_path) == fs_ops.INVALID


def test_remap_the_renamed_file_itself():
    assert fs_ops.remap_path(Path("/p/a.py"), Path("/p/a.py"), Path("/p/b.py")) == Path("/p/b.py")


def test_remap_files_inside_a_renamed_folder():
    assert fs_ops.remap_path(Path("/p/src/m/x.py"), Path("/p/src"), Path("/p/lib")) == Path("/p/lib/m/x.py")


def test_remap_ignores_unrelated_and_similarly_named_paths():
    assert fs_ops.remap_path(Path("/p/other/x.py"), Path("/p/src"), Path("/p/lib")) is None
    assert fs_ops.remap_path(Path("/p/src2/x.py"), Path("/p/src"), Path("/p/lib")) is None


def test_copy_name_is_free(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x")
    assert fs_ops.unique_copy_path(f).name == "a copy.py"
    (tmp_path / "a copy.py").write_text("y")
    assert fs_ops.unique_copy_path(f).name == "a copy 2.py"


def test_copy_name_for_a_folder_and_a_dotfile(tmp_path):
    folder = tmp_path / "pasta"
    folder.mkdir()
    assert fs_ops.unique_copy_path(folder).name == "pasta copy"
    hidden = tmp_path / ".env"
    hidden.write_text("A=1")
    assert fs_ops.unique_copy_path(hidden).name == ".env copy"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (b"a\nb\n", ("a\nb\n", "\n")),
        (b"a\r\nb\r\n", ("a\nb\n", "\r\n")),
        (b"a\r\nb\nc\r\n", ("a\r\nb\nc\r\n", "")),
        (b"a\rb\r", ("a\rb\r", "")),
        (b"", ("", "\n")),
        ("caf\u00e9\n".encode(), ("caf\u00e9\n", "\n")),
        (b"\xef\xbb\xbfx = 1\n", ("\ufeffx = 1\n", "\n")),
    ],
)
def test_decode_for_edit(raw, expected):
    assert fs_ops.decode_for_edit(raw) == expected


@pytest.mark.parametrize("raw", ["caf\u00e9".encode("latin-1"), b"\x00\x01binario", b"ok \xff\xfe"])
def test_files_that_are_not_clean_utf8_are_never_rewritten(raw):
    assert fs_ops.decode_for_edit(raw) is None


@pytest.mark.parametrize("raw", [b"a\nb\n", b"a\r\nb\r\n", b"a\r\nb\nc\r\n", b"a\rb\r", b"\xef\xbb\xbfok\r\n", "ação\r\n".encode()])
def test_decode_then_encode_is_lossless(raw):
    text, eol = fs_ops.decode_for_edit(raw)
    assert fs_ops.encode_text(text, eol) == raw
