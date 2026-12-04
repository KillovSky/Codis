"""Escrita atômica que preserva modo, links simbólicos e finais de linha."""

from __future__ import annotations

import os
import stat
import sys

import pytest

from src import fileio

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="modo e links POSIX")


def test_writes_exact_bytes_without_newline_translation(tmp_path):
    f = tmp_path / "a.txt"
    fileio.write_atomic(f, b"um\r\ndois\nlinha\rtres")
    assert f.read_bytes() == b"um\r\ndois\nlinha\rtres"


def test_creates_and_overwrites(tmp_path):
    f = tmp_path / "novo.txt"
    fileio.write_atomic(f, b"1")
    fileio.write_atomic(f, b"22")
    assert f.read_bytes() == b"22"


def test_empty_content_is_allowed(tmp_path):
    f = tmp_path / "vazio"
    f.write_bytes(b"antes")
    fileio.write_atomic(f, b"")
    assert f.read_bytes() == b""


def test_no_temporary_file_is_left(tmp_path):
    f = tmp_path / "a.py"
    fileio.write_atomic(f, b"x")
    assert [p.name for p in tmp_path.iterdir()] == ["a.py"]


@posix_only
def test_executable_bit_survives_a_save(tmp_path):
    script = tmp_path / "run.sh"
    script.write_bytes(b"#!/bin/sh\n")
    script.chmod(0o755)
    fileio.write_atomic(script, b"#!/bin/sh\necho oi\n")
    assert stat.S_IMODE(script.stat().st_mode) == 0o755


@posix_only
def test_restrictive_mode_survives_a_save(tmp_path):
    secret = tmp_path / ".env"
    secret.write_bytes(b"A=1")
    secret.chmod(0o600)
    fileio.write_atomic(secret, b"A=2")
    assert stat.S_IMODE(secret.stat().st_mode) == 0o600


@posix_only
def test_symlink_is_kept_and_its_target_is_updated(tmp_path):
    real = tmp_path / "real.conf"
    real.write_bytes(b"velho")
    link = tmp_path / "link.conf"
    link.symlink_to(real)
    fileio.write_atomic(link, b"novo")
    assert link.is_symlink() and real.read_bytes() == b"novo" and link.read_bytes() == b"novo"


def test_falls_back_to_in_place_when_rename_is_not_possible(tmp_path, monkeypatch):
    f = tmp_path / "a.txt"
    f.write_bytes(b"velho")

    def refuse(*_a, **_k):
        raise PermissionError("destino em uso")

    monkeypatch.setattr(os, "replace", refuse)
    fileio.write_atomic(f, b"novo")
    assert f.read_bytes() == b"novo"
    assert [p.name for p in tmp_path.iterdir()] == ["a.txt"]


def test_error_is_raised_when_nothing_works(tmp_path):
    with pytest.raises(OSError):
        fileio.write_atomic(tmp_path / "pasta_que_nao_existe" / "a.txt", b"x")


def test_a_failed_write_keeps_the_original(tmp_path, monkeypatch):
    f = tmp_path / "a.txt"
    f.write_bytes(b"original")
    real_open = open

    def flaky(path, mode="r", *a, **k):
        if str(path).endswith(fileio.TEMP_SUFFIX) and "w" in mode:
            raise OSError("disco cheio")
        return real_open(path, mode, *a, **k)

    monkeypatch.setattr("builtins.open", flaky)
    monkeypatch.setattr(fileio, "open", flaky, raising=False)
    # O temporário falha; o fallback grava no próprio arquivo (que ainda é gravável).
    fileio.write_atomic(f, b"novo")
    assert f.read_bytes() == b"novo"


def test_commit_temp_replaces_the_target(tmp_path):
    target = tmp_path / "t.txt"
    target.write_bytes(b"a")
    tmp = fileio.temp_path_for(target)
    tmp.write_bytes(b"b")
    fileio.commit_temp(tmp, target)
    assert target.read_bytes() == b"b" and not tmp.exists()


def test_temp_path_stays_next_to_the_target(tmp_path):
    target = tmp_path / "x.tar.gz"
    assert fileio.temp_path_for(target).parent == tmp_path
    assert fileio.temp_path_for(target).name.endswith(fileio.TEMP_SUFFIX)


@posix_only
def test_new_file_gets_the_requested_mode(tmp_path):
    secret = tmp_path / "perfil.env"
    fileio.write_atomic(secret, b"TOKEN=1\n", mode=0o600)
    assert stat.S_IMODE(secret.stat().st_mode) == 0o600


@posix_only
def test_requested_mode_does_not_change_an_existing_file(tmp_path):
    existing = tmp_path / "a.env"
    existing.write_bytes(b"x")
    existing.chmod(0o644)
    fileio.write_atomic(existing, b"y", mode=0o600)
    assert stat.S_IMODE(existing.stat().st_mode) == 0o644


@posix_only
def test_requested_mode_applies_in_the_in_place_fallback(tmp_path, monkeypatch):
    target = tmp_path / "novo.env"

    def refuse(*_a, **_k):
        raise PermissionError("sem rename")

    monkeypatch.setattr(os, "replace", refuse)
    fileio.write_atomic(target, b"k=v", mode=0o600)
    assert stat.S_IMODE(target.stat().st_mode) == 0o600 and target.read_bytes() == b"k=v"
