"""O assistente inicial tem tamanho fixo e não pode ser minimizado até terminar."""

from __future__ import annotations

import time

import pytest


def _pump(root, ms: int) -> None:
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        root.update()
        time.sleep(0.005)


@pytest.fixture()
def wizard(tk_root, tmp_path, monkeypatch):
    from src.config import ConfigManager
    from src.theme.manager import ThemeManager
    from src.ui.wizard import FirstRunWizard

    monkeypatch.setenv("HOME", str(tmp_path))
    cfg = ConfigManager()
    tmgr = ThemeManager(cfg.get("theme", "fluent_dark"))
    win = FirstRunWizard(tk_root, cfg, tmgr, lambda: None)
    _pump(tk_root, 100)
    yield win
    if win.winfo_exists():
        win.destroy()


def test_wizard_cannot_be_resized(wizard):
    assert tuple(wizard.resizable()) == (False, False)


def test_wizard_restores_itself_when_minimized(tk_root, wizard):
    wizard.iconify()
    _pump(tk_root, 300)
    assert wizard.state() != "iconic"
