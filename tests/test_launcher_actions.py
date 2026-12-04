"""Ações dos atalhos da tela inicial."""

import shutil
import subprocess
from pathlib import Path

import pytest

from src import launcher_actions as la


@pytest.mark.parametrize(
    ("url", "name"),
    [
        ("https://github.com/KillovSky/Codis.git", "Codis"),
        ("https://github.com/KillovSky/Codis/", "Codis"),
        ("git@github.com:KillovSky/Codis.git", "Codis"),
        ("ssh://git@host/a/b/repo.git", "repo"),
        ("/tmp/meu-projeto/", "meu-projeto"),
        ("https://exemplo.test/", "exemplo.test"),
    ],
)
def test_repo_name_from_url(url, name):
    assert la.repo_name_from_url(url) == name


@pytest.mark.parametrize("bad", ["", "   ", "-uploadpack=x", "ftp://x/y", "nao e um endereco", "https://"])
def test_invalid_sources_are_rejected(bad):
    with pytest.raises(la.CloneError):
        la.validate_clone_source(bad)


def test_valid_remote_forms_are_accepted():
    for ok in ("https://github.com/a/b", "git@github.com:a/b.git", "ssh://git@h/a/b"):
        assert la.validate_clone_source(f"  {ok}  ") == ok


needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git não instalado")


def _make_repo(path: Path) -> Path:
    path.mkdir()
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    import os

    full = {**os.environ, **env}
    subprocess.run(["git", "init", "-q", str(path)], check=True, env=full)
    (path / "a.txt").write_text("oi")
    subprocess.run(["git", "-C", str(path), "add", "."], check=True, env=full)
    subprocess.run(["git", "-C", str(path), "commit", "-qm", "inicial"], check=True, env=full)
    return path


@needs_git
def test_git_clone_local_repository(tmp_path):
    origin = _make_repo(tmp_path / "origem")
    dest = la.git_clone(str(origin), tmp_path / "destino_pai_inexistente_ok")
    assert dest == tmp_path / "destino_pai_inexistente_ok" / "origem"
    assert (dest / "a.txt").read_text() == "oi"


@needs_git
def test_git_clone_refuses_non_empty_destination(tmp_path):
    origin = _make_repo(tmp_path / "origem")
    target = tmp_path / "pai"
    (target / "origem").mkdir(parents=True)
    (target / "origem" / "x").write_text("x")
    with pytest.raises(la.CloneError, match="já existe"):
        la.git_clone(str(origin), target)


@needs_git
def test_git_clone_reports_git_error(tmp_path):
    not_a_repo = tmp_path / "vazia"
    not_a_repo.mkdir()
    with pytest.raises(la.CloneError):
        la.git_clone(str(not_a_repo), tmp_path / "pai")


def test_git_clone_without_git(tmp_path, monkeypatch):
    monkeypatch.setattr(la.shutil, "which", lambda _name: None)
    with pytest.raises(la.CloneError, match="Git"):
        la.git_clone("https://github.com/a/b", tmp_path)


class _Cfg(dict):
    def get(self, key, default=None):
        return super().get(key, default)


def test_recent_items_skip_missing_and_mix_kinds(tmp_path):
    folders = [tmp_path / f"p{i}" for i in range(5)]
    for f in folders:
        f.mkdir()
    files = []
    for i in range(5):
        f = tmp_path / f"f{i}.py"
        f.write_text("")
        files.append(f)
    cfg = _Cfg(recent_folders=[str(tmp_path / "morta"), *map(str, folders)], recent_files=[*map(str, files)])
    items = la.recent_items(cfg, limit=6)
    assert len(items) == 6
    assert [i.kind for i in items].count("dir") == 3 and [i.kind for i in items].count("file") == 3
    assert all(i.path.exists() for i in items)


def test_recent_items_fill_with_the_kind_that_exists(tmp_path):
    only_files = []
    for i in range(8):
        f = tmp_path / f"f{i}.txt"
        f.write_text("")
        only_files.append(str(f))
    items = la.recent_items(_Cfg(recent_files=only_files), limit=6)
    assert [i.kind for i in items] == ["file"] * 6
    assert la.recent_items(_Cfg(), limit=6) == []


def test_clean_dock_filters_dedupes_and_limits():
    known = [f"k{i}" for i in range(20)]
    assert la.clean_dock("lixo", known, ["k1"]) == ["k1"]
    assert la.clean_dock(["k2", "k2", "zzz", 3, "k3"], known, []) == ["k2", "k3"]
    assert len(la.clean_dock(known, known, [])) == la.DOCK_LIMIT


def test_toggle_dock():
    assert la.toggle_dock(["a", "b"], "a") == ["b"]
    assert la.toggle_dock(["a"], "b") == ["a", "b"]
    full = [f"k{i}" for i in range(la.DOCK_LIMIT)]
    assert la.toggle_dock(full, "novo") == full


def test_docs_target_prefers_local_copy(tmp_path):
    assert la.docs_target(tmp_path) == la.DOCS_FALLBACK_URL
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "index.html").write_text("<html>")
    assert la.docs_target(tmp_path).startswith("file://")


def test_ensure_startup_script_creates_from_template(tmp_path, monkeypatch):
    from src.plugins import startup

    monkeypatch.setattr(startup, "STARTUP_FILE", tmp_path / "startup.py")
    path = la.ensure_startup_script()
    assert path.read_text("utf-8") == startup.TEMPLATE
    path.write_text("# meu\n")
    assert la.ensure_startup_script().read_text() == "# meu\n"
