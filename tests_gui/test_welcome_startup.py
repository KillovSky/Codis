"""A opção ``show_welcome`` decide o que aparece quando não há sessão a restaurar."""

from __future__ import annotations

import pytest


@pytest.fixture()
def app(tk_root):
    from src.app import CodisApp

    tk_root.geometry("1100x700+0+0")
    instance = CodisApp(tk_root)
    tk_root.update()
    return instance


def test_welcome_is_shown_when_enabled(tk_root, app):
    app._cfg.set("show_welcome", True)
    app._show_start_content()
    tk_root.update()
    assert app._welcome.winfo_ismapped()


def test_disabled_welcome_is_hidden_and_a_blank_tab_opens(tk_root, app):
    app._cfg.set("show_welcome", False)
    before = len(app._editors)
    app._show_start_content()
    tk_root.update()
    assert not app._welcome.winfo_ismapped()
    assert len(app._editors) == before + 1
