"""Painel Git: operações de stash e tag mostram o resultado (``_set_status`` não existia)."""

from __future__ import annotations

import subprocess

import pytest

from src.config import ConfigManager
from src.ui.git_panel import GitPanel


def git(repo, *args):
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True, capture_output=True,
    )


@pytest.fixture()
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    (root / "a.txt").write_text("um\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "inicial")
    return root


@pytest.fixture()
def panel(tk_root, repo):
    from src.theme.base import _define_themes
    from src.theme.manager import ThemeManager

    _define_themes()
    widget = GitPanel(tk_root, ThemeManager("fluent_dark"), ConfigManager(), root_path=repo)
    widget.pack(fill="both", expand=True)
    tk_root.update()
    yield widget
    widget.destroy()


def test_set_status_writes_the_message_under_the_buttons(panel):
    panel._set_status("Pronto.")
    assert panel._status_lbl.cget("text") == "Pronto."


def test_pop_stash_reports_success_instead_of_crashing(panel, repo):
    """Regressão: ``self._set_status`` não existia e o pop levantava AttributeError depois de executar."""
    (repo / "a.txt").write_text("dois\n", encoding="utf-8")
    git(repo, "stash", "push", "-q")
    panel._pop_stash()
    assert "Stash restaurado" in panel._status_lbl.cget("text")
    assert (repo / "a.txt").read_text(encoding="utf-8") == "dois\n"
