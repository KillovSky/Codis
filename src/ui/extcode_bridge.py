"""Liga o código de uma extensão (em outro processo) ao editor: documento ativo, edições, diálogos e paleta."""

from __future__ import annotations

import contextlib
import logging
import threading
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, simpledialog
from typing import Any

from src.i18n import _t
from src.plugins.registry import CommandInfo

logger = logging.getLogger("Codis.ExtCode")

UI_WAIT_SECONDS = 900  # o usuário pode demorar para responder a uma pergunta da extensão


def _utf16_col(line: str, col: int) -> int:
    """Coluna do Tk (caracteres) em unidades UTF-16, como as APIs de origem contam."""
    return sum(2 if ord(ch) > 0xFFFF else 1 for ch in line[:col])


class TkBridge:
    """Implementa ``CodeBridge``. Todos os métodos podem ser chamados de threads de apoio."""

    def __init__(self, app: Any) -> None:
        self._app = app

    # --- execução na thread da interface ---------------------------------------------------

    def _on_ui(self, fn: Callable[[], Any]) -> Any:
        done = threading.Event()
        box: dict[str, Any] = {}

        def run() -> None:
            try:
                box["value"] = fn()
            except BaseException as exc:  # repassado à thread que pediu
                box["error"] = exc
            finally:
                done.set()

        self._app._root.after(0, run)
        if not done.wait(UI_WAIT_SECONDS):
            raise TimeoutError("a interface não respondeu a tempo")
        if "error" in box:
            raise box["error"]
        return box.get("value")

    # --- CodeBridge ------------------------------------------------------------------------

    def context(self) -> dict[str, Any]:
        return self._on_ui(self._snapshot)

    def _snapshot(self) -> dict[str, Any]:
        app = self._app
        workspace = [str(app._workspace)] if getattr(app, "_workspace", None) else []
        pane = getattr(app, "_active_pane", None)
        if pane is None or not hasattr(pane, "text"):
            return {"document": None, "selections": [], "workspace": workspace}
        widget = pane.text
        text = widget.get("1.0", "end-1c")
        lines = text.split("\n")

        def pos(index: str) -> dict[str, int]:
            line, col = (int(x) for x in widget.index(index).split("."))
            line = min(line, len(lines))
            return {"line": line - 1, "character": _utf16_col(lines[line - 1], col)}

        ranges = widget.tag_ranges("sel")
        if ranges:
            selection = {"start": pos(str(ranges[0])), "end": pos(str(ranges[1]))}
        else:
            cursor = pos("insert")
            selection = {"start": cursor, "end": dict(cursor)}
        document = {"text": text, "path": str(pane.path) if pane.path else None, "lang": pane.lang, "dirty": False}
        return {"document": document, "selections": [selection], "workspace": workspace}

    def request(self, ext_id: str, op: str, payload: dict[str, Any]) -> Any:
        handler = getattr(self, f"_req_{op}", None)
        if handler is None:
            raise ValueError(f"pedido não suportado: {op}")
        return handler(ext_id, payload)

    def event(self, ext_id: str, op: str, payload: dict[str, Any]) -> None:
        if op == "status":
            text = str(payload.get("text") or "")
            if text:
                self._notify(text[:200], "info")
        elif op == "error":
            text = str(payload.get("text") or "")
            self._app._root.after(0, lambda: messagebox.showerror(self._title(ext_id), text, parent=self._app._root))
        elif op == "unsupported":
            logger.info("Extensão %s usou uma API sem suporte: %s", ext_id, payload.get("api"))

    # --- pedidos ---------------------------------------------------------------------------

    def _title(self, ext_id: str) -> str:
        return _t("extcode.dialog_title", "Extensão: {id}", id=ext_id)

    def _notify(self, text: str, level: str) -> None:
        status = getattr(self._app, "_status", None)
        if status is not None:
            self._app._root.after(0, lambda: status.notify(text, 4000, level))

    def _req_edit(self, ext_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        edits = payload.get("edits")
        if not isinstance(edits, list):
            raise ValueError("edições inválidas")

        def apply() -> dict[str, Any]:
            pane = getattr(self._app, "_active_pane", None)
            if pane is None:
                raise RuntimeError("não há arquivo aberto no editor")
            pane.apply_lsp_edits(edits)
            return {"ok": True, "text": pane.text.get("1.0", "end-1c")}

        return self._on_ui(apply)

    def _req_message(self, ext_id: str, payload: dict[str, Any]) -> int | None:
        level, text = str(payload.get("level") or "info"), str(payload.get("text") or "")
        items = [str(i) for i in payload.get("items") or []]
        if not items:
            self._notify(text[:300], {"warning": "warn", "error": "error"}.get(level, "info"))
            return None
        return self._on_ui(lambda: _choice(self._app._root, self._title(ext_id), text, items))

    def _req_input(self, ext_id: str, payload: dict[str, Any]) -> str | None:
        def ask() -> str | None:
            return simpledialog.askstring(
                self._title(ext_id), str(payload.get("prompt") or ""), initialvalue=str(payload.get("value") or ""),
                show="*" if payload.get("password") else "", parent=self._app._root,
            )

        return self._on_ui(ask)

    def _req_pick(self, ext_id: str, payload: dict[str, Any]) -> Any:
        items = [str(i) for i in payload.get("items") or []]
        title = str(payload.get("title") or self._title(ext_id))
        return self._on_ui(lambda: _pick(self._app._root, title, items, bool(payload.get("multi"))))

    def _req_clipboard(self, ext_id: str, payload: dict[str, Any]) -> str | None:
        root = self._app._root

        def run() -> str | None:
            if payload.get("op") == "write":
                root.clipboard_clear()
                root.clipboard_append(str(payload.get("text") or ""))
                return None
            with contextlib.suppress(tk.TclError):
                return root.clipboard_get()
            return ""

        return self._on_ui(run)


def _choice(root: tk.Misc, title: str, text: str, items: list[str]) -> int | None:
    """Mensagem com um botão por item; devolve o índice escolhido ou ``None`` se fechada."""
    win = tk.Toplevel(root)
    win.title(title)
    win.transient(root)
    result: list[int | None] = [None]
    tk.Label(win, text=text, justify="left", wraplength=420, padx=16, pady=14).pack()
    row = tk.Frame(win)
    row.pack(padx=16, pady=(0, 12))
    for i, label in enumerate(items):
        tk.Button(row, text=label, padx=10, command=lambda i=i: (result.__setitem__(0, i), win.destroy())).pack(side="left", padx=4)
    win.grab_set()
    root.wait_window(win)
    return result[0]


def _pick(root: tk.Misc, title: str, items: list[str], multi: bool) -> Any:
    win = tk.Toplevel(root)
    win.title(title)
    win.transient(root)
    win.geometry("420x360")
    box = tk.Listbox(win, selectmode="extended" if multi else "browse", exportselection=False)
    for item in items:
        box.insert("end", item)
    box.pack(fill="both", expand=True, padx=10, pady=10)
    result: list[Any] = [None]

    def accept(_e: object = None) -> None:
        picked = list(box.curselection())
        if picked:
            result[0] = picked if multi else picked[0]
        win.destroy()

    box.bind("<Double-Button-1>", accept)
    box.bind("<Return>", accept)
    win.bind("<Escape>", lambda _e: win.destroy())
    tk.Button(win, text=_t("extcode.ok", "OK"), command=accept, padx=14).pack(pady=(0, 10))
    box.focus_set()
    win.grab_set()
    root.wait_window(win)
    return result[0]


class AppCommandSink:
    """Coloca os comandos da extensão na paleta do Codis e os tira de lá."""

    def __init__(self, app: Any) -> None:
        self._app = app

    def add(self, owner: str, cmd_id: str, label: str, category: str, handler: Callable[[], Any]) -> None:
        self._app._commands.register(
            CommandInfo(id=cmd_id, label=label, handler=handler, owner=owner, category=category, doc="")
        )

    def remove(self, owner: str) -> None:
        self._app._commands.remove_owner(owner)
