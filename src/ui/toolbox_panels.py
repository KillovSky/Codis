"""Painéis dos utilitários da tela inicial. A lógica fica em :mod:`src.toolbox`."""

from __future__ import annotations

import contextlib
import logging
import os
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any

from src import toolbox as tb
from src.constants import FONT_MONO, FONT_UI
from src.i18n import _t
from src.textfmt import format_size

logger = logging.getLogger("Codis")


def _button(parent: tk.Misc, theme: Any, text: str, command: Any, *, accent: bool = False) -> tk.Button:
    return tk.Button(
        parent,
        text=text,
        command=command,
        bg=theme.accent if accent else theme.sidebar_bg,
        fg="#ffffff" if accent else theme.fg,
        activebackground=theme.accent,
        activeforeground="#ffffff",
        relief="flat",
        bd=0,
        padx=10,
        pady=4,
        font=(FONT_UI, 9),
        cursor="hand2",
    )


def _text_box(parent: tk.Misc, theme: Any, *, height: int = 8, readonly: bool = False) -> tk.Text:
    box = tk.Text(
        parent,
        height=height,
        bg=theme.editor_bg,
        fg=theme.fg,
        insertbackground=theme.cursor,
        font=(FONT_MONO, 10),
        relief="flat",
        bd=0,
        wrap="word",
        undo=True,
        highlightthickness=1,
        highlightbackground=theme.border,
        highlightcolor=theme.accent,
    )
    if readonly:
        box.config(state="disabled")
    return box


def _set_text(box: tk.Text, text: str) -> None:
    state = str(box.cget("state"))
    box.config(state="normal")
    box.delete("1.0", "end")
    box.insert("1.0", text)
    box.config(state=state)


def _copy(widget: tk.Misc, text: str) -> None:
    with contextlib.suppress(tk.TclError):
        widget.clipboard_clear()
        widget.clipboard_append(text)


def _label(parent: tk.Misc, theme: Any, text: str, *, muted: bool = False, bg: str | None = None) -> tk.Label:
    return tk.Label(
        parent,
        text=text,
        bg=bg or theme.panel_bg,
        fg=theme.fg_muted if muted else theme.fg,
        font=(FONT_UI, 9),
        anchor="w",
    )


# Codificadores


class EncodersPanel(tk.Frame):
    """Converte texto entre Base64, URL, HTML e hexadecimal; calcula hashes e decodifica JWT."""

    def __init__(self, parent: tk.Misc, tmgr: Any, cfg: Any = None) -> None:
        t = tmgr.theme
        super().__init__(parent, bg=t.panel_bg)
        self._t = t
        self._job: str | None = None
        self._operation = tk.StringVar(value=next(iter(tb.OPERATIONS)))

        bar = tk.Frame(self, bg=t.panel_bg)
        bar.pack(fill="x", padx=10, pady=(10, 4))
        _label(bar, t, _t("toolbox.operation", "Operação:")).pack(side="left")
        menu = tk.OptionMenu(bar, self._operation, *tb.OPERATIONS, command=lambda _v: self._convert())
        menu.config(bg=t.sidebar_bg, fg=t.fg, activebackground=t.accent, activeforeground="#ffffff",
                    relief="flat", bd=0, highlightthickness=0, font=(FONT_UI, 9))
        menu["menu"].config(bg=t.floating_bg, fg=t.fg, activebackground=t.accent, activeforeground="#ffffff")
        menu.pack(side="left", padx=8)
        _button(bar, t, _t("toolbox.swap", "Usar saída como entrada"), self._swap).pack(side="right")
        _button(bar, t, _t("toolbox.copy_output", "Copiar saída"), self._copy_output, accent=True).pack(side="right", padx=6)

        _label(self, t, _t("toolbox.input", "Entrada"), muted=True).pack(fill="x", padx=10)
        self._input = _text_box(self, t, height=9)
        self._input.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self._input.bind("<<Modified>>", self._on_modified)

        self._status = _label(self, t, "", muted=True)
        self._status.pack(fill="x", padx=10)
        _label(self, t, _t("toolbox.output", "Saída"), muted=True).pack(fill="x", padx=10)
        self._output = _text_box(self, t, height=9, readonly=True)
        self._output.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _on_modified(self, _event: tk.Event) -> None:
        if not self._input.edit_modified():
            return
        self._input.edit_modified(False)
        if self._job is not None:
            self.after_cancel(self._job)
        self._job = self.after(120, self._convert)

    def _convert(self) -> None:
        self._job = None
        text = self._input.get("1.0", "end-1c")
        if not text:
            _set_text(self._output, "")
            self._status.config(text="")
            return
        try:
            result = tb.convert(self._operation.get(), text)
        except tb.ConversionError as exc:
            _set_text(self._output, "")
            self._status.config(text=f"⚠ {exc}", fg=getattr(self._t, "error_fg", "#ff5555"))
            return
        _set_text(self._output, result)
        self._status.config(text=_t("toolbox.chars", "{n} caracteres na saída", n=len(result)), fg=self._t.fg_muted)

    def _output_text(self) -> str:
        return self._output.get("1.0", "end-1c")

    def _copy_output(self) -> None:
        _copy(self, self._output_text())

    def _swap(self) -> None:
        result = self._output_text()
        if result:
            self._input.delete("1.0", "end")
            self._input.insert("1.0", result)
            self._convert()


# Geradores


class GeneratorsPanel(tk.Frame):
    """UUID, senhas, texto de preenchimento e conversão de timestamps."""

    _TABS = ("uuid", "password", "lorem", "timestamp")

    def __init__(self, parent: tk.Misc, tmgr: Any, cfg: Any = None) -> None:
        t = tmgr.theme
        super().__init__(parent, bg=t.panel_bg)
        self._t = t
        self._tabs: dict[str, tk.Frame] = {}
        self._tab_buttons: dict[str, tk.Button] = {}

        bar = tk.Frame(self, bg=t.panel_bg)
        bar.pack(fill="x", padx=10, pady=(10, 4))
        titles = {
            "uuid": "UUID",
            "password": _t("toolbox.tab.password", "Senha"),
            "lorem": "Lorem ipsum",
            "timestamp": "Timestamp",
        }
        for key in self._TABS:
            button = _button(bar, t, titles[key], lambda k=key: self._show(k))
            button.pack(side="left", padx=(0, 6))
            self._tab_buttons[key] = button
            self._tabs[key] = tk.Frame(self, bg=t.panel_bg)

        self._build_uuid(self._tabs["uuid"])
        self._build_password(self._tabs["password"])
        self._build_lorem(self._tabs["lorem"])
        self._build_timestamp(self._tabs["timestamp"])
        self._show("uuid")

    def _show(self, key: str) -> None:
        for name, frame in self._tabs.items():
            frame.pack_forget()
            self._tab_buttons[name].config(bg=self._t.accent if name == key else self._t.sidebar_bg,
                                           fg="#ffffff" if name == key else self._t.fg)
        self._tabs[key].pack(fill="both", expand=True, padx=10, pady=(4, 10))

    def _row(self, parent: tk.Misc) -> tk.Frame:
        row = tk.Frame(parent, bg=self._t.panel_bg)
        row.pack(fill="x", pady=(0, 6))
        return row

    def _spin(self, parent: tk.Misc, var: tk.IntVar, low: int, high: int) -> tk.Spinbox:
        t = self._t
        spin = tk.Spinbox(parent, from_=low, to=high, textvariable=var, width=5, bg=t.editor_bg, fg=t.fg,
                          insertbackground=t.cursor, relief="flat", font=(FONT_UI, 9),
                          buttonbackground=t.sidebar_bg, highlightthickness=1, highlightbackground=t.border)
        spin.pack(side="left", padx=(4, 12))
        return spin

    def _int(self, var: tk.IntVar, default: int) -> int:
        try:
            return int(var.get())
        except (tk.TclError, ValueError):
            return default

    # UUID
    def _build_uuid(self, frame: tk.Frame) -> None:
        t = self._t
        self._uuid_version = tk.StringVar(value="v4")
        self._uuid_count = tk.IntVar(value=5)
        row = self._row(frame)
        for value in ("v4", "v7"):
            tk.Radiobutton(row, text=value.upper(), value=value, variable=self._uuid_version, bg=t.panel_bg,
                           fg=t.fg, selectcolor=t.sidebar_bg, activebackground=t.panel_bg, activeforeground=t.fg,
                           font=(FONT_UI, 9)).pack(side="left", padx=(0, 8))
        _label(row, t, _t("toolbox.quantity", "Quantidade:")).pack(side="left")
        self._spin(row, self._uuid_count, 1, 500)
        _button(row, t, _t("toolbox.generate", "Gerar"), self._gen_uuid, accent=True).pack(side="left")
        _button(row, t, _t("toolbox.copy", "Copiar"), lambda: _copy(self, self._uuid_out.get("1.0", "end-1c"))).pack(side="right")
        self._uuid_out = _text_box(frame, t, height=12)
        self._uuid_out.pack(fill="both", expand=True)
        self._gen_uuid()

    def _gen_uuid(self) -> None:
        make = tb.uuid7 if self._uuid_version.get() == "v7" else tb.uuid4
        count = max(1, min(500, self._int(self._uuid_count, 5)))
        _set_text(self._uuid_out, "\n".join(make() for _ in range(count)))

    # Senha
    def _build_password(self, frame: tk.Frame) -> None:
        t = self._t
        self._pw_length = tk.IntVar(value=20)
        self._pw_opts = {
            "lower": tk.BooleanVar(value=True),
            "upper": tk.BooleanVar(value=True),
            "digits": tk.BooleanVar(value=True),
            "symbols": tk.BooleanVar(value=True),
            "avoid_ambiguous": tk.BooleanVar(value=True),
        }
        row = self._row(frame)
        _label(row, t, _t("toolbox.length", "Tamanho:")).pack(side="left")
        self._spin(row, self._pw_length, 4, 128)
        _button(row, t, _t("toolbox.generate", "Gerar"), self._gen_password, accent=True).pack(side="left")
        _button(row, t, _t("toolbox.copy", "Copiar"), lambda: _copy(self, self._pw_out.get())).pack(side="right")
        opts = self._row(frame)
        labels = {
            "lower": "a-z", "upper": "A-Z", "digits": "0-9", "symbols": "!@#",
            "avoid_ambiguous": _t("toolbox.avoid_ambiguous", "Evitar ambíguos (I l 1 O 0)"),
        }
        for key, var in self._pw_opts.items():
            tk.Checkbutton(opts, text=labels[key], variable=var, command=self._gen_password, bg=t.panel_bg,
                           fg=t.fg, selectcolor=t.sidebar_bg, activebackground=t.panel_bg, activeforeground=t.fg,
                           font=(FONT_UI, 9)).pack(side="left", padx=(0, 10))
        self._pw_out = tk.Entry(frame, bg=t.editor_bg, fg=t.fg, font=(FONT_MONO, 13), relief="flat",
                                insertbackground=t.cursor, justify="center", highlightthickness=1,
                                highlightbackground=t.border)
        self._pw_out.pack(fill="x", pady=(8, 4), ipady=8)
        self._pw_info = _label(frame, t, "", muted=True)
        self._pw_info.pack(fill="x")
        self._gen_password()

    def _gen_password(self) -> None:
        opts = {k: v.get() for k, v in self._pw_opts.items()}
        try:
            pwd = tb.generate_password(self._int(self._pw_length, 20), **opts)
        except ValueError as exc:
            self._pw_out.delete(0, "end")
            self._pw_info.config(text=f"⚠ {exc}", fg=getattr(self._t, "error_fg", "#ff5555"))
            return
        self._pw_out.delete(0, "end")
        self._pw_out.insert(0, pwd)
        pool = len(set(pwd))
        bits = tb.password_entropy_bits(pwd, max(pool, 2))
        self._pw_info.config(text=_t("toolbox.entropy", "Entropia aproximada: {bits:.0f} bits", bits=bits), fg=self._t.fg_muted)

    # Lorem
    def _build_lorem(self, frame: tk.Frame) -> None:
        t = self._t
        self._lorem_paragraphs = tk.IntVar(value=3)
        self._lorem_sentences = tk.IntVar(value=4)
        row = self._row(frame)
        _label(row, t, _t("toolbox.paragraphs", "Parágrafos:")).pack(side="left")
        self._spin(row, self._lorem_paragraphs, 1, 50)
        _label(row, t, _t("toolbox.sentences", "Frases:")).pack(side="left")
        self._spin(row, self._lorem_sentences, 1, 20)
        _button(row, t, _t("toolbox.generate", "Gerar"), self._gen_lorem, accent=True).pack(side="left")
        _button(row, t, _t("toolbox.copy", "Copiar"), lambda: _copy(self, self._lorem_out.get("1.0", "end-1c"))).pack(side="right")
        self._lorem_out = _text_box(frame, t, height=12)
        self._lorem_out.pack(fill="both", expand=True)
        self._gen_lorem()

    def _gen_lorem(self) -> None:
        _set_text(self._lorem_out, tb.lorem_ipsum(self._int(self._lorem_paragraphs, 3), self._int(self._lorem_sentences, 4)))

    # Timestamp
    def _build_timestamp(self, frame: tk.Frame) -> None:
        t = self._t
        self._ts_var = tk.StringVar(value=str(int(time.time())))
        row = self._row(frame)
        entry = tk.Entry(row, textvariable=self._ts_var, bg=t.editor_bg, fg=t.fg, font=(FONT_MONO, 11), relief="flat",
                         insertbackground=t.cursor, highlightthickness=1, highlightbackground=t.border)
        entry.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 8))
        entry.bind("<Return>", lambda _e: self._convert_ts())
        _button(row, t, _t("toolbox.now", "Agora"), self._ts_now).pack(side="left", padx=(0, 6))
        _button(row, t, _t("toolbox.convert", "Converter"), self._convert_ts, accent=True).pack(side="left")
        _label(frame, t, _t("toolbox.ts_hint", "Aceita segundos, milissegundos ou uma data como 2026-11-23 14:30:00 (UTC)."),
               muted=True).pack(fill="x", pady=(0, 6))
        self._ts_out = _text_box(frame, t, height=8, readonly=True)
        self._ts_out.pack(fill="both", expand=True)
        self._convert_ts()

    def _ts_now(self) -> None:
        self._ts_var.set(str(int(time.time())))
        self._convert_ts()

    def _convert_ts(self) -> None:
        try:
            _set_text(self._ts_out, tb.describe_timestamp(self._ts_var.get()))
        except tb.ConversionError as exc:
            _set_text(self._ts_out, f"⚠ {exc}")


# Visualizador hex


class HexViewerPanel(tk.Frame):
    """Mostra um arquivo em hexadecimal, por páginas, com ir-para e busca (somente leitura)."""

    PAGE = 16 * 1024
    WIDTH = 16

    def __init__(self, parent: tk.Misc, tmgr: Any, cfg: Any = None) -> None:
        t = tmgr.theme
        super().__init__(parent, bg=t.panel_bg)
        self._t = t
        self._path: str | None = None
        self._size = 0
        self._start = 0
        self._last_hit = -1
        self._hit_len = 0
        self._goto = tk.StringVar()
        self._query = tk.StringVar()
        self._as_hex = tk.BooleanVar(value=False)

        top = tk.Frame(self, bg=t.panel_bg)
        top.pack(fill="x", padx=10, pady=(10, 4))
        _button(top, t, _t("toolbox.open_file", "Abrir arquivo…"), self.open_dialog, accent=True).pack(side="left")
        self._info = _label(top, t, _t("toolbox.no_file", "Nenhum arquivo aberto"), muted=True)
        self._info.pack(side="left", padx=10)

        nav = tk.Frame(self, bg=t.panel_bg)
        nav.pack(fill="x", padx=10, pady=(0, 6))
        _button(nav, t, "◀", self.prev_page).pack(side="left")
        _button(nav, t, "▶", self.next_page).pack(side="left", padx=(4, 12))
        _label(nav, t, _t("toolbox.goto", "Ir para:")).pack(side="left")
        goto = self._entry(nav, self._goto, 12)
        goto.bind("<Return>", lambda _e: self.goto_text(self._goto.get()))
        _label(nav, t, _t("toolbox.search", "Buscar:")).pack(side="left", padx=(12, 0))
        query = self._entry(nav, self._query, 22)
        query.bind("<Return>", lambda _e: self.search(self._query.get(), self._as_hex.get()))
        tk.Checkbutton(nav, text="hex", variable=self._as_hex, bg=t.panel_bg, fg=t.fg, selectcolor=t.sidebar_bg,
                       activebackground=t.panel_bg, activeforeground=t.fg, font=(FONT_UI, 9)).pack(side="left", padx=4)
        _button(nav, t, _t("toolbox.find_next", "Próxima"),
                lambda: self.search(self._query.get(), self._as_hex.get())).pack(side="left")

        body = tk.Frame(self, bg=t.panel_bg)
        body.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self._view = tk.Text(body, bg=t.editor_bg, fg=t.fg, font=(FONT_MONO, 10), relief="flat", bd=0, wrap="none",
                             highlightthickness=1, highlightbackground=t.border, state="disabled", cursor="arrow")
        scroll = tk.Scrollbar(body, command=self._view.yview)
        self._view.config(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self._view.pack(side="left", fill="both", expand=True)
        self._view.tag_configure("offset", foreground=t.fg_muted)
        self._view.tag_configure("hit", background=t.accent, foreground="#ffffff")
        self._view.bind("<Prior>", lambda _e: self.prev_page())
        self._view.bind("<Next>", lambda _e: self.next_page())
        self._status = _label(self, t, "", muted=True)
        self._status.pack(fill="x", padx=10, pady=(0, 6))

    def _entry(self, parent: tk.Misc, var: tk.StringVar, width: int) -> tk.Entry:
        t = self._t
        entry = tk.Entry(parent, textvariable=var, width=width, bg=t.editor_bg, fg=t.fg, relief="flat",
                         insertbackground=t.cursor, font=(FONT_MONO, 10), highlightthickness=1,
                         highlightbackground=t.border)
        entry.pack(side="left", padx=(4, 0), ipady=3)
        return entry

    # Arquivo
    def open_dialog(self) -> None:
        chosen = filedialog.askopenfilename(parent=self)
        if chosen:
            self.load_file(chosen)

    def load_file(self, path: str) -> None:
        """Abre ``path`` no início."""
        try:
            size = os.path.getsize(path)
        except OSError as exc:
            messagebox.showerror(_t("toolbox.hex_title", "Visualizador hex"), str(exc), parent=self)
            return
        self._path, self._size, self._last_hit = path, size, -1
        self._show_page(0)

    def _show_page(self, start: int) -> None:
        if self._path is None:
            return
        start = max(0, min(start, max(0, self._size - 1))) // self.WIDTH * self.WIDTH
        try:
            with open(self._path, "rb") as handle:
                handle.seek(start)
                data = handle.read(self.PAGE)
        except OSError as exc:
            self._status.config(text=f"⚠ {exc}")
            return
        self._start = start
        self._view.config(state="normal")
        self._view.delete("1.0", "end")
        for line in tb.hexdump_lines(data, start, self.WIDTH):
            self._view.insert("end", line[:8], "offset")
            self._view.insert("end", line[8:] + "\n")
        self._view.config(state="disabled")
        self._view.yview_moveto(0)
        end = start + len(data)
        self._info.config(text=f"{Path(self._path).name}  -  {format_size(self._size)}")
        self._status.config(text=_t("toolbox.range", "Offsets 0x{a:x} a 0x{b:x} de 0x{c:x}", a=start, b=max(start, end - 1), c=self._size),
                            fg=self._t.fg_muted)
        self._mark_hit()

    def next_page(self) -> None:
        if self._path and self._start + self.PAGE < self._size:
            self._show_page(self._start + self.PAGE)

    def prev_page(self) -> None:
        if self._path and self._start > 0:
            self._show_page(self._start - self.PAGE)

    def goto_text(self, text: str) -> None:
        """Vai para um offset decimal ou hexadecimal (``0x1f40``)."""
        if self._path is None:
            return
        try:
            offset = int(text.strip(), 0)
        except ValueError:
            self._status.config(text=_t("toolbox.bad_offset", "⚠ Offset inválido (use 8192 ou 0x2000)"),
                                fg=getattr(self._t, "error_fg", "#ff5555"))
            return
        self._last_hit = -1
        self._show_page(offset // self.PAGE * self.PAGE)
        self._scroll_to(offset)

    def _scroll_to(self, offset: int) -> None:
        line = (offset - self._start) // self.WIDTH + 1
        self._view.see(f"{max(1, line)}.0")

    def search(self, query: str, as_hex: bool) -> None:
        """Procura ``query`` (texto ou hex) depois da última ocorrência e mostra a página dela."""
        if self._path is None:
            return
        try:
            needle = tb.parse_search_bytes(query, as_hex=as_hex)
        except tb.ConversionError as exc:
            self._status.config(text=f"⚠ {exc}", fg=getattr(self._t, "error_fg", "#ff5555"))
            return
        begin = self._last_hit + 1 if self._last_hit >= 0 else self._start
        offset = tb.find_bytes(self._path, needle, begin)
        if offset < 0 and begin > 0:
            offset = tb.find_bytes(self._path, needle, 0)
        if offset < 0:
            self._status.config(text=_t("toolbox.not_found", "Não encontrado"), fg=getattr(self._t, "error_fg", "#ff5555"))
            return
        self._last_hit, self._hit_len = offset, len(needle)
        page = offset // self.PAGE * self.PAGE
        if page != self._start:
            self._show_page(page)
        else:
            self._mark_hit()
        self._scroll_to(offset)
        self._status.config(text=_t("toolbox.found_at", "Encontrado em 0x{o:x}", o=offset), fg=self._t.fg_muted)

    def _mark_hit(self) -> None:
        self._view.tag_remove("hit", "1.0", "end")
        if self._last_hit < 0:
            return
        for index in range(self._last_hit, self._last_hit + self._hit_len):
            if not self._start <= index < self._start + self.PAGE:
                continue
            row, col = divmod(index - self._start, self.WIDTH)
            line = row + 1
            hex_col = 10 + col * 3
            self._view.tag_add("hit", f"{line}.{hex_col}", f"{line}.{hex_col + 2}")
            ascii_col = 10 + self.WIDTH * 3 - 1 + 2 + 1 + col
            self._view.tag_add("hit", f"{line}.{ascii_col}", f"{line}.{ascii_col + 1}")


# Servidor local


class ServerPanel(tk.Frame):
    """Serve uma pasta em ``127.0.0.1`` com recarga automática, para ver HTML, SVG e Markdown no navegador."""

    _SERVED = (".html", ".htm", ".md", ".markdown", ".svg")

    def __init__(self, parent: tk.Misc, tmgr: Any, cfg: Any = None) -> None:
        t = tmgr.theme
        super().__init__(parent, bg=t.panel_bg)
        self._t = t
        self._tmgr = tmgr
        self._server: Any = None
        self._folder_path: Path | None = None
        self._files: list[Path] = []
        self._live = tk.BooleanVar(value=True)

        top = tk.Frame(self, bg=t.panel_bg)
        top.pack(fill="x", padx=10, pady=(10, 4))
        _button(top, t, _t("toolbox.choose_folder", "Escolher pasta…"), self.choose_folder).pack(side="left")
        self._folder = _label(top, t, _t("toolbox.no_folder", "Nenhuma pasta escolhida"), muted=True)
        self._folder.pack(side="left", padx=10)

        ctl = tk.Frame(self, bg=t.panel_bg)
        ctl.pack(fill="x", padx=10, pady=(0, 6))
        self._toggle = _button(ctl, t, _t("toolbox.start", "Iniciar"), self.toggle, accent=True)
        self._toggle.pack(side="left")
        tk.Checkbutton(ctl, text=_t("toolbox.live_reload", "Recarregar a página ao salvar"), variable=self._live,
                       command=self._on_live_changed, bg=t.panel_bg, fg=t.fg, selectcolor=t.sidebar_bg,
                       activebackground=t.panel_bg, activeforeground=t.fg, font=(FONT_UI, 9)).pack(side="left", padx=12)
        self._url_var = tk.StringVar()
        url = tk.Entry(self, textvariable=self._url_var, state="readonly", readonlybackground=t.editor_bg, fg=t.fg,
                       relief="flat", font=(FONT_MONO, 11), highlightthickness=1, highlightbackground=t.border)
        url.pack(fill="x", padx=10, ipady=5)
        actions = tk.Frame(self, bg=t.panel_bg)
        actions.pack(fill="x", padx=10, pady=6)
        _button(actions, t, _t("toolbox.open_browser", "Abrir no navegador"), self.open_browser).pack(side="left")
        _button(actions, t, _t("toolbox.copy_url", "Copiar endereço"), lambda: _copy(self, self._url_var.get())).pack(side="left", padx=6)
        _button(actions, t, _t("toolbox.refresh", "Atualizar lista"), self._scan).pack(side="right")

        _label(self, t, _t("toolbox.pages", "Páginas (duplo clique abre no navegador)"), muted=True).pack(fill="x", padx=10)
        self._list = tk.Listbox(self, bg=t.editor_bg, fg=t.fg, selectbackground=t.accent, selectforeground="#ffffff",
                                relief="flat", font=(FONT_UI, 10), activestyle="none", highlightthickness=1,
                                highlightbackground=t.border)
        self._list.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self._list.bind("<Double-Button-1>", lambda _e: self.open_selected())
        self._status = _label(self, t, "", muted=True)
        self._status.pack(fill="x", padx=10, pady=(0, 8))
        self.bind("<Destroy>", self._on_destroy, add="+")

    # Pasta
    def choose_folder(self) -> None:
        chosen = filedialog.askdirectory(parent=self)
        if chosen:
            self.set_workspace(Path(chosen))

    def set_workspace(self, path: Path) -> None:
        """Define a pasta servida (reinicia o servidor se já estava ativo)."""
        was_running = self._server is not None
        self._stop()
        self._folder_path = Path(path).resolve()
        self._folder.config(text=str(self._folder_path))
        self._scan()
        if was_running:
            self._start()

    def _scan(self) -> None:
        self._list.delete(0, "end")
        self._files = []
        if self._folder_path is None:
            return
        skip = {".git", "node_modules", "__pycache__", ".venv", "venv"}
        for base, dirs, names in os.walk(self._folder_path):
            dirs[:] = sorted(d for d in dirs if d not in skip)
            for name in sorted(names):
                if name.lower().endswith(self._SERVED):
                    self._files.append(Path(base) / name)
            if len(self._files) >= 2000:
                break
        for path in self._files:
            self._list.insert("end", path.relative_to(self._folder_path).as_posix())
        if not self._files:
            self._list.insert("end", _t("toolbox.no_pages", "(nenhum .html, .md ou .svg nesta pasta)"))

    # Servidor
    def toggle(self) -> None:
        if self._server is None:
            self._start()
        else:
            self._stop()

    def _start(self) -> None:
        if self._folder_path is None:
            self.choose_folder()
            if self._folder_path is None:
                return
        from src.ui import webdev

        md_renderer = None
        with contextlib.suppress(Exception):
            from src.ui.web_preview import markdown_page

            md_renderer = lambda text, title: markdown_page(text, title, self._tmgr)  # noqa: E731
        try:
            self._server = webdev.DevServer(self._folder_path, md_renderer=md_renderer, live_reload=self._live.get())
            port = self._server.start()
        except OSError as exc:
            self._server = None
            self._status.config(text=f"⚠ {exc}", fg=getattr(self._t, "error_fg", "#ff5555"))
            return
        self._url_var.set(f"http://127.0.0.1:{port}/")
        self._toggle.config(text=_t("toolbox.stop", "Parar"))
        self._status.config(text=_t("toolbox.serving", "Servindo {folder}", folder=self._folder_path.name), fg=self._t.fg_muted)

    def _stop(self) -> None:
        if self._server is not None:
            with contextlib.suppress(Exception):
                self._server.stop()
            self._server = None
        self._url_var.set("")
        with contextlib.suppress(tk.TclError):
            self._toggle.config(text=_t("toolbox.start", "Iniciar"))
            self._status.config(text="")

    def _on_live_changed(self) -> None:
        if self._server is not None:
            self._stop()
            self._start()

    def open_browser(self) -> None:
        url = self._url_var.get()
        if url:
            webbrowser.open(url)

    def open_selected(self) -> None:
        selection = self._list.curselection()
        if not selection or self._server is None or selection[0] >= len(self._files):
            if self._server is None:
                self._status.config(text=_t("toolbox.start_first", "Inicie o servidor primeiro"))
            return
        url = self._server.url_for(self._files[selection[0]])
        if url:
            webbrowser.open(url)

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is self:
            self._stop()
