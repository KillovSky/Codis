"""Diálogo Tkinter de atualização do Codis.

Mostra a versão instalada e a disponível, as notas da release, o modo de
atualização e o progresso (download, verificação SHA-256, instalação). Depois de
instalar, oferece reiniciar o Codis.

O layout empacota primeiro as áreas fixas (cabeçalho e botões) e só então deixa
as notas ocuparem o espaço que sobrar, então os botões nunca ficam fora da
janela, qualquer que seja o tamanho do changelog ou da tela.
"""

from __future__ import annotations

import contextlib
import threading
import tkinter as tk
import webbrowser
from collections.abc import Callable
from typing import Any

from src.constants import FONT_MONO, FONT_UI
from src.i18n import _t
from src.ui.grab_safe import safe_grab_set

from .manager import UpdateManager
from .result import ReleaseInfo, UpdateMode, UpdateResult, UpdateStatus

_MODE_TEXT: dict[UpdateMode, tuple[str, str, str, str]] = {
    UpdateMode.SMART: (
        "update.mode_smart",
        "⚡  Inteligente",
        "update.mode_smart_desc",
        "Baixa só os arquivos modificados, conferindo o hash de cada um.",
    ),
    UpdateMode.ZIP: (
        "update.mode_zip",
        "📦  ZIP completo",
        "update.mode_zip_desc",
        "Baixa o ZIP do código-fonte e sobrescreve os arquivos existentes.",
    ),
    UpdateMode.REINSTALL: (
        "update.mode_reinstall",
        "🔄  Reinstalar",
        "update.mode_reinstall_desc",
        "Remove a instalação atual e instala do zero.",
    ),
    UpdateMode.FORCE: (
        "update.mode_force",
        "🔁  Forçar reinstalação",
        "update.mode_force_desc",
        "Reinstala mesmo que já esteja na versão mais recente.",
    ),
    UpdateMode.BINARY: (
        "update.mode_binary",
        "⚙️  Substituir o executável",
        "update.mode_binary_desc",
        "Baixa o executável da sua plataforma e o troca pelo atual.",
    ),
}


class _ProgressBar(tk.Canvas):
    """Barra de progresso simples, desenhada à mão.

    Evita ``ttk.Progressbar``: estilizá-la exige ``Style.theme_use``, que muda o
    tema de **todos** os widgets ttk do Codis, não só os deste diálogo.
    """

    def __init__(self, parent: tk.Misc, fg: str, bg: str, border: str) -> None:
        super().__init__(parent, height=8, bg=bg, highlightthickness=1, highlightbackground=border)
        self._fg = fg
        self._fraction = 0.0
        self.bind("<Configure>", lambda _e: self._draw())

    def set(self, fraction: float) -> None:
        """Define o progresso (0.0 a 1.0)."""
        self._fraction = max(0.0, min(1.0, fraction))
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        width = self.winfo_width()
        if self._fraction > 0:
            self.create_rectangle(
                0, 0, int(width * self._fraction), self.winfo_height(), fill=self._fg, width=0
            )


class UpdateDialog(tk.Toplevel):
    """Janela de atualização do Codis.

    Parâmetros
    ----------
    parent:
        Janela Tk pai.
    manager:
        Instância configurada do UpdateManager.
    auto_check:
        Se True, verifica atualizações automaticamente ao abrir.
    tmgr:
        ThemeManager do Codis (cores do tema ativo).
    on_restart:
        Chamado pelo botão de reiniciar (o app salva a sessão e reinicia). Sem
        ele, o diálogo reinicia o processo diretamente.
    """

    def __init__(
        self,
        parent: tk.Misc,
        manager: UpdateManager,
        auto_check: bool = True,
        tmgr: Any | None = None,
        on_restart: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._manager = manager
        self._tmgr = tmgr
        self._on_restart = on_restart
        self._release: ReleaseInfo | None = None
        self._busy = False
        self._modes = manager.available_modes()
        self._selected_mode = tk.StringVar(value=manager.default_mode().value)

        self._apply_theme()
        self._setup_window(parent)
        self._build_ui()
        safe_grab_set(self)

        if auto_check:
            self.after(100, self._start_check)

    # Janela

    def _apply_theme(self) -> None:
        theme = getattr(self._tmgr, "theme", None)
        self._bg = getattr(theme, "editor_bg", "#1e1e2e")
        self._fg = getattr(theme, "fg", "#cdd6f4")
        self._accent = getattr(theme, "accent", "#89b4fa")
        self._dim = getattr(theme, "fg_muted", "#6c7086")
        self._success = getattr(theme, "diff_add_fg", "#a6e3a1")
        self._warn = getattr(theme, "diff_del_fg", "#f38ba8")
        self._panel = getattr(theme, "floating_bg", "#181825")
        self._border = getattr(theme, "floating_border", "#313244")

    def _setup_window(self, parent: tk.Misc) -> None:
        self.title(_t("update.title", "Codis - Atualizações"))
        self.configure(bg=self._bg)
        self.transient(parent.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.minsize(560, 460)
        width = min(680, int(self.winfo_screenwidth() * 0.9))
        height = min(660, int(self.winfo_screenheight() * 0.85))
        x = (self.winfo_screenwidth() - width) // 2
        y = max(0, (self.winfo_screenheight() - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")

    # UI

    def _label(self, parent: tk.Misc, text: str = "", **opts: Any) -> tk.Label:
        opts.setdefault("fg", self._dim)
        opts.setdefault("font", (FONT_UI, 9))
        return tk.Label(parent, text=text, bg=opts.pop("bg", self._bg), **opts)

    def _build_ui(self) -> None:
        # Áreas fixas primeiro: o que é empacotado por último é o que perde espaço.
        header = tk.Frame(self, bg=self._panel, pady=12)
        header.pack(side="top", fill="x")
        self._label(
            header,
            _t("update.header", "🚀  Atualizações do Codis"),
            bg=self._panel,
            fg=self._accent,
            font=(FONT_UI, 15, "bold"),
        ).pack()
        self._status_lbl = self._label(
            header, _t("update.checking", "Verificando…"), bg=self._panel, wraplength=600
        )
        self._status_lbl.pack(pady=(2, 0))

        buttons = tk.Frame(self, bg=self._bg, pady=10)
        buttons.pack(side="bottom", fill="x", padx=20)
        self._build_buttons(buttons)

        self._build_progress()
        self._build_modes()

        versions = tk.Frame(self, bg=self._bg, pady=8)
        versions.pack(side="top", fill="x", padx=20)
        self._cur_lbl = self._badge(versions, _t("update.installed", "Instalado"), "left")
        self._new_lbl = self._badge(versions, _t("update.available", "Disponível"), "right")

        self._label(
            self, _t("update.news", "Novidades"), font=(FONT_UI, 8, "bold"), anchor="w"
        ).pack(side="top", fill="x", padx=20, pady=(4, 0))
        self._build_changelog()

    def _build_changelog(self) -> None:
        frame = tk.Frame(
            self, bg=self._panel, highlightthickness=1, highlightbackground=self._border
        )
        frame.pack(side="top", fill="both", expand=True, padx=20, pady=(2, 8))
        self._changelog = tk.Text(
            frame,
            bg=self._panel,
            fg=self._fg,
            font=(FONT_MONO, 9),
            relief="flat",
            bd=0,
            wrap="word",
            height=4,
            state="disabled",
            padx=10,
            pady=8,
        )
        scroll = tk.Scrollbar(frame, command=self._changelog.yview, width=10)
        self._changelog.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self._changelog.pack(side="left", fill="both", expand=True)
        self._set_changelog(
            _t("update.waiting_check", "Verificando disponibilidade de atualizações…")
        )

    def _build_modes(self) -> None:
        frame = tk.Frame(self, bg=self._bg)
        frame.pack(side="bottom", fill="x", padx=20, pady=(0, 6))
        if len(self._modes) == 1:
            _, _, desc_key, desc = _MODE_TEXT[self._modes[0]]
            self._label(frame, _t(desc_key, desc), anchor="w", justify="left", wraplength=600).pack(
                fill="x"
            )
        else:
            self._label(
                frame, _t("update.mode_title", "Modo de atualização"), font=(FONT_UI, 8, "bold")
            ).pack(anchor="w")
            for mode in self._modes:
                self._mode_row(frame, mode)
        self._label(
            frame,
            _t(
                "update.integrity_note",
                "🔒 Tudo é conferido com o SHA-256 publicado na release antes de ser instalado.",
            ),
            anchor="w",
            justify="left",
            wraplength=600,
            font=(FONT_UI, 8),
        ).pack(fill="x", pady=(4, 0))

    def _mode_row(self, parent: tk.Misc, mode: UpdateMode) -> None:
        label_key, label, desc_key, desc = _MODE_TEXT[mode]
        row = tk.Frame(parent, bg=self._bg)
        row.pack(fill="x")
        tk.Radiobutton(
            row,
            text=_t(label_key, label),
            variable=self._selected_mode,
            value=mode.value,
            bg=self._bg,
            fg=self._fg,
            selectcolor=self._panel,
            activebackground=self._bg,
            activeforeground=self._accent,
            font=(FONT_UI, 9),
            anchor="w",
        ).pack(side="left")
        self._label(row, "  " + _t(desc_key, desc), font=(FONT_UI, 8)).pack(side="left")

    def _build_progress(self) -> None:
        frame = tk.Frame(self, bg=self._bg)
        frame.pack(side="bottom", fill="x", padx=20, pady=(0, 4))
        self._prog_lbl = self._label(frame, anchor="w", font=(FONT_UI, 8))
        self._prog_lbl.pack(fill="x")
        self._prog_bar = _ProgressBar(frame, self._accent, self._panel, self._border)
        self._prog_bar.pack(fill="x", pady=(2, 0))

    def _build_buttons(self, bar: tk.Frame) -> None:
        self._check_btn = self._button(
            bar, _t("update.btn_check", "🔍  Verificar"), self._start_check
        )
        self._update_btn = self._button(
            bar, _t("update.btn_install", "⬇  Baixar e instalar"), self._start_update, accent=True
        )
        self._release_btn = self._button(
            bar, _t("update.btn_release", "🌐  Ver release"), self._open_release
        )
        self._cancel_btn = self._button(bar, _t("update.btn_cancel", "✕  Cancelar"), self._cancel)
        self._restart_btn = self._button(
            bar, _t("update.btn_restart", "↻  Reiniciar agora"), self._restart, accent=True
        )
        self._check_btn.pack(side="left", padx=(0, 6))
        self._update_btn.pack(side="left", padx=(0, 6))
        self._release_btn.pack(side="left")
        self._cancel_btn.pack(side="right")
        self._set_state(self._update_btn, False)
        self._set_state(self._release_btn, False)
        self._set_state(self._cancel_btn, False)

    def _badge(self, parent: tk.Frame, title: str, side: str) -> tk.Label:
        box = tk.Frame(
            parent,
            bg=self._panel,
            padx=10,
            pady=6,
            highlightthickness=1,
            highlightbackground=self._border,
        )
        box.pack(side=side, fill="x", expand=True, padx=(0, 4) if side == "left" else (4, 0))
        self._label(box, title, bg=self._panel, font=(FONT_UI, 7, "bold")).pack()
        value = self._label(box, "…", bg=self._panel, fg=self._fg, font=(FONT_UI, 13, "bold"))
        value.pack()
        return value

    def _button(
        self, parent: tk.Misc, text: str, command: Callable[[], None], accent: bool = False
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=self._accent if accent else self._panel,
            fg=self._bg if accent else self._fg,
            activebackground=self._fg if accent else self._border,
            disabledforeground=self._dim,
            relief="flat",
            bd=0,
            padx=12,
            pady=5,
            font=(FONT_UI, 9, "bold" if accent else "normal"),
            cursor="hand2",
        )

    # Ações

    def _start_check(self) -> None:
        """Verifica atualizações em background."""
        if self._busy:
            return
        self._set_busy(True)
        self._set_progress(_t("update.checking", "Verificando…"), 0.0)
        self._set_status(_t("update.connecting", "Conectando ao GitHub…"), self._dim)

        def worker() -> None:
            result = self._manager.check()
            self._call_ui(self._on_check_done, result)

        threading.Thread(target=worker, daemon=True, name="codis-check").start()

    def _on_check_done(self, result: UpdateResult) -> None:
        self._set_busy(False)
        if result.release:
            self._release = result.release
            self._cur_lbl.config(text=f"v{result.current_version}")
            self._new_lbl.config(text=f"v{result.latest_version}")
            self._set_changelog(result.release.body or _t("update.no_notes", "Sem notas de release."))
            self._set_state(self._release_btn, True)

        if result.status == UpdateStatus.UPDATE_AVAILABLE:
            self._set_status(
                _t("update.new_version", "⬆  Nova versão disponível: {version}", version=result.latest_version),
                self._accent,
            )
            self._set_progress(
                _t("update.ready", "Versão {version} pronta para baixar.", version=result.latest_version),
                0.0,
            )
            self._set_state(self._update_btn, True)
        elif result.status == UpdateStatus.UP_TO_DATE:
            self._set_status(
                _t("update.up_to_date", "✅  Codis está atualizado ({version})", version=result.current_version),
                self._success,
            )
            self._set_progress(_t("update.latest", "Você está na versão mais recente."), 1.0)
            self._set_state(self._update_btn, self._force_available())
        else:
            self._set_status(
                _t("update.error", "❌  {message}", message=result.message), self._warn
            )
            self._set_progress("", 0.0)

    def _force_available(self) -> bool:
        """Na versão atual só faz sentido reinstalar se o modo FORCE existir."""
        return UpdateMode.FORCE in self._modes

    def _start_update(self) -> None:
        """Inicia a atualização com o modo selecionado."""
        if self._busy:
            return
        mode = UpdateMode(self._selected_mode.get())
        self._set_busy(True)
        self._set_state(self._cancel_btn, True)
        self._set_status(_t("update.updating", "Atualizando…"), self._fg)
        self._manager.set_progress_callback(
            lambda msg, pct: self._call_ui(self._set_progress, msg, pct)
        )
        self._manager.run_in_thread(
            mode, callback=lambda result: self._call_ui(self._on_update_done, result)
        )

    def _on_update_done(self, result: UpdateResult) -> None:
        self._manager.set_progress_callback(None)
        self._set_busy(False)
        self._set_state(self._cancel_btn, False)

        if result.status in (UpdateStatus.SUCCESS, UpdateStatus.PENDING_RESTART):
            self._set_status(f"✅  {result.message}", self._success)
            self._set_progress(_t("update.done", "Atualização concluída!"), 1.0)
            self._set_state(self._update_btn, False)
            if result.restart_required:
                self._restart_btn.pack(side="left", padx=(6, 0))
        elif result.status == UpdateStatus.CANCELLED:
            self._set_status(_t("update.cancelled", "⚠  Atualização cancelada."), self._warn)
            self._set_progress("", 0.0)
        else:
            self._set_status(
                _t("update.error", "❌  {message}", message=result.message), self._warn
            )
            self._set_progress(
                _t("update.failed_hint", "Falha. Nada foi instalado; tente novamente."), 0.0
            )

    def _cancel(self) -> None:
        self._manager.cancel()
        self._set_state(self._cancel_btn, False)
        self._set_status(_t("update.cancelling", "Cancelando…"), self._warn)

    def _open_release(self) -> None:
        if self._release:
            webbrowser.open(self._release.html_url)

    def _restart(self) -> None:
        callback = self._on_restart or UpdateManager.restart_app
        self.destroy()
        callback()

    def _on_close(self) -> None:
        self._manager.cancel()
        self._manager.set_progress_callback(None)
        self.destroy()

    # Helpers

    def _call_ui(self, func: Callable[..., None], *args: Any) -> None:
        """Executa ``func`` na thread da interface, se o diálogo ainda existir."""
        with contextlib.suppress(tk.TclError, RuntimeError):
            self.after(0, lambda: self._run_if_alive(func, *args))

    def _run_if_alive(self, func: Callable[..., None], *args: Any) -> None:
        with contextlib.suppress(tk.TclError):
            if self.winfo_exists():
                func(*args)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._set_state(self._check_btn, not busy)
        if busy:
            self._set_state(self._update_btn, False)

    @staticmethod
    def _set_state(button: tk.Button, enabled: bool) -> None:
        button.config(state="normal" if enabled else "disabled")

    def _set_status(self, text: str, color: str) -> None:
        self._status_lbl.config(text=text, fg=color)

    def _set_changelog(self, text: str) -> None:
        self._changelog.config(state="normal")
        self._changelog.delete("1.0", "end")
        self._changelog.insert("1.0", text)
        self._changelog.config(state="disabled")

    def _set_progress(self, message: str, fraction: float) -> None:
        self._prog_lbl.config(text=message)
        self._prog_bar.set(fraction)


def open_update_dialog(
    parent: tk.Misc,
    manager: UpdateManager,
    tmgr: Any | None = None,
    on_restart: Callable[[], None] | None = None,
    auto_check: bool = True,
) -> UpdateDialog:
    """Abre o diálogo de atualização do Codis.

    Args:
        parent: Janela Tk pai.
        manager: Gerenciador (use :meth:`UpdateManager.from_config`).
        tmgr: ThemeManager do Codis.
        on_restart: Callback de reinício do app.
        auto_check: Verifica automaticamente ao abrir.
    """
    return UpdateDialog(parent, manager, auto_check=auto_check, tmgr=tmgr, on_restart=on_restart)
