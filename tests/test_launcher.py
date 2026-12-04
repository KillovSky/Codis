"""Tela inicial: catálogo, busca, layout, ícones e abertura das ferramentas (sem janela)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from src import pyexec, standalone
from src.ui import launcher as lc

LOCALES = Path(__file__).resolve().parent.parent / "src" / "locales"


# Catálogo


def test_every_standalone_mode_has_a_shortcut_and_vice_versa():
    modes = set(standalone._ALL_MODES) - {"--home"}
    flags = {a.flag for a in lc.APPS if a.flag}
    assert modes == flags, (sorted(modes - flags), sorted(flags - modes))


def test_the_editor_shortcut_is_the_only_one_without_a_flag():
    assert [a.key for a in lc.APPS if not a.flag] == ["ide"]


def test_keys_and_flags_are_unique():
    assert len({a.key for a in lc.APPS}) == len(lc.APPS)
    flags = [a.flag for a in lc.APPS if a.flag]
    assert len(set(flags)) == len(flags)


def test_every_shortcut_has_an_icon_a_known_category_and_a_valid_color():
    categories = {k for k, _ in lc.CATEGORIES}
    for app in lc.APPS:
        assert app.key in lc.ICONS, app.key
        assert app.category in categories, app.key
        assert len(app.color) == 7 and app.color.startswith("#"), app.key
        int(app.color[1:], 16)
        assert app.arg in ("", "dir", "file", "two", "any"), app.key


def test_every_category_is_used_and_the_dock_points_to_real_shortcuts():
    # "recent" é montada na hora, a partir do histórico; as demais vêm do catálogo.
    assert {a.category for a in (*lc.APPS, *lc.QUICK)} == {k for k, _ in lc.CATEGORIES} - {"recent"}
    assert all(lc.app_by_key(k) for k in lc.DOCK)


@pytest.mark.parametrize("language", ["pt-BR", "en"])
def test_every_shortcut_and_category_is_translated(language):
    data = json.loads((LOCALES / f"{language}.json").read_text(encoding="utf-8"))
    missing = [
        key
        for app in (*lc.APPS, *lc.QUICK)
        for key in (f"launcher.app.{app.key}.title", f"launcher.app.{app.key}.desc")
        if key not in data
    ] + [f"launcher.cat.{k}" for k, _ in lc.CATEGORIES if f"launcher.cat.{k}" not in data]
    assert missing == []


# Busca


@pytest.mark.parametrize(
    ("text", "expected"),
    [("Calculadora", "calculadora"), ("Mídia e ARTE", "midia e arte"), ("Ação", "acao"), ("", "")],
)
def test_fold_ignores_case_and_accents(text, expected):
    assert lc.fold(text) == expected


def test_search_matches_title_description_key_and_flag_without_accents():
    assert lc.matches(lc.app_by_key("calculator"), "calculadora")
    assert lc.matches(lc.app_by_key("git"), "commits")
    assert lc.matches(lc.app_by_key("color"), "color-picker")
    assert lc.matches(lc.app_by_key("player"), "AUDIO video")
    assert not lc.matches(lc.app_by_key("git"), "calculadora")


def test_every_word_of_the_query_must_match():
    assert [a.key for _, items in lc.grouped("zen player") for a in items] == ["player"]


def test_empty_query_lists_everything_grouped_in_category_order():
    groups = lc.grouped("")
    assert [k for k, _ in groups] == [k for k, _ in lc.CATEGORIES if k != "recent"]
    assert sum(len(items) for _, items in groups) == len(lc.APPS) + len(lc.QUICK)


def test_categories_without_matches_disappear():
    groups = lc.grouped("pomodoro")
    assert [k for k, _ in groups] == ["prod"]
    assert lc.grouped("zzzzzz") == []


# Layout


def test_layout_has_at_least_one_column_even_in_a_tiny_window():
    layout = lc.compute_layout(lc.grouped(), 10, 0)
    assert layout.columns == 1 and len(layout.tiles) == len(lc.APPS) + len(lc.QUICK)


def test_layout_uses_as_many_columns_as_fit():
    width = 2 * lc.PAD_X + 5 * lc.CELL_W
    assert lc.compute_layout(lc.grouped(), width, 0).columns == 5


def test_tiles_never_overlap_and_stay_inside_the_window():
    for width in (400, 820, 1180, 1900):
        layout = lc.compute_layout(lc.grouped(), width, 90)
        boxes = [(cx - lc.CELL_W // 2, y, cx + lc.CELL_W // 2, y + lc.CELL_H) for _, cx, y in layout.tiles]
        assert all(0 <= b[0] and b[2] <= max(width, lc.CELL_W) for b in boxes), width
        for i, a in enumerate(boxes):
            for b in boxes[i + 1 :]:
                assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], (width, a, b)


def test_each_section_title_sits_above_its_tiles():
    layout = lc.compute_layout(lc.grouped(), 900, 80)
    first_tile_y = {}
    for app, _, y in layout.tiles:
        first_tile_y.setdefault(app.category, y)
    for category, _, title_y in layout.titles:
        assert title_y < first_tile_y[category]


def test_layout_height_covers_the_last_row():
    layout = lc.compute_layout(lc.grouped(), 900, 80)
    last = max(y for _, _, y in layout.tiles)
    assert 80 + layout.height >= last + lc.CELL_H


def test_layout_of_nothing_is_empty():
    layout = lc.compute_layout([], 900, 80)
    assert layout.tiles == () and layout.titles == () and layout.height == 0


# Ícones


class RecordingCanvas:
    """Canvas falso que guarda o que foi desenhado."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple, dict]] = []

    def __getattr__(self, name):
        if not name.startswith("create_"):
            raise AttributeError(name)
        return lambda *args, **kw: self.calls.append((name, args, kw))


@pytest.mark.parametrize("key", sorted(lc.ICONS))
def test_icon_draws_something_inside_its_box(key):
    canvas = RecordingCanvas()
    lc.draw_icon(canvas, key, 100, 200, 80, "#ffffff", ("t",))
    assert canvas.calls, key
    for name, args, kw in canvas.calls:
        assert kw["tags"] == ("t",)
        coords = args if name != "create_text" else args[:2]
        xs, ys = coords[0::2], coords[1::2]
        assert all(100 - 40.01 <= x <= 100 + 40.01 for x in xs), (key, name, xs)
        assert all(200 - 40.01 <= y <= 200 + 40.01 for y in ys), (key, name, ys)


def test_icon_line_width_grows_with_the_icon_size():
    small, big = RecordingCanvas(), RecordingCanvas()
    lc.draw_icon(small, "ide", 0, 0, 24, "#fff", ())
    lc.draw_icon(big, "ide", 0, 0, 96, "#fff", ())
    assert big.calls[0][2]["width"] > small.calls[0][2]["width"] >= 2


# Abertura


def test_launch_args_for_tools_and_for_the_editor():
    assert lc.launch_args(lc.app_by_key("sql")) == ["--sql"]
    assert lc.launch_args(lc.app_by_key("git"), ["/proj"]) == ["--git", "/proj"]
    assert lc.launch_args(lc.app_by_key("diff"), ["a.py", "b.py"]) == ["--diff", "a.py", "b.py"]


def test_the_editor_is_opened_with_the_editor_flag_so_it_never_loops_back_to_home():
    assert lc.launch_args(lc.app_by_key("ide")) == ["--editor"]
    assert lc.launch_args(lc.app_by_key("ide"), ["/proj"]) == ["--editor", "/proj"]


# Spawn_codis


class FakePopen:
    instances: list[FakePopen] = []

    def __init__(self, cmd, **kwargs):
        self.cmd, self.kwargs = cmd, kwargs
        self.waited = False
        FakePopen.instances.append(self)

    def wait(self):
        self.waited = True


@pytest.fixture()
def fake_popen(monkeypatch):
    FakePopen.instances = []
    monkeypatch.setattr(pyexec.subprocess, "Popen", FakePopen)
    return FakePopen


def test_spawn_codis_appends_args_to_the_new_window_command(fake_popen, monkeypatch):
    monkeypatch.setattr(pyexec, "new_window_command", lambda: ["codis", "--venv", "v"])
    pyexec.spawn_codis(["--sql"])
    assert fake_popen.instances[0].cmd == ["codis", "--venv", "v", "--sql"]


def test_spawn_codis_does_not_wait_for_the_child_on_the_calling_thread(fake_popen):
    """Regressão: ``with Popen(...)`` bloqueava a interface até a nova janela fechar."""
    import threading

    caller = threading.current_thread()
    seen = []
    FakePopen.wait = lambda self: seen.append(threading.current_thread())  # noqa: E731
    pyexec.spawn_codis([])
    for t in threading.enumerate():
        if t.name == "codis-reaper":
            t.join(1)
    assert seen and seen[0] is not caller


def test_spawn_codis_restarts_the_depth_counter(fake_popen, monkeypatch):
    monkeypatch.setenv(pyexec.ENV_DEPTH, "3")
    pyexec.spawn_codis([])
    assert pyexec.ENV_DEPTH not in fake_popen.instances[0].kwargs["env"]


def test_spawn_codis_detaches_the_child(fake_popen):
    pyexec.spawn_codis([])
    kwargs = fake_popen.instances[0].kwargs
    if sys.platform == "win32":
        # No Windows o stdin é herdado: redirecioná-lo para NUL fazia o shell fechar após o prompt.
        assert "stdin" not in kwargs
        assert kwargs["creationflags"] & subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        assert kwargs["stdin"] == subprocess.DEVNULL
        assert kwargs["start_new_session"] is True


# Dispatch


@pytest.fixture()
def home_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(standalone, "run_home", lambda: calls.append("home"))
    monkeypatch.setitem(standalone._SPECIAL, "--home", lambda: calls.append("home"))
    return calls


def test_home_flag_opens_the_home_screen(home_calls):
    assert standalone.dispatch(["--home"]) is True
    assert home_calls == ["home"]


def test_no_arguments_opens_the_editor_by_default(home_calls, monkeypatch):
    monkeypatch.setattr(standalone, "_starts_with_home", lambda: False)
    assert standalone.dispatch([]) is False
    assert home_calls == []


def test_no_arguments_opens_home_when_the_preference_says_so(home_calls, monkeypatch):
    monkeypatch.setattr(standalone, "_starts_with_home", lambda: True)
    assert standalone.dispatch([]) is True
    assert home_calls == ["home"]


def test_editor_flag_forces_the_editor_and_is_removed_from_argv(home_calls, monkeypatch):
    monkeypatch.setattr(standalone, "_starts_with_home", lambda: True)
    monkeypatch.setattr(sys, "argv", ["codis", "--editor", "a.py"])
    assert standalone.dispatch(["--editor", "a.py"]) is False
    assert sys.argv == ["codis", "a.py"] and home_calls == []


def test_files_on_the_command_line_always_open_the_editor(home_calls, monkeypatch):
    monkeypatch.setattr(standalone, "_starts_with_home", lambda: True)
    assert standalone.dispatch(["a.py"]) is False and home_calls == []


def test_startup_preference_is_read_from_the_config(monkeypatch, tmp_path):
    from src.config import ConfigManager

    cfg = ConfigManager()
    assert standalone._starts_with_home() is False
    cfg.set("startup_screen", "launcher")
    cfg.save()
    assert standalone._starts_with_home() is True


def test_startup_screen_rejects_unknown_values():
    from src.config import ConfigManager

    cfg = ConfigManager()
    assert cfg.get("startup_screen") == "editor"
    cfg._data["startup_screen"] = "desktop"
    cfg._coerce_types()
    assert cfg.get("startup_screen") == "editor"
    cfg._data["startup_screen"] = "launcher"
    cfg._coerce_types()
    assert cfg.get("startup_screen") == "launcher"


def test_every_registry_panel_class_can_be_imported():
    """Cada modo registrado aponta para uma classe que existe (erro de digitação só aparecia ao clicar)."""
    import importlib

    from src import standalone

    for flag, spec in standalone._REGISTRY.items():
        if not spec.cls_path:
            continue
        module, cls = spec.cls_path.rsplit(".", 1)
        assert hasattr(importlib.import_module(module), cls), f"{flag}: {spec.cls_path}"


def test_every_special_runner_is_callable_and_listed_in_help():
    from src import standalone

    for flag, runner in standalone._SPECIAL.items():
        assert callable(runner), flag
        assert flag in standalone._ALL_MODES or flag == "--a11y", flag


def test_new_tools_are_in_the_catalog_with_icons():
    from src.ui import launcher

    for key in ("search", "deps", "serve", "newproject", "encode", "generate", "hex", "time", "trash", "performance", "settings"):
        assert key in launcher.ICONS
        assert launcher.app_by_key(key).flag.startswith("--")


# Atalhos e teclado


def test_quick_actions_have_unique_keys_icons_and_an_action():
    keys = [a.key for a in lc.QUICK]
    assert len(set(keys)) == len(keys) and not set(keys) & {a.key for a in lc.APPS}
    for app in lc.QUICK:
        assert app.action and not app.flag and app.icon in lc.ICONS, app.key


def test_recent_entries_open_their_path_and_appear_first():
    from pathlib import Path

    folder_path, file_path = Path("/tmp/projeto"), Path("/tmp/a.py")
    folder = lc.recent_entry(0, "dir", folder_path)
    file = lc.recent_entry(1, "file", file_path)
    assert folder.action == f"open:{folder_path}" and folder.icon == "recent_dir"
    assert file.action == f"open:{file_path}" and file.icon == "recent_file"
    groups = lc.grouped("", [folder, file])
    assert [k for k, _ in groups][:2] == ["recent", "quick"]
    assert [a.title for a in groups[0][1]] == ["projeto", "a.py"]


def test_recents_are_found_by_search():
    from pathlib import Path

    entry = lc.recent_entry(0, "dir", Path("/tmp/meu_site"))
    assert [k for k, _ in lc.grouped("meu_site", [entry])] == ["recent"]


def _tiles(rows):
    """``rows``: lista de linhas, cada uma com as chaves dos azulejos (3 colunas de 100 px)."""
    out = []
    for r, keys in enumerate(rows):
        for c, key in enumerate(keys):
            out.append((lc.AppEntry(key, "--x", "dev", key, "", "#000000"), 50 + c * 100, r * 140))
    return out


def test_neighbor_tile_moves_horizontally_in_grid_order():
    tiles = _tiles([["a", "b", "c"], ["d", "e"]])
    assert lc.neighbor_tile(tiles, "a", 1, 0) == "b"
    assert lc.neighbor_tile(tiles, "c", 1, 0) == "d"
    assert lc.neighbor_tile(tiles, "a", -1, 0) is None
    assert lc.neighbor_tile(tiles, "e", 1, 0) is None


def test_neighbor_tile_moves_vertically_to_the_aligned_tile():
    tiles = _tiles([["a", "b", "c"], ["d", "e"]])
    assert lc.neighbor_tile(tiles, "b", 0, 1) == "e"
    assert lc.neighbor_tile(tiles, "c", 0, 1) == "e"  # última coluna da linha curta
    assert lc.neighbor_tile(tiles, "e", 0, -1) == "b"
    assert lc.neighbor_tile(tiles, "a", 0, -1) is None
    assert lc.neighbor_tile(tiles, "d", 0, 1) is None


def test_neighbor_tile_starts_at_the_first_when_nothing_is_selected():
    tiles = _tiles([["a", "b"]])
    assert lc.neighbor_tile(tiles, "", 1, 0) == "a"
    assert lc.neighbor_tile([], "", 1, 0) is None
