"""GUI real do painel de plugins e dos retornos de thread: sem crash ao listar e sem callback em widget morto."""

from __future__ import annotations

import threading
import time
import tkinter as tk
import zipfile
from unittest.mock import MagicMock

import pytest

from src.plugins import loader as loader_mod
from src.plugins.api import PluginAPI
from src.plugins.loader import PluginLoader
from src.ui import thread_safe_tk as bridge
from src.ui.plugin_panel import PluginPanel
from src.ui.thread_safe_tk import after_alive

PLUGIN_SOURCE = "PLUGIN = {'name': 'Exemplo', 'version': '1.0.0'}\ndef activate(api):\n    pass\n"


@pytest.fixture()
def tmgr():
    from src.theme.base import _define_themes
    from src.theme.manager import ThemeManager

    _define_themes()
    return ThemeManager("fluent_dark")


@pytest.fixture()
def loader_with_plugins(tmp_path, monkeypatch):
    plugins = tmp_path / "plugins"
    plugins.mkdir()
    for name in ("alfa", "beta", "gama"):
        with zipfile.ZipFile(plugins / f"{name}.zip", "w") as zf:
            zf.writestr("plugin.py", PLUGIN_SOURCE)
    monkeypatch.setattr(loader_mod, "PLUGINS_DIR", plugins)
    return PluginLoader(PluginAPI(MagicMock()))


def test_panel_with_installed_plugins_builds_without_crashing(tk_root, tmgr, loader_with_plugins):
    """Regressão: ``_on_cards_configure`` era chamado mas nunca existiu (AttributeError ao abrir o Codis)."""
    panel = PluginPanel(tk_root, tmgr, loader_with_plugins)
    panel.pack(fill="both", expand=True)
    tk_root.update()
    try:
        assert panel._cards_frame.winfo_children(), "os cartões dos plugins instalados devem aparecer"
        panel.refresh()
        tk_root.update()
    finally:
        panel.destroy()


def test_panel_updates_the_scroll_region_to_fit_the_cards(tk_root, tmgr, loader_with_plugins):
    panel = PluginPanel(tk_root, tmgr, loader_with_plugins)
    panel.pack(fill="both", expand=True)
    tk_root.update()
    try:
        region = [float(v) for v in str(panel._canvas.cget("scrollregion")).split()]
        assert len(region) == 4 and region[3] > 0
    finally:
        panel.destroy()


def test_panel_with_no_plugins_also_builds(tk_root, tmgr, tmp_path, monkeypatch):
    empty = tmp_path / "vazio"
    empty.mkdir()
    monkeypatch.setattr(loader_mod, "PLUGINS_DIR", empty)
    panel = PluginPanel(tk_root, tmgr, PluginLoader(PluginAPI(MagicMock())))
    panel.pack()
    tk_root.update()
    panel.destroy()


# After_alive


def spin(root, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.002)


def test_after_alive_runs_the_callback_while_the_widget_exists(tk_root):
    frame = tk.Frame(tk_root)
    seen = []
    after_alive(frame, seen.append, "ok")
    spin(tk_root, 0.1)
    frame.destroy()
    assert seen == ["ok"]


def test_after_alive_skips_the_callback_after_the_widget_is_destroyed(tk_root):
    """Regressão: README da loja chegava depois de o painel fechar e levantava TclError."""
    text = tk.Text(tk_root)
    errors, seen = [], []

    def touch(value):
        seen.append(value)
        text.config(state="normal")  # levantaria TclError se rodasse com o widget destruído

    after_alive(text, touch, 1)
    text.destroy()
    tk_root.report_callback_exception = lambda *exc: errors.append(exc)
    spin(tk_root, 0.1)
    assert seen == [] and errors == []


def test_after_alive_works_from_a_worker_thread_after_the_widget_was_destroyed(tk_root):
    bridge.install(tk_root)
    try:
        label = tk.Label(tk_root)
        seen = []
        done = threading.Event()

        def worker():
            time.sleep(0.05)
            after_alive(label, seen.append, "tarde")
            done.set()

        threading.Thread(target=worker, daemon=True).start()
        label.destroy()
        deadline = time.monotonic() + 2
        while not done.is_set() and time.monotonic() < deadline:
            tk_root.update()
            time.sleep(0.005)
        spin(tk_root, 0.1)
        assert done.is_set() and seen == []
    finally:
        bridge.uninstall()
