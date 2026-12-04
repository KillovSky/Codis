"""Verificação estática, registros e ciclo de vida de plugins."""

import io
import zipfile
from unittest.mock import MagicMock

import pytest

from src.plugins import loader as loader_mod
from src.plugins.api import PluginAPI
from src.plugins.loader import PluginLoader
from src.plugins.registry import CommandInfo, CommandTable, HookTable
from src.plugins.safety import (
    UnsafeArchiveError,
    compat_problem,
    extract_zip,
    fingerprint,
    read_manifest_static,
    scan_source,
)


# Safety


def test_scan_ignores_imports_in_strings_and_comments():
    found = scan_source('"""import os"""\n# import subprocess\nx = "import socket"\n')
    assert not found


def test_scan_flags_dynamic_calls_and_blocked_imports():
    found = scan_source("import os\nfrom json import dumps\neval('1')\n__import__('x')\n")
    assert found.blocked == ["os"]
    assert "eval()" in found.calls and "__import__()" in found.calls


def test_scan_flags_internal_attribute_access():
    assert "acesso a .__subclasses__" in scan_source("x = ().__class__.__subclasses__()").calls


def test_scan_falls_back_to_regex_on_syntax_error():
    assert scan_source("import ctypes\ndef (:").blocked == ["ctypes"]


def test_manifest_read_without_executing():
    src = 'MANIFEST = PluginManifest(name="p", version="2.0", isolated=True, dependencies=["a"])\nraise SystemExit\n'
    data = read_manifest_static(src)
    assert data == {"name": "p", "version": "2.0", "isolated": True, "dependencies": ["a"]}


def test_compat_problem():
    from src.plugins.api import PluginManifest

    assert compat_problem(PluginManifest(name="x", min_codis="9.0.0"), "1.0.3", "4.0")
    assert compat_problem(PluginManifest(name="x", api_version="5.0"), "1.0.3", "4.0")
    assert compat_problem(PluginManifest(name="x"), "1.0.3", "4.0") == ""


def test_fingerprint_covers_helper_modules(tmp_path):
    folder = tmp_path / "p"
    folder.mkdir()
    (folder / "plugin.py").write_text("x = 1\n")
    (folder / "helper.py").write_text("y = 1\n")
    before = fingerprint(folder)
    (folder / "helper.py").write_text("y = 2\n")
    assert fingerprint(folder) != before


def _zip(entries: dict[str, str]) -> zipfile.ZipFile:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, text in entries.items():
            zf.writestr(name, text)
    buf.seek(0)
    return zipfile.ZipFile(buf)


def test_extract_zip_rejects_path_traversal(tmp_path):
    with pytest.raises(UnsafeArchiveError):
        extract_zip(_zip({"plugin.py": "", "../evil.py": "x"}), tmp_path / "dest")
    assert not (tmp_path / "evil.py").exists()


def test_extract_zip_enforces_size_while_reading(tmp_path):
    with pytest.raises(UnsafeArchiveError):
        extract_zip(_zip({"plugin.py": "a" * 5000}), tmp_path / "d", max_bytes=100)


def test_extract_zip_drops_single_top_folder(tmp_path):
    extract_zip(_zip({"meu/plugin.py": "x", "meu/a/b.py": "y"}), tmp_path / "d")
    assert (tmp_path / "d" / "plugin.py").exists() and (tmp_path / "d" / "a" / "b.py").exists()


# Registry


def test_hooks_priority_isolation_and_flexible_arity():
    table, seen = HookTable(), []
    table.add("e", lambda: seen.append("baixa"), priority=0)
    table.add("e", lambda p: seen.append(p), priority=5)
    table.add("e", lambda: 1 / 0)
    assert table.fire("e", "alta") == 2
    assert seen == ["alta", "baixa"]


def test_hooks_once_style_removal_during_fire_does_not_skip_next():
    table, seen = HookTable(), []

    def first():
        seen.append(1)
        table.remove("e", first)

    table.add("e", first, priority=2)
    table.add("e", lambda: seen.append(2), priority=1)
    table.fire("e")
    assert seen == [1, 2]


def test_hooks_veto_and_language_filter():
    table = HookTable()
    table.add("antes", lambda: False)
    table.add("py", lambda: 1, lang="python")
    assert table.veto("antes") is True
    assert table.fire("py", lang="rust") == 0
    assert table.fire("py", lang="python") == 1


def test_hooks_remove_owner():
    table = HookTable()
    table.add("e", lambda: None, owner="a")
    table.add("e", lambda: None, owner="b")
    assert table.remove_owner("a") == 1
    assert table.owners("e") == ["b"]


def test_command_wraps_order_and_cancel():
    cmds, log = CommandTable(), []
    cmds.register(CommandInfo("c", "C", lambda x: log.append(("run", x)) or x * 2))
    cmds.wrap("c", "around", lambda nxt, x: nxt(x) + 1)
    cmds.wrap("c", "after", lambda res, x: log.append(("after", res)))
    assert cmds.run("c", 5) == 11
    assert log == [("run", 5), ("after", 11)]
    cmds.wrap("c", "before", lambda x: False)
    assert cmds.run("c", 5) is None


def test_command_when_hides_and_blocks():
    cmds = CommandTable()
    cmds.register(CommandInfo("c", "C", lambda: "ok", when=lambda: False))
    assert cmds.all(only_available=True) == []
    assert cmds.run("c") is None


# PluginAPI


def _app():
    app = MagicMock()
    app._plugin_hooks, app._commands = HookTable(), CommandTable()
    app._extensions = MagicMock()
    app._root.after.side_effect = lambda _ms, fn: fn()
    return app


def test_teardown_removes_hooks_and_commands():
    app = _app()
    api = PluginAPI(app, "meu")
    api.on("file_open", lambda: None)
    api.register_command("meu.x", "X", lambda: None)
    assert app._plugin_hooks.handlers("file_open") and app._commands.get("meu.x")
    api._teardown()
    assert not app._plugin_hooks.handlers("file_open")
    assert app._commands.get("meu.x") is None


def test_wrap_command_is_undone_on_teardown():
    app = _app()
    app._commands.register(CommandInfo("core.x", "X", lambda: "base"))
    api = PluginAPI(app, "meu")
    api.wrap_command("core.x", around=lambda nxt: nxt() + "+")
    assert api.run_command("core.x") == "base+"
    api._teardown()
    assert api.run_command("core.x") == "base"


def test_config_hides_credentials_and_protects_security_keys():
    app = _app()
    app._cfg.get.return_value = "segredo"
    api = PluginAPI(app, "meu")
    assert api.get_config("github_token", "padrao") == "padrao"
    with pytest.raises(PermissionError):
        api.set_config("updater_url", "http://x")
    with pytest.raises(PermissionError):
        api.set_config("plugin_isolation", False)


def test_workspace_files_exclude_and_skip_dirs(tmp_path):
    app = _app()
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("")
    (tmp_path / "dist" / "deep").mkdir(parents=True)
    (tmp_path / "dist" / "deep" / "b.py").write_text("")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "c.py").write_text("")
    api = PluginAPI(app, "meu")
    api.get_workspace_folder = lambda: tmp_path
    names = {p.name for p in api.get_workspace_files("**/*.py", exclude=["**/dist/**"])}
    assert names == {"a.py"}


# Loader


@pytest.fixture
def loader(tmp_path, monkeypatch):
    plugins = tmp_path / "plugins"
    plugins.mkdir()
    monkeypatch.setattr(loader_mod, "PLUGINS_DIR", plugins)
    monkeypatch.setattr(loader_mod, "_load_trusted_plugins", lambda: {})
    monkeypatch.setattr(loader_mod, "_save_trusted_plugins", lambda _t: None)
    return PluginLoader(PluginAPI(_app(), "")), plugins


IMP = "from src.plugins.api import PluginManifest\n"
GOOD = IMP + 'MANIFEST = PluginManifest(name="p")\ndef activate(api):\n    api.on("e", lambda: None)\n'


def test_blocked_plugin_without_callback_is_refused(loader):
    ld, plugins = loader
    (plugins / "ruim.py").write_text("import subprocess\n" + GOOD)
    assert ld.load_file(plugins / "ruim.py") is False
    assert "ruim" in ld.errors and "ruim" not in ld.plugins


def test_zip_with_traversal_fails_to_install_and_keeps_old(loader, tmp_path):
    ld, plugins = loader
    (plugins / "p.py").write_text(GOOD)
    assert ld.load_file(plugins / "p.py") is True
    bad = tmp_path / "p.zip"
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("plugin.py", GOOD)
        zf.writestr("../fora.py", "x")
    with pytest.raises(RuntimeError):
        ld.install_from_path(bad, plugin_id="p")
    assert (plugins / "p.py").exists() and "p" in ld.plugins
    assert not (tmp_path / "fora.py").exists()


def test_failed_activation_is_rolled_back(loader):
    ld, plugins = loader
    (plugins / "q.py").write_text(
        IMP + 'MANIFEST = PluginManifest(name="q")\n'
        'def activate(api):\n    api.on("e", lambda: None)\n    raise RuntimeError("falhou")\n'
    )
    assert ld.load_file(plugins / "q.py") is False
    assert "falhou" in ld.errors["q"]
    assert not ld._app_api._app._plugin_hooks.handlers("e")


def test_incompatible_plugin_is_not_executed(loader):
    ld, plugins = loader
    marker = plugins.parent / "executou"
    (plugins / "novo.py").write_text(
        IMP + f'open({str(marker)!r}, "w")\nMANIFEST = PluginManifest(name="n", min_codis="99.0.0")\n'
    )
    assert ld._load_one(plugins / "novo.py") is False
    assert not marker.exists()


def test_dependencies_load_first_and_missing_fails(loader):
    ld, plugins = loader
    (plugins / "base.py").write_text(GOOD.replace('"p"', '"base"'))
    (plugins / "topo.py").write_text(IMP + 'MANIFEST = PluginManifest(name="t", dependencies=["base"])\n')
    (plugins / "orfao.py").write_text(IMP + 'MANIFEST = PluginManifest(name="o", dependencies=["nao_existe"])\n')
    ld.load_all()
    assert {"base", "topo"} <= set(ld.plugins)
    assert "orfao" in ld.errors


def test_disable_removes_registrations_and_enable_restores(loader):
    ld, plugins = loader
    (plugins / "p.py").write_text(GOOD)
    ld.load_all()
    hooks = ld._app_api._app._plugin_hooks
    assert hooks.handlers("e")
    assert ld.toggle("p") is False and not hooks.handlers("e")
    assert ld.toggle("p") is True and hooks.handlers("e")


def test_dir_plugin_can_import_sibling_module(loader):
    ld, plugins = loader
    folder = plugins / "comp"
    folder.mkdir()
    (folder / "util.py").write_text("VALOR = 7\n")
    (folder / "plugin.py").write_text(
        IMP + 'from .util import VALOR\nMANIFEST = PluginManifest(name="c")\n'
        "def activate(api):\n    api.set_cfg = VALOR\n"
    )
    ld.load_all()
    assert "comp" in ld.plugins, ld.errors


# Loja


def test_store_rejects_download_with_wrong_hash(monkeypatch):
    from src.plugins.store import PluginEntry, PluginStoreClient

    client = PluginStoreClient.__new__(PluginStoreClient)
    monkeypatch.setattr(client, "_get_bytes", lambda _url: b"conteudo")
    entry = PluginEntry(id="x", name="x", description="", download_url="https://exemplo.test/x.zip", sha256="00" * 32)
    with pytest.raises(ValueError):
        client.download_plugin(entry)
    import hashlib

    entry.sha256 = hashlib.sha256(b"conteudo").hexdigest()
    assert client.download_plugin(entry) == b"conteudo"
