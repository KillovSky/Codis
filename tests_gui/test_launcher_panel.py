"""GUI real da tela inicial: grade, busca, clique, menu de contexto, rolagem e limpeza."""

from __future__ import annotations

import time
import tkinter as tk

import pytest

from src.config import ConfigManager
from src.ui import launcher as lc


def spin(root, seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


@pytest.fixture()
def tmgr():
    from src.theme.base import _define_themes
    from src.theme.manager import ThemeManager

    _define_themes()
    return ThemeManager("fluent_dark")


@pytest.fixture()
def spawned(monkeypatch):
    calls: list[list[str]] = []
    monkeypatch.setattr(lc, "spawn_codis", lambda args: calls.append(list(args)))
    return calls


@pytest.fixture()
def make_launcher(tk_root, tmgr):
    made: list[tk.Toplevel] = []

    def factory(geometry: str = "1180x760+0+0") -> lc.LauncherPanel:
        window = tk.Toplevel(tk_root)
        window.geometry(geometry)
        panel = lc.LauncherPanel(window, tmgr, ConfigManager())
        panel.pack(fill="both", expand=True)
        made.append(window)
        spin(tk_root)
        return panel

    yield factory
    for window in made:
        if window.winfo_exists():
            window.destroy()


def tile_keys(panel) -> list[str]:
    return [
        tag[2:]
        for item in panel._canvas.find_withtag("body")
        for tag in panel._canvas.gettags(item)
        if tag.startswith("t:")
    ]


def click(panel, key: str) -> None:
    item = panel._canvas.find_withtag(f"t:{key}")[0]
    x1, y1, x2, y2 = panel._canvas.bbox(item)
    panel._canvas.event_generate("<Button-1>", x=(x1 + x2) // 2, y=(y1 + y2) // 2)
    panel.update()


def test_every_shortcut_is_drawn_once(make_launcher):
    panel = make_launcher()
    assert sorted(tile_keys(panel)) == sorted(a.key for a in (*lc.QUICK, *lc.APPS))


def test_window_has_a_title_and_a_minimum_size(make_launcher):
    panel = make_launcher()
    window = panel.winfo_toplevel()
    assert "Codis" in window.title() and window.minsize() == (640, 480)


def test_the_wallpaper_is_behind_everything(make_launcher):
    panel = make_launcher()
    canvas = panel._canvas
    wall = canvas.find_withtag("wall")
    chrome = canvas.find_withtag("chrome_item")
    assert wall and chrome and max(wall) < min(chrome)


def test_clicking_a_tile_launches_that_tool(make_launcher, spawned, tk_root):
    panel = make_launcher()
    click(panel, "sql")
    assert spawned == [["--sql"]]


def test_clicking_the_editor_tile_uses_the_editor_flag(make_launcher, spawned):
    click(make_launcher(), "ide")
    assert spawned == [["--editor"]]


def test_double_clicks_do_not_open_two_windows(make_launcher, spawned):
    panel = make_launcher()
    click(panel, "git")
    click(panel, "git")
    assert spawned == [["--git"]]


def test_taskbar_dock_launches_too(make_launcher, spawned):
    panel = make_launcher()
    canvas = panel._canvas
    item = canvas.find_withtag("d:player")[0]
    x1, y1, x2, y2 = canvas.bbox(item)
    canvas.event_generate("<Button-1>", x=(x1 + x2) // 2, y=(y1 + y2) // 2)
    panel.update()
    assert spawned == [["--player"]]


def test_a_failure_to_start_is_reported_not_raised(make_launcher, monkeypatch):
    shown = []
    monkeypatch.setattr(lc, "spawn_codis", lambda args: (_ for _ in ()).throw(OSError("sem permissão")))
    monkeypatch.setattr(lc.messagebox, "showerror", lambda *a, **k: shown.append(a))
    click(make_launcher(), "sql")
    assert shown and "sem permissão" in shown[0][1]


def test_hover_highlights_the_tile_and_shows_its_description(make_launcher):
    panel = make_launcher()
    item = panel._canvas.find_withtag("t:git")[0]
    x1, y1, x2, y2 = panel._canvas.bbox(item)
    panel._canvas.event_generate("<Enter>", x=(x1 + x2) // 2, y=(y1 + y2) // 2)
    panel.update()
    assert "Git" in panel._canvas.itemcget(panel._hint_item, "text")
    panel._canvas.event_generate("<Leave>", x=0, y=0)


def test_typing_filters_the_grid_and_clearing_restores_it(make_launcher, tk_root):
    panel = make_launcher()
    panel._search.focus_force()
    spin(tk_root, 0.1)
    panel._search.insert(0, "calcul")
    spin(tk_root, 0.2)
    assert tile_keys(panel) == ["calculator"]
    panel._clear_search()
    spin(tk_root, 0.2)
    assert len(tile_keys(panel)) == len(lc.QUICK) + len(lc.APPS)


def test_no_match_shows_a_message(make_launcher, tk_root):
    panel = make_launcher()
    panel._search.focus_force()
    spin(tk_root, 0.1)
    panel._search.insert(0, "zzzzzz")
    spin(tk_root, 0.2)
    texts = [panel._canvas.itemcget(i, "text") for i in panel._canvas.find_withtag("content") if panel._canvas.type(i) == "text"]
    assert any("Nenhuma ferramenta" in t for t in texts)


def test_enter_launches_the_first_match(make_launcher, spawned, tk_root):
    panel = make_launcher()
    panel._search.focus_force()
    spin(tk_root, 0.1)
    panel._search.insert(0, "pomodoro")
    spin(tk_root, 0.2)
    panel._search.event_generate("<Return>")
    panel.update()
    assert spawned == [["--pomodoro"]]


def test_typing_anywhere_starts_a_search(make_launcher, tk_root):
    panel = make_launcher()
    panel.winfo_toplevel().focus_force()
    tk_root.update()
    panel._on_key(type("E", (), {"widget": panel._canvas, "state": 0, "char": "g"})())
    assert panel._search.get().endswith("g") and panel._query() == "g"


def test_control_keys_do_not_start_a_search(make_launcher):
    panel = make_launcher()
    panel._on_key(type("E", (), {"widget": panel._canvas, "state": 4, "char": "\x03"})())
    assert panel._query() == ""


def test_the_placeholder_is_not_treated_as_a_query(make_launcher):
    panel = make_launcher()
    assert panel._search.get() == panel._placeholder and panel._query() == ""


def test_the_grid_reflows_when_the_window_gets_narrower(make_launcher, tk_root):
    panel = make_launcher()
    wide = max(x for _, x, _ in lc.compute_layout(lc.grouped(), panel._canvas.winfo_width(), 80).tiles)
    panel.winfo_toplevel().geometry("700x700+0+0")
    spin(tk_root, 0.4)
    xs = [panel._canvas.bbox(i)[0] for i in panel._canvas.find_withtag("body")]
    assert max(xs) < wide and max(xs) + lc.TILE <= panel._canvas.winfo_width()


def test_wheel_scrolls_the_content_but_not_the_wallpaper_or_header(make_launcher, tk_root):
    panel = make_launcher("820x560+0+0")
    canvas = panel._canvas
    tile = canvas.find_withtag("t:ide")[0]
    before = canvas.bbox(tile)[1]
    wall_before = canvas.bbox(canvas.find_withtag("wall")[0])
    canvas.event_generate("<Button-5>")
    panel.update()
    assert canvas.bbox(tile)[1] < before
    assert canvas.bbox(canvas.find_withtag("wall")[0]) == wall_before
    assert panel._offset < 0


def test_scrolling_stops_at_the_top_and_at_the_bottom(make_launcher):
    panel = make_launcher("820x560+0+0")
    panel._canvas.event_generate("<MouseWheel>", delta=120)
    panel.update()
    assert panel._offset == 0
    for _ in range(200):
        panel._canvas.event_generate("<MouseWheel>", delta=-120)
    panel.update()
    visible = panel._canvas.winfo_height() - lc.HEADER_H - lc.TASKBAR_H - 10
    assert panel._offset == visible - panel._content_height


def test_scroll_indicator_only_exists_when_there_is_something_to_scroll(make_launcher):
    panel = make_launcher("820x560+0+0")
    assert panel._canvas.find_withtag("thumb")
    width = panel._canvas.winfo_width()
    panel._draw_scroll_thumb(width, panel._content_height + lc.HEADER_H + lc.TASKBAR_H + 20)
    assert not panel._canvas.find_withtag("thumb")


def test_context_menu_offers_folder_choice_only_for_tools_that_take_one(make_launcher, monkeypatch):
    panel = make_launcher()
    labels: dict[str, list[str]] = {}

    class FakeMenu:
        def __init__(self, *a, **k):
            self.items: list[str] = []

        def add_command(self, label, command=None, **_kw):
            self.items.append(label)

        def add_separator(self):
            pass

        def tk_popup(self, *a):
            labels[self.key] = self.items

        def grab_release(self):
            pass

    for key in ("git", "paint", "diff", "ide", "sql"):
        menu = FakeMenu()
        menu.key = key
        monkeypatch.setattr(lc.tk, "Menu", lambda *a, _m=menu, **k: _m)
        panel._context_menu(type("E", (), {"x_root": 0, "y_root": 0})(), lc.app_by_key(key))
    assert labels["sql"][0] == "Abrir"
    assert "Abrir pasta…" not in labels["sql"] and "Abrir arquivo…" not in labels["sql"]
    assert "Abrir pasta…" in labels["git"] and "Abrir arquivo…" not in labels["git"]
    assert "Abrir arquivo…" in labels["paint"] and "Abrir pasta…" not in labels["paint"]
    assert "Comparar dois arquivos…" in labels["diff"]
    assert {"Abrir pasta…", "Abrir arquivo…"} <= set(labels["ide"])


def test_open_with_passes_the_chosen_path(make_launcher, spawned, monkeypatch):
    panel = make_launcher()
    monkeypatch.setattr(lc.filedialog, "askdirectory", lambda **k: "/meu/projeto")
    panel._open_with(lc.app_by_key("git"), "dir")
    assert spawned == [["--git", "/meu/projeto"]]


def test_open_with_cancelled_dialog_launches_nothing(make_launcher, spawned, monkeypatch):
    panel = make_launcher()
    monkeypatch.setattr(lc.filedialog, "askdirectory", lambda **k: "")
    panel._open_with(lc.app_by_key("git"), "dir")
    assert spawned == []


def test_compare_needs_both_files(make_launcher, spawned, monkeypatch):
    panel = make_launcher()
    answers = iter(["a.py", ""])
    monkeypatch.setattr(lc.filedialog, "askopenfilename", lambda **k: next(answers))
    panel._open_with(lc.app_by_key("diff"), "two")
    assert spawned == []
    answers = iter(["a.py", "b.py"])
    panel._last_launch.clear()
    panel._open_with(lc.app_by_key("diff"), "two")
    assert spawned == [["--diff", "a.py", "b.py"]]


def test_destroying_the_panel_cancels_the_clock_timer(make_launcher, tk_root):
    panel = make_launcher()
    assert panel._clock_job is not None
    panel.winfo_toplevel().destroy()
    spin(tk_root, 0.1)
    assert panel._clock_job is None


@pytest.mark.parametrize("name", ["fluent_dark", "fluent_light", "sepia", "github_light"])
def test_renders_in_dark_and_light_themes(tk_root, name, spawned):
    from src.theme.manager import ThemeManager

    window = tk.Toplevel(tk_root)
    window.geometry("900x640+0+0")
    panel = lc.LauncherPanel(window, ThemeManager(name), ConfigManager())
    panel.pack(fill="both", expand=True)
    spin(tk_root)
    try:
        assert len(tile_keys(panel)) == len(lc.QUICK) + len(lc.APPS)
    finally:
        window.destroy()
