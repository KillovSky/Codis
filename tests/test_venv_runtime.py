"""Testes de src/venv_runtime.py: Codis rodando em cima de um ambiente virtual."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import venv
from pathlib import Path

import pytest

from src import pyexec, venv_runtime

ROOT = Path(__file__).resolve().parent.parent
PY_MM = f"{sys.version_info[0]}.{sys.version_info[1]}"
WIN = sys.platform == "win32"


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    """Cada teste começa e termina sem venv adotado e com sys.path/ambiente intactos."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "meta_path", list(sys.meta_path))
    monkeypatch.setenv("PATH", os.environ.get("PATH", ""))
    for var in ("VIRTUAL_ENV", "PYTHONHOME", venv_runtime.ENV_VENV):
        monkeypatch.delenv(var, raising=False)
    venv_runtime.reset_for_tests()
    yield
    venv_runtime.reset_for_tests()


def make_fake_venv(base: Path, name: str = "env", version: str | None = None) -> Path:
    """Estrutura mínima de venv (sem executar nada): pyvenv.cfg, python e site-packages."""
    root = base / name
    version = version or f"{PY_MM}.1"
    root.mkdir(parents=True)
    (root / "pyvenv.cfg").write_text(f"home = /usr/bin\nversion = {version}\n", encoding="utf-8")
    if WIN:
        (root / "Scripts").mkdir()
        (root / "Scripts" / "python.exe").write_bytes(b"")
        (root / "Lib" / "site-packages").mkdir(parents=True)
    else:
        (root / "bin").mkdir()
        (root / "bin" / "python").write_text("#!/bin/sh\n", encoding="utf-8")
        major_minor = ".".join(version.split(".")[:2])
        (root / "lib" / f"python{major_minor}" / "site-packages").mkdir(parents=True)
    return root


def site_of(root: Path) -> Path:
    return venv_runtime.site_packages_of(root)[0]


@pytest.fixture
def frozen(monkeypatch, tmp_path):
    """Simula o executável compilado, sem nenhum Python no sistema."""
    fake_exe = tmp_path / "Codis"
    fake_exe.write_text("#!/bin/sh\n")
    fake_exe.chmod(0o755)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "bundle"), raising=False)
    monkeypatch.delenv(pyexec.ENV_DEPTH, raising=False)
    monkeypatch.delenv(pyexec.ENV_PYTHON, raising=False)
    monkeypatch.setattr(pyexec, "_candidates", lambda: [])
    pyexec._system_python.cache_clear()
    yield fake_exe
    pyexec._system_python.cache_clear()


# Argv


def test_parse_argv_removes_venv_flags_only():
    cleaned, override, disabled = venv_runtime.parse_argv(
        ["a.py", "--venv", "/x/env", "b.py"]
    )
    assert cleaned == ["a.py", "b.py"] and override == "/x/env" and not disabled
    assert venv_runtime.parse_argv(["--venv=/y"])[1] == "/y"
    assert venv_runtime.parse_argv(["--no-venv", "f"]) == (["f"], None, True)
    assert venv_runtime.parse_argv(["--venv"])[0] == ["--venv"], "sem valor: não engole nada"


# Origem do venv


def test_resolve_target_priority(tmp_path):
    env = {"VIRTUAL_ENV": "/shell"}
    assert venv_runtime.resolve_target(env=env) == (Path("/shell"), venv_runtime.SRC_SHELL)
    venv_runtime.save_choice(Path("/saved"))
    assert venv_runtime.resolve_target(env=env) == (Path("/saved"), venv_runtime.SRC_SAVED)
    env[venv_runtime.ENV_VENV] = "/fromenv"
    assert venv_runtime.resolve_target(env=env) == (Path("/fromenv"), venv_runtime.SRC_ENV)
    assert venv_runtime.resolve_target("/flag", env=env) == (Path("/flag"), venv_runtime.SRC_FLAG)


def test_shell_venv_is_found_from_path_when_pyinstaller_stripped_virtual_env(tmp_path):
    root = make_fake_venv(tmp_path)
    bin_dir = str(venv_runtime.python_of(root).parent)
    path = os.pathsep.join(["/usr/bin", str(tmp_path / "bin"), bin_dir, "/bin"])
    assert venv_runtime.shell_venv({"PATH": path}) == root
    assert venv_runtime.resolve_target(env={"PATH": path}) == (root, venv_runtime.SRC_SHELL)
    assert venv_runtime.shell_venv({"PATH": "/usr/bin" + os.pathsep + "/bin"}) is None
    assert venv_runtime.shell_venv({"PATH": "", "VIRTUAL_ENV": "/declarado"}) == Path("/declarado")


def test_shell_venv_ignores_bin_dirs_that_are_not_venvs(tmp_path):
    (tmp_path / "x" / "bin").mkdir(parents=True)
    assert venv_runtime.shell_venv({"PATH": str(tmp_path / "x" / "bin")}) is None


@pytest.mark.parametrize("word", ["", "0", "off", "none", "system"])
def test_off_words_disable_adoption(word):
    venv_runtime.save_choice(Path("/saved"))
    assert venv_runtime.resolve_target(env={venv_runtime.ENV_VENV: word}) is None
    assert venv_runtime.resolve_target(word) is None


def test_no_venv_flag_wins_over_everything():
    venv_runtime.save_choice(Path("/saved"))
    env = {venv_runtime.ENV_VENV: "/e", "VIRTUAL_ENV": "/s"}
    assert venv_runtime.resolve_target("/flag", disabled=True, env=env) is None


def test_saved_choice_roundtrip_and_clear(tmp_path):
    assert venv_runtime.load_choice() is None
    venv_runtime.save_choice(tmp_path / "meu-env")
    assert venv_runtime.load_choice() == tmp_path / "meu-env"
    assert json.loads(venv_runtime.state_file().read_text())["python"] == PY_MM
    venv_runtime.save_choice(None)
    assert venv_runtime.load_choice() is None
    venv_runtime.state_file().write_text("{lixo", encoding="utf-8")
    assert venv_runtime.load_choice() is None


# Validação


def test_inspect_rejects_invalid_dirs(tmp_path):
    assert venv_runtime.inspect_venv(tmp_path / "nao-existe") is None
    (tmp_path / "vazio").mkdir()
    assert venv_runtime.inspect_venv(tmp_path / "vazio") is None
    sem_python = tmp_path / "semp"
    sem_python.mkdir()
    (sem_python / "pyvenv.cfg").write_text("version = 3.12.0\n")
    assert venv_runtime.inspect_venv(sem_python) is None


def test_inspect_reads_version_and_site_packages(tmp_path):
    root = make_fake_venv(tmp_path)
    info = venv_runtime.inspect_venv(root)
    assert info is not None
    assert info.version == tuple(sys.version_info[:2]) and info.abi_compatible
    assert info.site_dirs == (site_of(root),)
    other = venv_runtime.inspect_venv(make_fake_venv(tmp_path, "old", "3.9.7"))
    assert other.version == (3, 9) and not other.abi_compatible


def test_inspect_reads_virtualenv_style_version_info(tmp_path):
    root = make_fake_venv(tmp_path)
    (root / "pyvenv.cfg").write_text(f"version_info = {PY_MM}.4.final.0\n")
    assert venv_runtime.inspect_venv(root).version == tuple(sys.version_info[:2])


def test_inspect_refuses_venv_whose_python_is_codis_itself(tmp_path, monkeypatch):
    root = make_fake_venv(tmp_path)
    monkeypatch.setattr(sys, "executable", str(venv_runtime.python_of(root)))
    assert venv_runtime.inspect_venv(root) is None


# Ambiente


def test_apply_and_restore_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin" + os.pathsep + "/bin")
    monkeypatch.setenv("PYTHONHOME", "/algo")
    info = venv_runtime.inspect_venv(make_fake_venv(tmp_path))
    venv_runtime.apply_environment(info)
    venv_runtime.apply_environment(info)
    parts = os.environ["PATH"].split(os.pathsep)
    assert parts[0] == str(info.bin_dir) and parts.count(str(info.bin_dir)) == 1
    assert os.environ["VIRTUAL_ENV"] == str(info.root) and "PYTHONHOME" not in os.environ
    assert venv_runtime.env_python() == str(info.python)
    venv_runtime.restore_environment()
    assert os.environ["PATH"] == "/usr/bin" + os.pathsep + "/bin"
    assert "VIRTUAL_ENV" not in os.environ and os.environ["PYTHONHOME"] == "/algo"
    assert venv_runtime.env_python() is None


def test_python_executable_uses_adopted_venv_even_without_system_python(frozen, tmp_path):
    with pytest.raises(pyexec.NoPythonError):
        pyexec.python_executable()
    info = venv_runtime.set_choice(make_fake_venv(tmp_path))
    assert pyexec.python_executable() == str(info.python)
    assert pyexec.python_cmd("-m", "pip", "list") == [str(info.python), "-m", "pip", "list"]
    assert pyexec.python_executable("/outro/python") == "/outro/python", "explícito vence"
    venv_runtime.clear_choice()
    with pytest.raises(pyexec.NoPythonError):
        pyexec.python_executable()


def test_adopted_python_that_vanished_falls_back(frozen, tmp_path):
    info = venv_runtime.set_choice(make_fake_venv(tmp_path))
    info.python.unlink()
    assert venv_runtime.env_python() is None
    with pytest.raises(pyexec.NoPythonError):
        pyexec.python_executable()


def test_set_choice_rejects_garbage(tmp_path):
    with pytest.raises(ValueError):
        venv_runtime.set_choice(tmp_path)
    assert venv_runtime.load_choice() is None


# Imports


def test_activate_puts_venv_site_before_bundle_and_follows_pth(tmp_path):
    root = make_fake_venv(tmp_path)
    site_dir = site_of(root)
    extra = tmp_path / "extra_from_pth"
    extra.mkdir()
    (site_dir / "meu.pth").write_text(f"{extra}\n", encoding="utf-8")
    bundle = str(tmp_path / "bundle")
    sys.path.insert(0, bundle)
    info = venv_runtime.inspect_venv(root)
    assert venv_runtime.activate(info, venv_runtime.SRC_FLAG) is True
    assert sys.path[0] == str(site_dir)
    assert sys.path.index(str(extra)) < sys.path.index(bundle)
    assert any(isinstance(f, venv_runtime._GuardFinder) for f in sys.meta_path)
    assert venv_runtime.status()["imports_from_venv"] is True
    assert venv_runtime.needs_restart() is False


def test_incompatible_python_only_adopts_environment(tmp_path):
    root = make_fake_venv(tmp_path, "old", "3.9.7")
    before = list(sys.path)
    info = venv_runtime.inspect_venv(root)
    assert venv_runtime.activate(info) is False
    assert sys.path == before, "extensões compiladas de outra versão não podem entrar"
    assert venv_runtime.env_python() == str(info.python)
    st = venv_runtime.status()
    assert not st["imports_from_venv"] and "3.9" in st["import_reason"]
    assert st["needs_restart"] is False


def test_needs_restart_after_choice_made_at_runtime(tmp_path):
    root = make_fake_venv(tmp_path)
    assert venv_runtime.needs_restart() is False
    venv_runtime.set_choice(root)
    assert venv_runtime.needs_restart() is True
    venv_runtime.activate(venv_runtime.inspect_venv(root))
    assert venv_runtime.needs_restart() is False
    venv_runtime.clear_choice()
    assert venv_runtime.needs_restart() is True, "imports ainda vêm do venv até reiniciar"


def test_switching_to_another_venv_needs_restart(tmp_path):
    a, b = make_fake_venv(tmp_path, "a"), make_fake_venv(tmp_path, "b")
    venv_runtime.activate(venv_runtime.inspect_venv(a))
    venv_runtime.set_choice(b)
    assert venv_runtime.needs_restart() is True


# Startup


def test_startup_strips_flags_and_adopts(tmp_path, monkeypatch):
    root = make_fake_venv(tmp_path)
    monkeypatch.setattr(sys, "argv", ["codis", "--venv", str(root), "a.py"])
    out = venv_runtime.startup()
    assert out == ["codis", "a.py"] and sys.argv == ["codis", "a.py"]
    assert venv_runtime.current().root == root.resolve()
    assert venv_runtime.launch_args() == ["--venv", str(root.resolve())]


def test_startup_from_saved_choice_and_shell(tmp_path, monkeypatch):
    saved = make_fake_venv(tmp_path, "saved")
    shell = make_fake_venv(tmp_path, "shell")
    monkeypatch.setenv("VIRTUAL_ENV", str(shell))
    venv_runtime.startup(["codis"])
    assert venv_runtime.current().root == shell.resolve()
    venv_runtime.reset_for_tests()
    monkeypatch.setenv("VIRTUAL_ENV", str(shell))
    venv_runtime.save_choice(saved)
    venv_runtime.startup(["codis"])
    assert venv_runtime.current().root == saved.resolve()
    assert venv_runtime.launch_args() == [], "só a flag precisa ser repassada"


def test_startup_never_raises_on_broken_venv(tmp_path, capsys):
    out = venv_runtime.startup(["codis", "--venv", str(tmp_path / "quebrado"), "x"])
    assert out == ["codis", "x"] and venv_runtime.current() is None
    assert "venv inválido" in capsys.readouterr().err


def test_startup_ignores_stale_shell_venv_silently(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("VIRTUAL_ENV", str(tmp_path / "apagado"))
    venv_runtime.startup(["codis"])
    assert venv_runtime.current() is None and capsys.readouterr().err == ""


def test_startup_no_venv_flag(tmp_path, monkeypatch):
    monkeypatch.setenv("VIRTUAL_ENV", str(make_fake_venv(tmp_path)))
    out = venv_runtime.startup(["codis", "--no-venv"])
    assert out == ["codis"] and venv_runtime.current() is None


def test_guard_startup_adopts_venv_and_cleans_sys_argv(tmp_path, monkeypatch):
    root = make_fake_venv(tmp_path)
    monkeypatch.setattr(sys, "argv", ["codis", "--venv", str(root), "projeto"])
    monkeypatch.delenv(pyexec.ENV_DEPTH, raising=False)
    pyexec.guard_startup(sys.argv)
    assert sys.argv == ["codis", "projeto"]
    assert venv_runtime.current().root == root.resolve()


def test_restart_and_new_window_keep_flag_venv(frozen, tmp_path, monkeypatch):
    root = make_fake_venv(tmp_path)
    monkeypatch.setattr(sys, "argv", [str(frozen), "--venv", str(root), "p"])
    pyexec.guard_startup(sys.argv)
    r = str(root.resolve())
    assert pyexec.restart_command() == [str(frozen), "--venv", r, "--editor", "p"]
    assert pyexec.new_window_command() == [str(frozen), "--venv", r]


# Ponta a ponta (processo)


@pytest.fixture(scope="module")
def real_venv(tmp_path_factory):
    """Venv de verdade (com pip) com módulos que tentam sobrepor o bundle e a stdlib."""
    root = tmp_path_factory.mktemp("real") / "venv"
    venv.EnvBuilder(with_pip=True).create(root)
    site_dir = venv_runtime.site_packages_of(root)[0]
    (site_dir / "fakemod.py").write_text("VALUE = 'venv'\n", encoding="utf-8")
    (site_dir / "colorsys.py").write_text("SHADOW = True\n", encoding="utf-8")
    (site_dir / "run.py").write_text("SHADOW = True\n", encoding="utf-8")
    return root


_PROBE = r"""
import importlib.util, json, sys
sys.path.insert(0, {bundle!r})
sys.path.insert(0, {root!r})
from src import venv_runtime
venv_runtime.startup(["codis"] + {args!r})
import fakemod, colorsys, pip
print(json.dumps({{
    "fakemod": fakemod.VALUE,
    "colorsys_is_stdlib": not hasattr(colorsys, "SHADOW"),
    "run": importlib.util.find_spec("run").origin,
    "pip": pip.__file__,
    "status": venv_runtime.status(),
}}))
"""


def _probe(tmp_path, real_venv, args, env_extra=None):
    bundle = tmp_path / "bundle"
    bundle.mkdir(exist_ok=True)
    (bundle / "fakemod.py").write_text("VALUE = 'bundle'\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", venv_runtime.ENV_VENV)}
    env["HOME"] = str(tmp_path)
    env["USERPROFILE"] = str(tmp_path)
    env.update(env_extra or {})
    code = _PROBE.format(bundle=str(bundle), root=str(ROOT), args=args)
    r = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=ROOT, timeout=60
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_end_to_end_venv_modules_beat_bundled_ones(tmp_path, real_venv):
    out = _probe(tmp_path, real_venv, ["--venv", str(real_venv)])
    assert out["fakemod"] == "venv", "o módulo do venv deve vencer o do bundle"
    assert out["colorsys_is_stdlib"], "a stdlib nunca pode ser sobreposta pelo venv"
    assert Path(out["run"]).resolve() == (ROOT / "run.py").resolve()
    assert str(real_venv.resolve()) in str(Path(out["pip"]).resolve()), "pip do venv"
    assert out["status"]["imports_from_venv"] is True


def test_end_to_end_via_env_variable_and_saved_choice(tmp_path, real_venv):
    out = _probe(tmp_path, real_venv, [], {venv_runtime.ENV_VENV: str(real_venv)})
    assert out["fakemod"] == "venv"
    cfg = tmp_path / ".codis"
    cfg.mkdir()
    (cfg / venv_runtime.STATE_FILENAME).write_text(json.dumps({"venv": str(real_venv)}))
    out = _probe(tmp_path, real_venv, [])
    assert out["fakemod"] == "venv" and out["status"]["source"] == venv_runtime.SRC_SAVED


def test_end_to_end_without_venv_bundle_wins(tmp_path, real_venv):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "fakemod.py").write_text("VALUE = 'bundle'\n", encoding="utf-8")
    code = (
        f"import sys; sys.path.insert(0, {str(bundle)!r}); sys.path.insert(0, {str(ROOT)!r})\n"
        "from src import venv_runtime; venv_runtime.startup(['codis'])\n"
        "import fakemod; print(fakemod.VALUE, venv_runtime.current())"
    )
    env = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", venv_runtime.ENV_VENV)}
    env["HOME"] = env["USERPROFILE"] = str(tmp_path)
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=ROOT)
    assert r.stdout.split() == ["bundle", "None"], r.stderr


def test_end_to_end_venv_python_runs_pip(real_venv):
    info = venv_runtime.inspect_venv(real_venv)
    out = subprocess.run(
        [str(info.python), "-m", "pip", "--version"], capture_output=True, text=True, timeout=60
    )
    assert out.returncode == 0 and str(info.root) in out.stdout


# Integração com os módulos


def test_lsp_python_lookup_cache_is_cleared_when_environment_changes(tmp_path):
    from src.lsp import client

    client._python_with_module.cache_clear()
    assert client._python_with_module("json") == sys.executable
    assert client._python_with_module.cache_info().currsize == 1
    venv_runtime.set_choice(make_fake_venv(tmp_path))
    assert client._python_with_module.cache_info().currsize == 0
    client._python_with_module("json")
    venv_runtime.clear_choice()
    assert client._python_with_module.cache_info().currsize == 0


def test_lsp_asks_the_adopted_venv_python_even_from_source(tmp_path, monkeypatch):
    from src.lsp import client

    client._python_with_module.cache_clear()
    info = venv_runtime.set_choice(make_fake_venv(tmp_path))
    asked: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        asked.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(client.subprocess, "run", fake_run)
    assert client._python_with_module("pylsp") == str(info.python)
    assert asked and asked[0][0] == str(info.python)
    client._python_with_module.cache_clear()


def test_code_runner_python_follows_the_adopted_venv(tmp_path):
    from src.ui import code_runner as cr

    assert cr._BUILTIN_RUNNERS["python"]["cmd"] == cr._PY_SENTINEL
    assert cr._resolve_cmd(cr._PY_SENTINEL) == sys.executable
    info = venv_runtime.set_choice(make_fake_venv(tmp_path))
    assert cr._resolve_cmd(cr._PY_SENTINEL) == str(info.python)


@pytest.mark.skipif(WIN, reason="usa link simbólico para o interpretador base")
def test_pip_manager_does_not_confuse_venvs_sharing_the_same_base_python(tmp_path):
    from src.ui import pip_manager as pm

    roots = []
    for name in ("a", "b"):
        root = make_fake_venv(tmp_path, name)
        py = root / "bin" / "python"
        py.unlink()
        py.symlink_to(sys.executable)
        roots.append(root)
    ra, rb = (pm._env_root_of(str(r / "bin" / "python")) for r in roots)
    assert ra == roots[0].resolve() and rb == roots[1].resolve() and ra != rb
    assert pm._env_root_of(None) is None


def test_pip_manager_env_labels_disambiguate_same_names(tmp_path, monkeypatch):
    from src.ui import pip_manager as pm

    one = make_fake_venv(tmp_path / "proj1", ".venv")
    two = make_fake_venv(tmp_path / "proj2", ".venv")
    solo = make_fake_venv(tmp_path / "proj3", "env")
    monkeypatch.setattr(pm, "_find_venvs", lambda base=None: [one])
    panel = object.__new__(pm.PipManagerPanel)
    panel._venvs = [two, solo]
    labels = dict(panel._env_choices())
    assert set(labels) == {"proj1/.venv", "proj2/.venv", "env"}
    assert labels["env"] == solo.resolve()


def test_pip_manager_lists_the_adopted_venv_even_outside_scanned_folders(tmp_path, monkeypatch):
    from src.ui import pip_manager as pm

    elsewhere = make_fake_venv(tmp_path / "qualquer" / "lugar", "meuenv")
    monkeypatch.setattr(pm, "_find_venvs", lambda base=None: [])
    venv_runtime.set_choice(elsewhere)
    panel = object.__new__(pm.PipManagerPanel)
    panel._venvs = []
    assert [lb for lb, _ in panel._env_choices()] == ["meuenv"]
