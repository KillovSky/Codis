"""Aviso de risco exibido antes de abrir o terminal Python interno."""

from __future__ import annotations

import tkinter as tk
from typing import Any

from src.constants import FONT_UI
from src.i18n import _t
from src.terminal.internal import acknowledge, needs_warning
from src.ui.grab_safe import safe_grab_set


class InternalPythonWarning(tk.Toplevel):
    """Pede confirmação explícita; ``accepted`` e ``dont_show_again`` guardam a resposta."""

    def __init__(self, parent: tk.Misc, tmgr: Any) -> None:
        super().__init__(parent)
        t = tmgr.theme
        self.accepted = False
        self.dont_show_again = False
        self._skip = tk.BooleanVar(value=False)

        title = _t("terminal.internal_warning.title", "Terminal Python interno: risco real")
        self.title(title)
        self.configure(bg=t.floating_bg)
        self.resizable(False, False)
        self.transient(parent)

        tk.Label(
            self, text="⚠  " + title, bg=t.floating_bg, fg=getattr(t, "warn_fg", t.fg),
            font=(FONT_UI, 12, "bold"), anchor="w",
        ).pack(fill="x", padx=20, pady=(18, 6))
        tk.Label(
            self,
            text=_t(
                "terminal.internal_warning.body",
                "Este terminal executa Python dentro do próprio processo do Codis, com acesso "
                "direto aos objetos em uso (app, root, cfg ...).\n\n"
                "Alterar o Codis em tempo real pode causar bugs difíceis de diagnosticar, "
                "travar ou fechar o programa e perder trabalho não salvo. Um laço infinito, "
                "um módulo recarregado pela metade ou um widget destruído podem deixar a "
                "sessão instável até reiniciar o Codis.\n\n"
                "Nada é aberto na rede: o único ponto de acesso é esta aba. Salve seus "
                "arquivos antes de continuar.\n\n"
                "Ao continuar, você assume esse risco.",
            ),
            bg=t.floating_bg, fg=t.fg, font=(FONT_UI, 9), anchor="w", justify="left", wraplength=470,
        ).pack(fill="x", padx=20, pady=(0, 10))
        tk.Checkbutton(
            self, text=_t("terminal.internal_warning.skip", "Não mostrar este aviso novamente"),
            variable=self._skip, bg=t.floating_bg, activebackground=t.floating_bg,
            selectcolor=t.sidebar_bg, fg=t.fg_muted, activeforeground=t.fg, highlightthickness=0,
            bd=0, font=(FONT_UI, 9), anchor="w",
        ).pack(fill="x", padx=18, pady=(0, 4))

        buttons = tk.Frame(self, bg=t.floating_bg)
        buttons.pack(fill="x", padx=20, pady=16)
        self._button(
            buttons, t, _t("terminal.internal_warning.accept", "Entendo o risco e quero continuar"),
            self._accept, True,
        ).pack(side="right")
        self._button(
            buttons, t, _t("terminal.internal_warning.cancel", "Cancelar"), self.destroy, False
        ).pack(side="right", padx=8)

        self.bind("<Escape>", lambda _e: self.destroy())
        self.update_idletasks()
        width, height = max(520, self.winfo_reqwidth()), self.winfo_reqheight()
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")
        safe_grab_set(self)

    @staticmethod
    def _button(parent: tk.Misc, t: Any, text: str, command: Any, primary: bool) -> tk.Button:
        return tk.Button(
            parent, text=text, command=command, relief="flat", cursor="hand2", padx=14, pady=5,
            bg=getattr(t, "accent", t.sel_bg) if primary else t.sidebar_bg,
            fg=getattr(t, "sel_fg", "#fff") if primary else t.fg, font=(FONT_UI, 9),
        )

    def _accept(self) -> None:
        self.accepted = True
        self.dont_show_again = bool(self._skip.get())
        self.destroy()


def confirm_internal_python(parent: tk.Misc, tmgr: Any, cfg: Any) -> bool:
    """Mostra o aviso se ele não foi desligado. Devolve ``True`` se pode abrir o terminal."""
    if not needs_warning(cfg):
        return True
    dialog = InternalPythonWarning(parent, tmgr)
    parent.wait_window(dialog)
    if not dialog.accepted:
        return False
    acknowledge(cfg, dont_show_again=dialog.dont_show_again)
    return True
