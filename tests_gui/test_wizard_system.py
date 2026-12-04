"""Wizard de primeira execução com Tkinter real: padrões vindos do sistema e todos os passos."""

from __future__ import annotations

import contextlib

import pytest

from src import system_profile as sp
from src.theme.manager import ThemeManager
from src.ui import wizard as wz

pytestmark = pytest.mark.usefixtures("tk_root")


class Cfg(dict):
    def get(self, key, default=None):
        return dict.get(self, key, default)

    def set(self, key, value):
        self[key] = value

    def save(self):
        pass


@pytest.fixture
def make_wizard(tk_root, monkeypatch):
    made = []

    def build(profile, finished=None):
        monkeypatch.setattr(wz, "detect_profile", lambda _root: profile)
        win = wz.FirstRunWizard(tk_root, Cfg(), ThemeManager("fluent_dark"), finished or (lambda: None))
        made.append(win)
        return win

    yield build
    for win in made:
        with contextlib.suppress(Exception):
            win.destroy()


def test_defaults_follow_the_detected_system(make_wizard):
    prof = sp.SystemProfile(
        screen_height=1440, dark_mode=False, locale_code="de", fonts=("JetBrains Mono",),
        memory_mb=16384, cpu_count=8,
    )
    win = make_wizard(prof)
    assert win._locale_var.get() == "de"
    assert win._theme_var.get() == "fluent_light"
    assert win._font_var.get() == "JetBrains Mono"
    assert win._size_var.get() == 14
    assert win._scale_auto.get() is True


def test_every_step_renders(make_wizard):
    win = make_wizard(sp.SystemProfile(memory_mb=2048, cpu_count=2))
    for step in range(win.STEPS):
        win._show_step(step)
        win.update()
        assert win._content.winfo_children(), step


def test_recommended_button_restores_values(make_wizard):
    win = make_wizard(sp.SystemProfile(dark_mode=True, locale_code="pt-BR"))
    win._size_var.set(20)
    win._scale_auto.set(False)
    win._opts["minimap"].set(not win._rec.toggles["minimap"])
    win._show_step(win._STEP_DISPLAY)
    win._apply_recommended()
    win.update()
    assert win._size_var.get() == win._rec.font_size
    assert win._scale_auto.get() is True
    assert win._opts["minimap"].get() == win._rec.toggles["minimap"]


def test_finish_saves_scale_and_detected_values(tk_root, monkeypatch):
    prof = sp.SystemProfile(locale_code="es", dark_mode=True, memory_mb=8192, cpu_count=4)
    monkeypatch.setattr(wz, "detect_profile", lambda _root: prof)
    cfg, done = Cfg(), []
    win = wz.FirstRunWizard(tk_root, cfg, ThemeManager("fluent_dark"), lambda: done.append(1))
    win._scale_auto.set(False)
    win._scale_manual.set(125)
    win._finish()
    assert cfg["ui_scale"] == 125 and cfg["language"] == "es" and cfg["first_run_done"] is True
    assert done == [1]


def test_automatic_scale_is_saved_as_zero(tk_root, monkeypatch):
    monkeypatch.setattr(wz, "detect_profile", lambda _root: sp.SystemProfile())
    cfg = Cfg()
    win = wz.FirstRunWizard(tk_root, cfg, ThemeManager("fluent_dark"), lambda: None)
    win._finish()
    assert cfg["ui_scale"] == 0


def test_scroll_handles_linux_and_windows_events(make_wizard):
    win = make_wizard(sp.SystemProfile())
    calls = []
    win._canvas.yview_scroll = lambda n, _u: calls.append(n)

    class Evt:
        def __init__(self, num=0, delta=0):
            self.num, self.delta = num, delta

    win._on_scroll(Evt(num=4))
    win._on_scroll(Evt(num=5))
    win._on_scroll(Evt(delta=120))
    win._on_scroll(Evt(delta=-120))
    assert calls == [-1, 1, -1, 1]


def test_theme_pick_rethemes_the_whole_window(make_wizard):
    win = make_wizard(sp.SystemProfile(dark_mode=True))
    before = win._root_frame
    win._tmgr.set("fluent_light")
    win._rebuild_all()
    win.update()
    assert win._root_frame is not before and win._root_frame.winfo_exists()


