"""Catálogo de dependências: verificação sem importar pacotes, lotes seguros e consistência com o projeto."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from src import dep_catalog as dc

ROOT = Path(__file__).resolve().parent.parent


def _names(lines):
    out = set()
    for line in lines:
        line = line.split("#")[0].split(";")[0].strip().strip(",").strip('"').strip("'")
        if line:
            out.add(re.split(r"[<>=!\[ ]", line)[0].lower())
    return out


def test_version_comparison():
    assert dc.version_at_least("10.1.0", "10.0.0")
    assert dc.version_at_least("3.0.20123", "3.0.20123")
    assert dc.version_at_least("1.10.0", "1.8.0")
    assert not dc.version_at_least("1.8", "1.10")
    assert dc.version_at_least("13.0.0.post1", "10.0.0")
    assert not dc.version_at_least("", "1.0")


def test_pip_names_are_unique():
    names = [d.pkg.lower() for d in dc.CATALOG]
    assert len(names) == len(set(names))


def test_every_group_is_declared():
    known = {key for key, _title in dc.GROUPS}
    assert {d.group for d in dc.CATALOG} <= known


def test_requirements_txt_is_covered():
    text = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    required = _names(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert required <= {d.pkg.lower() for d in dc.CATALOG}


def test_pyproject_dev_extras_are_visible_to_the_user():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = text.split("dev = [", 1)[1].split("]", 1)[0]
    in_catalog = {d.pkg.lower() for d in dc.CATALOG}
    # Ferramentas que o fluxo de build/teste do projeto realmente usa.
    for needed in ("pyinstaller", "pytest", "ruff"):
        assert needed in _names(block.splitlines())
        assert needed in in_catalog


def test_pyinstaller_is_listed_for_building():
    dep = next(d for d in dc.CATALOG if d.pkg == "pyinstaller")
    assert dep.group == "build" and dep.module == "PyInstaller"
    assert "pyinstaller" in dc.PROFILES["build"][1]


def test_check_never_imports_the_package(monkeypatch):
    """Importar mpv/vlc sem a biblioteca nativa quebra; a checagem deve usar só find_spec."""
    imported = []
    real_import = __builtins__["__import__"] if isinstance(__builtins__, dict) else __builtins__.__import__

    def spy(name, *a, **k):
        if name in ("mpv", "vlc"):
            imported.append(name)
        return real_import(name, *a, **k)

    monkeypatch.setattr("builtins.__import__", spy)
    dc.check_all()
    assert imported == []


def _dep(**kw):
    base = {"pkg": "fakepkg", "min": "1.0", "group": "system", "desc": "x", "module": "fakepkg_mod"}
    base.update(kw)
    return dc.Dep(**base)


def test_missing_and_present_states(monkeypatch):
    dep = _dep()
    monkeypatch.setattr(dc, "module_present", lambda _m: False)
    assert dc.check(dep).state == dc.MISSING
    monkeypatch.setattr(dc, "module_present", lambda _m: True)
    monkeypatch.setattr(dc, "installed_version", lambda _d: "2.0")
    assert dc.check(dep).state == dc.OK
    monkeypatch.setattr(dc, "installed_version", lambda _d: "0.5")
    status = dc.check(dep)
    assert status.state == dc.OUTDATED and status.version == "0.5"


def test_native_library_states(monkeypatch):
    lib = dc.SystemLib("libx", ("x",))
    dep = _dep(lib=lib, manual=True)
    monkeypatch.setattr(dc, "find_system_lib", lambda _l: "")
    monkeypatch.setattr(dc, "module_present", lambda _m: False)
    assert dc.check(dep).state == dc.BLOCKED
    monkeypatch.setattr(dc, "module_present", lambda _m: True)
    monkeypatch.setattr(dc, "installed_version", lambda _d: "2.0")
    assert dc.check(dep).state == dc.NO_LIB
    monkeypatch.setattr(dc, "find_system_lib", lambda _l: "/usr/lib/libx.so")
    assert dc.check(dep).state == dc.OK


def test_platform_and_python_filters():
    win_only = _dep(platform="win32")
    assert dc.applies(win_only, "win32") and not dc.applies(win_only, "linux")
    old_python = _dep(python_lt=(3, 11))
    assert dc.applies(old_python, "linux", (3, 10)) and not dc.applies(old_python, "linux", (3, 12))
    assert dc.check(win_only, "linux").state == dc.NOT_APPLICABLE


def test_media_packages_never_enter_a_batch(monkeypatch):
    monkeypatch.setattr(dc, "module_present", lambda _m: False)
    monkeypatch.setattr(dc, "find_system_lib", lambda _l: "/lib/found")  # até com a lib presente
    statuses = dc.check_all(platform="linux")
    specs = dc.batch_specs(statuses)
    assert not any(s.startswith(("python-mpv", "python-vlc", "tkinterweb")) for s in specs)
    assert not any(s.startswith(("pyinstaller", "pytest", "black", "psycopg2")) for s in specs)
    assert any(s.startswith("Pillow") for s in specs)
    everything = dc.batch_specs(statuses, [d.pkg for d in dc.CATALOG])
    assert not any(s.startswith(("python-mpv", "python-vlc")) for s in everything)


def test_profiles_install_only_what_is_pending(monkeypatch):
    present = {"PyInstaller": False, "PIL": True}
    monkeypatch.setattr(dc, "module_present", lambda m: present.get(m, True))
    monkeypatch.setattr(dc, "installed_version", lambda _d: "99.0")
    statuses = dc.check_all(platform="linux")
    assert dc.profile_specs("build", statuses) == ["pyinstaller>=6.0"]


def test_outdated_package_is_offered_an_upgrade(monkeypatch):
    monkeypatch.setattr(dc, "module_present", lambda _m: True)
    monkeypatch.setattr(dc, "installed_version", lambda d: "0.1" if d.pkg == "Pillow" else "999")
    statuses = dc.check_all(platform="linux")
    assert "Pillow>=10.0.0" in dc.batch_specs(statuses)


def test_grouping_follows_declared_order():
    groups = [title for title, _ in dc.by_group(dc.check_all(platform="linux"))]
    order = [title for _k, title in dc.GROUPS]
    assert groups == [t for t in order if t in groups]


def test_summary_does_not_count_native_gaps_as_ready(monkeypatch):
    monkeypatch.setattr(dc, "module_present", lambda _m: True)
    monkeypatch.setattr(dc, "installed_version", lambda _d: "999")
    monkeypatch.setattr(dc, "find_system_lib", lambda _l: "")
    ready, total = dc.summary(dc.check_all(platform="linux"))
    assert ready == total - 2  # python-mpv e python-vlc


def test_lib_help_is_given_per_platform():
    mpv = next(d for d in dc.CATALOG if d.pkg == "python-mpv")
    assert "brew" in dc.lib_help(mpv, "darwin") and "apt" in dc.lib_help(mpv, "linux")
    assert dc.lib_help(next(d for d in dc.CATALOG if d.pkg == "Pillow")) == ""


def test_report_lists_environment_and_states():
    text = dc.build_report(dc.check_all(), "1.1.0")
    assert text.startswith("Codis 1.1.0") and "Python:" in text and "[Compilar o Codis]" in text
    assert "pyinstaller" in text


@pytest.mark.skipif(sys.platform == "win32", reason="caminho POSIX")
def test_find_system_lib_uses_known_paths(tmp_path):
    fake = tmp_path / "libfake.so"
    fake.write_text("")
    assert dc.find_system_lib(dc.SystemLib("fake", ("nao_existe_xyz",), (str(fake),))) == str(fake)
    assert dc.find_system_lib(dc.SystemLib("none", ("nao_existe_xyz",), ())) == ""


def test_probe_reads_another_interpreter():
    probe = dc.probe_interpreter(sys.executable, [d for d in dc.CATALOG if d.pkg in ("pytest", "pyinstaller")])
    assert probe is not None
    assert probe.modules["pytest"] is True and probe.modules["PyInstaller"] in (True, False)
    assert probe.versions.get("pytest")


def test_probe_failure_returns_none():
    assert dc.probe_interpreter("/caminho/que/nao/existe/python") is None


def test_check_all_uses_the_probe_for_a_different_python(monkeypatch, tmp_path):
    other = tmp_path / "python"
    other.write_text("")
    probe = dc.Probe({"PyInstaller": True}, {"pyinstaller": "6.9.0"})
    monkeypatch.setattr(dc, "probe_interpreter", lambda py, deps: probe)
    states = {s.dep.pkg: s for s in dc.check_all(python=str(other))}
    assert states["pyinstaller"].state == dc.OK and states["pyinstaller"].version == "6.9.0"
    assert states["Pillow"].state == dc.MISSING  # o outro ambiente não tem Pillow


def test_check_all_stays_local_for_the_current_python(monkeypatch):
    monkeypatch.setattr(dc, "probe_interpreter", lambda *a, **k: pytest.fail("não deveria consultar subprocesso"))
    dc.check_all(python=sys.executable)
