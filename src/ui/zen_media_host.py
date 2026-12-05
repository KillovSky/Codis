"""Codis - Processo de mídia do Zen Player.

Executa o libmpv/libvlc fora do processo do Codis (ver
:mod:`src.ui.zen_media_client`). Se uma chamada nativa derrubar este processo,
o editor continua aberto e só a reprodução é interrompida.

Todos os comandos rodam numa única thread, um de cada vez, então o libvlc nunca
recebe chamadas concorrentes (busca, parada e consulta de estado).

Uso: ``python -m src.ui.zen_media_host`` (o Codis o inicia sozinho).
"""

from __future__ import annotations

import contextlib
import faulthandler
import json
import logging
import os
import queue
import signal
import sys
import threading
import time
from typing import Any

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

logger = logging.getLogger("Codis.ZenMediaHost")

_TICK = 0.3
_IDLE_SIGNAL = 1.0
_EOF = object()


class _Host:
    """Estado do player ativo e tratamento dos comandos recebidos do Codis."""

    def __init__(self, out: Any, media: Any) -> None:
        self._out = out
        self._media = media
        self._out_lock = threading.Lock()
        self._player: Any = None
        self._kind: str | None = None
        self._play_id = 0
        self._stopping = False
        self._ended_sent = False
        self._seeked_at = 0.0
        self._last_signal = 0.0

    def emit(self, **message: Any) -> None:
        """Envia um evento ao Codis; sem o Codis do outro lado o processo encerra."""
        line = json.dumps(message, separators=(",", ":")) + "\n"
        try:
            with self._out_lock:
                self._out.write(line)
                self._out.flush()
        except (OSError, ValueError):
            os._exit(0)

    def handle(self, message: dict[str, Any]) -> bool:
        """Trata um comando. Retorna ``False`` quando o processo deve encerrar."""
        cmd = message.get("cmd")
        try:
            if cmd == "play":
                self._play(message)
            elif cmd == "stop":
                self._stop_current()
                self.emit(ev="stopped", seq=message.get("seq"))
            elif cmd == "quit":
                self._stop_current()
                return False
            elif cmd in ("pause", "seek", "volume", "eq"):
                self._control(cmd, message)
        except Exception:
            logger.exception("comando %r falhou", cmd)
        return True

    def tick(self) -> None:
        """Informa posição e fim da faixa; parado, só emite um sinal de vida."""
        now = time.monotonic()
        player, kind, play_id = self._player, self._kind, self._play_id
        if player is None:
            if now - self._last_signal >= _IDLE_SIGNAL:
                self._last_signal = now
                self.emit(ev="tick")
            return
        self._last_signal = now
        ended = False
        try:
            if kind == "vlc":
                position = player.get_time() / 1000.0
                duration = player.get_length() / 1000.0
                vlc = self._media.vlc
                ended = player.get_state() in (vlc.State.Ended, vlc.State.Error)
            else:
                position = player.time_pos or 0.0
                duration = player.duration or 0.0
        except Exception:
            return
        self.emit(ev="pos", id=play_id, pos=position, dur=duration)
        if ended and not self._ended_sent:
            self._ended_sent = True
            self.emit(ev="ended", id=play_id)

    def _play(self, message: dict[str, Any]) -> None:
        self._stop_current()
        play_id = int(message["id"])
        self._play_id = play_id
        self._stopping = False
        self._ended_sent = False
        self._seeked_at = 0.0
        try:
            if self._media.MPV_AVAILABLE:
                self._play_mpv(message)
            elif self._media.VLC_AVAILABLE:
                self._play_vlc(message)
            else:
                raise RuntimeError("nenhum backend de mídia disponível")
        except Exception as exc:
            logger.exception("falha ao iniciar a reprodução")
            self._stop_current()
            self.emit(ev="error", id=play_id, msg=str(exc))
            return
        self.emit(ev="started", id=play_id, backend=self._kind)

    def _play_mpv(self, message: dict[str, Any]) -> None:
        media = self._media
        url = message["url"]
        wid = message.get("wid")
        play_id = self._play_id
        ytdlp = bool(message.get("ytdlp"))

        import locale

        with contextlib.suppress(Exception):
            locale.setlocale(locale.LC_NUMERIC, "C")
        kwargs: dict[str, Any] = {
            "ytdl": ytdlp,
            "video": "auto" if wid is not None else "no",
            "input_default_bindings": False,
            "input_vo_keyboard": False,
            "osc": False,
            "log_handler": lambda level, component, text: logger.debug(
                "[mpv/%s] %s", component, text),
            "loglevel": "error",
        }
        if wid is not None:
            kwargs["wid"] = str(wid)
            if ytdlp and media._is_youtube(url):
                kwargs["ytdl_format"] = "bestvideo[height<=?1080]+bestaudio/best"
        forced_ao = os.environ.get("CODIS_MEDIA_AO")
        if forced_ao:
            kwargs["ao"] = forced_ao
        player = media.mpv.MPV(**kwargs)
        self._player, self._kind = player, "mpv"

        @player.property_observer("pause")
        def _on_pause(_name: str, value: Any) -> None:
            if value is not None and play_id == self._play_id and not self._stopping:
                self.emit(ev="paused", id=play_id, value=bool(value))

        @player.event_callback("end-file")
        def _on_end(_event: Any) -> None:
            if play_id == self._play_id and not self._stopping and not self._ended_sent:
                self._ended_sent = True
                self.emit(ev="ended", id=play_id)

        with contextlib.suppress(Exception):
            player.volume = int(message.get("volume", 70))
        self._apply_eq(message.get("gains"), message.get("enabled"))
        start = float(message.get("start") or 0.0)
        if start > 0:
            with contextlib.suppress(Exception):
                player.start = f"{start:.3f}"
        if message.get("paused"):
            with contextlib.suppress(Exception):
                player.pause = True
        player.play(url)

    def _play_vlc(self, message: dict[str, Any]) -> None:
        media = self._media
        vlc = media.vlc
        url = message["url"]
        wid = message.get("wid")
        flags = ["--quiet"]
        if wid is None:
            flags += ["--no-video", "--no-xlib"]
        instance = vlc.Instance(*flags)
        player = instance.media_player_new()
        self._player, self._kind = player, "vlc"
        if wid is not None:
            with contextlib.suppress(AttributeError, RuntimeError):
                if sys.platform == "win32":
                    player.set_hwnd(wid)
                elif sys.platform == "darwin":
                    player.set_nsobject(wid)
                else:
                    player.set_xwindow(wid)
        item = instance.media_new(url)
        if media._is_youtube(url):
            item.add_option(":network-caching=1500")
        start = float(message.get("start") or 0.0)
        if start > 0:
            item.add_option(f":start-time={start:.3f}")
        player.set_media(item)
        with contextlib.suppress(AttributeError, RuntimeError):
            item.release()
        with contextlib.suppress(AttributeError, RuntimeError):
            player.audio_set_volume(int(message.get("volume", 70)))
        self._apply_eq(message.get("gains"), message.get("enabled"))
        player.play()
        if message.get("paused"):
            with contextlib.suppress(AttributeError, RuntimeError):
                player.set_pause(1)

    def _control(self, cmd: str, message: dict[str, Any]) -> None:
        player, kind = self._player, self._kind
        if player is None or message.get("id") != self._play_id:
            return
        if cmd == "pause":
            paused = bool(message.get("paused"))
            if kind == "mpv":
                player.pause = paused
            else:
                player.set_pause(1 if paused else 0)
        elif cmd == "seek":
            position = float(message.get("pos", 0.0))
            if kind == "mpv":
                player.seek(position, reference="absolute")
            elif not self._media._vlc_is_opening(player):
                self._seeked_at = time.monotonic()
                player.set_time(int(position * 1000))
        elif cmd == "volume":
            value = int(message.get("value", 70))
            if kind == "mpv":
                player.volume = value
            else:
                player.audio_set_volume(value)
        elif cmd == "eq":
            self._apply_eq(message.get("gains"), message.get("enabled"))

    def _apply_eq(self, gains: Any, enabled: Any) -> None:
        from src.ui.zen_audio import apply_vlc_equalizer, clamp_gains, mpv_af_string

        player = self._player
        if player is None:
            return
        values = clamp_gains(gains)
        on = bool(enabled)
        if self._kind == "mpv":
            with contextlib.suppress(Exception):
                player.af = mpv_af_string(values) if on else ""
        elif self._kind == "vlc":
            apply_vlc_equalizer(player, values, on)

    def _stop_current(self) -> None:
        player, kind = self._player, self._kind
        self._player = None
        self._kind = None
        self._stopping = True
        if player is None:
            return
        try:
            if kind == "mpv":
                with contextlib.suppress(Exception):
                    player.terminate()
            else:
                self._media._stop_vlc(player, None, True, self._seeked_at)
        except Exception:
            logger.exception("falha ao encerrar o player")
        self._seeked_at = 0.0


def _read_commands(commands: queue.Queue) -> None:
    """Lê comandos JSON da entrada padrão; o fim da entrada significa Codis encerrado."""
    try:
        for raw in sys.stdin.buffer:
            try:
                message = json.loads(raw)
            except ValueError:
                continue
            if isinstance(message, dict):
                commands.put(message)
    except (OSError, ValueError):
        pass
    commands.put(_EOF)


def main() -> int:
    """Laço do processo de mídia. Retorna o código de saída."""
    # O protocolo usa uma cópia do stdout original; qualquer escrita das
    # bibliotecas nativas no stdout vai para o stderr.
    out = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1, newline="\n")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    logging.basicConfig(
        level=logging.WARNING, stream=sys.stderr,
        format="%(levelname)s  %(name)s - %(message)s")
    with contextlib.suppress(OSError, ValueError, AttributeError, RuntimeError):
        faulthandler.enable(file=sys.stderr, all_threads=True)
    with contextlib.suppress(ValueError, OSError):
        signal.signal(signal.SIGINT, signal.SIG_IGN)

    from src.ui import zen_media

    host = _Host(out, zen_media)
    host.emit(
        ev="hello", pid=os.getpid(),
        mpv=zen_media.MPV_AVAILABLE, vlc=zen_media.VLC_AVAILABLE)

    commands: queue.Queue = queue.Queue()
    threading.Thread(target=_read_commands, args=(commands,), daemon=True).start()
    while True:
        try:
            message = commands.get(timeout=_TICK)
        except queue.Empty:
            host.tick()
            continue
        if message is _EOF:
            os._exit(0)
        if not host.handle(message):
            return 0


if __name__ == "__main__":
    sys.exit(main())
