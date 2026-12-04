"""APP_VERSION como fonte única: leitura, propagação e sincronia do repositório."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import appversion  # noqa: E402
import sync_version  # noqa: E402


def test_repository_is_in_sync_with_app_version():
    """Falha se alguém mudar APP_VERSION e esquecer de rodar ``tools/sync_version.py``."""
    drift = sync_version.pending(appversion.app_version(), "2000-01-01")
    assert drift == {}, [str(p) for p in drift]


def test_app_version_matches_constants_module():
    from src.constants import APP_CODENAME, APP_VERSION

    assert appversion.app_version() == APP_VERSION
    assert appversion.app_codename() == APP_CODENAME


def test_read_constant_from_a_custom_root(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "constants.py").write_text('APP_VERSION = "9.8.7"\nOUTRO = 1\n', encoding="utf-8")
    assert appversion.app_version(tmp_path) == "9.8.7"
    with pytest.raises(RuntimeError, match="APP_CODENAME"):
        appversion.app_codename(tmp_path)


def test_stamp_updates_only_version_markers():
    text = "v<!--v-->1.0.0<!--/v--> e <!--v-->2.0<!--/v-->"
    assert sync_version.stamp(text, "1.2.3") == "v<!--v-->1.2.3<!--/v--> e <!--v-->1.2.3<!--/v-->"


def test_documentation_that_mentions_the_markers_is_left_alone():
    text = "Use `<!--v-->` e `<!--/v-->` ao redor da versão."
    assert sync_version.stamp(text, "9.9.9") == text
    assert sync_version.expand_markers(text, "9.9.9") == text


def test_expand_markers_leaves_plain_text_for_the_site():
    assert sync_version.expand_markers("Versão <!--v-->1.0.0<!--/v-->.", "1.2.3") == "Versão 1.2.3."


def test_stamp_is_idempotent():
    once = sync_version.stamp("<!--v-->0<!--/v-->", "1.2.3")
    assert sync_version.stamp(once, "1.2.3") == once


def test_citation_date_changes_only_when_the_version_changes(tmp_path, monkeypatch):
    cff = tmp_path / "CITATION.cff"
    cff.write_text('title: Codis\nversion: "1.0.0"\ndate-released: "2026-01-01"\n', encoding="utf-8")
    monkeypatch.setattr(sync_version, "CITATION", cff)
    assert sync_version.citation_text("1.0.0", "2030-05-05") == cff.read_text(encoding="utf-8")
    new = sync_version.citation_text("1.0.1", "2030-05-05")
    assert 'version: "1.0.1"' in new and 'date-released: "2030-05-05"' in new and "title: Codis" in new
