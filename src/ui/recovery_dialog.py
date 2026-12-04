"""Diálogo que oferece restaurar alterações guardadas por uma sessão que não fechou normalmente."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import datetime
from typing import Any

from src import recovery
from src.constants import FONT_UI
from src.i18n import _t
from src.ui.grab_safe import safe_grab_set


class RecoveryDialog(tk.Toplevel):
    """Lista os arquivos recuperáveis e devolve a escolha por callbacks.

    ``on_restore(snapshots)`` recebe o que o usuário marcou; ``on_discard()`` é chamado para
    "Descartar tudo". Fechar a janela ou "Agora não" não apaga nada: a oferta volta na próxima abertura.
    """

    def __init__(
        self,
        parent: tk.Misc,
        tmgr: Any,
        orphans: list[recovery.Orphan],
        on_restore: Callable[[list[recovery.Snapshot]], None],
        on_discard: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        t = tmgr.theme
        self._on_restore = on_restore
        self._on_discard = on_discard
        self._checks: list[tuple[tk.BooleanVar, recovery.Snapshot]] = []

        self.title(_t("recovery.title", "Recuperar alterações não salvas"))
        self.configure(bg=t.floating_bg)
        self.resizable(True, True)
        self.transient(parent)

        tk.Label(
            self, text=_t("recovery.title", "Recuperar alterações não salvas"), bg=t.floating_bg, fg=t.fg,
            font=(FONT_UI, 12, "bold"), anchor="w",
        ).pack(fill="x", padx=20, pady=(18, 4))
        tk.Label(
            self,
            text=_t(
                "recovery.intro",
                "O Codis foi fechado sem salvar. Estas alterações foram guardadas automaticamente:",
            ),
            bg=t.floating_bg, fg=t.fg_muted, font=(FONT_UI, 9), anchor="w", justify="left", wraplength=480,
        ).pack(fill="x", padx=20, pady=(0, 10))

        body = tk.Frame(self, bg=t.floating_bg)
        body.pack(fill="both", expand=True, padx=20)
        for orphan in orphans:
            when = datetime.fromtimestamp(orphan.started).strftime("%d/%m/%Y %H:%M")
            tk.Label(
                body, text=_t("recovery.session", "Sessão de {when}", when=when), bg=t.floating_bg,
                fg=t.fg_muted, font=(FONT_UI, 8, "bold"), anchor="w",
            ).pack(fill="x", pady=(6, 2))
            for snap in orphan.snapshots:
                self._add_row(body, t, snap)

        buttons = tk.Frame(self, bg=t.floating_bg)
        buttons.pack(fill="x", padx=20, pady=16)
        self._button(buttons, t, _t("recovery.restore", "Restaurar selecionados"), self._restore, True).pack(side="right")
        self._button(buttons, t, _t("recovery.later", "Agora não"), self.destroy, False).pack(side="right", padx=8)
        self._button(buttons, t, _t("recovery.discard", "Descartar tudo"), self._discard, False).pack(side="left")

        self.bind("<Escape>", lambda _e: self.destroy())
        self.update_idletasks()
        width = max(520, self.winfo_reqwidth())
        height = min(max(260, self.winfo_reqheight()), int(self.winfo_screenheight() * 0.8))
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")
        safe_grab_set(self)

    def _add_row(self, parent: tk.Misc, t: Any, snap: recovery.Snapshot) -> None:
        var = tk.BooleanVar(value=True)
        self._checks.append((var, snap))
        row = tk.Frame(parent, bg=t.floating_bg)
        row.pack(fill="x", pady=1)
        tk.Checkbutton(
            row, variable=var, bg=t.floating_bg, activebackground=t.floating_bg, selectcolor=t.sidebar_bg,
            fg=t.fg, activeforeground=t.fg, highlightthickness=0, bd=0,
        ).pack(side="left")
        label = snap.title or snap.key
        tk.Label(row, text=label, bg=t.floating_bg, fg=t.fg, font=(FONT_UI, 9, "bold")).pack(side="left")
        note = self._note_for(snap)
        size = _t("recovery.lines", "{n} linhas", n=snap.text.count("\n") + 1)
        tk.Label(
            row, text=f"{size}" + (f"  -  {note}" if note else ""), bg=t.floating_bg,
            fg=getattr(t, "warn_fg", t.fg_muted) if note else t.fg_muted, font=(FONT_UI, 8),
        ).pack(side="left", padx=(8, 0))

    @staticmethod
    def _note_for(snap: recovery.Snapshot) -> str:
        if recovery.file_missing(snap):
            return _t("recovery.missing", "o arquivo não existe mais; será aberto como cópia")
        if recovery.disk_changed(snap):
            return _t("recovery.changed", "o arquivo mudou no disco depois; será aberto como cópia")
        return ""

    @staticmethod
    def _button(parent: tk.Misc, t: Any, text: str, command: Callable[[], None], primary: bool) -> tk.Button:
        return tk.Button(
            parent, text=text, command=command, relief="flat", cursor="hand2", padx=14, pady=5,
            bg=getattr(t, "accent", t.sel_bg) if primary else t.sidebar_bg,
            fg=getattr(t, "sel_fg", "#fff") if primary else t.fg, font=(FONT_UI, 9),
        )

    def _restore(self) -> None:
        chosen = [snap for var, snap in self._checks if var.get()]
        self.destroy()
        self._on_restore(chosen)

    def _discard(self) -> None:
        self.destroy()
        self._on_discard()
