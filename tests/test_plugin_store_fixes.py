"""Correções do sistema de plugins: id de instalação, caminho local da loja e timers."""

from __future__ import annotations

import threading
import time
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.plugins import loader as loader_mod
from src.plugins.api import PluginAPI
from src.plugins.loader import PluginLoader
from src.plugins.store import PluginStoreClient

PLUGIN_SOURCE = (
    "PLUGIN = {'name': 'Meu Plugin', 'version': '1.0.0'}\n"
    "def activate(api):\n    pass\n"
)


def make_zip(path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("plugin.py", PLUGIN_SOURCE)
    return path


@pytest.fixture()
def plugins_dir(tmp_path, monkeypatch):
    target = tmp_path / "plugins"
    target.mkdir()
    monkeypatch.setattr(loader_mod, "PLUGINS_DIR", target)
    return target


@pytest.fixture()
def plugin_loader(plugins_dir):
    return PluginLoader(PluginAPI(MagicMock()))


# Id da instalação


def test_install_uses_the_explicit_plugin_id_not_the_temporary_file_name(plugin_loader, plugins_dir, tmp_path):
    """Regressão: a loja baixa para um temporário de nome aleatório e o id virava esse nome."""
    temp = make_zip(tmp_path / "codis_plugin_meu_x8k2q9.zip")
    plugin_loader.install_from_path(temp, plugin_id="meu_plugin")
    installed = sorted(p.name for p in plugins_dir.iterdir())
    assert "meu_plugin" in installed
    assert not any("x8k2q9" in name for name in installed)


def test_reinstalling_the_same_plugin_reuses_its_folder(plugin_loader, plugins_dir, tmp_path):
    for suffix in ("aaaa", "bbbb", "cccc"):
        plugin_loader.install_from_path(make_zip(tmp_path / f"tmp_{suffix}.zip"), plugin_id="meu_plugin")
    assert [p.name for p in plugins_dir.iterdir()] == ["meu_plugin"]


def test_file_names_with_spaces_still_install(plugin_loader, plugins_dir, tmp_path):
    plugin_loader.install_from_path(make_zip(tmp_path / "Meu Plugin Novo.zip"))
    assert (plugins_dir / "Meu Plugin Novo").exists()


def test_without_an_explicit_id_the_file_name_is_used(plugin_loader, plugins_dir, tmp_path):
    plugin_loader.install_from_path(make_zip(tmp_path / "outro.zip"))
    assert (plugins_dir / "outro").exists()


@pytest.mark.parametrize("bad", ["", ".", "..", "../fora", "a/b", "a\\b"])
def test_unsafe_plugin_ids_are_rejected(plugin_loader, plugins_dir, tmp_path, bad):
    with pytest.raises(RuntimeError, match="inválido"):
        plugin_loader.install_from_path(make_zip(tmp_path / "p.zip"), plugin_id=bad)
    assert list(plugins_dir.iterdir()) == []
    assert not (tmp_path / "fora").exists()


def test_store_passes_the_entry_id_to_the_installer():
    import inspect

    from src.plugins import store

    source = inspect.getsource(store.PluginStorePanel)
    assert "plugin_id=entry.id" in source


# Set_repo


@pytest.mark.skipif(not hasattr(Path, "is_absolute"), reason="sempre disponível")
def test_set_repo_keeps_the_leading_slash_of_an_absolute_local_index(tmp_path):
    index = tmp_path / "indice.json"
    index.write_text("[]", encoding="utf-8")
    client = PluginStoreClient()
    client.set_repo(str(index))
    assert client._local_path == str(index.resolve())
    assert client._repo == str(index)


def test_set_repo_absolute_posix_path_is_not_turned_into_a_relative_one():
    client = PluginStoreClient()
    client.set_repo("/tmp/inexistente/indice.json")
    assert client._repo == "/tmp/inexistente/indice.json"
    assert client._repo.startswith("/")


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("https://github.com/dono/repo/", "dono/repo"),
        ("/dono/repo/", "dono/repo"),
        ("dono/repo", "dono/repo"),
        ("  dono/repo  ", "dono/repo"),
    ],
)
def test_set_repo_normalizes_github_style_names(given, expected):
    client = PluginStoreClient()
    client.set_repo(given)
    assert client._repo == expected


def test_set_repo_custom_url_drops_only_the_trailing_slash():
    client = PluginStoreClient()
    client.set_repo("https://exemplo.com/indice.json/")
    assert client._custom_url == "https://exemplo.com/indice.json"


# Timers


def make_api() -> PluginAPI:
    app = MagicMock()
    # A UI real executa o callback na thread principal; aqui basta rodá-lo na hora.
    app._root.after.side_effect = lambda _ms, fn: fn()
    return PluginAPI(app, plugin_id="t")


def test_clear_timer_inside_its_own_interval_callback_stops_the_interval():
    """Regressão: o intervalo seguia agendando depois de se cancelar de dentro do callback."""
    api = make_api()
    calls: list[int] = []
    handle: list[int] = []

    def tick():
        calls.append(1)
        api.clear_timer(handle[0])

    handle.append(api.set_interval(20, tick))
    time.sleep(0.4)
    assert calls == [1]


def test_clear_timer_from_outside_still_stops_the_interval():
    api = make_api()
    calls: list[int] = []
    handle = api.set_interval(20, lambda: calls.append(1))
    time.sleep(0.15)
    api.clear_timer(handle)
    seen = len(calls)
    time.sleep(0.15)
    assert seen >= 1 and len(calls) == seen


def test_clear_timer_unknown_handle_is_harmless():
    make_api().clear_timer(99999)


def test_interval_keeps_running_until_cleared():
    api = make_api()
    ticks = threading.Event()
    count = []

    def tick():
        count.append(1)
        if len(count) >= 3:
            ticks.set()

    handle = api.set_interval(15, tick)
    assert ticks.wait(2)
    api.clear_timer(handle)
