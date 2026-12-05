"""Testes GUI do Zen Player: attach/detach, EQ, capas e integração com o app."""

from __future__ import annotations

import os
import time
import tkinter as tk

import pytest


def _pump(root, ms: int) -> None:
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        root.update()
        time.sleep(0.005)


def _wait(root, predicate, timeout_ms: int = 5000) -> bool:
    """Bombeia o Tk até ``predicate()`` ser verdadeiro (ou estourar o tempo)."""
    end = time.monotonic() + timeout_ms / 1000
    while time.monotonic() < end:
        root.update()
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


@pytest.fixture()
def safe_tk(tk_root):
    """Como no app: ``after`` vindo de threads de fundo vai para a thread principal."""
    from src.ui import thread_safe_tk

    thread_safe_tk.install(tk_root)
    yield
    thread_safe_tk.uninstall()


@pytest.fixture()
def rig(tk_root, tmp_path, monkeypatch):
    from PIL import Image

    from src.config import ConfigManager
    from src.theme.manager import ThemeManager
    from src.ui.zen_media import ZenMediaPlayer
    from src.ui.zen_player import ZenPlayerHost

    monkeypatch.setenv("HOME", str(tmp_path))
    song = tmp_path / "Artista - Faixa.mp3"
    song.write_bytes(b"x")
    Image.new("RGB", (80, 80), "#e91e63").save(tmp_path / "Artista - Faixa.png")
    other = tmp_path / "outra.wav"
    other.write_bytes(b"x")

    cfg = ConfigManager()
    tmgr = ThemeManager(cfg.get("theme", "fluent_dark"))
    holder = tk.Frame(tk_root)
    holder.pack(fill="both", expand=True)
    player = ZenMediaPlayer(tk_root=tk_root)
    player._available = False
    player.set_playlist([{"name": "Artista - Faixa", "url": str(song)},
                         {"name": "outra", "url": str(other)}])
    host = ZenPlayerHost(tk_root, player, cfg, tmgr, dock_before=holder)
    yield host, player, cfg, holder
    host.destroy()
    holder.destroy()


def test_attach_detach_roundtrip(tk_root, rig):
    host, _player, cfg, holder = rig
    host.show()
    _pump(tk_root, 100)
    assert host.mode == "floating" and host._win is not None and host.visible

    host.toggle_dock()
    _pump(tk_root, 100)
    assert host.mode == "docked" and host._win is None
    assert host._view._compact is True
    assert host._view.master is tk_root
    assert cfg.get("zen_player_mode") == "docked"
    assert str(host._view) in [str(w) for w in tk_root.pack_slaves()]

    host.toggle_dock()
    _pump(tk_root, 100)
    assert host.mode == "floating" and host._win is not None
    assert host._view._compact is False


def test_hide_and_show_keep_mode(tk_root, rig):
    host, *_ = rig
    host.set_mode("docked")
    host.hide()
    assert not host.visible
    host.show()
    assert host.mode == "docked" and host.visible


def test_cover_and_metadata_load_from_sidecar(tk_root, rig):
    host, *_ = rig
    host.show()
    assert _wait(tk_root, lambda: host._view._info.origin != "none")
    info = host._view._info
    assert info.origin == "sidecar"
    assert info.title == "Faixa" and info.artist == "Artista"
    assert host._view._cover_photo is not None
    assert info.accent and info.accent.startswith("#")


def test_next_track_uses_generated_cover(tk_root, rig):
    host, player, *_ = rig
    host.show()
    assert _wait(tk_root, lambda: host._view._info.origin == "sidecar")
    player.next()
    assert _wait(tk_root, lambda: host._view._info.origin == "generated")


def test_equalizer_panel_updates_engine_and_config(tk_root, rig):
    host, player, cfg, _ = rig
    host.show()
    view = host._view
    view.show_page("eq")
    view._eq.apply_preset("Bass Boost")
    assert player.eq_gains[0] == 6 and player.eq_enabled
    assert cfg.get("zen_eq_gains")[0] == 6
    view._eq.set_enabled(False)
    assert player.eq_enabled is False
    view._eq.reset()
    assert player.eq_gains == [0.0] * 10 and view._eq.current_preset_name() == "Flat"


def test_equalizer_band_drag_and_custom_preset(tk_root, rig, monkeypatch):
    host, player, cfg, _ = rig
    host.show()
    view = host._view
    view.show_page("eq")
    _pump(tk_root, 100)
    eq = view._eq
    eq._set_band(3, 4.0)
    assert player.eq_gains[3] == 4.0 and eq.current_preset_name() == "Personalizado"
    monkeypatch.setattr("tkinter.simpledialog.askstring", lambda *a, **k: "Meu Som")
    eq._save_preset()
    assert cfg.get("zen_eq_custom")["Meu Som"][3] == 4.0
    eq.reset()
    eq.apply_custom("Meu Som")
    assert player.eq_gains[3] == 4.0 and eq.current_preset_name() == "Meu Som"


def test_eq_state_restored_by_new_host(tk_root, rig):
    host, player, cfg, holder = rig
    cfg.set("zen_eq_gains", [1, 2, 3, 0, 0, 0, 0, 0, 0, -3])
    cfg.set("zen_eq_enabled", True)
    from src.ui.zen_media import ZenMediaPlayer
    from src.ui.zen_player import ZenPlayerHost

    fresh = ZenMediaPlayer(tk_root=tk_root)
    ZenPlayerHost(tk_root, fresh, cfg, host._tmgr, dock_before=holder)
    assert fresh.eq_gains[:3] == [1.0, 2.0, 3.0] and fresh.eq_gains[-1] == -3.0


def test_seek_and_volume_controls(tk_root, rig):
    host, player, *_ = rig
    host.show()
    view = host._view
    view._volume_set(0.25)
    assert player.volume == 25
    view._toggle_mute()
    assert player.volume == 0
    view._toggle_mute()
    assert player.volume == 25


def test_listeners_do_not_steal_each_other(tk_root, rig):
    _host, player, *_ = rig
    calls: list[str] = []

    class A:
        def cb(self): calls.append("a")

    class B:
        def cb(self): calls.append("b")

    a, b = A(), B()
    player.on_change(a.cb)
    player.on_change(b.cb)
    player._notify_change()
    assert sorted(calls) == ["a", "b"]
    player.remove_listener(a)


def test_minimize_calls_callback_and_hides(tk_root, rig):
    host, *_ = rig
    seen: list[int] = []
    host._on_minimize = lambda: seen.append(1)
    host.show()
    host.minimize()
    assert seen == [1] and not host.visible


def test_app_integration_menu_and_shortcut(tk_root, tmp_path):
    from src.app import CodisApp

    tk_root.geometry("1100x700+0+0")
    app = CodisApp(tk_root)
    tk_root.update()
    assert "<Control-Alt-Key-p>" in set(tk_root.bind())
    app._toggle_zen_player()
    _pump(tk_root, 150)
    assert app._zen_player is not None and app._zen_player.visible
    app._toggle_zen_player()
    assert not app._zen_player.visible


class _FakeMpv:
    """Substituto do módulo ``mpv``: registra como cada instância foi criada."""

    created: list[dict] = []

    class MPV:
        def __init__(self, **kwargs):
            _FakeMpv.created.append({"kwargs": kwargs, "obj": self})
            self.start = None
            self.pause = False
            self.terminated = False

        def property_observer(self, _name):
            return lambda fn: fn

        def event_callback(self, _name):
            return lambda fn: fn

        def play(self, url):
            self.url = url

        def terminate(self):
            self.terminated = True


@pytest.fixture()
def video_rig(tk_root, safe_tk, tmp_path, monkeypatch):
    from src.config import ConfigManager
    from src.theme.manager import ThemeManager
    from src.ui import zen_media
    from src.ui.zen_media import ZenMediaPlayer
    from src.ui.zen_player import ZenPlayerHost

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(zen_media, "mpv", _FakeMpv, raising=False)
    monkeypatch.setattr(zen_media, "MPV_AVAILABLE", True)
    _FakeMpv.created.clear()
    movie = tmp_path / "filme.mp4"
    movie.write_bytes(b"x")
    song = tmp_path / "musica.mp3"
    song.write_bytes(b"x")

    cfg = ConfigManager()
    tmgr = ThemeManager(cfg.get("theme", "fluent_dark"))
    holder = tk.Frame(tk_root)
    holder.pack(fill="both", expand=True)
    player = ZenMediaPlayer(tk_root=tk_root)
    player.set_playlist([{"name": "filme", "url": str(movie)},
                         {"name": "musica", "url": str(song)}])
    host = ZenPlayerHost(tk_root, player, cfg, tmgr, dock_before=holder)
    yield host, player
    player.stop()
    host.destroy()
    holder.destroy()


def test_is_video_url():
    from src.ui.zen_media import ZenMediaPlayer

    is_video = ZenMediaPlayer.is_video_url
    assert is_video("/tmp/a.MP4") and is_video("C:\\v\\a.mkv")
    assert is_video("https://example.com/a.webm?x=1")
    assert is_video("https://www.youtube.com/watch?v=abc")
    assert not is_video("/tmp/a.mp3") and not is_video("") and not is_video("https://x.com/a")


def test_video_track_plays_inside_the_player_surface(tk_root, video_rig):
    host, player = video_rig
    host.show()
    _pump(tk_root, 100)
    player.play_index(0)
    view = host._view
    assert _wait(tk_root, lambda: len(_FakeMpv.created) == 1)
    kwargs = _FakeMpv.created[0]["kwargs"]
    assert view._video_on and player.video_surface == view._video_frame.winfo_id()
    assert kwargs["video"] == "auto" and kwargs["wid"] == str(player.video_surface)


def test_audio_track_hides_surface_and_disables_video(tk_root, video_rig):
    host, player = video_rig
    host.show()
    player.play_index(0)
    _pump(tk_root, 100)
    player.play_index(1)
    assert _wait(tk_root, lambda: len(_FakeMpv.created) == 2)
    kwargs = _FakeMpv.created[1]["kwargs"]
    assert kwargs["video"] == "no" and "wid" not in kwargs
    assert player.video_surface is None and not host._view._video_on


def test_video_without_surface_plays_audio_only(tk_root, video_rig):
    _host, player = video_rig
    player.play_index(0)
    assert _wait(tk_root, lambda: len(_FakeMpv.created) == 1)
    assert _FakeMpv.created[0]["kwargs"]["video"] == "no"


def test_dock_toggle_keeps_video_and_position(tk_root, video_rig):
    host, player = video_rig
    host.show()
    player.play_index(0)
    assert _wait(tk_root, lambda: len(_FakeMpv.created) == 1)
    player._position = 42.0
    host.toggle_dock()
    view = host._view
    assert view._compact and view._video_on
    assert _wait(tk_root, lambda: len(_FakeMpv.created) == 2)
    second = _FakeMpv.created[1]
    assert second["kwargs"]["wid"] == str(view._video_frame.winfo_id())
    assert second["obj"].start == "42.000"
    assert _FakeMpv.created[0]["obj"].terminated


def test_hiding_player_keeps_sound_without_video(tk_root, video_rig):
    host, player = video_rig
    host.show()
    player.play_index(0)
    assert _wait(tk_root, lambda: len(_FakeMpv.created) == 1)
    host.hide()
    assert player.video_surface is None
    assert _wait(tk_root, lambda: len(_FakeMpv.created) == 2)
    assert _FakeMpv.created[1]["kwargs"]["video"] == "no" and player.is_playing


def test_stop_returns_cover(tk_root, video_rig):
    host, player = video_rig
    host.show()
    player.play_index(0)
    _pump(tk_root, 100)
    assert host._view._video_on
    player.stop()
    assert not host._view._video_on and player.video_surface is None


# --- ciclo de vida do backend: o que derrubava o processo com o VLC -----------


class _SlowMpv(_FakeMpv):
    """``mpv`` cujo ``terminate`` demora, para expor quem destrói a janela cedo demais."""

    class MPV(_FakeMpv.MPV):
        delay = 0.3

        def terminate(self):
            time.sleep(self.delay)
            self.terminated = True


@pytest.fixture()
def slow_rig(video_rig, monkeypatch):
    from src.ui import zen_media

    monkeypatch.setattr(zen_media, "mpv", _SlowMpv, raising=False)
    return video_rig


def test_window_is_destroyed_only_after_the_backend_stops(tk_root, slow_rig):
    host, player = slow_rig
    host.show()
    player.play_index(0)
    assert _wait(tk_root, lambda: len(_FakeMpv.created) == 1)
    old = _FakeMpv.created[0]["obj"]
    view, win = host._view, host._win

    host.hide()
    assert view.winfo_exists() and win.winfo_exists()
    assert win.state() == "withdrawn"

    assert _wait(tk_root, lambda: not view.winfo_exists(), 5000)
    assert old.terminated, "a janela foi destruída antes de o backend parar"
    assert not win.winfo_exists()


def test_release_waits_for_surface_in_use(tk_root, video_rig):
    _host, player = video_rig
    called = []
    player._surface_add(77)
    player.release_video_surface(77, lambda: called.append(1))
    _pump(tk_root, 50)
    assert called == []
    player._surface_done(77)
    assert _wait(tk_root, lambda: called == [1])


def test_release_of_unused_surface_calls_back_at_once(video_rig):
    _host, player = video_rig
    called = []
    player.release_video_surface(99, lambda: called.append(1))
    player.release_video_surface(None, lambda: called.append(2))
    assert called == [1, 2]


def test_shutdown_returns_after_the_backend_stopped(tk_root, slow_rig):
    host, player = slow_rig
    host.show()
    player.play_index(0)
    assert _wait(tk_root, lambda: len(_FakeMpv.created) == 1)
    old = _FakeMpv.created[0]["obj"]

    player.shutdown()
    assert old.terminated and player._pending_ops == 0
    assert not player.is_playing


def test_superseded_track_never_starts_a_backend(tk_root, video_rig):
    """Duas trocas seguidas, com o worker preso: só a última cria um player."""
    _host, player = video_rig
    with player._backend_lock:
        player.play_index(1)
        player.play_index(0)
        player.play_index(1)
        _pump(tk_root, 80)
        assert _FakeMpv.created == []
    assert _wait(tk_root, lambda: len(_FakeMpv.created) == 1)
    _pump(tk_root, 100)
    assert len(_FakeMpv.created) == 1
    assert _FakeMpv.created[0]["kwargs"]["video"] == "no"


class _FakeVlc:
    """Módulo ``vlc`` simulado que registra a ordem das chamadas ao libvlc."""

    log: list[tuple] = []
    times: dict[str, float] = {}
    open_polls = 6

    class State:
        NothingSpecial = "nothing"
        Opening = "opening"
        Playing = "playing"
        Paused = "paused"
        Ended = "ended"
        Error = "error"

    class Instance:
        count = 0

        def __init__(self, *flags):
            _FakeVlc.Instance.count += 1
            self.n = _FakeVlc.Instance.count
            self.flags = flags
            self.released = False

        def media_player_new(self):
            return _FakeVlc.Player(self)

        def media_new(self, url):
            return _FakeVlc.Media()

        def release(self):
            self.released = True
            _FakeVlc.log.append(("instance.release", self.n))

    class Media:
        def add_option(self, _opt):
            pass

        def release(self):
            pass

    class Player:
        def __init__(self, instance):
            self._instance = instance
            self.n = instance.n
            self.polls = 0
            self.started = False
            self.stopped = False

        def get_instance(self):
            return self._instance

        def set_media(self, _media):
            pass

        def audio_set_volume(self, _v):
            pass

        def set_hwnd(self, _wid):
            pass

        set_xwindow = set_nsobject = set_hwnd

        def play(self):
            self.started = True
            _FakeVlc.log.append(("play", self.n))

        def set_pause(self, _v):
            pass

        def get_state(self):
            self.polls += 1
            if self.started and self.polls <= _FakeVlc.open_polls:
                return _FakeVlc.State.Opening
            return _FakeVlc.State.Playing

        def set_time(self, _ms):
            _FakeVlc.times["seek"] = time.monotonic()

        def get_time(self):
            return 1000

        def get_length(self):
            return 60000

        def stop(self):
            self.stopped = True
            _FakeVlc.times["stop"] = time.monotonic()
            _FakeVlc.log.append(("stop", self.n, self.polls))

        def release(self):
            _FakeVlc.log.append(("player.release", self.n))


@pytest.fixture()
def vlc_rig(tk_root, safe_tk, tmp_path, monkeypatch):
    from src.config import ConfigManager
    from src.ui import zen_media
    from src.ui.zen_media import ZenMediaPlayer

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(zen_media, "vlc", _FakeVlc, raising=False)
    monkeypatch.setattr(zen_media, "VLC_AVAILABLE", True)
    monkeypatch.setattr(zen_media, "MPV_AVAILABLE", False)
    _FakeVlc.log.clear()
    _FakeVlc.times.clear()
    _FakeVlc.Instance.count = 0
    _FakeVlc.open_polls = 6
    ConfigManager()
    files = []
    for name in ("a.mp3", "b.mp3"):
        f = tmp_path / name
        f.write_bytes(b"x")
        files.append({"name": name, "url": str(f)})
    player = ZenMediaPlayer(tk_root=tk_root)
    player.set_playlist(files)
    yield player
    player.shutdown()


def test_vlc_is_not_stopped_while_the_media_is_opening(tk_root, vlc_rig):
    player = vlc_rig
    player.play_index(0)
    assert _wait(tk_root, lambda: ("play", 1) in _FakeVlc.log)
    player.play_index(1)
    assert _wait(tk_root, lambda: ("play", 2) in _FakeVlc.log)

    stop = next(e for e in _FakeVlc.log if e[:2] == ("stop", 1))
    assert stop[2] > _FakeVlc.open_polls, "o VLC foi parado ainda abrindo a mídia"


def test_vlc_is_not_stopped_right_after_a_seek(tk_root, vlc_rig):
    from src.ui.zen_media import _VLC_SEEK_SETTLE

    player = vlc_rig
    _FakeVlc.open_polls = 0
    player.play_index(0)
    assert _wait(tk_root, lambda: ("play", 1) in _FakeVlc.log)
    assert _wait(tk_root, lambda: not player.is_loading)
    player.seek(5.0)
    player.seek(2.0)
    player.play_index(1)
    assert _wait(tk_root, lambda: ("play", 2) in _FakeVlc.log, timeout_ms=8000)
    gap = _FakeVlc.times["stop"] - _FakeVlc.times["seek"]
    assert gap >= _VLC_SEEK_SETTLE - 0.05, "o VLC foi parado com a busca em andamento"


def test_vlc_old_player_is_released_before_the_next_one_starts(tk_root, vlc_rig):
    player = vlc_rig
    player.play_index(0)
    assert _wait(tk_root, lambda: ("play", 1) in _FakeVlc.log)
    player.play_index(1)
    assert _wait(tk_root, lambda: ("play", 2) in _FakeVlc.log)

    order = [e[:2] for e in _FakeVlc.log]
    first_end = order.index(("instance.release", 1))
    assert order.index(("stop", 1)) < order.index(("player.release", 1)) < first_end
    assert first_end < order.index(("play", 2))


def test_vlc_shutdown_releases_everything(tk_root, vlc_rig):
    player = vlc_rig
    player.play_index(0)
    assert _wait(tk_root, lambda: ("play", 1) in _FakeVlc.log)
    player.shutdown()
    order = [e[:2] for e in _FakeVlc.log]
    assert order.index(("stop", 1)) < order.index(("instance.release", 1))
    assert player._pending_ops == 0 and player._player_instance is None


def test_vlc_without_video_uses_no_video_flags(tk_root, vlc_rig, monkeypatch):
    seen = []
    original = _FakeVlc.Instance.__init__

    def spy(self, *flags):
        seen.append(flags)
        original(self, *flags)

    monkeypatch.setattr(_FakeVlc.Instance, "__init__", spy)
    vlc_rig.play_index(0)
    assert _wait(tk_root, lambda: len(seen) == 1)
    assert "--no-video" in seen[0]


def test_autoplay_shows_the_player_before_playing():
    from types import SimpleNamespace

    from src._app_kui import _AppKuiMixin

    calls = []
    host = SimpleNamespace(visible=False, show=lambda: calls.append("show"))
    media = SimpleNamespace(track_count=1, play=lambda: calls.append("play"))
    fake = SimpleNamespace(
        _zen_media_player=media,
        _cfg=SimpleNamespace(get=lambda _k, d=None: True),
        _zen_player_host=lambda: host,
    )
    _AppKuiMixin._zen_media_autoplay(fake)
    assert calls == ["show", "play"]


def test_media_host_crash_does_not_take_the_app_down(tk_root, tmp_path, monkeypatch):
    """O libvlc/libmpv caindo no processo de mídia não derruba o Codis."""
    from src.ui import zen_media
    from src.ui.zen_media import ZenMediaPlayer

    (tmp_path / "mpv.py").write_text(
        "import ctypes\n"
        "class MPV:\n"
        "    def __init__(self, **kw):\n"
        "        self.time_pos, self.duration, self.url = 1.5, 60.0, ''\n"
        "    def property_observer(self, _n):\n"
        "        return lambda f: f\n"
        "    event_callback = property_observer\n"
        "    def play(self, url):\n"
        "        self.url = url\n"
        "    def terminate(self):\n"
        "        if 'queda' in self.url:\n"
        "            ctypes.string_at(0)\n",
        encoding="utf-8",
    )
    existing = os.environ.get("PYTHONPATH")
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(filter(None, [str(tmp_path), existing])))
    monkeypatch.delenv("CODIS_MEDIA_INPROC")
    monkeypatch.setattr(zen_media, "MPV_AVAILABLE", True)
    player = ZenMediaPlayer(tk_root=tk_root)
    player.set_playlist([{"name": "a", "url": "/m/a.mp3"},
                         {"name": "queda", "url": "/m/queda.mp3"},
                         {"name": "b", "url": "/m/b.mp3"}])
    try:
        player.play_index(1)
        assert _wait(tk_root, lambda: player.position > 0)
        player.play_index(2)
        assert _wait(tk_root, lambda: player.current_track == "b" and player.position > 0
                     and player.is_playing and not player.is_loading, 15000)
        assert player._host is not None and player._host.alive
    finally:
        player.shutdown()
