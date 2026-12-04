"""Host Python dos plugins do Sublime Text: um subconjunto das APIs ``sublime`` e ``sublime_plugin``.

Roda em um interpretador externo, falando com o Codis por JSON em linhas (stdin/stdout).
Uso: python -I py_host.py <pasta-do-pacote> <pasta-de-dados> [permissões separadas por vírgula]
"""

from __future__ import annotations

import contextlib
import heapq
import importlib.util
import json
import os
import queue
import re
import sys
import sysconfig
import threading
import time
import types
from pathlib import Path
from typing import Any

_PROTOCOL = sys.stdout
PACKAGE_DIR = Path(sys.argv[1]).resolve()
STORAGE_DIR = Path(sys.argv[2]).resolve()
GRANTED = frozenset(p for p in (sys.argv[3] if len(sys.argv) > 3 else "").split(",") if p)
_send_lock = threading.Lock()


def _send(message: dict[str, Any]) -> None:
    with _send_lock:
        _PROTOCOL.write(json.dumps(message, ensure_ascii=False) + "\n")
        _PROTOCOL.flush()


class _LogStream:
    def __init__(self, level: str) -> None:
        self.level = level

    def write(self, text: str) -> int:
        if text.strip():
            _send({"t": "evt", "op": "log", "level": self.level, "text": text[:4000]})
        return len(text)

    def flush(self) -> None:
        pass


sys.stdout, sys.stderr = _LogStream("stdout"), _LogStream("stderr")  # type: ignore[assignment]


# --- restrições (reduzem estragos, não são um isolamento completo) -------------------------
# Cada grupo de eventos de auditoria depende de uma permissão; sem ela a operação é recusada.

_PROCESS_EVENTS = {
    "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty",
}
_NATIVE_EVENTS = {"ctypes.dlopen", "ctypes.dlsym", "ctypes.call_function", "ctypes.cdata", "winreg.OpenKey"}
_NEEDS = {**dict.fromkeys(_PROCESS_EVENTS, ("process", "Processos")), **dict.fromkeys(_NATIVE_EVENTS, ("native", "Módulos nativos"))}


def _can(perm: str) -> bool:
    return "unrestricted" in GRANTED or perm in GRANTED


def _roots(*extra: Any) -> list[str]:
    paths = {sys.prefix, sys.base_prefix, sys.exec_prefix, *(str(v) for v in sysconfig.get_paths().values())}
    paths.update(str(p) for p in extra)
    paths.update({"/usr/lib", "/usr/share", "/lib", "/etc/localtime", "/etc/ssl", "/dev", "/proc/self"})
    return [os.path.normcase(os.path.realpath(p)) for p in paths if p]


_READ_ROOTS = _roots(PACKAGE_DIR, STORAGE_DIR, Path(__file__).parent, os.environ.get("TEMP", ""), os.environ.get("SYSTEMROOT", ""))
_WRITE_ROOTS = [os.path.normcase(os.path.realpath(str(STORAGE_DIR)))]


_DEVNULL = {os.path.normcase(os.devnull), os.path.normcase("\\\\.\\nul")}


def _is_devnull(path: str) -> bool:
    return os.path.normcase(path) in _DEVNULL


def _inside(path: str, roots: list[str]) -> bool:
    real = os.path.normcase(os.path.realpath(path))
    return any(real == r or real.startswith(r + os.sep) for r in roots)


def _audit(event: str, args: tuple[Any, ...]) -> None:
    need = _NEEDS.get(event)
    if need is not None and not _can(need[0]):
        raise PermissionError(f"operação bloqueada pelo Codis: {event} (exige a permissão \"{need[1]}\" desta extensão)")
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)) and not _can("files"):
        path = os.fsdecode(args[0])
        mode = str(args[1] or "r") if len(args) > 1 else "r"
        writing = any(c in mode for c in "wax+")
        if not path or path.isdigit() or _is_devnull(path):
            return
        if writing and not _inside(path, _WRITE_ROOTS):
            raise PermissionError(f"escrita fora da pasta de dados da extensão: {path} (exige a permissão \"Arquivos\")")
        if not writing and not _inside(path, _READ_ROOTS):
            raise PermissionError(f"leitura fora da pasta da extensão: {path} (exige a permissão \"Arquivos\")")


# --- API do Sublime -----------------------------------------------------------------------

_unsupported: set[str] = set()
_pending: dict[int, dict[str, Any]] = {}
_pending_lock = threading.Lock()
_next_req = [1]


def _note(name: str) -> None:
    if name not in _unsupported:
        _unsupported.add(name)
        _send({"t": "evt", "op": "unsupported", "api": name})


def _request(op: str, **payload: Any) -> Any:
    with _pending_lock:
        req_id = _next_req[0]
        _next_req[0] += 1
        slot = {"event": threading.Event(), "reply": None}
        _pending[req_id] = slot
    _send({"t": "req", "id": req_id, "op": op, **payload})
    slot["event"].wait()
    reply = slot["reply"] or {}
    if reply.get("ok") is False:
        raise RuntimeError(reply.get("error") or "recusado")
    return reply.get("value")


class Region:
    def __init__(self, a: int, b: int | None = None) -> None:
        self.a, self.b = a, a if b is None else b

    def begin(self) -> int:
        return min(self.a, self.b)

    def end(self) -> int:
        return max(self.a, self.b)

    def size(self) -> int:
        return self.end() - self.begin()

    def empty(self) -> bool:
        return self.a == self.b

    def contains(self, x: Any) -> bool:
        if isinstance(x, Region):
            return self.begin() <= x.begin() and x.end() <= self.end()
        return self.begin() <= x <= self.end()

    def intersects(self, other: Region) -> bool:
        return self.begin() < other.end() and other.begin() < self.end() or self == other

    def cover(self, other: Region) -> Region:
        return Region(min(self.begin(), other.begin()), max(self.end(), other.end()))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Region) and (self.a, self.b) == (other.a, other.b)

    def __hash__(self) -> int:
        return hash((self.a, self.b))

    def __iter__(self):
        return iter((self.a, self.b))

    def __repr__(self) -> str:
        return f"Region({self.a}, {self.b})"


class Selection:
    def __init__(self, regions: list[Region]) -> None:
        self._r = regions

    def __iter__(self):
        return iter(list(self._r))

    def __len__(self) -> int:
        return len(self._r)

    def __getitem__(self, i: int) -> Region:
        return self._r[i]

    def add(self, region: Any) -> None:
        self._r.append(region if isinstance(region, Region) else Region(region))

    def clear(self) -> None:
        self._r.clear()

    def add_all(self, regions: Any) -> None:
        for r in regions:
            self.add(r)

    def subtract(self, region: Region) -> None:
        self._r = [r for r in self._r if r != region]

    def contains(self, region: Region) -> bool:
        return any(r.contains(region) for r in self._r)


class Settings(dict):
    def get(self, key: str, default: Any = None) -> Any:
        return super().get(key, default)

    def set(self, key: str, value: Any) -> None:
        self[key] = value

    def has(self, key: str) -> bool:
        return key in self

    def erase(self, key: str) -> None:
        self.pop(key, None)

    def add_on_change(self, *_: Any) -> None:
        pass

    def clear_on_change(self, *_: Any) -> None:
        pass


class Edit:
    pass


class View:
    def __init__(self, snapshot: dict[str, Any] | None, window: Window) -> None:
        snapshot = snapshot or {"text": "", "path": None, "lang": "text", "dirty": False}
        self._text: str = snapshot["text"]
        self._orig: str = snapshot["text"]
        self._path: str | None = snapshot.get("path")
        self._dirty: bool = bool(snapshot.get("dirty"))
        self._window = window
        self._settings = Settings({"tab_size": 4, "translate_tabs_to_spaces": False})
        self._sel = Selection([])

    # texto
    def size(self) -> int:
        return len(self._text)

    def substr(self, x: Any) -> str:
        if isinstance(x, Region):
            return self._text[x.begin() : x.end()]
        return self._text[x : x + 1]

    def line(self, x: Any) -> Region:
        pos = x.begin() if isinstance(x, Region) else x
        start = self._text.rfind("\n", 0, pos) + 1
        end = self._text.find("\n", pos)
        return Region(start, len(self._text) if end == -1 else end)

    def full_line(self, x: Any) -> Region:
        r = self.line(x)
        return Region(r.begin(), min(r.end() + 1, len(self._text)))

    def lines(self, region: Region) -> list[Region]:
        out, pos = [], region.begin()
        while True:
            ln = self.line(pos)
            out.append(ln)
            if ln.end() >= region.end() or ln.end() >= len(self._text):
                return out
            pos = ln.end() + 1

    def word(self, x: Any) -> Region:
        pos = x.begin() if isinstance(x, Region) else x
        a = pos
        while a > 0 and (self._text[a - 1].isalnum() or self._text[a - 1] == "_"):
            a -= 1
        b = pos
        while b < len(self._text) and (self._text[b].isalnum() or self._text[b] == "_"):
            b += 1
        return Region(a, b)

    def rowcol(self, pt: int) -> tuple[int, int]:
        row = self._text.count("\n", 0, pt)
        return row, pt - (self._text.rfind("\n", 0, pt) + 1)

    def text_point(self, row: int, col: int) -> int:
        pos = 0
        for _ in range(row):
            nxt = self._text.find("\n", pos)
            if nxt == -1:
                return len(self._text)
            pos = nxt + 1
        return min(pos + col, len(self._text))

    # edição: altera o buffer local; o resultado vai ao Codis no fim do comando
    def replace(self, edit: Edit, region: Region, text: str) -> None:
        self._text = self._text[: region.begin()] + text + self._text[region.end() :]
        self._shift_after(region.end(), len(text) - region.size())

    def insert(self, edit: Edit, point: int, text: str) -> int:
        self._text = self._text[:point] + text + self._text[point:]
        self._shift_after(point, len(text))
        return len(text)

    def erase(self, edit: Edit, region: Region) -> None:
        self.replace(edit, region, "")

    def _shift_after(self, at: int, delta: int) -> None:
        if not delta:
            return
        for r in self._sel._r:
            if r.a >= at:
                r.a += delta
            if r.b >= at:
                r.b += delta

    # estado
    def sel(self) -> Selection:
        return self._sel

    def file_name(self) -> str | None:
        return self._path

    def name(self) -> str:
        return Path(self._path).name if self._path else ""

    def is_dirty(self) -> bool:
        return self._dirty

    def is_read_only(self) -> bool:
        return False

    def id(self) -> int:
        return 1

    def buffer_id(self) -> int:
        return 1

    def window(self) -> Window:
        return self._window

    def settings(self) -> Settings:
        return self._settings

    def scope_name(self, _pt: int = 0) -> str:
        return "text.plain "

    def match_selector(self, *_: Any) -> bool:
        return False

    def set_status(self, key: str, text: str) -> None:
        _send({"t": "evt", "op": "status", "text": text})

    def erase_status(self, key: str) -> None:
        _send({"t": "evt", "op": "status", "text": ""})

    def show(self, *_: Any, **__: Any) -> None:
        pass

    def show_at_center(self, *_: Any) -> None:
        pass

    def set_name(self, *_: Any) -> None:
        pass

    def run_command(self, name: str, args: dict[str, Any] | None = None) -> None:
        run_command(name, args or {}, view=self, window=self._window)

    def find(self, pattern: str, start: int, flags: int = 0) -> Region:
        m = re.compile(pattern if not flags & LITERAL else re.escape(pattern)).search(self._text, start)
        return Region(m.start(), m.end()) if m else Region(-1, -1)

    def find_all(self, pattern: str, flags: int = 0) -> list[Region]:
        rx = re.compile(pattern if not flags & LITERAL else re.escape(pattern))
        return [Region(m.start(), m.end()) for m in rx.finditer(self._text)]


class Window:
    def __init__(self) -> None:
        self._view: View | None = None
        self._folders: list[str] = []

    def active_view(self) -> View | None:
        return self._view

    def views(self) -> list[View]:
        return [self._view] if self._view else []

    def folders(self) -> list[str]:
        return list(self._folders)

    def id(self) -> int:
        return 1

    def status_message(self, text: str) -> None:
        status_message(text)

    def run_command(self, name: str, args: dict[str, Any] | None = None) -> None:
        run_command(name, args or {}, view=self._view, window=self)

    def show_input_panel(self, caption: str, initial: str, on_done: Any, on_change: Any, on_cancel: Any) -> None:
        value = _request("input", prompt=caption, value=initial, password=False)
        if isinstance(value, str):
            if on_done:
                on_done(value)
        elif on_cancel:
            on_cancel()

    def show_quick_panel(self, items: list[Any], on_select: Any, flags: int = 0, selected_index: int = -1, *_: Any) -> None:
        labels = [i if isinstance(i, str) else " — ".join(str(x) for x in i) for i in items]
        picked = _request("pick", title="", items=labels, multi=False)
        if on_select:
            on_select(picked if isinstance(picked, int) else -1)

    def new_file(self, *_: Any, **__: Any) -> View:
        _note("Window.new_file")
        return View(None, self)

    def open_file(self, *_: Any, **__: Any) -> None:
        _note("Window.open_file")
        raise RuntimeError("Window.open_file não é suportado pelo Codis")

    def create_output_panel(self, name: str) -> View:
        return View(None, self)

    def get_output_panel(self, name: str) -> View:
        return View(None, self)

    def project_data(self) -> None:
        return None


class _Namespace(types.ModuleType):
    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        _note(f"sublime.{name}")
        return lambda *a, **k: None


LITERAL, IGNORECASE = 1, 2
HIDDEN, DRAW_EMPTY, MONOSPACE_FONT = 4, 1, 1
_window = Window()
_timers: list[tuple[float, int, Any]] = []
_timer_ids = [0]


def status_message(text: str) -> None:
    _send({"t": "evt", "op": "status", "text": str(text)})


def message_dialog(text: str) -> None:
    _request("message", level="info", text=str(text), items=[])


def error_message(text: str) -> None:
    _request("message", level="error", text=str(text), items=[])


def ok_cancel_dialog(text: str, ok_title: str = "OK", title: str = "") -> bool:
    return _request("message", level="info", text=str(text), items=[ok_title or "OK", "Cancelar"]) == 0


def yes_no_cancel_dialog(text: str, yes_title: str = "Sim", no_title: str = "Não") -> int:
    choice = _request("message", level="info", text=str(text), items=[yes_title, no_title, "Cancelar"])
    return {0: 1, 1: 2}.get(choice, 0)  # DIALOG_YES = 1, DIALOG_NO = 2, DIALOG_CANCEL = 0


def set_timeout(callback: Any, delay: int = 0) -> None:
    _timer_ids[0] += 1
    heapq.heappush(_timers, (time.monotonic() + delay / 1000, _timer_ids[0], callback))


set_timeout_async = set_timeout


def load_settings(name: str) -> Settings:
    settings = Settings()
    target = PACKAGE_DIR / name
    if target.is_file():
        with contextlib.suppress(ValueError, OSError):
            settings.update(json.loads(re.sub(r"^\s*//.*$", "", target.read_text("utf-8"), flags=re.MULTILINE)))
    return settings


def save_settings(name: str) -> None:
    pass


def active_window() -> Window:
    return _window


def windows() -> list[Window]:
    return [_window]


def version() -> str:
    return "4126"


def platform() -> str:
    return {"win32": "windows", "darwin": "osx"}.get(sys.platform, "linux")


def arch() -> str:
    return "x64"


def channel() -> str:
    return "stable"


def log_message(text: str) -> None:
    print(text)


def packages_path() -> str:
    return str(PACKAGE_DIR.parent)


def cache_path() -> str:
    return str(STORAGE_DIR)


def expand_variables(value: Any, variables: dict[str, str]) -> Any:
    if isinstance(value, str):
        return re.sub(r"\$\{(\w+)\}", lambda m: variables.get(m.group(1), m.group(0)), value)
    return value


def set_clipboard(text: str) -> None:
    _request("clipboard", op="write", text=text)


def get_clipboard(limit: int = 0) -> str:
    return str(_request("clipboard", op="read") or "")


# --- sublime_plugin -----------------------------------------------------------------------

_commands: dict[str, type] = {}


def _command_name(cls_name: str) -> str:
    base = cls_name[:-7] if cls_name.endswith("Command") else cls_name
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", base).lower()


class _Command:
    def __init_subclass__(cls, **kw: Any) -> None:
        super().__init_subclass__(**kw)
        if cls.__module__ != __name__ and any(b in (TextCommand, WindowCommand, ApplicationCommand) for b in cls.__mro__):
            _commands[_command_name(cls.__name__)] = cls

    def is_enabled(self, *_: Any, **__: Any) -> bool:
        return True

    def is_visible(self, *_: Any, **__: Any) -> bool:
        return True

    def description(self, *_: Any, **__: Any) -> str:
        return ""


class ApplicationCommand(_Command):
    pass


class WindowCommand(_Command):
    def __init__(self, window: Window) -> None:
        self.window = window


class TextCommand(_Command):
    def __init__(self, view: View) -> None:
        self.view = view


class EventListener:
    def __init_subclass__(cls, **kw: Any) -> None:
        super().__init_subclass__(**kw)
        for name in dir(cls):
            if name.startswith("on_") and callable(getattr(cls, name)):
                _note(f"EventListener.{name}")


class ViewEventListener(EventListener):
    pass


class TextInputHandler:
    pass


class ListInputHandler:
    pass


def run_command(name: str, args: dict[str, Any], *, view: View | None, window: Window | None) -> None:
    cls = _commands.get(name)
    if cls is None:
        raise RuntimeError(f"comando '{name}' não existe nesta extensão")
    window = window or _window
    if issubclass(cls, TextCommand):
        if view is None:
            raise RuntimeError("não há arquivo aberto no editor")
        inst = cls(view)
        if not inst.is_enabled(**args):
            raise RuntimeError(f"comando '{name}' está desabilitado agora")
        inst.run(Edit(), **args)
    elif issubclass(cls, WindowCommand):
        inst = cls(window)
        if not inst.is_enabled(**args):
            raise RuntimeError(f"comando '{name}' está desabilitado agora")
        inst.run(**args)
    else:
        inst = cls()
        inst.run(**args)


def _install_modules() -> None:
    sublime = _Namespace("sublime")
    for name, value in list(globals().items()):
        if name in ("Region", "Selection", "View", "Window", "Edit", "Settings", "LITERAL", "IGNORECASE", "HIDDEN", "DRAW_EMPTY",
                    "MONOSPACE_FONT", "status_message", "message_dialog", "error_message", "ok_cancel_dialog",
                    "yes_no_cancel_dialog", "set_timeout", "set_timeout_async", "load_settings", "save_settings",
                    "active_window", "windows", "version", "platform", "arch", "channel", "log_message", "packages_path",
                    "cache_path", "expand_variables", "set_clipboard", "get_clipboard"):
            setattr(sublime, name, value)
    sublime.DIALOG_CANCEL, sublime.DIALOG_YES, sublime.DIALOG_NO = 0, 1, 2
    plugin = types.ModuleType("sublime_plugin")
    for cls in (ApplicationCommand, WindowCommand, TextCommand, EventListener, ViewEventListener, TextInputHandler, ListInputHandler):
        setattr(plugin, cls.__name__, cls)
    sys.modules["sublime"], sys.modules["sublime_plugin"] = sublime, plugin


# --- carregamento e laço principal ---------------------------------------------------------

_inbox: queue.Queue[dict[str, Any]] = queue.Queue()


def _reader() -> None:
    for line in sys.__stdin__:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if msg.get("t") == "reply":
            with _pending_lock:
                slot = _pending.pop(msg.get("id"), None)
            if slot:
                slot["reply"] = msg
                slot["event"].set()
        else:
            _inbox.put(msg)
    _inbox.put({"t": "shutdown"})


def _load_package() -> list[str]:
    pkg_name = re.sub(r"\W", "_", PACKAGE_DIR.name) or "pkg"
    package = types.ModuleType(pkg_name)
    package.__path__ = [str(PACKAGE_DIR)]  # type: ignore[attr-defined]
    sys.modules[pkg_name] = package
    sys.path.insert(0, str(PACKAGE_DIR))
    loaded = []
    for file in sorted(PACKAGE_DIR.glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"{pkg_name}.{file.stem}", file)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        loaded.append(file.name)
        if hasattr(module, "plugin_loaded"):
            module.plugin_loaded()
    return loaded


def _prepare_window(ctx: dict[str, Any]) -> View | None:
    _window._folders = list(ctx.get("workspace") or [])
    doc = ctx.get("document")
    if not doc:
        _window._view = None
        return None
    view = View(doc, _window)
    offsets = []
    for sel in ctx.get("selections") or [{"start": {"line": 0, "character": 0}, "end": {"line": 0, "character": 0}}]:
        a = view.text_point(sel["start"]["line"], sel["start"]["character"])
        b = view.text_point(sel["end"]["line"], sel["end"]["character"])
        offsets.append(Region(a, b))
    view._sel = Selection(offsets)
    _window._view = view
    return view


def _diff_edit(old: str, new: str) -> dict[str, Any]:
    """Uma única edição que transforma ``old`` em ``new`` (prefixo e sufixo em comum ficam de fora)."""
    start = 0
    limit = min(len(old), len(new))
    while start < limit and old[start] == new[start]:
        start += 1
    end_old, end_new = len(old), len(new)
    while end_old > start and end_new > start and old[end_old - 1] == new[end_new - 1]:
        end_old -= 1
        end_new -= 1

    def pos(offset: int) -> dict[str, int]:
        line = old.count("\n", 0, offset)
        return {"line": line, "character": offset - (old.rfind("\n", 0, offset) + 1)}

    return {"range": {"start": pos(start), "end": pos(end_old)}, "newText": new[start:end_new]}


def _flush(view: View | None) -> None:
    if view is not None and view._text != view._orig:
        _request("edit", edits=[_diff_edit(view._orig, view._text)])
        view._orig = view._text


def _run_due_timers(view: View | None) -> None:
    while _timers and _timers[0][0] <= time.monotonic():
        _, _, callback = heapq.heappop(_timers)
        try:
            callback()
            _flush(view)
        except Exception as exc:
            print(f"erro em set_timeout: {exc!r}")


def main() -> None:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=_reader, daemon=True).start()
    _install_modules()
    if "unrestricted" not in GRANTED:
        sys.addaudithook(_audit)
    current: View | None = None
    while True:
        wait = max(0.0, _timers[0][0] - time.monotonic()) if _timers else None
        try:
            msg = _inbox.get(timeout=wait)
        except queue.Empty:
            _run_due_timers(current)
            continue
        kind = msg.get("t")
        if kind == "init":
            try:
                loaded = _load_package()
                _send({"t": "ready", "commands": sorted(_commands), "unsupported": sorted(_unsupported), "files": loaded})
            except BaseException as exc:
                import traceback
                _send({"t": "error", "where": "activate", "message": traceback.format_exc()[-4000:] or repr(exc)})
        elif kind == "exec":
            try:
                current = _prepare_window(msg.get("ctx") or {})
                run_command(msg["command"], (msg.get("args") or [{}])[0] if msg.get("args") else {}, view=current, window=_window)
                _flush(current)
                _send({"t": "result", "id": msg["id"], "ok": True, "value": None})
            except BaseException as exc:
                _send({"t": "result", "id": msg["id"], "ok": False, "error": f"{type(exc).__name__}: {exc}"[:2000]})
            _run_due_timers(current)
        elif kind == "shutdown":
            break
    os._exit(0)


if __name__ == "__main__":
    main()
