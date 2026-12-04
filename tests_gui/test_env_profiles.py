"""Perfis .env: nomes seguros, sem sobrescrever em silêncio e com permissão restrita."""

from __future__ import annotations

import stat
import sys

import pytest

from src.theme.base import _define_themes
from src.theme.manager import ThemeManager
from src.ui import env_manager as em

pytestmark = pytest.mark.usefixtures("tk_root")


class Cfg(dict):
    def get(self, key, default=None):
        return dict.get(self, key, default)


class Msgs:
    def __init__(self):
        self.errors = []
        self.answer = False

    def showerror(self, _t, message, **_k):
        self.errors.append(message)

    def askyesno(self, *_a, **_k):
        return self.answer


@pytest.fixture
def panel(tk_root, tmp_path, monkeypatch):
    _define_themes()
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    monkeypatch.setattr(em, "_PROFILES_DIR", profiles)
    msgs = Msgs()
    monkeypatch.setattr(em.messagebox, "showerror", msgs.showerror)
    monkeypatch.setattr(em.messagebox, "askyesno", msgs.askyesno)
    widget = em.EnvManagerPanel(tk_root, ThemeManager("fluent_dark"), Cfg())
    widget.pack()
    widget._msgs = msgs
    widget._dir = profiles
    yield widget
    widget.destroy()


def _name(monkeypatch, value):
    monkeypatch.setattr(em.tk.simpledialog, "askstring", lambda *a, **k: value)


def test_new_profile_is_created(panel, monkeypatch):
    _name(monkeypatch, "dev")
    panel._new_profile()
    assert (panel._dir / "dev.env").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="modo POSIX")
def test_profiles_are_private_by_default(panel, monkeypatch):
    _name(monkeypatch, "segredos")
    panel._new_profile()
    assert stat.S_IMODE((panel._dir / "segredos.env").stat().st_mode) == 0o600


@pytest.mark.parametrize("bad", ["../fora", "a/b", "..\\x"])
def test_profile_name_cannot_escape_the_folder(panel, monkeypatch, bad, tmp_path):
    _name(monkeypatch, bad)
    panel._new_profile()
    assert not list(tmp_path.glob("fora.env")) and len(panel._msgs.errors) == 1
    assert list(panel._dir.iterdir()) == []


def test_existing_profile_is_not_overwritten(panel, monkeypatch):
    (panel._dir / "dev.env").write_text("A=1\n")
    _name(monkeypatch, "dev")
    panel._new_profile()
    assert (panel._dir / "dev.env").read_text() == "A=1\n" and len(panel._msgs.errors) == 1


def test_import_asks_before_replacing(panel, monkeypatch, tmp_path):
    (panel._dir / "x.env").write_text("ANTIGO=1\n")
    source = tmp_path / "x.env"
    source.write_text("NOVO=2\n")
    monkeypatch.setattr(em.filedialog, "askopenfilename", lambda **_k: str(source))
    panel._import_profile()
    assert (panel._dir / "x.env").read_text() == "ANTIGO=1\n"
    panel._msgs.answer = True
    panel._import_profile()
    assert (panel._dir / "x.env").read_text() == "NOVO=2\n"
