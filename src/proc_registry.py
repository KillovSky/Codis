"""Registro central dos subprocessos e tarefas em segundo plano do Codis.

Quem inicia um processo externo (Git, terminal, LSP, build, depuração...) ou uma tarefa
cancelável (pedido à IA) o registra aqui. O Gerenciador de Processos lista e encerra
pelo registro, e o desligamento do app encerra tudo o que sobrou, sem deixar órfãos.

O encerramento é escalonado: pede com educação (``terminate``), espera o prazo e só
então força (``kill``), sempre na árvore inteira, porque um build ou um shell costuma
ter filhos que sobreviveriam ao pai.
"""

from __future__ import annotations

import contextlib
import itertools
import logging
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

try:
    import psutil
except ImportError:  # psutil é opcional; sem ele o encerramento cobre só o processo e o grupo
    psutil = None

logger = logging.getLogger("Codis.Procs")

GRACE_SECONDS = 2.0

_ids = itertools.count(1)
_lock = threading.RLock()
_entries: dict[int, Entry] = {}


@dataclass
class Entry:
    """Um processo ou tarefa registrado."""

    id: int
    kind: str
    label: str
    proc: subprocess.Popen | None = None
    cancel: Callable[[], None] | None = None
    started: float = field(default_factory=time.monotonic)

    @property
    def pid(self) -> int | None:
        return self.proc.pid if self.proc is not None else None

    @property
    def alive(self) -> bool:
        if self.proc is not None:
            return self.proc.poll() is None
        return True

    def done(self) -> None:
        """Marca a tarefa como concluída (remove do registro)."""
        with _lock:
            _entries.pop(self.id, None)


def track(proc: subprocess.Popen, kind: str, label: str = "") -> subprocess.Popen:
    """Registra um subprocesso e devolve o mesmo objeto, para encadear na criação."""
    entry = Entry(next(_ids), kind, label or _describe(proc), proc=proc)
    with _lock:
        _prune()
        _entries[entry.id] = entry
    return proc


def track_task(kind: str, label: str, cancel: Callable[[], None] | None = None) -> Entry:
    """Registra uma tarefa sem processo (thread). ``cancel`` é chamado ao encerrá-la."""
    entry = Entry(next(_ids), kind, label, cancel=cancel)
    with _lock:
        _entries[entry.id] = entry
    return entry


def snapshot(kind: str | None = None) -> list[Entry]:
    """Entradas vivas, da mais antiga para a mais nova."""
    with _lock:
        _prune()
        items = [e for e in _entries.values() if kind is None or e.kind == kind]
    return sorted(items, key=lambda e: e.id)


def stop_entry(entry: Entry, grace: float = GRACE_SECONDS) -> bool:
    """Encerra uma entrada. Devolve ``True`` se não restou nada vivo."""
    ok = True
    if entry.cancel is not None:
        with contextlib.suppress(Exception):
            entry.cancel()
    if entry.proc is not None:
        ok = terminate_tree(entry.proc, grace)
    if ok:
        entry.done()
    return ok


def stop_kind(kind: str, grace: float = GRACE_SECONDS) -> tuple[int, int]:
    """Encerra tudo de um tipo. Devolve ``(encerrados, que_resistiram)``."""
    stopped = failed = 0
    for entry in snapshot(kind):
        if stop_entry(entry, grace):
            stopped += 1
        else:
            failed += 1
    return stopped, failed


def stop_all(grace: float = GRACE_SECONDS) -> tuple[int, int]:
    """Encerra tudo o que está registrado."""
    stopped = failed = 0
    for entry in snapshot():
        if stop_entry(entry, grace):
            stopped += 1
        else:
            failed += 1
    return stopped, failed


def terminate_tree(target: subprocess.Popen | int, grace: float = GRACE_SECONDS) -> bool:
    """Encerra um processo e todos os descendentes: ``terminate``, espera, depois ``kill``.

    Devolve ``True`` quando nada do grupo continua vivo.
    """
    pid = target.pid if isinstance(target, subprocess.Popen) else int(target)
    if pid == os.getpid():
        return False
    if psutil is not None:
        try:
            root = psutil.Process(pid)
            group = [*root.children(recursive=True), root]
        except psutil.NoSuchProcess:
            _reap(target)
            return True
        except psutil.Error:
            return False
        survivors = _terminate_procs(group, grace)
        _reap(target)
        return not survivors
    return _terminate_fallback(pid, target, grace)


def run(
    args: Sequence[str] | str,
    *,
    kind: str,
    label: str = "",
    timeout: float | None = None,
    input: str | None = None,  # noqa: A002 - mesmo nome do subprocess.run
    **popen_kwargs: Any,
) -> subprocess.CompletedProcess:
    """Substituto de ``subprocess.run`` que registra o processo e mata a árvore no timeout.

    Aceita as mesmas opções de ``Popen``. Em estouro de tempo, levanta
    ``subprocess.TimeoutExpired`` depois de encerrar o processo e os filhos.
    """
    capture = popen_kwargs.pop("capture_output", False)
    check = popen_kwargs.pop("check", False)
    if capture:
        popen_kwargs.setdefault("stdout", subprocess.PIPE)
        popen_kwargs.setdefault("stderr", subprocess.PIPE)
    if input is not None:
        popen_kwargs.setdefault("stdin", subprocess.PIPE)
    argv = args if isinstance(args, str) else list(args)
    proc = subprocess.Popen(argv, **popen_kwargs)
    entry = Entry(next(_ids), kind, label or _describe(proc), proc=proc)
    with _lock:
        _entries[entry.id] = entry
    try:
        out, err = proc.communicate(input, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        terminate_tree(proc, grace=1.0)
        with contextlib.suppress(Exception):
            out, err = proc.communicate(timeout=1)
            exc.output, exc.stderr = out, err
        raise
    except BaseException:
        terminate_tree(proc, grace=1.0)
        raise
    finally:
        entry.done()
    if check and proc.returncode:
        raise subprocess.CalledProcessError(proc.returncode, argv, out, err)
    return subprocess.CompletedProcess(argv, proc.returncode, out, err)


def _describe(proc: subprocess.Popen) -> str:
    args = proc.args
    if isinstance(args, (list, tuple)) and args:
        return " ".join(str(a) for a in args[:3])
    return str(args)[:60]


def _prune() -> None:
    for key in [k for k, e in _entries.items() if e.proc is not None and e.proc.poll() is not None]:
        _entries.pop(key, None)


def _reap(target: subprocess.Popen | int) -> None:
    """Recolhe o status do filho direto para não deixar zumbi."""
    if isinstance(target, subprocess.Popen):
        with contextlib.suppress(Exception):
            target.wait(timeout=0.5)


def _terminate_procs(procs: list[Any], grace: float) -> list[Any]:
    """``terminate`` em todos, espera ``grace`` e dá ``kill`` nos que resistirem."""
    for proc in procs:
        with contextlib.suppress(psutil.Error):
            proc.terminate()
    _gone, alive = psutil.wait_procs(procs, timeout=grace)
    for proc in alive:
        with contextlib.suppress(psutil.Error):
            proc.kill()
    if alive:
        _gone, alive = psutil.wait_procs(alive, timeout=1.0)
    return [proc for proc in alive if not _is_zombie(proc)]


def _is_zombie(proc: Any) -> bool:
    """Zumbi já morreu; só falta quem o gerou recolher o status."""
    try:
        return proc.status() == psutil.STATUS_ZOMBIE
    except psutil.Error:
        return True


def _terminate_fallback(pid: int, target: subprocess.Popen | int, grace: float) -> bool:
    """Encerramento sem psutil: grupo de processos no POSIX, ``taskkill /T`` no Windows."""
    if sys.platform == "win32":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with contextlib.suppress(OSError):
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True, check=False, creationflags=flags, timeout=10,
            )
    else:
        sigs = (signal.SIGTERM, signal.SIGKILL)
        for sig in sigs:
            try:
                pgid = os.getpgid(pid)
                if pgid == pid:
                    os.killpg(pgid, sig)
                else:
                    os.kill(pid, sig)
            except ProcessLookupError:
                break
            except OSError:
                break
            if _wait_gone(target, pid, grace if sig == signal.SIGTERM else 1.0):
                break
    _reap(target)
    return _wait_gone(target, pid, 0.2)


def _wait_gone(target: subprocess.Popen | int, pid: int, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if isinstance(target, subprocess.Popen):
            if target.poll() is not None:
                return True
        else:
            try:
                os.kill(pid, 0)
            except OSError:
                return True
        time.sleep(0.05)
    if isinstance(target, subprocess.Popen):
        return target.poll() is not None
    return False
