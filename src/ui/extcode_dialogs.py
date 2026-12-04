"""Diálogos da execução de código de extensões: avisos de risco, confirmações e saída do processo."""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.constants import FONT_MONO, FONT_UI
from src.extcompat import Extension
from src.extcompat.code import RISK_PHRASE, permissions, phrase_for, phrase_ok
from src.extcompat.code.locate import RuntimeInfo
from src.extcompat.code.sandbox import LaunchPlan
from src.i18n import _t

GLOBAL_WARNING = (
    "Executar o código de uma extensão é um RISCO IMENSO.\n\n"
    "Uma extensão é um programa. Ao executá-la, ela roda no seu computador com os seus privilégios e pode "
    "enviar dados pela rede e, conforme as permissões que você conceder, ler, alterar e apagar arquivos e abrir "
    "outros programas. O Codis a executa em um processo separado, com ambiente reduzido e limites, mas isso "
    "reduz acidentes: NÃO é uma barreira segura contra código malicioso.\n\n"
    "Por padrão cada extensão recebe o mínimo. Processos, arquivos, módulos nativos, variáveis de ambiente e a "
    "remoção total do isolamento são permissões que você concede, uma a uma, em cada extensão.\n\n"
    "Antes de sequer baixar uma extensão, leia e audite o código-fonte dela (repositório, dependências e "
    "histórico) e confie no autor. Muitas extensões não vão funcionar: só uma parte pequena da API do "
    "editor de origem é reproduzida."
)

RUN_WARNING = (
    "O código abaixo vai ser executado no seu computador. Abra a pasta, leia os arquivos e só continue se "
    "confiar nele. A confirmação vale para este conteúdo exato (impressão digital SHA-256) e para as "
    "permissões marcadas: se qualquer arquivo mudar, o Codis pede de novo."
)

_RISK_TEXT = {
    permissions.NONE: "Nível de risco: padrão. A extensão roda no isolamento básico.",
    permissions.MEDIUM: "Nível de risco: médio.",
    permissions.HIGH: "Nível de risco: ALTO.",
    permissions.CRITICAL: "Nível de risco: CRÍTICO. Nada isola esta extensão do seu computador.",
}
_RISK_LABEL = {permissions.MEDIUM: "médio", permissions.HIGH: "alto", permissions.CRITICAL: "crítico"}


def open_folder(path: Path) -> None:
    """Abre a pasta no gerenciador de arquivos do sistema, para o usuário auditar o código."""
    with contextlib.suppress(OSError):
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])  # noqa: S603, S607
        else:
            subprocess.Popen(["xdg-open", str(path)])  # noqa: S603, S607


class _ConfirmDialog(tk.Toplevel):
    """Aviso com caixas de marcação e uma frase digitada; o botão só habilita com tudo certo."""

    def __init__(
        self,
        parent: tk.Misc,
        theme: Any,
        *,
        title: str,
        warning: str,
        details: str = "",
        checks: list[str],
        phrase: str,
        action: str,
        extra: list[tuple[str, Callable[[], None]]] | None = None,
    ) -> None:
        super().__init__(parent)
        t = theme
        self.result = False
        self._phrase = phrase
        self.title(title)
        self.configure(bg=t.floating_bg)
        self.geometry("680x620" if details else "680x500")
        self.minsize(560, 420)
        self.transient(parent)

        tk.Label(
            self, text=warning, justify="left", anchor="w", wraplength=640, bg=t.floating_bg, fg=t.err_fg,
            font=(FONT_UI, 10, "bold"),
        ).pack(fill="x", padx=16, pady=(14, 8))
        if details:
            box = tk.Text(
                self, height=9, wrap="word", bd=0, highlightthickness=1, highlightbackground=t.border, bg=t.input_bg,
                fg=t.fg, font=(FONT_MONO, 9), padx=8, pady=6,
            )
            box.insert("1.0", details)
            box.configure(state="disabled")
            box.pack(fill="both", expand=True, padx=16)

        self._vars: list[tk.BooleanVar] = []
        for text in checks:
            var = tk.BooleanVar(value=False)
            var.trace_add("write", lambda *_a: self._update())
            self._vars.append(var)
            tk.Checkbutton(
                self, text=text, variable=var, justify="left", anchor="w", wraplength=620, bg=t.floating_bg, fg=t.fg,
                selectcolor=t.input_bg, activebackground=t.floating_bg, activeforeground=t.fg, font=(FONT_UI, 9),
            ).pack(fill="x", padx=16, pady=2)

        tk.Label(
            self, text=_t("extcode.type_phrase", "Para continuar, digite: {phrase}", phrase=phrase), anchor="w",
            bg=t.floating_bg, fg=t.fg_muted, font=(FONT_UI, 9),
        ).pack(fill="x", padx=16, pady=(10, 2))
        self._entry_var = tk.StringVar()
        self._entry_var.trace_add("write", lambda *_a: self._update())
        entry = tk.Entry(
            self, textvariable=self._entry_var, bg=t.input_bg, fg=t.fg, insertbackground=t.fg, relief="flat",
            font=(FONT_UI, 10),
        )
        entry.pack(fill="x", padx=16, ipady=4)
        entry.focus_set()

        row = tk.Frame(self, bg=t.floating_bg)
        row.pack(fill="x", padx=16, pady=12)
        self._go = tk.Button(
            row, text=action, command=self._accept, state="disabled", relief="flat", padx=14, pady=4,
            bg=t.btn_primary, fg=t.btn_primary_fg, font=(FONT_UI, 9),
        )
        self._go.pack(side="right")
        tk.Button(
            row, text=_t("extcode.cancel", "Cancelar"), command=self.destroy, relief="flat", padx=14, pady=4,
            bg=t.btn_bg, fg=t.btn_fg, font=(FONT_UI, 9),
        ).pack(side="right", padx=6)
        for label, fn in extra or []:
            tk.Button(
                row, text=label, command=fn, relief="flat", padx=12, pady=4, bg=t.btn_bg, fg=t.btn_fg, font=(FONT_UI, 9)
            ).pack(side="left", padx=(0, 6))
        self.bind("<Escape>", lambda _e: self.destroy())
        self.grab_set()

    def _update(self) -> None:
        ok = all(v.get() for v in self._vars) and phrase_ok(self._entry_var.get(), self._phrase)
        self._go.configure(state="normal" if ok else "disabled")

    def _accept(self) -> None:
        self.result = True
        self.destroy()


class _ConsentDialog(tk.Toplevel):
    """Confirmação por extensão: o usuário marca as permissões e o aviso, a frase e as declarações acompanham o risco."""

    def __init__(
        self,
        parent: tk.Misc,
        theme: Any,
        *,
        title: str,
        details: str,
        initial: frozenset[str],
        hints: dict[str, list[str]],
        runtime_notes: Callable[[frozenset[str]], tuple[str, ...]],
        action: str,
        extra: list[tuple[str, Callable[[], None]]] | None = None,
    ) -> None:
        super().__init__(parent)
        self._t = t = theme
        self.result: frozenset[str] | None = None
        self._runtime_notes = runtime_notes
        self.title(title)
        self.configure(bg=t.floating_bg)
        self.geometry("700x680")
        self.minsize(580, 480)
        self.transient(parent)

        tk.Label(
            self, text=_t("extcode.run_warning", RUN_WARNING), justify="left", anchor="w", wraplength=660,
            bg=t.floating_bg, fg=t.err_fg, font=(FONT_UI, 10, "bold"),
        ).pack(fill="x", padx=16, pady=(14, 8))

        footer = tk.Frame(self, bg=t.floating_bg)
        footer.pack(side="bottom", fill="x")
        body = self._scrolling_body()

        box = tk.Text(
            body, height=8, wrap="word", bd=0, highlightthickness=1, highlightbackground=t.border, bg=t.input_bg,
            fg=t.fg, font=(FONT_MONO, 9), padx=8, pady=6,
        )
        box.insert("1.0", details)
        box.configure(state="disabled")
        box.pack(fill="x", padx=16)

        tk.Label(
            body, text=_t("extcode.perm_title", "Permissões desta extensão"), anchor="w", bg=t.floating_bg, fg=t.fg,
            font=(FONT_UI, 10, "bold"),
        ).pack(fill="x", padx=16, pady=(12, 0))
        tk.Label(
            body, anchor="w", justify="left", wraplength=640, bg=t.floating_bg, fg=t.fg_muted, font=(FONT_UI, 9),
            text=_t("extcode.perm_intro", "Sem nenhuma marcada, a extensão só lê a própria pasta, grava só nos próprios dados, "
                    "não abre processos nem carrega código nativo e recebe um ambiente sem credenciais."),
        ).pack(fill="x", padx=16, pady=(0, 4))

        self._perm_vars: dict[str, tk.BooleanVar] = {}
        self._perm_boxes: dict[str, tk.Checkbutton] = {}
        for perm in permissions.CATALOG:
            var = tk.BooleanVar(value=perm.id in initial)
            var.trace_add("write", lambda *_a: self._changed())
            self._perm_vars[perm.id] = var
            box_btn = tk.Checkbutton(
                body, text=f"{perm.label}  ·  risco {_RISK_LABEL[perm.risk]}", variable=var, anchor="w", justify="left",
                bg=t.floating_bg, fg=t.err_fg if perm.risk != permissions.MEDIUM else t.warn_fg, selectcolor=t.input_bg,
                activebackground=t.floating_bg, activeforeground=t.fg, font=(FONT_UI, 9, "bold"),
            )
            box_btn.pack(fill="x", padx=16, pady=(4, 0))
            self._perm_boxes[perm.id] = box_btn
            seen = hints.get(perm.id)
            text = perm.grants + (f"\nO código parece usar isto: {', '.join(seen)}" if seen else "")
            tk.Label(
                body, text=text, anchor="w", justify="left", wraplength=620, bg=t.floating_bg, fg=t.fg_muted,
                font=(FONT_UI, 9),
            ).pack(fill="x", padx=(40, 16))

        self._level = tk.Label(body, anchor="w", justify="left", wraplength=640, bg=t.floating_bg, font=(FONT_UI, 10, "bold"))
        self._level.pack(fill="x", padx=16, pady=(12, 0))
        self._danger = tk.Label(
            body, anchor="w", justify="left", wraplength=640, bg=t.floating_bg, fg=t.fg, font=(FONT_UI, 9)
        )
        self._danger.pack(fill="x", padx=16)
        self._notes = tk.Label(
            body, anchor="w", justify="left", wraplength=640, bg=t.floating_bg, fg=t.warn_fg, font=(FONT_UI, 9, "bold")
        )
        self._notes.pack(fill="x", padx=16, pady=(4, 0))

        # Declarações: as duas primeiras sempre; as demais aparecem conforme o nível de risco.
        self._checks_frame = tk.Frame(body, bg=t.floating_bg)
        self._checks_frame.pack(fill="x", padx=16, pady=(10, 8))
        self._checks: list[tuple[str, tk.BooleanVar, tk.Checkbutton]] = []
        for need, text in (
            (permissions.NONE, _t("extcode.check_read", "Auditei o código desta extensão e confio nele (ou assumo o risco de não o ter feito).")),
            (permissions.NONE, _t("extcode.check_power", "Entendo que ela pode usar a rede e agir com os meus privilégios dentro dos limites acima.")),
            (permissions.HIGH, _t("extcode.check_perm", "Concedi cada permissão marcada de propósito e sei o que ela libera.")),
            (permissions.CRITICAL, _t("extcode.check_wide", "Entendo que, sem isolamento, esta extensão pode fazer com o meu computador tudo o que eu posso fazer.")),
        ):
            var = tk.BooleanVar(value=False)
            var.trace_add("write", lambda *_a: self._update())
            widget = tk.Checkbutton(
                self._checks_frame, text=text, variable=var, justify="left", anchor="w", wraplength=620, bg=t.floating_bg,
                fg=t.fg, selectcolor=t.input_bg, activebackground=t.floating_bg, activeforeground=t.fg, font=(FONT_UI, 9),
            )
            self._checks.append((need, var, widget))

        self._phrase_label = tk.Label(footer, anchor="w", bg=t.floating_bg, fg=t.fg_muted, font=(FONT_UI, 9))
        self._phrase_label.pack(fill="x", padx=16, pady=(8, 2))
        self._entry_var = tk.StringVar()
        self._entry_var.trace_add("write", lambda *_a: self._update())
        entry = tk.Entry(
            footer, textvariable=self._entry_var, bg=t.input_bg, fg=t.fg, insertbackground=t.fg, relief="flat", font=(FONT_UI, 10)
        )
        entry.pack(fill="x", padx=16, ipady=4)
        row = tk.Frame(footer, bg=t.floating_bg)
        row.pack(fill="x", padx=16, pady=10)
        self._go = tk.Button(
            row, text=action, command=self._accept, state="disabled", relief="flat", padx=14, pady=4,
            bg=t.btn_primary, fg=t.btn_primary_fg, font=(FONT_UI, 9),
        )
        self._go.pack(side="right")
        tk.Button(
            row, text=_t("extcode.cancel", "Cancelar"), command=self.destroy, relief="flat", padx=14, pady=4,
            bg=t.btn_bg, fg=t.btn_fg, font=(FONT_UI, 9),
        ).pack(side="right", padx=6)
        for label, fn in extra or []:
            tk.Button(row, text=label, command=fn, relief="flat", padx=12, pady=4, bg=t.btn_bg, fg=t.btn_fg, font=(FONT_UI, 9)).pack(
                side="left", padx=(0, 6)
            )
        self.bind("<Escape>", lambda _e: self.destroy())
        self._changed()
        entry.focus_set()
        self.grab_set()

    def _scrolling_body(self) -> tk.Frame:
        """Área central rolável: com todas as permissões e declarações a janela não cabe em telas pequenas."""
        t = self._t
        holder = tk.Frame(self, bg=t.floating_bg)
        holder.pack(fill="both", expand=True)
        canvas = tk.Canvas(holder, bg=t.floating_bg, highlightthickness=0)
        bar = tk.Scrollbar(holder, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(canvas, bg=t.floating_bg)
        window = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))

        def wheel(event: tk.Event) -> None:
            canvas.yview_scroll(-1 if (event.num == 4 or event.delta > 0) else 1, "units")

        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind_all(seq, wheel)
        self.bind("<Destroy>", lambda e: [self.unbind_all(q) for q in ("<MouseWheel>", "<Button-4>", "<Button-5>")] if e.widget is self else None)
        return inner

    def _selected(self) -> frozenset[str]:
        return frozenset(pid for pid, var in self._perm_vars.items() if var.get())

    def _changed(self) -> None:
        t = self._t
        selected = self._selected()
        wide = permissions.UNRESTRICTED in selected
        for pid, widget in self._perm_boxes.items():
            if pid != permissions.UNRESTRICTED:
                widget.configure(state="disabled" if wide else "normal")
        level = permissions.level(selected)
        self._level.configure(
            text=_t("extcode.risk_" + level, _RISK_TEXT[level]),
            fg=t.ok_fg if level == permissions.NONE else (t.warn_fg if level == permissions.MEDIUM else t.err_fg),
        )
        danger = [permissions.BY_ID[p].danger for p in permissions.ordered(selected) if not (wide and p != permissions.UNRESTRICTED)]
        self._danger.configure(text="\n".join(f"• {d}" for d in danger))
        self._notes.configure(text="\n".join(self._runtime_notes(selected)))
        needed = [(n, v, w) for n, v, w in self._checks if self._applies(n, level)]
        for _n, _v, widget in self._checks:
            widget.pack_forget()
        for _n, _v, widget in needed:
            widget.pack(fill="x", pady=2)
        self._phrase_label.configure(text=_t("extcode.type_phrase", "Para continuar, digite: {phrase}", phrase=phrase_for(selected)))
        self._update()

    @staticmethod
    def _applies(need: str, level: str) -> bool:
        order = (permissions.NONE, permissions.MEDIUM, permissions.HIGH, permissions.CRITICAL)
        return order.index(level) >= order.index(need)

    def _update(self) -> None:
        selected = self._selected()
        level = permissions.level(selected)
        checks_ok = all(v.get() for n, v, _w in self._checks if self._applies(n, level))
        self._go.configure(state="normal" if checks_ok and phrase_ok(self._entry_var.get(), phrase_for(selected)) else "disabled")

    def _accept(self) -> None:
        self.result = self._selected()
        self.destroy()


def ask_global_risk(parent: tk.Misc, theme: Any) -> bool:
    """Liga a execução de código de extensões, depois de três confirmações e da frase de risco."""
    dlg = _ConfirmDialog(
        parent, theme,
        title=_t("extcode.global_title", "Executar código de extensões"),
        warning=_t("extcode.global_warning", GLOBAL_WARNING),
        checks=[
            _t("extcode.check_risk", "Entendo que isto representa um risco imenso para o meu computador e para os meus dados."),
            _t("extcode.check_audit", "Vou auditar o código de cada extensão antes de baixá-la ou instalá-la."),
            _t("extcode.check_assume", "Assumo todos os riscos de executar código de terceiros."),
        ],
        phrase=RISK_PHRASE,
        action=_t("extcode.global_action", "Liberar execução de código"),
    )
    parent.wait_window(dlg)
    return dlg.result


def ask_extension_consent(
    parent: tk.Misc,
    theme: Any,
    ext: Extension,
    runtime: RuntimeInfo,
    digest: tuple[str, int, int],
    plan_for: Callable[[frozenset[str]], LaunchPlan],
    current: frozenset[str] = frozenset(),
) -> frozenset[str] | None:
    """Confirma a execução do código desta extensão e as permissões extras.

    Devolve o conjunto de permissões escolhido (vazio é o isolamento básico) ou ``None`` se o usuário desistiu.
    O conteúdo exato é identificado pelo SHA-256.
    """
    assert ext.code is not None
    commands = "\n".join(f"  • {c.title}  [{c.id}]" for c in ext.code.commands[:25]) or "  (nenhum comando declarado)"
    details = (
        f"Extensão:  {ext.name} {ext.version}  ({ext.id})\n"
        f"Autor:     {ext.publisher or '-'}\n"
        f"Executa em: {runtime.path}  (v{runtime.version})\n"
        f"Entrada:   {ext.code.entry}\n"
        f"Arquivos:  {digest[1]}  ({digest[2] / 1024:.0f} KiB)\n"
        f"SHA-256:   {digest[0]}\n\n"
        f"Comandos que irão para a paleta:\n{commands}\n"
    )
    dlg = _ConsentDialog(
        parent, theme,
        title=_t("extcode.run_title", "Executar o código desta extensão"),
        details=details,
        initial=current,
        hints=permissions.detect(ext.path),
        runtime_notes=lambda selected: plan_for(selected).notes,
        action=_t("extcode.run_action", "Executar esta extensão"),
        extra=[(_t("extcode.open_folder", "Abrir pasta para auditar"), lambda: open_folder(ext.path))],
    )
    parent.wait_window(dlg)
    return dlg.result


def show_output(parent: tk.Misc, theme: Any, title: str, lines: list[str]) -> None:
    t = theme
    win = tk.Toplevel(parent)
    win.title(title)
    win.configure(bg=t.floating_bg)
    win.geometry("720x420")
    win.transient(parent)
    box = tk.Text(win, wrap="word", bd=0, bg=t.input_bg, fg=t.fg, font=(FONT_MONO, 9), padx=8, pady=6)
    box.insert("1.0", "\n".join(lines) or _t("extcode.no_output", "(sem saída até agora)"))
    box.configure(state="disabled")
    box.pack(fill="both", expand=True, padx=8, pady=8)
    win.bind("<Escape>", lambda _e: win.destroy())
