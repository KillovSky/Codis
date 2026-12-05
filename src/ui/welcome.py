#!/usr/bin/env python3
"""Tela de boas-vindas do Codis.

``WelcomeScreen`` aparece na inicialização, ou pelo menu Ajuda, quando não há
arquivo aberto. Reúne as ações de início, os arquivos e pastas recentes, os
links de ajuda e uma dica de uso.
"""

from __future__ import annotations

import contextlib
import math
import os
import random
import tkinter as tk
import webbrowser
from collections.abc import Callable
from pathlib import Path

from src.config import ConfigManager
from src.constants import (
    APP_CODENAME,
    APP_NAME,
    APP_VERSION,
    DISCORD_URL,
    FONT_UI,
    RELEASES_URL,
    REPO_URL,
)
from src.i18n import _t
from src.ui.git_clone_dialog import launch_git_clone
from src.ui.ui_scale import px

_MAX_RECENT_FILES = 6
_MAX_RECENT_FOLDERS = 3
_TIP_COUNT = 13
_PATH_LIMIT = 46

_BADGES = {
    ".py": "PY", ".pyw": "PY", ".js": "JS", ".mjs": "JS", ".jsx": "JSX", ".ts": "TS",
    ".tsx": "TSX", ".html": "HTML", ".htm": "HTML", ".css": "CSS", ".scss": "SCSS",
    ".json": "JSON", ".md": "MD", ".yml": "YML", ".yaml": "YML", ".toml": "TOML",
    ".rs": "RS", ".go": "GO", ".java": "JAVA", ".c": "C", ".h": "H", ".cpp": "C++",
    ".cs": "C#", ".rb": "RB", ".php": "PHP", ".sh": "SH", ".sql": "SQL", ".txt": "TXT",
}


def existing_recent_folders(cfg: ConfigManager, limit: int = _MAX_RECENT_FOLDERS) -> list[str]:
    """Pastas recentes que ainda existem no disco, da mais recente para a mais antiga."""
    folders: list[str] = []
    for raw in cfg.get("recent_folders", []):
        if len(folders) >= limit:
            break
        with contextlib.suppress(OSError):
            if Path(str(raw)).is_dir():
                folders.append(str(raw))
    return folders


def _short_dir(path: Path, limit: int = _PATH_LIMIT) -> str:
    """Caminho legível: usa ``~`` para a home e corta o meio quando é longo demais."""
    text = str(path)
    home = str(Path.home())
    if text == home or text.startswith(home + os.sep):
        text = "~" + text[len(home):]
    if len(text) <= limit:
        return text
    head = text[: limit // 3]
    return f"{head}…{text[-(limit - len(head) - 1):]}"


def _badge_for(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in _BADGES:
        return _BADGES[ext]
    return ext[1:5].upper() if ext else "TXT"


def _rounded_rect(cv: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kw) -> int:
    pts = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
        x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return cv.create_polygon(pts, smooth=True, **kw)


def _draw_icon(cv: tk.Canvas, name: str, color: str, size: int) -> None:
    """Desenha um ícone de traço numa grade de 16x16, escalado para ``size`` pixels."""
    s = size / 16
    w = max(1, round(1.4 * s))

    def line(*xy: float) -> None:
        cv.create_line(*(v * s for v in xy), fill=color, width=w, capstyle="round",
                       joinstyle="round", tags="ic")

    def poly(*xy: float) -> None:
        cv.create_polygon(*(v * s for v in xy), outline=color, fill="", width=w,
                          joinstyle="round", tags="ic")

    def oval(x1: float, y1: float, x2: float, y2: float) -> None:
        cv.create_oval(x1 * s, y1 * s, x2 * s, y2 * s, outline=color, fill="", width=w, tags="ic")

    if name == "file_plus":
        poly(3, 1.5, 9.5, 1.5, 13, 5, 13, 14.5, 3, 14.5)
        line(8, 7.5, 8, 12)
        line(5.7, 9.75, 10.3, 9.75)
    elif name == "file":
        poly(3, 1.5, 9.5, 1.5, 13, 5, 13, 14.5, 3, 14.5)
        line(9.5, 1.5, 9.5, 5, 13, 5)
        line(5.5, 8.5, 10.5, 8.5)
        line(5.5, 11.5, 10.5, 11.5)
    elif name == "folder":
        poly(1.5, 3.5, 6, 3.5, 7.5, 5.5, 14.5, 5.5, 14.5, 13, 1.5, 13)
    elif name == "branch":
        oval(2.5, 1.7, 5.5, 4.7)
        oval(2.5, 11.3, 5.5, 14.3)
        oval(10.5, 4.5, 13.5, 7.5)
        line(4, 4.7, 4, 11.3)
        line(12, 7.5, 12, 9, 4.6, 11.4)
    elif name == "book":
        poly(1.5, 3, 8, 4.5, 8, 13.5, 1.5, 12)
        poly(14.5, 3, 8, 4.5, 8, 13.5, 14.5, 12)
    elif name == "keys":
        poly(1.5, 4, 14.5, 4, 14.5, 12, 1.5, 12)
        for y in (6.3, 8.1):
            for x in (4, 6.7, 9.3, 12):
                line(x, y, x + 0.1, y)
        line(5.5, 10.2, 10.5, 10.2)
    elif name == "chat":
        poly(2, 3, 14, 3, 14, 11, 8.5, 11, 5, 14, 5, 11, 2, 11)
    elif name == "notes":
        for y in (4, 8, 12):
            line(2.5, y, 2.7, y)
            line(5.5, y, 13.5, y)
    elif name == "gear":
        oval(5, 5, 11, 11)
        for deg in range(0, 360, 45):
            c, d = math.cos(math.radians(deg)), math.sin(math.radians(deg))
            line(8 + 4.2 * c, 8 + 4.2 * d, 8 + 6.4 * c, 8 + 6.4 * d)


def _recolor_icon(cv: tk.Canvas, color: str) -> None:
    for item in cv.find_withtag("ic"):
        if cv.type(item) == "line":
            cv.itemconfigure(item, fill=color)
        else:
            cv.itemconfigure(item, outline=color)


class _Row(tk.Frame):
    """Linha clicável com ícone (ou selo), título, subtítulo e atalho.

    Responde a hover, clique e, com o foco, a Enter/Espaço.
    """

    def __init__(
        self,
        parent: tk.Misc,
        theme,
        command: Callable[[], None],
        *,
        title: str,
        icon: str = "",
        icon_color: str = "",
        badge: tuple[str, str] | None = None,
        subtitle: str = "",
        hint: str = "",
    ) -> None:
        self._theme = theme
        self._bg = str(parent.cget("bg"))
        super().__init__(
            parent,
            bg=self._bg,
            cursor="hand2",
            takefocus=True,
            highlightthickness=1,
            highlightbackground=self._bg,
            highlightcolor=theme.accent,
        )
        self._command = command
        self._paint_targets: list[tk.Misc] = [self]
        self._icon_cv: tk.Canvas | None = None
        self._icon_color = icon_color or theme.fg_muted
        dim = getattr(theme, "fg_dim", "") or theme.fg_muted

        if icon:
            size = px(18)
            cv = tk.Canvas(self, width=size, height=size, bg=self._bg, highlightthickness=0)
            cv.pack(side="left", padx=(px(10), px(10)), pady=px(7))
            _draw_icon(cv, icon, self._icon_color, size)
            self._icon_cv = cv
            self._paint_targets.append(cv)
        elif badge:
            text, color = badge
            badge_lbl = tk.Label(
                self, text=text, width=5, fg=color, bg=self._bg, font=(FONT_UI, 8, "bold"),
                highlightthickness=1, highlightbackground=theme.border,
            )
            badge_lbl.pack(side="left", padx=(px(10), px(10)), pady=px(7))
            self._paint_targets.append(badge_lbl)

        if hint:
            hint_lbl = tk.Label(self, text=hint, bg=self._bg, fg=dim, font=(FONT_UI, 8))
            hint_lbl.pack(side="right", padx=(px(8), px(12)))
            self._paint_targets.append(hint_lbl)

        body = tk.Frame(self, bg=self._bg)
        body.pack(side="left", fill="x", expand=True, pady=px(5))
        self._paint_targets.append(body)
        title_lbl = tk.Label(body, text=title, bg=self._bg, fg=theme.fg, anchor="w",
                             font=(FONT_UI, 10))
        title_lbl.pack(fill="x")
        self._paint_targets.append(title_lbl)
        if subtitle:
            sub_lbl = tk.Label(body, text=subtitle, bg=self._bg, fg=dim, anchor="w",
                               font=(FONT_UI, 8))
            sub_lbl.pack(fill="x")
            self._paint_targets.append(sub_lbl)

        self._wire(self)
        for key in ("<Return>", "<KP_Enter>", "<space>"):
            self.bind(key, lambda _e: self._invoke())

    def _wire(self, widget: tk.Misc) -> None:
        widget.bind("<Enter>", lambda _e: self._paint(True), add="+")
        widget.bind("<Leave>", self._on_leave, add="+")
        widget.bind("<Button-1>", lambda _e: self._invoke(), add="+")
        for child in widget.winfo_children():
            self._wire(child)

    def _owns(self, widget: tk.Misc | None) -> bool:
        while widget is not None:
            if widget is self:
                return True
            widget = widget.master
        return False

    def _on_leave(self, _event: tk.Event) -> None:
        try:
            under = self.winfo_containing(*self.winfo_pointerxy())
        except (KeyError, tk.TclError):
            under = None
        if not self._owns(under):
            self._paint(False)

    def _paint(self, active: bool) -> None:
        bg = self._theme.sel_bg if active else self._bg
        for widget in self._paint_targets:
            with contextlib.suppress(tk.TclError):
                widget.configure(bg=bg)
        with contextlib.suppress(tk.TclError):
            self.configure(highlightbackground=bg)
            if self._icon_cv is not None:
                _recolor_icon(self._icon_cv, self._theme.accent if active else self._icon_color)

    def _invoke(self) -> None:
        with contextlib.suppress(tk.TclError):
            self.focus_set()
        self._command()


class WelcomeScreen(tk.Frame):
    """Tela de boas-vindas exibida na inicialização ou quando pedida pelo menu."""

    def __init__(
        self,
        parent,
        tmgr,
        cfg: ConfigManager,
        on_new: Callable,
        on_open_file: Callable,
        on_open_folder: Callable,
        on_open_recent: Callable[[str], None],
        recent_files: list[str],
        on_clone_success: Callable[[Path], None] | None = None,
        on_log: Callable[[str, str, str], None] | None = None,
        on_shortcuts: Callable[[], None] | None = None,
        on_settings: Callable[[], None] | None = None,
        recent_folders: list[str] | None = None,
        on_open_recent_folder: Callable[[str], None] | None = None,
    ) -> None:
        """Cria a tela de boas-vindas.

        Args:
            parent: Widget pai Tkinter.
            tmgr: ThemeManager com o tema ativo.
            cfg: ConfigManager (lê e grava ``show_welcome``).
            on_new: Cria um arquivo novo.
            on_open_file: Abre o diálogo de abrir arquivo.
            on_open_folder: Abre o diálogo de abrir pasta.
            on_open_recent: Abre um arquivo recente, recebendo o caminho.
            recent_files: Caminhos dos arquivos recentes, do mais novo ao mais antigo.
            on_clone_success: Chamado com a pasta criada ao concluir um clone.
            on_log: Reservado para mensagens de log do clone.
            on_shortcuts: Abre a referência de atalhos; sem ele o link não aparece.
            on_settings: Abre as configurações; sem ele o link não aparece.
            recent_folders: Pastas recentes a listar junto dos arquivos.
            on_open_recent_folder: Abre uma pasta recente, recebendo o caminho.
        """
        super().__init__(parent, bg=tmgr.theme.editor_bg)
        self._tmgr = tmgr
        self._cfg = cfg
        self._on_new = on_new
        self._on_open_file = on_open_file
        self._on_open_folder = on_open_folder
        self._on_open_recent = on_open_recent
        self._recent_files = recent_files
        self._recent_folders = recent_folders or []
        self._on_open_recent_folder = on_open_recent_folder
        self._on_clone_success = on_clone_success
        self._on_log = on_log
        self._on_shortcuts = on_shortcuts
        self._on_settings = on_settings
        self._tip_index = random.randrange(_TIP_COUNT)
        self._content: tk.Frame | None = None
        self._cards: tuple[tk.Frame, tk.Frame, tk.Frame] | None = None
        self._tip: tk.Label | None = None
        self._offset = 0
        self._overflow = False
        self._layout_job: str | None = None
        self.bind("<Configure>", self._schedule_layout)
        self._build()

    # --- construção -------------------------------------------------------------------

    def _build(self) -> None:
        t = self._tmgr.theme
        bg = t.editor_bg
        for child in self.winfo_children():
            with contextlib.suppress(tk.TclError):
                child.destroy()

        content = tk.Frame(self, bg=bg)
        self._content = content
        self._build_hero(content, bg)

        start, start_body = self._card(content, _t("welcome.start"))
        for icon, key, cmd, hint in (
            ("file_plus", "welcome.new_file", self._on_new, "Ctrl+N"),
            ("file", "welcome.open_file", self._on_open_file, "Ctrl+O"),
            ("folder", "welcome.open_folder", self._on_open_folder, ""),
            ("branch", "welcome.clone_git", self._clone_repo, ""),
        ):
            self._row(start_body, icon, _t(key), cmd, hint=hint, color=t.accent)

        recent, recent_body = self._card(content, _t("welcome.recent"))
        self._fill_recent(recent_body)

        helpc, help_body = self._card(content, _t("welcome.help"))
        links: list[tuple[str, str, Callable[[], None], str]] = [
            ("book", "welcome.docs", lambda: webbrowser.open(REPO_URL), ""),
        ]
        if self._on_shortcuts is not None:
            links.append(("keys", "welcome.shortcuts", self._on_shortcuts, ""))
        links.append(("notes", "welcome.release_notes", lambda: webbrowser.open(RELEASES_URL), ""))
        links.append(("chat", "welcome.community", lambda: webbrowser.open(DISCORD_URL), ""))
        if self._on_settings is not None:
            links.append(("gear", "welcome.settings", self._on_settings, "Ctrl+,"))
        for icon, key, cmd, hint in links:
            self._row(help_body, icon, _t(key), cmd, hint=hint, color=t.fg_muted)

        self._cards = (start, recent, helpc)

        self._tip = tk.Label(
            content,
            text=_t(f"welcome.tip.{self._tip_index}"),
            bg=bg,
            fg=getattr(t, "fg_dim", "") or t.fg_muted,
            font=(FONT_UI, 9, "italic"),
            wraplength=px(620),
            justify="center",
        )
        self._show_var = tk.BooleanVar(value=bool(self._cfg.get("show_welcome", True)))
        self._startup_check = tk.Checkbutton(
            content,
            text=_t("welcome.show_on_startup"),
            variable=self._show_var,
            bg=bg,
            fg=t.fg_muted,
            activebackground=bg,
            activeforeground=t.fg,
            selectcolor=t.sel_bg,
            font=(FONT_UI, 8),
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            command=self._save_show_on_startup,
        )
        self._bind_wheel(self)
        self._schedule_layout()

    def _save_show_on_startup(self) -> None:
        self._cfg.set("show_welcome", self._show_var.get())
        self._cfg.save()

    def _build_hero(self, parent: tk.Frame, bg: str) -> None:
        t = self._tmgr.theme
        self._hero = tk.Frame(parent, bg=bg)
        size = px(64)
        emblem = tk.Canvas(self._hero, width=size, height=size, bg=bg, highlightthickness=0)
        emblem.pack(side="left", padx=(0, px(18)))
        _rounded_rect(emblem, 1, 1, size - 1, size - 1, size * 0.24, fill=t.btn_primary, outline="")
        glyph = {
            "fill": t.btn_primary_fg,
            "width": max(2, round(size * 0.075)),
            "capstyle": "round",
            "joinstyle": "round",
        }
        for pts in ((0.38, 0.34, 0.23, 0.5, 0.38, 0.66), (0.62, 0.34, 0.77, 0.5, 0.62, 0.66),
                    (0.55, 0.28, 0.45, 0.72)):
            emblem.create_line(*(v * size for v in pts), **glyph)

        text = tk.Frame(self._hero, bg=bg)
        text.pack(side="left")
        row = tk.Frame(text, bg=bg)
        row.pack(anchor="w")
        tk.Label(row, text=APP_NAME, bg=bg, fg=t.fg, font=(FONT_UI, 32, "bold")).pack(side="left")
        tk.Label(
            row,
            text=_t("welcome.release", codename=APP_CODENAME, version=APP_VERSION),
            bg=bg,
            fg=t.accent,
            font=(FONT_UI, 9),
            padx=px(8),
            highlightthickness=1,
            highlightbackground=t.border,
        ).pack(side="left", padx=(px(14), 0), pady=(px(8), 0))
        tk.Label(text, text=_t("welcome.subtitle"), bg=bg, fg=t.fg_muted,
                 font=(FONT_UI, 11), anchor="w").pack(anchor="w")

    def _card(self, parent: tk.Frame, title: str) -> tuple[tk.Frame, tk.Frame]:
        t = self._tmgr.theme
        card = tk.Frame(parent, bg=t.sidebar_bg, highlightthickness=1, highlightbackground=t.border)
        tk.Label(card, text=title, bg=t.sidebar_bg, fg=t.fg_muted, anchor="w",
                 font=(FONT_UI, 9, "bold")).pack(fill="x", padx=px(16), pady=(px(14), px(6)))
        body = tk.Frame(card, bg=t.sidebar_bg)
        body.pack(fill="both", expand=True, padx=px(6), pady=(0, px(10)))
        return card, body

    def _row(self, parent: tk.Frame, icon: str, title: str, command: Callable[[], None],
             *, hint: str, color: str) -> None:
        _Row(parent, self._tmgr.theme, command, title=title, icon=icon, icon_color=color,
             hint=hint).pack(fill="x")

    def _fill_recent(self, body: tk.Frame) -> None:
        t = self._tmgr.theme
        palette = (t.t_func, t.t_keyword, t.t_string, t.t_number, t.t_type, t.t_decorator)
        shown = 0
        if self._on_open_recent_folder is not None:
            for raw in self._recent_folders[:_MAX_RECENT_FOLDERS]:
                path = Path(raw)
                _Row(
                    body, t, lambda p=raw: self._on_open_recent_folder(p),
                    title=path.name or str(path), icon="folder", icon_color=t.warn_fg,
                    subtitle=_short_dir(path.parent),
                ).pack(fill="x")
                shown += 1
        for raw in self._recent_files[:_MAX_RECENT_FILES]:
            path = Path(raw)
            label = _badge_for(path)
            color = palette[sum(map(ord, label)) % len(palette)]
            _Row(
                body, t, lambda p=raw: self._on_open_recent(p),
                title=path.name, badge=(label, color), subtitle=_short_dir(path.parent),
            ).pack(fill="x")
            shown += 1
        if not shown:
            tk.Label(
                body, text=_t("welcome.no_recent"), bg=t.sidebar_bg,
                fg=getattr(t, "fg_dim", "") or t.fg_muted, font=(FONT_UI, 9),
                anchor="w",
            ).pack(fill="x", padx=px(10), pady=px(8))

    # --- layout e rolagem -------------------------------------------------------------

    def _schedule_layout(self, _event: tk.Event | None = None) -> None:
        if self._layout_job is not None:
            return
        with contextlib.suppress(tk.TclError):
            self._layout_job = self.after_idle(self._relayout)

    def _relayout(self) -> None:
        self._layout_job = None
        content, cards = self._content, self._cards
        if content is None or cards is None or self._tip is None:
            return
        try:
            width, height = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        if width <= 1 or height <= 1:
            return

        start, recent, helpc = cards
        for widget in (self._hero, start, recent, helpc, self._tip, self._startup_check):
            widget.grid_forget()
        wide = width >= px(900)
        col_min = px(400) if wide else min(px(520), max(px(300), width - px(48)))
        gap = px(16)

        self._hero.grid(row=0, column=0, columnspan=2 if wide else 1, sticky="w", pady=(0, px(26)))
        if wide:
            start.grid(row=1, column=0, sticky="nsew", padx=(0, gap // 2), pady=(0, gap))
            helpc.grid(row=2, column=0, sticky="nsew", padx=(0, gap // 2))
            recent.grid(row=1, column=1, rowspan=2, sticky="nsew", padx=(gap // 2, 0))
            tip_row = 3
        else:
            start.grid(row=1, column=0, sticky="nsew", pady=(0, gap))
            recent.grid(row=2, column=0, sticky="nsew", pady=(0, gap))
            helpc.grid(row=3, column=0, sticky="nsew")
            tip_row = 4
        span = 2 if wide else 1
        self._tip.grid(row=tip_row, column=0, columnspan=span, pady=(px(22), px(6)))
        self._startup_check.grid(row=tip_row + 1, column=0, columnspan=span)
        for col in range(2):
            if col < span:
                content.grid_columnconfigure(col, minsize=col_min, weight=1, uniform="welcome")
            else:
                content.grid_columnconfigure(col, minsize=0, weight=0, uniform="")

        content.update_idletasks()
        needed = content.winfo_reqheight()
        margin = px(24)
        if needed + margin <= height:
            self._overflow = False
            self._offset = 0
            content.place(relx=0.5, y=(height - needed) // 2, anchor="n")
        else:
            self._overflow = True
            self._offset = max(height - needed - margin, min(0, self._offset))
            content.place(relx=0.5, y=px(12) + self._offset, anchor="n")

    def _bind_wheel(self, widget: tk.Misc) -> None:
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            widget.bind(sequence, self._on_wheel, add="+")
        for child in widget.winfo_children():
            self._bind_wheel(child)

    def _on_wheel(self, event: tk.Event) -> str | None:
        if not self._overflow:
            return None
        if getattr(event, "num", 0) == 4 or getattr(event, "delta", 0) > 0:
            self._offset += px(48)
        else:
            self._offset -= px(48)
        self._relayout()
        return "break"

    # --- ações ------------------------------------------------------------------------

    def _clone_repo(self) -> None:
        """Abre o diálogo de clonar repositório Git."""
        with contextlib.suppress(tk.TclError, OSError):
            launch_git_clone(
                parent=self.winfo_toplevel(),
                theme=self._tmgr.theme,
                on_success=self._on_clone_success,
            )

    def apply_theme(self, theme) -> None:
        """Reconstrói a tela com as cores do tema.

        Args:
            theme: Tema a aplicar.
        """
        self.config(bg=theme.editor_bg)
        self._build()
