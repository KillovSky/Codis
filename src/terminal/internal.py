"""Terminal Python interno: um REPL que roda dentro do próprio processo do Codis.

Diferente dos outros shells, não há processo filho nem pseudo-terminal. O código
digitado é executado no interpretador que já está rodando o Codis, com acesso aos
objetos vivos (``app``, ``root``, ``cfg`` ...). Isso permite inspecionar e alterar
o programa em tempo real e, por isso mesmo, também permite quebrá-lo.

Nada é exposto pela rede: o único ponto de acesso é esta aba do terminal.
Não depende de Tkinter; a interface só fornece os objetos e a janela raiz.

O código do usuário roda numa thread dedicada. Assim a interface continua
respondendo e Ctrl+C consegue interromper um laço infinito. Chamadas ao Tk feitas
dali são repassadas pelo ``_tkinter`` à thread principal; para mexer em widgets
de forma explicitamente segura use ``ui(funcao, ...)``.
"""

from __future__ import annotations

import code
import contextlib
import ctypes
import importlib
import io
import logging
import os
import pathlib
import queue
import runpy
import sys
import threading
from collections.abc import Callable, Iterator
from types import ModuleType
from typing import Any

import src

from .backends import Backend

logger = logging.getLogger("Codis.Terminal")

WARNING_KEY = "terminal_internal_python_warning"
_INTERRUPT = object()
_OUT_CHUNKS = 1024


def needs_warning(cfg: Any) -> bool:
    """``True`` se o aviso de risco ainda deve ser mostrado antes de abrir o terminal."""
    return bool(cfg.get(WARNING_KEY, True))


def acknowledge(cfg: Any, *, dont_show_again: bool) -> None:
    """Registra que o usuário aceitou o risco; opcionalmente desliga avisos futuros."""
    if dont_show_again:
        cfg.set(WARNING_KEY, False)
        cfg.save()


def run_on_ui(
    root: Any, fn: Callable[..., Any], *args: Any, abort: threading.Event | None = None, **kwargs: Any
) -> Any:
    """Executa ``fn`` na thread da interface e devolve o resultado (ou repete a exceção)."""
    if root is None or threading.current_thread() is threading.main_thread():
        return fn(*args, **kwargs)
    done = threading.Event()
    box: dict[str, Any] = {}

    def _job() -> None:
        try:
            box["value"] = fn(*args, **kwargs)
        except BaseException as exc:
            box["error"] = exc
        finally:
            done.set()

    root.after(0, _job)
    while not done.wait(0.1):
        if abort is not None and abort.is_set():
            raise RuntimeError("O terminal foi fechado antes de a interface responder.")
    if "error" in box:
        raise box["error"]
    return box.get("value")


def build_namespace(
    *,
    app: Any = None,
    root: Any = None,
    cfg: Any = None,
    tmgr: Any = None,
    panel: Any = None,
    cwd: str = "",
    abort: threading.Event | None = None,
) -> dict[str, Any]:
    """Monta o espaço de nomes do REPL com os objetos vivos do Codis e alguns atalhos."""
    ns: dict[str, Any] = {
        "__name__": "__console__",
        "__doc__": None,
        "app": app,
        "root": root,
        "cfg": cfg,
        "tmgr": tmgr,
        "terminal": panel,
        "cwd": cwd,
        "src": src,
        "sys": sys,
        "os": os,
        "Path": pathlib.Path,
        "importlib": importlib,
    }

    def ui(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Executa ``fn(*args, **kwargs)`` na thread da interface e devolve o resultado."""
        return run_on_ui(root, fn, *args, abort=abort, **kwargs)

    def reload(target: ModuleType | str) -> None:
        """Recarrega um módulo do Codis. Instâncias já criadas continuam com as classes antigas."""
        if isinstance(target, str) and target not in sys.modules:
            importlib.import_module(target)
            print(f"Importado: {target}")
            return
        mod = sys.modules[target] if isinstance(target, str) else target
        importlib.reload(mod)
        print(f"Recarregado: {mod.__name__} (objetos já criados mantêm o código antigo)")

    def modules(prefix: str = "src") -> list[str]:
        """Nomes dos módulos carregados que começam com ``prefix``."""
        return sorted(n for n in sys.modules if n == prefix or n.startswith(prefix + "."))

    def cd(path: str | os.PathLike[str]) -> None:
        """Muda a variável ``cwd`` deste terminal (não altera o diretório do processo)."""
        target = pathlib.Path(path).expanduser()
        if not target.is_dir():
            print(f"Diretório inexistente: {target}")
            return
        ns["cwd"] = str(target.resolve())

    def run_file(path: str | os.PathLike[str]) -> None:
        """Executa um arquivo .py como ``__main__`` neste processo."""
        old_argv = sys.argv
        sys.argv = [str(path)]
        try:
            runpy.run_path(str(path), run_name="__main__")
        finally:
            sys.argv = old_argv

    ns.update(ui=ui, reload=reload, modules=modules, cd=cd, run_file=run_file)
    return ns


def helper_names() -> list[str]:
    """Nomes que ``build_namespace`` coloca no REPL, para exibir no banner."""
    return [
        "app", "root", "cfg", "tmgr", "terminal", "cwd", "src",
        "ui()", "reload()", "modules()", "cd()", "run_file()",
    ]


def make_banner(title: str, hint: str) -> str:
    """Texto de abertura do REPL."""
    return (
        f"{title}\nPython {sys.version.split()[0]}\n"
        f"{', '.join(helper_names())}\n{hint}\n\n"
    )


class _Sink(io.TextIOBase):
    """Destino de ``print`` e dos erros do código digitado: vai para a tela do terminal."""

    encoding = "utf-8"

    def __init__(self, emit: Callable[[str], None]) -> None:
        self._emit = emit

    def writable(self) -> bool:
        return True

    def isatty(self) -> bool:
        return False

    def write(self, data: str) -> int:
        self._emit(data)
        return len(data)

    def flush(self) -> None:
        return None


@contextlib.contextmanager
def _redirected_io(sink: _Sink) -> Iterator[None]:
    old = sys.stdin
    sys.stdin = io.StringIO("")
    try:
        with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            yield
    finally:
        sys.stdin = old


class _Console(code.InteractiveConsole):
    def __init__(self, namespace: dict[str, Any], emit: Callable[[str], None]) -> None:
        super().__init__(namespace, filename="<codis>")
        self._emit = emit

    def write(self, data: str) -> None:
        self._emit(data)

    def runcode(self, code_obj: Any) -> None:
        try:
            with _redirected_io(_Sink(self._emit)):
                exec(code_obj, self.locals)
        except SystemExit:
            self._emit("SystemExit ignorado: o Codis continua em execução.\n")
        except KeyboardInterrupt:
            self._emit("\nKeyboardInterrupt\n")
        except BaseException:
            self.showtraceback()


def _set_async_exc(ident: int | None, exc: type[BaseException] | None) -> None:
    if ident is None:
        return
    ctypes.pythonapi.PyThreadState_SetAsyncExc(
        ctypes.c_ulong(ident), ctypes.py_object(exc) if exc is not None else None
    )


class InternalPythonBackend(Backend):
    """Backend que entrega a entrada digitada a um REPL dentro do processo atual."""

    local_echo = True
    PS1 = ">>> "
    PS2 = "... "

    def __init__(self, namespace: dict[str, Any], banner: str = "") -> None:
        self.namespace = namespace
        self._out: queue.Queue[bytes] = queue.Queue(maxsize=_OUT_CHUNKS)
        self._in: queue.Queue[Any] = queue.Queue()
        self._closed = threading.Event()
        self._partial = ""
        self._state_lock = threading.Lock()
        self._running = False
        self._console = _Console(namespace, self._emit)
        self._worker = threading.Thread(target=self._loop, daemon=True, name="codis-internal-python")
        self._emit(banner)
        self._prompt(False)
        self._worker.start()

    def _emit(self, text: str) -> None:
        if not text:
            return
        chunk = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8", errors="replace")
        while not self._closed.is_set():
            try:
                self._out.put(chunk, timeout=0.25)
                return
            except queue.Full:
                continue

    def _prompt(self, more: bool) -> None:
        self._emit(self.PS2 if more else self.PS1)

    def _set_running(self, value: bool) -> None:
        with self._state_lock:
            self._running = value
            if not value:
                # Descarta uma interrupção que chegou tarde demais para a linha atual.
                _set_async_exc(self._worker.ident, None)

    def _loop(self) -> None:
        while not self._closed.is_set():
            item = self._in.get()
            if item is None:
                break
            try:
                if item is _INTERRUPT:
                    self._console.resetbuffer()
                    self._prompt(False)
                else:
                    self._execute(item)
            except KeyboardInterrupt:
                self._console.resetbuffer()
                self._prompt(False)
            except Exception:
                logger.exception("Terminal Python interno: falha inesperada")
                self._console.resetbuffer()
                self._prompt(False)

    def _execute(self, line: str) -> None:
        self._set_running(True)
        more = False
        try:
            more = self._console.push(line)
        except KeyboardInterrupt:
            self._emit("\nKeyboardInterrupt\n")
            self._console.resetbuffer()
        finally:
            self._set_running(False)
        self._prompt(more)

    def read(self, size: int = 65536) -> bytes:
        while True:
            try:
                data = self._out.get(timeout=0.25)
            except queue.Empty:
                if self._closed.is_set():
                    return b""
                continue
            while len(data) < size:
                try:
                    data += self._out.get_nowait()
                except queue.Empty:
                    break
            return data

    def write(self, data: bytes) -> None:
        if self._closed.is_set():
            return
        text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        self._partial += text
        while "\n" in self._partial:
            line, self._partial = self._partial.split("\n", 1)
            self._in.put(line)

    def resize(self, rows: int, cols: int) -> None:
        return None

    def interrupt(self) -> None:
        with self._state_lock:
            if self._running:
                _set_async_exc(self._worker.ident, KeyboardInterrupt)
                return
        self._in.put(_INTERRUPT)

    def terminate(self) -> None:
        self._closed.set()
        self._in.put(None)
        with self._state_lock:
            if self._running:
                _set_async_exc(self._worker.ident, KeyboardInterrupt)

    def close(self) -> None:
        self.terminate()

    @property
    def alive(self) -> bool:
        return not self._closed.is_set() and self._worker.is_alive()
