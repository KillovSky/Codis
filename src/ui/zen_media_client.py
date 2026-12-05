"""Codis - Cliente do processo de mídia do Zen Player.

O libvlc e o libmpv são código nativo: uma violação de acesso dentro deles
(``libvlc_media_player_stop`` ao trocar de faixa logo depois de uma busca, por
exemplo) mata o processo inteiro e nenhum ``try/except`` do Python a captura.
Por isso o motor de reprodução roda num processo filho
(:mod:`src.ui.zen_media_host`) e o Codis conversa com ele por linhas JSON:

    * Codis -> host (stdin):  ``play``, ``pause``, ``seek``, ``volume``, ``eq``,
      ``stop`` e ``quit``.
    * host -> Codis (stdout): ``hello``, ``started``, ``pos``, ``paused``,
      ``ended``, ``error``, ``stopped`` e ``tick``.

Se o filho cai ou trava, só a reprodução é perdida: o Codis registra o motivo
e sobe um novo processo na próxima faixa. Este módulo não depende do Tkinter.
"""

from __future__ import annotations

import collections
import contextlib
import itertools
import json
import logging
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

logger = logging.getLogger("Codis.ZenMediaHost")

# Tempo máximo para o processo filho importar as bibliotecas e responder.
HOST_START_WAIT = 20.0
# Tempo máximo esperando a confirmação de um ``stop``; passado disso o filho é encerrado.
HOST_STOP_WAIT = 10.0
# Silêncio máximo do filho (ele emite sinais de vida mesmo parado) antes de ser encerrado.
HOST_HANG_LIMIT = 20.0
# Tempo dado ao filho para sair sozinho em ``quit`` antes de ser encerrado à força.
HOST_QUIT_WAIT = 2.0

_CREATE_NO_WINDOW = 0x08000000


def host_command() -> list[str]:
    """Linha de comando do processo de mídia (também funciona no executável congelado)."""
    return [sys.executable, "-m", "src.ui.zen_media_host"]


def _host_env() -> dict[str, str]:
    env = dict(os.environ)
    env.update(PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    return env


class MediaHostClient:
    """Processo filho do motor de mídia e o canal de comunicação com ele.

    Args:
        on_event: Chamado na thread leitora com cada evento do host
            (``dict`` com a chave ``ev``).
        on_exit:  Chamado na thread leitora quando o filho termina sem que o
            encerramento tenha sido pedido: ``on_exit(cliente, código_de_saída)``.
    """

    def __init__(
        self,
        on_event: Callable[[dict[str, Any]], None],
        on_exit: Callable[[MediaHostClient, int | None], None],
    ) -> None:
        self._on_event = on_event
        self._on_exit = on_exit
        self._proc: subprocess.Popen[bytes] | None = None
        self._write_lock = threading.Lock()
        self._ready = threading.Event()
        self._dead = threading.Event()
        self._closing = False
        self._last_seen = time.monotonic()
        self._acks: dict[int, threading.Event] = {}
        self._ack_lock = threading.Lock()
        self._seq = itertools.count(1)
        self._stderr_thread: threading.Thread | None = None
        self.caps: dict[str, bool] = {}
        self.stderr_tail: collections.deque[str] = collections.deque(maxlen=60)

    @property
    def alive(self) -> bool:
        """``True`` enquanto o processo filho existe e responde ao canal."""
        return self._proc is not None and not self._dead.is_set()

    def start(self) -> bool:
        """Sobe o processo filho e espera o ``hello``. Retorna se ele ficou pronto."""
        kwargs: dict[str, Any] = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = _CREATE_NO_WINDOW
        if not getattr(sys, "frozen", False):
            kwargs["cwd"] = str(Path(__file__).resolve().parents[2])
        try:
            self._proc = subprocess.Popen(  # noqa: S603 - comando montado só com sys.executable
                host_command(),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=_host_env(),
                **kwargs,
            )
        except OSError as exc:
            logger.error("não foi possível iniciar o processo de mídia: %s", exc)
            return False
        self._last_seen = time.monotonic()
        self._stderr_thread = threading.Thread(
            target=self._stderr_loop, daemon=True, name="CodisMediaHostErr")
        self._stderr_thread.start()
        threading.Thread(target=self._read_loop, daemon=True, name="CodisMediaHostRead").start()
        threading.Thread(target=self._watch_loop, daemon=True, name="CodisMediaHostWatch").start()
        if not self._ready.wait(HOST_START_WAIT) or self._dead.is_set():
            logger.error("o processo de mídia não respondeu ao iniciar")
            self.kill()
            return False
        return True

    def send(self, **message: Any) -> bool:
        """Envia um comando ao host. ``False`` se o canal não está mais disponível."""
        proc = self._proc
        if proc is None or self._dead.is_set():
            return False
        data = (json.dumps(message, separators=(",", ":")) + "\n").encode("utf-8")
        try:
            with self._write_lock:
                proc.stdin.write(data)  # type: ignore[union-attr]
                proc.stdin.flush()  # type: ignore[union-attr]
        except (OSError, ValueError):
            return False
        return True

    def request_stop(self, timeout: float = HOST_STOP_WAIT) -> bool:
        """Pede ao host que pare a reprodução e espera a confirmação.

        Se o host não confirmar a tempo (travado dentro do libvlc/libmpv) ele é
        encerrado à força: com o processo morto a superfície de vídeo fica livre.

        Returns:
            ``True`` se o host parou (ou já não existe); ``False`` se foi preciso matá-lo.
        """
        if not self.alive:
            return True
        seq = next(self._seq)
        ack = threading.Event()
        with self._ack_lock:
            self._acks[seq] = ack
        try:
            if not self.send(cmd="stop", seq=seq):
                return not self.alive
            if ack.wait(timeout):
                return True
            logger.error("o processo de mídia não parou em %.0fs; encerrando", timeout)
            self.kill()
            return False
        finally:
            with self._ack_lock:
                self._acks.pop(seq, None)

    def kill(self) -> None:
        """Encerra o processo filho imediatamente."""
        proc = self._proc
        if proc is not None:
            with contextlib.suppress(OSError):
                proc.kill()

    def close(self) -> None:
        """Encerramento ordenado: pede ``quit`` e mata o filho se ele não sair."""
        self._closing = True
        if self._proc is None:
            return
        self.send(cmd="quit")
        if not self._dead.wait(HOST_QUIT_WAIT):
            self.kill()

    def _read_loop(self) -> None:
        proc = self._proc
        assert proc is not None and proc.stdout is not None
        try:
            for raw in proc.stdout:
                self._last_seen = time.monotonic()
                try:
                    message = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(message, dict):
                    continue
                event = message.get("ev")
                if event == "tick":
                    continue
                if event == "hello":
                    self.caps = {"mpv": bool(message.get("mpv")), "vlc": bool(message.get("vlc"))}
                    self._ready.set()
                    continue
                if event == "stopped":
                    with self._ack_lock:
                        ack = self._acks.get(message.get("seq", -1))
                    if ack is not None:
                        ack.set()
                    continue
                try:
                    self._on_event(message)
                except Exception:
                    logger.exception("falha ao tratar o evento %r do processo de mídia", event)
        except (OSError, ValueError):
            pass
        finally:
            code = self._reap(proc)
            self._dead.set()
            self._ready.set()
            with self._ack_lock:
                for ack in self._acks.values():
                    ack.set()
            if not self._closing:
                self._report_exit(code)
                with contextlib.suppress(Exception):
                    self._on_exit(self, code)

    @staticmethod
    def _reap(proc: subprocess.Popen[bytes]) -> int | None:
        try:
            return proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(OSError):
                proc.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                return proc.wait(timeout=2.0)
        return None

    def _report_exit(self, code: int | None) -> None:
        """Registra a queda do filho com o que ele escreveu em stderr (faulthandler)."""
        thread = self._stderr_thread
        if thread is not None:
            thread.join(0.5)
        shown: Any = code
        if isinstance(code, int) and code < 0:
            shown = f"sinal {-code}"
        elif isinstance(code, int) and code > 255:
            shown = hex(code)
        logger.error(
            "o processo de mídia terminou de forma inesperada (código %s); o Codis continua aberto",
            shown,
        )
        if self.stderr_tail:
            logger.error("saída do processo de mídia:\n%s", "\n".join(self.stderr_tail))

    def _stderr_loop(self) -> None:
        proc = self._proc
        assert proc is not None and proc.stderr is not None
        with contextlib.suppress(OSError, ValueError):
            for raw in proc.stderr:
                line = raw.decode("utf-8", "replace").rstrip()
                if line:
                    self.stderr_tail.append(line)
                    logger.debug("[host] %s", line)

    def _watch_loop(self) -> None:
        while not self._dead.wait(1.0):
            silent = time.monotonic() - self._last_seen
            if silent > HOST_HANG_LIMIT:
                logger.error("o processo de mídia ficou %.0fs sem responder; encerrando", silent)
                self.kill()
                return


class RemotePlayback:
    """Uma reprodução no host, com a mesma superfície de controle de um player local.

    Args:
        host:    Cliente do processo de mídia.
        play_id: Identificador da reprodução (a geração do motor); comandos de
            reproduções antigas são ignorados pelo host.
    """

    def __init__(self, host: MediaHostClient, play_id: int) -> None:
        self.host = host
        self.play_id = play_id

    def pause(self, paused: bool) -> None:
        """Pausa ou retoma."""
        self.host.send(cmd="pause", id=self.play_id, paused=bool(paused))

    def seek(self, position: float) -> None:
        """Busca a posição *position*, em segundos."""
        self.host.send(cmd="seek", id=self.play_id, pos=float(position))

    def volume(self, value: int) -> None:
        """Define o volume (0-100)."""
        self.host.send(cmd="volume", id=self.play_id, value=int(value))

    def equalizer(self, gains: list[float], enabled: bool) -> None:
        """Aplica o equalizador."""
        self.host.send(cmd="eq", id=self.play_id, gains=list(gains), enabled=bool(enabled))

    def stop(self) -> None:
        """Para a reprodução e espera o host confirmar."""
        self.host.request_stop()
