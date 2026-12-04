"""Testes de integridade do atualizador: hashes, assets, extração e troca do executável."""

from __future__ import annotations

import hashlib
import io
import os
import sys
import tarfile
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.updater import IntegrityError, UpdateChannel, UpdateManager, UpdateMode
from src.updater import manager as manager_mod
from src.updater.assets import (
    extract_executable,
    find_binary_asset,
    find_source_asset,
    looks_like_executable,
    platform_suffix,
)
from src.updater.integrity import (
    api_digest,
    git_blob_sha1,
    parse_checksums,
    same_digest,
    verify_download,
)
from src.updater.result import UpdateStatus
from tests.updater_fakes import FakeGitHub
from tests.updater_fakes import make_zip_bytes as _make_zip_bytes

ELF = b"\x7fELF" + b"\x02\x01\x01" + b"\x00" * 64


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def flip_last_byte(data: bytes) -> bytes:
    """Mesmo tamanho, conteúdo diferente: só o hash pode denunciar a adulteração."""
    return data[:-1] + bytes([data[-1] ^ 1])


# Integrity


def test_parse_checksums_gnu_binary_and_bsd_formats():
    h1, h2, h3 = sha(b"1"), sha(b"2"), sha(b"3")
    text = f"{h1}  a.zip\n{h2} *b.tar.gz\nSHA256 (c.zip) = {h3.upper()}\nlixo\n{h1}  ../evil\n{h1}  dir/x\n"
    assert parse_checksums(text) == {"a.zip": h1, "b.tar.gz": h2, "c.zip": h3}


def test_git_blob_sha1_matches_git():
    # git hash-object de "hello\n" == ce013625030ba8dba906f756967f9e9ca394464a
    assert git_blob_sha1(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"


def test_api_digest_only_accepts_sha256():
    h = sha(b"x")
    assert api_digest({"digest": f"sha256:{h}"}) == h
    assert api_digest({"digest": "sha1:abc"}) is None
    assert api_digest({"digest": "sha256:curto"}) is None
    assert api_digest({}) is None


def test_same_digest_ignores_case():
    h = sha(b"x")
    assert same_digest(h.upper(), h)
    assert not same_digest(h, sha(b"y"))


def test_verify_download_accepts_match_and_rejects_everything_else():
    good = sha(b"data")
    verify_download("a.zip", good, {"a.zip": good})
    verify_download("a.zip", good, {"a.zip": good}, api_value=good)
    with pytest.raises(IntegrityError, match="não confere"):
        verify_download("a.zip", sha(b"other"), {"a.zip": good})
    with pytest.raises(IntegrityError, match="não lista"):
        verify_download("a.zip", good, {"b.zip": good})
    with pytest.raises(IntegrityError, match="difere do informado"):
        verify_download("a.zip", good, {"a.zip": good}, api_value=sha(b"z"))


# Assets


@pytest.mark.parametrize(
    ("system", "machine", "bits", "expected"),
    [
        ("Linux", "x86_64", 64, "linux-x64"),
        ("Linux", "aarch64", 64, "linux-arm64"),
        ("Windows", "AMD64", 64, "windows-x64"),
        ("Windows", "AMD64", 32, "windows-x86"),
        ("Windows", "ARM64", 64, "windows-arm64"),
        ("Darwin", "arm64", 64, "macos-arm64"),
        ("Darwin", "x86_64", 64, "macos-x64"),
        ("FreeBSD", "amd64", 64, None),
        ("Linux", "riscv64", 64, None),
    ],
)
def test_platform_suffix(system, machine, bits, expected):
    assert platform_suffix(system, machine, bits) == expected


ASSETS = [
    {"name": "Codis-v1.0.2-linux-x64.tar.gz"},
    {"name": "Codis-v1.0.2-windows-x64.zip"},
    {"name": "Codis-v1.0.2-windows-x86.zip"},
    {"name": "Codis-v1.0.2-macos-arm64.zip"},
    {"name": "Codis-v1.0.2-source.zip"},
    {"name": "SHA256SUMS.txt"},
]


@pytest.mark.parametrize(
    ("suffix", "expected"),
    [
        ("linux-x64", "Codis-v1.0.2-linux-x64.tar.gz"),
        ("windows-x64", "Codis-v1.0.2-windows-x64.zip"),
        ("windows-x86", "Codis-v1.0.2-windows-x86.zip"),
        ("macos-arm64", "Codis-v1.0.2-macos-arm64.zip"),
    ],
)
def test_find_binary_asset_picks_only_the_platform_archive(suffix, expected):
    assert find_binary_asset(ASSETS, suffix)["name"] == expected


def test_find_binary_asset_never_returns_source_or_checksums():
    assert find_binary_asset(ASSETS, "linux-arm64") is None
    assert find_binary_asset(ASSETS, None) is None
    assert find_binary_asset([{"name": "SHA256SUMS.txt"}, {"name": "Codis-source.zip"}], "linux-x64") is None


def test_find_source_asset_prefers_the_source_zip_not_a_binary_zip():
    """Regressão: o ZIP de código-fonte era descartado e um zip de binário era escolhido."""
    assert find_source_asset(ASSETS)["name"] == "Codis-v1.0.2-source.zip"
    assert find_source_asset([{"name": "Codis-v1.0.2-windows-x64.zip"}]) is None


def _zip_with(files: dict[str, bytes], path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


def _tar_with(files: dict[str, bytes], path: Path) -> Path:
    with tarfile.open(path, "w:gz") as tf:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return path


def test_extract_executable_from_zip_and_tar(tmp_path):
    (tmp_path / "o1").mkdir()
    (tmp_path / "o2").mkdir()
    z = _zip_with({"Codis.exe": b"MZ" + b"\0" * 10, "LEIAME.txt": b"x"}, tmp_path / "a.zip")
    assert extract_executable(z, "Codis.exe", tmp_path / "o1").read_bytes().startswith(b"MZ")
    t = _tar_with({"Codis": ELF, "outro": b"x"}, tmp_path / "a.tar.gz")
    assert extract_executable(t, "Codis", tmp_path / "o2").read_bytes() == ELF


def test_extract_executable_finds_macos_app_bundle_binary(tmp_path):
    z = _zip_with({"Codis.app/Contents/MacOS/Codis": b"\xcf\xfa\xed\xfe" + b"\0" * 8,
                   "Codis.app/Contents/Info.plist": b"<plist/>"}, tmp_path / "m.zip")
    (tmp_path / "o").mkdir()
    assert extract_executable(z, "Codis", tmp_path / "o").read_bytes().startswith(b"\xcf\xfa")


def test_extract_executable_ignores_paths_in_the_archive(tmp_path):
    """Uma entrada ``../../x`` nunca é gravada fora do destino: só o nome do executável vale."""
    z = _zip_with({"../../escapou/Codis": ELF}, tmp_path / "evil.zip")
    (tmp_path / "o").mkdir()
    out = extract_executable(z, "Codis", tmp_path / "o")
    assert out.parent == tmp_path / "o" and not (tmp_path.parent / "escapou").exists()


def test_extract_executable_missing_member(tmp_path):
    z = _zip_with({"leia.txt": b"x"}, tmp_path / "a.zip")
    (tmp_path / "o").mkdir()
    with pytest.raises(RuntimeError, match="não contém"):
        extract_executable(z, "Codis", tmp_path / "o")


def test_extract_executable_rejects_garbage(tmp_path):
    bad = tmp_path / "bad.tar.gz"
    bad.write_bytes(b"isto nao e um arquivo")
    with pytest.raises(RuntimeError, match="ilegível"):
        extract_executable(bad, "Codis", tmp_path)


def test_looks_like_executable(tmp_path):
    elf, exe, page = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    elf.write_bytes(ELF)
    exe.write_bytes(b"MZ\x90\x00")
    page.write_bytes(b"<html>404</html>")
    assert looks_like_executable(elf, "linux-x64") and looks_like_executable(exe, "windows-x64")
    assert not looks_like_executable(page, "linux-x64")
    assert not looks_like_executable(elf, "windows-x64")
    assert not looks_like_executable(tmp_path / "nao-existe", "linux-x64")


# Atualização com adulteração


@pytest.fixture()
def app_dir(tmp_path):
    root = tmp_path / "app"
    (root / "src").mkdir(parents=True)
    (root / "src" / "main.py").write_text("# 1.0.0\n", encoding="utf-8")
    (root / "config.json").write_text('{"meu": "ajuste"}', encoding="utf-8")
    return root


@pytest.fixture()
def gh():
    server = FakeGitHub()
    server.add_asset("Codis-v2.0.0-source.zip", _make_zip_bytes({"src/main.py": "# 2.0.0\n"}))
    return server


@pytest.fixture()
def mgr(app_dir, gh):
    ch = MagicMock(spec=UpdateChannel)
    ch.fetch_latest_release.side_effect = lambda: gh.release()
    ch.fetch_release_by_tag.side_effect = lambda tag: gh.release(tag)
    ch.fetch_changed_files.return_value = []
    ch.download_to_file.side_effect = gh.download_to_file
    ch.download_file.side_effect = gh.download_file
    return UpdateManager("1.0.0", app_dir=app_dir, channel=ch)


def _main(app_dir: Path) -> str:
    return (app_dir / "src" / "main.py").read_text(encoding="utf-8")


def test_verified_zip_is_installed(mgr, app_dir):
    result = mgr.update(UpdateMode.ZIP)
    assert result.status == UpdateStatus.SUCCESS and _main(app_dir) == "# 2.0.0\n"
    assert "ajuste" in (app_dir / "config.json").read_text(encoding="utf-8")


def test_tampered_zip_is_refused_and_nothing_changes(mgr, app_dir, gh):
    gh.tamper["Codis-v2.0.0-source.zip"] = flip_last_byte(gh.assets["Codis-v2.0.0-source.zip"])
    result = mgr.update(UpdateMode.ZIP)
    assert result.status == UpdateStatus.ERROR
    assert isinstance(result.error, IntegrityError) and "não confere" in result.message
    assert _main(app_dir) == "# 1.0.0\n"


def test_release_without_checksums_is_refused(mgr, app_dir, gh):
    gh.publish_sums = False
    result = mgr.update(UpdateMode.ZIP)
    assert result.status == UpdateStatus.ERROR and "SHA256SUMS" in result.message
    assert _main(app_dir) == "# 1.0.0\n"


def test_checksums_missing_the_asset_line_is_refused(mgr, app_dir, gh):
    gh.add_asset("Codis-v2.0.0-source.zip", _make_zip_bytes({"src/main.py": "# 2.0.0\n"}))
    ch = mgr._channel
    original = ch.fetch_latest_release.side_effect

    def release_without_line():
        rel = original()
        gh.blobs[rel.assets[-1]["browser_download_url"]] = f"{sha(b'x')}  outro.zip\n".encode()
        return rel

    ch.fetch_latest_release.side_effect = release_without_line
    result = mgr.update(UpdateMode.ZIP)
    assert result.status == UpdateStatus.ERROR and "não lista" in result.message
    assert _main(app_dir) == "# 1.0.0\n"


def test_wrong_published_hash_is_refused(mgr, app_dir, gh):
    gh.sums_overrides["Codis-v2.0.0-source.zip"] = sha(b"outra coisa")
    result = mgr.update(UpdateMode.ZIP)
    assert result.status == UpdateStatus.ERROR and _main(app_dir) == "# 1.0.0\n"


def test_api_digest_disagreeing_with_sums_is_refused(mgr, app_dir, gh):
    original = mgr._channel.fetch_latest_release.side_effect

    def with_bad_digest():
        rel = original()
        rel.assets[0]["digest"] = f"sha256:{sha(b'forjado')}"
        return rel

    mgr._channel.fetch_latest_release.side_effect = with_bad_digest
    result = mgr.update(UpdateMode.ZIP)
    assert result.status == UpdateStatus.ERROR and "difere do informado" in result.message
    assert _main(app_dir) == "# 1.0.0\n"


def test_size_mismatch_is_refused(mgr, app_dir):
    original = mgr._channel.fetch_latest_release.side_effect

    def wrong_size():
        rel = original()
        rel.assets[0]["size"] += 1
        return rel

    mgr._channel.fetch_latest_release.side_effect = wrong_size
    assert mgr.update(UpdateMode.ZIP).status == UpdateStatus.ERROR
    assert _main(app_dir) == "# 1.0.0\n"


def test_reinstall_uses_the_same_verification(mgr, app_dir, gh):
    gh.tamper["Codis-v2.0.0-source.zip"] = flip_last_byte(gh.assets["Codis-v2.0.0-source.zip"])
    assert mgr.update(UpdateMode.REINSTALL).status == UpdateStatus.ERROR
    assert _main(app_dir) == "# 1.0.0\n"


def test_a_binary_zip_is_never_used_as_the_source(mgr, app_dir, gh):
    """Regressão: sem ``*-source.zip`` o updater instalava o zip do executável por cima do código."""
    gh.assets.clear()
    gh.add_asset("Codis-v2.0.0-windows-x64.zip", _make_zip_bytes({"Codis.exe": "MZ"}))
    result = mgr.update(UpdateMode.ZIP)
    assert result.status == UpdateStatus.ERROR and "código-fonte" in result.message
    assert not (app_dir / "Codis.exe").exists()


def test_cancel_during_copy_reports_cancelled_and_restores(mgr, app_dir, monkeypatch):
    real = manager_mod.UpdateManager._overwrite_from_dir

    def cancel_then_copy(self, *a, **kw):
        self.cancel()
        return real(self, *a, **kw)

    monkeypatch.setattr(manager_mod.UpdateManager, "_overwrite_from_dir", cancel_then_copy)
    assert mgr.update(UpdateMode.ZIP).status == UpdateStatus.CANCELLED
    assert _main(app_dir) == "# 1.0.0\n"


# Modo inteligente


def _changed(name: str, data: bytes, **extra):
    return {"filename": name, "status": "modified", "raw_url": f"https://raw.githubusercontent.com/x/{name}",
            "sha": git_blob_sha1(data), **extra}


def test_smart_applies_verified_files(mgr, app_dir):
    new = b"# 2.0.0 inteligente\n"
    mgr._channel.fetch_changed_files.return_value = [_changed("src/main.py", new)]
    mgr._channel.download_file.side_effect = lambda url: new
    result = mgr.update(UpdateMode.SMART)
    assert result.status == UpdateStatus.SUCCESS and _main(app_dir) == new.decode()


def test_smart_rejects_a_file_whose_git_hash_differs_and_writes_nothing(mgr, app_dir):
    good = b"# bom\n"
    mgr._channel.fetch_changed_files.return_value = [
        _changed("src/a.py", good),
        _changed("src/main.py", b"# o que deveria ser\n"),
    ]
    mgr._channel.download_file.side_effect = lambda url: good
    result = mgr.update(UpdateMode.SMART)
    assert result.status == UpdateStatus.ERROR and "hash do Git" in result.message
    assert _main(app_dir) == "# 1.0.0\n" and not (app_dir / "src" / "a.py").exists()


def test_smart_refuses_paths_that_escape_the_install_dir(mgr, app_dir, tmp_path):
    data = b"x"
    mgr._channel.fetch_changed_files.return_value = [_changed("../fora.py", data)]
    mgr._channel.download_file.side_effect = lambda url: data
    result = mgr.update(UpdateMode.SMART)
    assert result.status == UpdateStatus.ERROR and "inseguro" in result.message
    assert not (tmp_path / "fora.py").exists()


def test_smart_falls_back_to_verified_zip_when_hash_is_missing(mgr, app_dir):
    mgr._channel.fetch_changed_files.return_value = [
        {"filename": "src/main.py", "status": "modified", "raw_url": "https://x/y", "sha": ""}
    ]
    result = mgr.update(UpdateMode.SMART)
    assert result.mode == UpdateMode.ZIP and _main(app_dir) == "# 2.0.0\n"


def test_smart_falls_back_to_zip_when_the_file_list_is_truncated(mgr, app_dir):
    mgr._channel.fetch_changed_files.return_value = [
        _changed(f"src/f{i}.py", b"x") for i in range(manager_mod._COMPARE_FILE_LIMIT)
    ]
    result = mgr.update(UpdateMode.SMART)
    assert result.mode == UpdateMode.ZIP
    mgr._channel.download_file.assert_called()  # só o SHA256SUMS.txt


# Modos x ambiente


def test_available_modes_follow_the_installation_type(monkeypatch):
    assert UpdateMode.BINARY not in UpdateManager.available_modes()
    assert UpdateManager.default_mode() == UpdateMode.SMART
    monkeypatch.setattr(manager_mod, "is_frozen", lambda: True)
    assert UpdateManager.available_modes() == [UpdateMode.BINARY]
    assert UpdateManager.default_mode() == UpdateMode.BINARY


def test_frozen_install_refuses_source_modes(mgr, monkeypatch):
    monkeypatch.setattr(manager_mod, "is_frozen", lambda: True)
    result = mgr.update(UpdateMode.ZIP)
    assert result.status == UpdateStatus.ERROR and "não se aplica" in result.message


def test_source_install_refuses_binary_mode(mgr):
    result = mgr.update(UpdateMode.BINARY)
    assert result.status == UpdateStatus.ERROR and "não se aplica" in result.message


# Executável (BINARY)


@pytest.fixture()
def frozen_install(tmp_path, monkeypatch):
    """Simula um Codis congelado cujo executável fica em ``tmp_path/bin``."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exe = bin_dir / "Codis"
    exe.write_bytes(ELF + b"ANTIGO")
    exe.chmod(0o755)
    monkeypatch.setattr(manager_mod, "is_frozen", lambda: True)
    monkeypatch.setattr(manager_mod, "platform_suffix", lambda: "linux-x64")
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setattr(manager_mod.sys, "platform", "linux")
    return exe


@pytest.fixture()
def binary_mgr(frozen_install, tmp_path, gh):
    gh.assets.clear()
    archive = _tar_with({"Codis": ELF + b"NOVO"}, tmp_path / "bin.tar.gz")
    gh.add_asset("Codis-v2.0.0-linux-x64.tar.gz", archive.read_bytes())
    ch = MagicMock(spec=UpdateChannel)
    ch.fetch_latest_release.side_effect = lambda: gh.release()
    ch.download_to_file.side_effect = gh.download_to_file
    ch.download_file.side_effect = gh.download_file
    return UpdateManager("1.0.0", app_dir=tmp_path / "app", channel=ch)


def test_binary_update_replaces_the_executable_after_verification(binary_mgr, frozen_install):
    result = binary_mgr.update(UpdateMode.BINARY)
    assert result.status == UpdateStatus.PENDING_RESTART and result.restart_required
    assert frozen_install.read_bytes() == ELF + b"NOVO"
    assert os.access(frozen_install, os.X_OK)
    assert (frozen_install.with_name("Codis.old")).read_bytes() == ELF + b"ANTIGO"
    assert not frozen_install.with_name("Codis.new").exists()


def test_binary_update_refuses_a_tampered_archive(binary_mgr, frozen_install, gh):
    gh.tamper["Codis-v2.0.0-linux-x64.tar.gz"] = flip_last_byte(
        gh.assets["Codis-v2.0.0-linux-x64.tar.gz"]
    )
    result = binary_mgr.update(UpdateMode.BINARY)
    assert result.status == UpdateStatus.ERROR and "não confere" in result.message
    assert frozen_install.read_bytes() == ELF + b"ANTIGO"
    assert not frozen_install.with_name("Codis.old").exists()


def test_binary_update_refuses_release_without_checksums(binary_mgr, frozen_install, gh):
    gh.publish_sums = False
    result = binary_mgr.update(UpdateMode.BINARY)
    assert result.status == UpdateStatus.ERROR and "SHA256SUMS" in result.message
    assert frozen_install.read_bytes() == ELF + b"ANTIGO"


def test_binary_update_refuses_a_verified_archive_that_is_not_a_program(binary_mgr, frozen_install, gh, tmp_path):
    """O hash confere, mas o conteúdo não é um executável: não pode substituir o atual."""
    gh.assets.clear()
    archive = _tar_with({"Codis": b"<html>erro</html>"}, tmp_path / "x.tar.gz")
    gh.add_asset("Codis-v2.0.0-linux-x64.tar.gz", archive.read_bytes())
    result = binary_mgr.update(UpdateMode.BINARY)
    assert result.status == UpdateStatus.ERROR and "executável válido" in result.message
    assert frozen_install.read_bytes() == ELF + b"ANTIGO"


def test_binary_update_without_an_asset_for_this_platform(binary_mgr, frozen_install, monkeypatch):
    monkeypatch.setattr(manager_mod, "platform_suffix", lambda: "linux-arm64")
    result = binary_mgr.update(UpdateMode.BINARY)
    assert result.status == UpdateStatus.ERROR and "linux-arm64" in result.message


def test_binary_dry_run_changes_nothing(binary_mgr, frozen_install):
    result = binary_mgr.update(UpdateMode.BINARY, dry_run=True)
    assert result.ok and "[dry-run]" in result.message
    assert frozen_install.read_bytes() == ELF + b"ANTIGO"


def test_swap_rolls_back_when_the_second_rename_fails(tmp_path, monkeypatch):
    exe = tmp_path / "Codis"
    exe.write_bytes(b"antigo")
    new = tmp_path / "novo"
    new.write_bytes(b"novo")
    real_replace = os.replace
    calls = []

    def flaky(src, dst):
        calls.append((Path(src).name, Path(dst).name))
        if Path(src).name == "Codis.new":
            raise OSError("disco cheio")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", flaky)
    with pytest.raises(OSError, match="disco cheio"):
        UpdateManager._swap_executable(exe, new)
    assert exe.read_bytes() == b"antigo"
    assert not (tmp_path / "Codis.new").exists()


def test_cleanup_leftovers_removes_old_and_new(tmp_path):
    exe = tmp_path / "Codis"
    exe.write_bytes(b"x")
    (tmp_path / "Codis.old").write_bytes(b"o")
    (tmp_path / "Codis.new").write_bytes(b"n")
    UpdateManager.cleanup_leftovers(exe)
    assert exe.exists() and not (tmp_path / "Codis.old").exists() and not (tmp_path / "Codis.new").exists()
    UpdateManager.cleanup_leftovers(exe)  # idempotente
