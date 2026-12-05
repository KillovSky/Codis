"""Processo de mídia do Zen Player: protocolo e sobrevivência a quedas nativas."""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
import time

import pytest

from src.ui.zen_media_client import MediaHostClient, RemotePlayback


def _real_tkinter() -> bool:
    """O ``conftest`` troca o tkinter por um stub; o processo de mídia usa o real."""
    probe = subprocess.run([sys.executable, "-c", "import tkinter"], capture_output=True, check=False)
    return probe.returncode == 0


pytestmark = pytest.mark.skipif(
    not _real_tkinter(), reason="o processo de mídia importa o tkinter"
)

FAKE_MPV = textwrap.dedent(
    """
    import os


    class MPV:
        def __init__(self, **kwargs):
            self.time_pos = 1.5
            self.duration = 60.0
            self.volume = 70
            self.af = ""
            self.pause = False
            self.url = ""

        def property_observer(self, _name):
            return lambda func: func

        def event_callback(self, _name):
            return lambda func: func

        def play(self, url):
            self.url = url

        def seek(self, position, reference=None):
            self.time_pos = position

        def terminate(self):
            # ``ctypes.string_at(0)`` vira OSError no Windows; sair de vez imita a queda do processo.
            if "queda" in self.url:
                os._exit(139)
    """
)

PLAY = dict(wid=None, start=0.0, paused=False, volume=50, gains=[0.0] * 10, enabled=False, ytdlp=False)


@pytest.fixture()
def client_factory(tmp_path, monkeypatch):
    (tmp_path / "mpv.py").write_text(FAKE_MPV, encoding="utf-8")
    existing = os.environ.get("PYTHONPATH")
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(filter(None, [str(tmp_path), existing])))
    made: list[MediaHostClient] = []

    def factory():
        events: list[dict] = []
        exits: list[int | None] = []
        client = MediaHostClient(events.append, lambda _c, code: exits.append(code))
        made.append(client)
        assert client.start()
        return client, events, exits

    yield factory
    for client in made:
        client.close()


def _wait(predicate, timeout=5.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


def test_host_plays_reports_progress_and_stops(client_factory):
    client, events, exits = client_factory()
    assert client.caps["mpv"]
    assert client.send(cmd="play", id=1, url="/m/faixa.mp3", **PLAY)
    assert _wait(lambda: any(e["ev"] == "pos" and e["id"] == 1 for e in events))
    assert any(e["ev"] == "started" for e in events)
    RemotePlayback(client, 1).seek(10.0)
    assert client.request_stop(5.0)
    assert client.alive and exits == []


def test_a_native_crash_only_kills_the_host(client_factory):
    client, _events, exits = client_factory()
    assert client.send(cmd="play", id=1, url="/m/queda.mp3", **PLAY)
    time.sleep(0.3)
    client.request_stop(5.0)
    assert _wait(lambda: not client.alive and len(exits) == 1)
    assert exits[0] != 0
    assert not client.send(cmd="play", id=2, url="/m/outra.mp3", **PLAY)
    replacement, events, _ = client_factory()
    assert replacement.send(cmd="play", id=1, url="/m/outra.mp3", **PLAY)
    assert _wait(lambda: any(e["ev"] == "pos" for e in events))


def test_stale_controls_are_ignored(client_factory):
    client, events, _exits = client_factory()
    assert client.send(cmd="play", id=2, url="/m/faixa.mp3", **PLAY)
    assert _wait(lambda: any(e["ev"] == "pos" for e in events))
    RemotePlayback(client, 1).seek(30.0)
    time.sleep(0.8)
    assert all(e["pos"] == 1.5 for e in events if e["ev"] == "pos")
