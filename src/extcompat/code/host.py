"""Supervisor de um processo externo que executa o código de uma extensão.

O processo (Node ou Python) fala com o Codis por JSON em linhas: o Codis manda ``init``,
``exec`` e ``shutdown``; o processo manda ``ready``, ``result``, pedidos (``req``, que esperam
resposta) e eventos. Este módulo não conhece Tkinter: quem trata os pedidos é o ``on_request``,
chamado em threads de apoio.
"""

from __future__ import annotations

import collections
import contextlib
import json
import logging
import os
import signal
import subprocess
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src import proc_registry

from . import permissions

logger = logging.getLogger("Codis")

MAX_LINE_BYTES = 4 * 1024 * 1024
MAX_LOG_LINES = 2000
FLOOD_LIMIT = 20000  # mensagens recebidas em FLOOD_WINDOW segundos
FLOOD_WINDOW = 10.0
_SECRET_HINTS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "AUTH", "COOKIE", "SESSION")
_KEEP_ENV = ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL", "TZ")


class HostError(Exception):
    """O processo falhou, travou ou foi encerrado."""


@dataclass
class HostSpec:
    argv: list[str]
    cwd: Path
    home: Path
    extra_env: dict[str, str] = field(default_factory=dict)
    permissions: frozenset[str] = frozenset()


def clean_env(spec: HostSpec) -> dict[str, str]:
    """Ambiente do processo.

    Por padrão é mínimo: sem credenciais, tokens ou variáveis do usuário, e com ``HOME`` na pasta de
    dados. Com a permissão de ambiente a extensão recebe as variáveis do Codis como estão.
    """
    if permissions.allows(spec.permissions, permissions.ENV):
        env = dict(os.environ)
        env.update(CODIS_EXTENSION_HOST="1", PYTHONIOENCODING="utf-8")
    else:
        env = {k: v for k, v in os.environ.items() if k.upper() in _KEEP_ENV and not any(h in k.upper() for h in _SECRET_HINTS)}
        env.update(HOME=str(spec.home), USERPROFILE=str(spec.home), CODIS_EXTENSION_HOST="1", PYTHONIOENCODING="utf-8")
    env.update(spec.extra_env)
    return env


class _Waiter:
    __slots__ = ("event", "message")

    def __init__(self) -> None:
        self.event = threading.Event()
        self.message: dict[str, Any] | None = None


class ExtensionHost:
    def __init__(
        self,
        ext_id: str,
        spec: HostSpec,
        on_request: Callable[[str, dict[str, Any]], Any],
        on_event: Callable[[str, dict[str, Any]], None],
    ) -> None:
        self.ext_id = ext_id
        self.spec = spec
        self._on_request = on_request
        self._on_event = on_event
        self._proc: subprocess.Popen[bytes] | None = None
        self._waiters: dict[int, _Waiter] = {}
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._next_id = 1
        self._start_waiter = _Waiter()
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix=f"ext-{ext_id}")
        self._last_activity = time.monotonic()
        self._in_flight = 0  # pedidos do processo ao usuário em andamento; o relógio de travamento fica parado
        self._recent: collections.deque[float] = collections.deque()
        self._dead_reason = ""
        self.output: collections.deque[str] = collections.deque(maxlen=MAX_LOG_LINES)
        self.ready_info: dict[str, Any] = {}

    # --- ciclo de vida -----------------------------------------------------------------

    @property
    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None and not self._dead_reason

    def start(self, init_message: dict[str, Any], timeout: float = 25.0) -> dict[str, Any]:
        """Sobe o processo, manda ``init`` e espera a ativação. Levanta ``HostError`` se falhar."""
        self.spec.home.mkdir(parents=True, exist_ok=True)
        kwargs: dict[str, Any] = {}
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        else:
            kwargs["start_new_session"] = True
        try:
            self._proc = subprocess.Popen(  # noqa: S603 - argv montado pelo Codis, sem shell
                self.spec.argv,
                cwd=self.spec.cwd,
                env=clean_env(self.spec),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                **kwargs,
            )
            proc_registry.track(self._proc, "ext", "extensão")
        except OSError as exc:
            raise HostError(f"não foi possível iniciar {self.spec.argv[0]}: {exc}") from exc
        threading.Thread(target=self._read_stdout, daemon=True, name=f"ext-out-{self.ext_id}").start()
        threading.Thread(target=self._read_stderr, daemon=True, name=f"ext-err-{self.ext_id}").start()
        self._send(init_message)
        self._last_activity = time.monotonic()
        while not self._start_waiter.event.wait(0.25):
            if not self.alive:
                reason = self._dead_reason or "o processo terminou durante a ativação"
                self._wait_exit()
                self._close_pipes()
                raise self.failure(reason)
            if self._stalled(timeout):
                self.stop()
                raise self.failure("a ativação demorou demais")
        message = self._start_waiter.message
        if message is None:  # o processo morreu antes de responder
            self._wait_exit()
            self.stop()
            raise self.failure(self._dead_reason or "o processo terminou durante a ativação")
        if message.get("t") == "error":
            self.stop()
            raise HostError(str(message.get("message") or "falha na ativação"))
        self.ready_info = message
        return message

    def execute(self, command: str, args: list[Any], ctx: dict[str, Any], timeout: float = 120.0) -> Any:
        """Roda um comando. ``timeout`` conta o tempo sem sinal do processo (pedidos ao usuário não contam)."""
        if not self.alive:
            raise self.failure(self._dead_reason or "a extensão não está em execução")
        waiter = _Waiter()
        with self._lock:
            exec_id = self._next_id
            self._next_id += 1
            self._waiters[exec_id] = waiter
        self._last_activity = time.monotonic()
        try:
            self._send({"t": "exec", "id": exec_id, "command": command, "args": args, "ctx": ctx})
            while not waiter.event.wait(0.25):
                if not self.alive:
                    self._wait_exit()
                    raise self.failure(self._dead_reason or "o processo terminou durante o comando")
                if self._stalled(timeout):
                    self.stop()
                    raise HostError(f"o comando '{command}' travou (sem resposta em {int(timeout)} s) e a extensão foi encerrada")
        finally:
            with self._lock:
                self._waiters.pop(exec_id, None)
        reply = waiter.message or {}
        if reply.get("ok") is False:
            raise HostError(str(reply.get("error") or "o comando falhou"))
        return reply.get("value")

    def tail(self, lines: int = 12) -> str:
        """Últimas linhas que o processo escreveu (stderr incluso), para explicar uma falha."""
        return "\n".join(list(self.output)[-lines:]).strip()

    def failure(self, reason: str) -> HostError:
        extra = self.tail()
        return HostError(f"{reason}\n\n{extra}" if extra else reason)

    def _close_pipes(self) -> None:
        """Fecha os três pipes de forma explícita; sem isso, o fechamento no coletor de lixo falha no Windows."""
        proc = self._proc
        if proc is None:
            return
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            if pipe is not None:
                with contextlib.suppress(OSError, ValueError):
                    pipe.close()

    def _stalled(self, timeout: float) -> bool:
        return self._in_flight == 0 and time.monotonic() - self._last_activity > timeout

    def _wait_exit(self) -> None:
        """Dá um instante para as threads de leitura recolherem a última saída do processo."""
        proc = self._proc
        if proc is not None:
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(timeout=2)
        time.sleep(0.2)

    def stop(self) -> None:
        proc = self._proc
        if proc is None:
            return
        if proc.poll() is None:
            with contextlib.suppress(HostError, OSError):
                self._send({"t": "shutdown"})
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._kill(proc)
        self._dead_reason = self._dead_reason or "encerrada"
        self._fail_waiters("a extensão foi encerrada")
        self._close_pipes()
        self._pool.shutdown(wait=False, cancel_futures=True)

    @staticmethod
    def _kill(proc: subprocess.Popen[bytes]) -> None:
        with contextlib.suppress(OSError, ProcessLookupError):
            if os.name == "nt":
                subprocess.run(  # noqa: S603, S607
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    capture_output=True, check=False, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            else:
                os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(OSError):
            proc.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=3)

    # --- E/S ------------------------------------------------------------------------------

    def _send(self, message: dict[str, Any]) -> None:
        proc = self._proc
        if proc is None or proc.stdin is None or proc.poll() is not None:
            raise HostError("o processo não está ativo")
        data = (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
        try:
            with self._write_lock:
                proc.stdin.write(data)
                proc.stdin.flush()
        except (OSError, ValueError) as exc:
            raise HostError("o processo não está ativo") from exc

    def _log(self, line: str) -> None:
        self.output.append(line.rstrip("\n")[:4000])

    def _read_stderr(self) -> None:
        proc = self._proc
        assert proc is not None and proc.stderr is not None
        for raw in proc.stderr:
            self._log("[stderr] " + raw.decode("utf-8", errors="replace"))

    def _read_stdout(self) -> None:
        proc = self._proc
        assert proc is not None and proc.stdout is not None
        while True:
            raw = proc.stdout.readline(MAX_LINE_BYTES + 1)
            if not raw:
                break
            if len(raw) > MAX_LINE_BYTES:
                self._die("mensagem grande demais do processo")
                break
            self._last_activity = time.monotonic()
            if self._flooding():
                self._die("excesso de mensagens do processo")
                break
            try:
                msg = json.loads(raw)
            except ValueError:
                self._log(raw.decode("utf-8", errors="replace"))
                continue
            if isinstance(msg, dict):
                self._dispatch(msg)
        if not self._dead_reason:
            try:
                code = proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                code = None
            self._dead_reason = "o processo terminou" + (f" (código {code})" if code not in (None, 0) else "")
        self._fail_waiters(self._dead_reason)

    def _flooding(self) -> bool:
        now = time.monotonic()
        self._recent.append(now)
        while self._recent and now - self._recent[0] > FLOOD_WINDOW:
            self._recent.popleft()
        return len(self._recent) > FLOOD_LIMIT

    def _die(self, reason: str) -> None:
        self._dead_reason = reason
        self._log(f"[codis] {reason}; processo encerrado")
        if self._proc is not None:
            self._kill(self._proc)

    def _fail_waiters(self, reason: str) -> None:
        self._start_waiter.event.set()
        with self._lock:
            waiters = list(self._waiters.values())
        for w in waiters:
            w.message = {"ok": False, "error": reason}
            w.event.set()

    def _dispatch(self, msg: dict[str, Any]) -> None:
        kind = msg.get("t")
        if kind in ("ready", "error") and not self._start_waiter.event.is_set():
            self._start_waiter.message = msg
            self._start_waiter.event.set()
        elif kind == "result":
            with self._lock:
                waiter = self._waiters.get(msg.get("id"))  # type: ignore[arg-type]
            if waiter is not None:
                waiter.message = msg
                waiter.event.set()
        elif kind == "req":
            with contextlib.suppress(RuntimeError):  # pool já encerrado junto com o processo
                self._pool.submit(self._answer, msg)
        elif kind == "evt":
            op = str(msg.get("op"))
            if op == "log":
                self._log(f"[{msg.get('level', 'log')}] {msg.get('text', '')}")
            elif op == "output":
                self._log(f"[{msg.get('channel', 'saída')}] {str(msg.get('text', '')).rstrip()}")
            with contextlib.suppress(Exception):
                self._on_event(op, msg)

    def _answer(self, msg: dict[str, Any]) -> None:
        req_id, op = msg.get("id"), str(msg.get("op"))
        with self._lock:
            self._in_flight += 1
        try:
            value = self._on_request(op, msg)
            reply = {"t": "reply", "id": req_id, "ok": True, "value": value}
        except Exception as exc:
            reply = {"t": "reply", "id": req_id, "ok": False, "error": f"{type(exc).__name__}: {exc}"[:500]}
        finally:
            with self._lock:
                self._in_flight -= 1
        with contextlib.suppress(HostError):
            self._send(reply)
        self._last_activity = time.monotonic()
