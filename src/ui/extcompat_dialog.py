"""Diálogo das extensões de outros editores (VS Code, Sublime, JetBrains, Emacs, Eclipse, Pulsar e outros)."""

from __future__ import annotations

import contextlib
import logging
import threading
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any

from src.constants import FONT_UI
from src.extcompat import Extension, ExtensionRuntime, ExtensionStore, InstallError, registry
from src.extcompat.code import HostError, permissions
from src.extcompat.code import locate as code_locate
from src.extcompat.market import Listing, search_many
from src.extcompat.market.sources import default_sources
from src.i18n import _t

logger = logging.getLogger("Codis.ExtCompat")

_PACKAGE_PATTERNS = ("*.vsix", "*.zip", "*.jar", "*.sublime-package", "*.tar", "*.tgz", "*.tar.gz")


def _run_bg(widget: tk.Misc, work: Callable[[], Any], done: Callable[[Any, Exception | None], None]) -> None:
    """Roda ``work`` numa thread e entrega o resultado em ``done`` na thread da interface."""

    def target() -> None:
        try:
            result, error = work(), None
        except Exception as exc:  # o erro é mostrado ao usuário em ``done``
            result, error = None, exc

        def deliver() -> None:
            if widget.winfo_exists():
                done(result, error)

        try:
            widget.after(0, deliver)
        except (tk.TclError, RuntimeError):
            logger.debug("Diálogo de extensões fechado antes do fim da operação")

    threading.Thread(target=target, daemon=True, name="extcompat-bg").start()


class ExtCompatDialog(tk.Toplevel):
    def __init__(
        self, parent: tk.Misc, tmgr: Any, store: ExtensionStore, runtime: ExtensionRuntime, app: Any = None,
        code: Any = None,
    ) -> None:
        super().__init__(parent)
        self._t = tmgr.theme
        self._store, self._runtime, self._app, self._code = store, runtime, app, code
        self._items: list[Extension] = []
        t = self._t
        self.title(_t("extcompat.title", "Extensões de outros editores"))
        self.configure(bg=t.floating_bg)
        self.geometry("820x580")
        self.minsize(640, 420)
        self.transient(parent)

        tk.Label(
            self, anchor="w", justify="left", bg=t.floating_bg, fg=t.fg_muted, font=(FONT_UI, 9), wraplength=780,
            text=_t(
                "extcompat.intro",
                "Importa o que extensões de dezenas de editores declaram (VS Code, Sublime, JetBrains, Emacs, Eclipse, "
                "Pulsar, Notepad++, Geany, Kate, gedit, Helix e outros): temas, snippets, linguagens e gramáticas. "
                "O código das extensões só roda se você liberar, e com confirmação expressa.",
            ),
        ).pack(fill="x", padx=14, pady=(12, 6))

        bar = tk.Frame(self, bg=t.floating_bg)
        bar.pack(fill="x", padx=14, pady=(0, 8))
        for text, cmd in (
            (_t("extcompat.install_file", "Instalar de arquivo..."), self._install_file),
            (_t("extcompat.install_folder", "Instalar de pasta..."), self._install_folder),
            (_t("extcompat.search", "Buscar na internet..."), self._open_search),
        ):
            self._button(bar, text, cmd).pack(side="left", padx=(0, 6))
        if code is not None:
            self._gate_btn = self._button(bar, "", self._toggle_gate)
            self._gate_btn.pack(side="right")

        body = tk.Frame(self, bg=t.floating_bg)
        body.pack(fill="both", expand=True, padx=14)
        self._list = tk.Listbox(
            body, width=34, exportselection=False, activestyle="none", bd=0, highlightthickness=1,
            highlightbackground=t.border, bg=t.input_bg, fg=t.fg, selectbackground=t.sel_bg,
            selectforeground=t.sel_fg, font=(FONT_UI, 10),
        )
        self._list.pack(side="left", fill="y")
        self._list.bind("<<ListboxSelect>>", lambda _e: self._show_details())
        self._details = tk.Text(
            body, wrap="word", state="disabled", bd=0, highlightthickness=1, highlightbackground=t.border,
            bg=t.input_bg, fg=t.fg, font=(FONT_UI, 10), padx=10, pady=8,
        )
        self._details.pack(side="left", fill="both", expand=True, padx=(8, 0))

        self._status = tk.Label(self, anchor="w", bg=t.floating_bg, fg=t.fg_muted, font=(FONT_UI, 9))
        self._status.pack(fill="x", padx=14, pady=(6, 0))
        foot = tk.Frame(self, bg=t.floating_bg)
        foot.pack(fill="x", padx=14, pady=10)
        self._button(foot, _t("extcompat.close", "Fechar"), self.destroy).pack(side="right")
        self._button(foot, _t("extcompat.remove", "Remover"), self._remove).pack(side="left")
        self._toggle_btn = self._button(foot, _t("extcompat.disable", "Desativar"), self._toggle)
        self._toggle_btn.pack(side="left", padx=6)
        if app is not None:
            self._button(
                foot, _t("extcompat.themes", "Abrir seletor de temas"), self._open_theme_selector
            ).pack(side="left")
        if code is not None:
            code_bar = tk.Frame(self, bg=t.floating_bg)
            code_bar.pack(fill="x", padx=14, pady=(0, 8), before=foot)
            self._code_btn = self._button(code_bar, "", self._toggle_code)
            self._code_btn.pack(side="left")
            self._perm_btn = self._button(code_bar, _t("extcode.permissions", "Permissões..."), self._edit_permissions)
            self._perm_btn.pack(side="left", padx=6)
            self._button(code_bar, _t("extcode.output", "Ver saída"), self._show_code_output).pack(side="left")
            self._button(code_bar, _t("extcode.runtime", "Escolher executável..."), self._pick_runtime).pack(side="left", padx=6)
        self.bind("<Escape>", lambda _e: self.destroy())
        self._refresh()

    def _button(self, parent: tk.Misc, text: str, command: Callable[[], None]) -> tk.Button:
        t = self._t
        return tk.Button(
            parent, text=text, command=command, relief="flat", cursor="hand2", padx=12, pady=4,
            bg=t.btn_bg, fg=t.btn_fg, activebackground=t.btn_hover, activeforeground=t.btn_fg, font=(FONT_UI, 9),
        )

    # --- lista e detalhes -------------------------------------------------------------------

    def _selected(self) -> Extension | None:
        sel = self._list.curselection()
        return self._items[sel[0]] if sel and sel[0] < len(self._items) else None

    def _refresh(self, select: str | None = None) -> None:
        self._items = self._store.installed()
        self._list.delete(0, "end")
        for ext in self._items:
            mark = "●" if self._store.is_enabled(ext.id) else "○"
            self._list.insert("end", f"{mark}  {ext.name}  ({registry.label(ext.kind)})")
        index = next((i for i, e in enumerate(self._items) if e.id == select), 0 if self._items else -1)
        if index >= 0:
            self._list.selection_set(index)
        self._show_details()

    def _write(self, text: str) -> None:
        self._details.configure(state="normal")
        self._details.delete("1.0", "end")
        self._details.insert("1.0", text)
        self._details.configure(state="disabled")

    def _sync_code_buttons(self, ext: Extension | None) -> None:
        if self._code is None:
            return
        on = self._code.state.enabled
        self._gate_btn.configure(
            text=_t("extcode.gate_off", "Desligar execução de código") if on else _t("extcode.gate_on", "Execução de código...")
        )
        status = self._code.status(ext) if ext is not None else None
        running = status is not None and status.state in ("active", "running")
        self._code_btn.configure(
            text=_t("extcode.stop", "Parar código") if running else _t("extcode.run", "Executar código..."),
            state="normal" if status is not None and status.state != "none" else "disabled",
        )
        self._perm_btn.configure(
            state="normal" if status is not None and status.state in ("ready", "active", "running") else "disabled"
        )

    def _show_details(self) -> None:
        ext = self._selected()
        self._sync_code_buttons(ext)
        if ext is None:
            self._write(_t("extcompat.empty", "Nenhuma extensão instalada. Use os botões acima para importar uma."))
            self._toggle_btn.configure(text=_t("extcompat.disable", "Desativar"))
            return
        enabled = self._store.is_enabled(ext.id)
        self._toggle_btn.configure(
            text=_t("extcompat.disable", "Desativar") if enabled else _t("extcompat.enable", "Ativar")
        )
        c = ext.counts()
        lines = [
            f"{ext.name}  {ext.version}",
            f"{registry.label(ext.kind)} · {ext.id}"
            + (f" · {ext.publisher}" if ext.publisher and ext.kind != "vscode" else ""),
            "",
            ext.description,
            "",
            _t("extcompat.imported", "Importado: {themes} tema(s), {snippets} snippet(s), {languages} linguagem(ns).", **c),
            _t("extcompat.state_on", "Estado: ativa") if enabled else _t("extcompat.state_off", "Estado: desativada"),
        ]
        if ext.themes:
            lines += ["", _t("extcompat.themes_title", "Temas:")] + [f"  • {th.name}" for th in ext.themes]
        if ext.languages:
            lines += ["", _t("extcompat.langs_title", "Linguagens:")] + [
                f"  • {lg.label} ({', '.join(lg.extensions)})" for lg in ext.languages
            ]
        if ext.code is not None and self._code is not None:
            lines += ["", _t("extcode.status_title", "Código ({n} comando(s)):", n=len(ext.code.commands)),
                      f"  {self._code.status(ext).text}",
                      _t("extcode.perms_line", "  Permissões: {list}", list=permissions.describe(self._code.permissions(ext)))]
        if ext.ignored:
            lines += ["", _t("extcompat.ignored_title", "Não suportado (ignorado):")] + [f"  • {i}" for i in ext.ignored]
        if ext.warnings:
            lines += ["", _t("extcompat.warnings_title", "Avisos:")] + [f"  • {w}" for w in ext.warnings]
        self._write("\n".join(lines))

    # --- ações ----------------------------------------------------------------------------------

    def _apply_runtime(self) -> None:
        self._runtime.activate_all()
        if self._app is not None:
            try:
                self._app._rebuild_theme_menu()
            except Exception:
                logger.debug("Não foi possível atualizar o menu de temas", exc_info=True)

    def _finish_install(self, ext: Extension | None, error: Exception | None) -> None:
        if error is not None:
            msg = str(error) if isinstance(error, InstallError) else f"{type(error).__name__}: {error}"
            messagebox.showerror(_t("extcompat.title", "Extensões de outros editores"), msg, parent=self)
            self._status.configure(text="", fg=self._t.fg_muted)
            return
        if ext is None:
            return
        self._apply_runtime()
        self._refresh(select=ext.id)
        self._status.configure(
            text=_t("extcompat.installed", "Instalada: {name}.", name=ext.name), fg=self._t.ok_fg
        )

    def _install_path(self, path: Path) -> None:
        self._status.configure(text=_t("extcompat.installing", "Instalando..."), fg=self._t.fg_muted)
        _run_bg(self, lambda: self._store.install(path), self._finish_install)

    @staticmethod
    def _file_patterns() -> str:
        singles = [f"*{sfx}" for sfx in registry.file_suffixes()]
        return " ".join(dict.fromkeys([*_PACKAGE_PATTERNS, "*.vim", "*.lua", *singles]))

    def _install_file(self) -> None:
        picked = filedialog.askopenfilename(
            parent=self, title=_t("extcompat.install_file", "Instalar de arquivo..."),
            filetypes=[
                (_t("extcompat.filetypes", "Extensões e esquemas"), self._file_patterns()),
                (_t("extcompat.all_files", "Todos"), "*.*"),
            ],
        )
        if picked:
            self._install_path(Path(picked))

    def _install_folder(self) -> None:
        picked = filedialog.askdirectory(parent=self, title=_t("extcompat.install_folder", "Instalar de pasta..."))
        if picked:
            self._install_path(Path(picked))

    def _toggle(self) -> None:
        ext = self._selected()
        if ext is None:
            return
        self._store.set_enabled(ext.id, not self._store.is_enabled(ext.id))
        self._apply_runtime()
        self._refresh(select=ext.id)

    def _remove(self) -> None:
        ext = self._selected()
        if ext is None:
            return
        if not messagebox.askyesno(
            _t("extcompat.title", "Extensões de outros editores"),
            _t("extcompat.confirm_remove", "Remover \"{name}\"?", name=ext.name), parent=self,
        ):
            return
        self._runtime.deactivate(ext.id)
        if self._code is not None:
            self._code.forget(ext.id)
        self._store.remove(ext.id)
        self._apply_runtime()
        self._refresh()

    # --- execução de código ---------------------------------------------------------------------

    def _toggle_gate(self) -> None:
        from src.ui.extcode_dialogs import ask_global_risk

        code = self._code
        if code.state.enabled:
            if messagebox.askyesno(
                _t("extcode.gate_title", "Execução de código"),
                _t("extcode.gate_off_ask", "Desligar a execução de código? Os processos em andamento serão encerrados e os "
                   "comandos saem da paleta. As confirmações por extensão ficam guardadas."), parent=self,
            ):
                for ext_id in code.state.active_ids():
                    code.deactivate(ext_id)
                    code.state.set_active(ext_id, True)  # volta a ficar ativa se o recurso for religado
                code.stop_all()
                for ext in self._items:
                    code.sink.remove(f"ext:{ext.id}")
                code.state.set_enabled(False)
        elif ask_global_risk(self, self._t):
            code.state.set_enabled(True)
        self._show_details()

    def _toggle_code(self) -> None:
        ext, code = self._selected(), self._code
        if ext is None or ext.code is None:
            return
        status = code.status(ext)
        title = _t("extcode.gate_title", "Execução de código")
        if status.state in ("active", "running"):
            code.deactivate(ext.id)
        elif status.state == "off":
            messagebox.showinfo(title, _t("extcode.need_gate", "Libere primeiro a execução de código (botão no alto da janela)."), parent=self)
        elif status.state == "no_runtime":
            self._pick_runtime()
        else:
            if status.can_confirm:
                chosen = self._ask_permissions(ext, status)
                if chosen is None:
                    return
                code.confirm(ext, chosen)
            try:
                code.activate(ext)
            except HostError as exc:
                messagebox.showerror(title, str(exc), parent=self)
                return
            self._status.configure(
                text=_t("extcode.activated", "Código ativo: os comandos estão na paleta (inicia ao usar um)."), fg=self._t.ok_fg
            )
        self._refresh(select=ext.id)

    def _ask_permissions(self, ext: Extension, status: Any, current: frozenset[str] = frozenset()) -> frozenset[str] | None:
        """Testa o runtime e abre a confirmação com as permissões; ``None`` se algo falhou ou o usuário desistiu."""
        from src.ui.extcode_dialogs import ask_extension_consent

        code = self._code
        title = _t("extcode.gate_title", "Execução de código")
        digest = code.fingerprint(ext)
        if digest is None:
            messagebox.showerror(title, _t("extcode.too_big", "O código é grande demais para ser auditado; recusado."), parent=self)
            return None
        self._status.configure(text=_t("extcode.testing", "Testando o runtime..."), fg=self._t.fg_muted)
        self.update_idletasks()
        check = code.check_runtime(status.runtime)
        self._status.configure(text="")
        if check.problem:
            messagebox.showerror(
                title, _t("extcode.runtime_failed", "O runtime não conseguiu iniciar o host:\n\n{problem}", problem=check.problem),
                parent=self,
            )
            return None
        return ask_extension_consent(
            self, self._t, ext, check.runtime, digest, lambda chosen: code.launch_plan(check.runtime, chosen), current
        )

    def _edit_permissions(self) -> None:
        ext, code = self._selected(), self._code
        if ext is None or ext.code is None:
            return
        status = code.status(ext)
        if status.state not in ("ready", "active", "running"):
            messagebox.showinfo(
                _t("extcode.gate_title", "Execução de código"),
                _t("extcode.need_confirm", "Confirme a execução do código desta extensão primeiro (botão Executar código)."), parent=self,
            )
            return
        chosen = self._ask_permissions(ext, status, code.permissions(ext))
        if chosen is not None:
            code.confirm(ext, chosen)
            self._refresh(select=ext.id)

    def _show_code_output(self) -> None:
        from src.ui.extcode_dialogs import show_output

        ext = self._selected()
        if ext is not None:
            show_output(self, self._t, f"{ext.name}: {_t('extcode.output', 'Ver saída')}", self._code.output(ext.id))

    def _pick_runtime(self) -> None:
        ext = self._selected()
        if ext is None or ext.code is None:
            return
        kind = ext.code.runtime
        picked = filedialog.askopenfilename(
            parent=self, title=_t("extcode.pick_runtime", "Escolha o executável ({kind})", kind=kind)
        )
        if not picked:
            return
        if code_locate.find(kind, picked) is None or code_locate.find(kind, picked).path != picked:
            messagebox.showerror(
                _t("extcode.gate_title", "Execução de código"),
                _t("extcode.bad_runtime", "Esse arquivo não é um {kind} utilizável (Node 18+ ou Python 3.8+).", kind=kind), parent=self,
            )
            return
        self._code.state.set_runtime_path(kind, picked)
        self._refresh(select=ext.id)

    def _open_theme_selector(self) -> None:
        try:
            self._app._open_theme_panel()
        except Exception:
            logger.debug("Não foi possível abrir o seletor de temas", exc_info=True)

    def _open_search(self) -> None:
        _MarketSearch(self, self._t, self._store, self._finish_install_from_search, self._code)

    def _finish_install_from_search(self, ext: Extension | None, error: Exception | None) -> None:
        self._finish_install(ext, error)


class _MarketSearch(tk.Toplevel):
    """Busca em vários catálogos (Open VSX, JetBrains, Pulsar, MELPA, GitHub); só usa a rede quando o usuário pede."""

    SEARCH_DEADLINE_MS = 55_000
    INSTALL_DEADLINE_MS = 150_000

    def __init__(
        self, parent: ExtCompatDialog, theme: Any, store: ExtensionStore, on_done: Callable, code: Any = None
    ) -> None:
        super().__init__(parent)
        t = theme
        self._store, self._on_done, self._code = store, on_done, code
        self._sources = default_sources()
        self._vars = {s.id: tk.BooleanVar(value=True) for s in self._sources}
        self._results: list[Listing] = []
        self._by_source: dict[str, list[Listing]] = {}
        self._report: dict[str, str] = {}
        self._token = 0
        self._busy = False
        self.title(_t("extcompat.search_title", "Buscar extensões e temas"))
        self.configure(bg=t.floating_bg)
        self.geometry("720x520")
        self.transient(parent)
        row = tk.Frame(self, bg=t.floating_bg)
        row.pack(fill="x", padx=12, pady=(12, 4))
        self._query = tk.Entry(row, bg=t.input_bg, fg=t.fg, insertbackground=t.fg, relief="flat", font=(FONT_UI, 10))
        self._query.pack(side="left", fill="x", expand=True, ipady=4)
        self._query.bind("<Return>", lambda _e: self._search())
        self._query.focus_set()
        tk.Button(
            row, text=_t("extcompat.search_go", "Buscar"), command=self._search, relief="flat", cursor="hand2", padx=12,
            bg=t.btn_primary, fg=t.btn_primary_fg, font=(FONT_UI, 9),
        ).pack(side="left", padx=(6, 0))
        srcs = tk.Frame(self, bg=t.floating_bg)
        srcs.pack(fill="x", padx=12)
        for src in self._sources:
            tk.Checkbutton(
                srcs, text=src.label, variable=self._vars[src.id], bg=t.floating_bg, fg=t.fg, selectcolor=t.input_bg,
                activebackground=t.floating_bg, activeforeground=t.fg, font=(FONT_UI, 9),
            ).pack(side="left", padx=(0, 8))
        self._list = tk.Listbox(
            self, activestyle="none", bd=0, highlightthickness=1, highlightbackground=t.border, bg=t.input_bg,
            fg=t.fg, selectbackground=t.sel_bg, selectforeground=t.sel_fg, font=(FONT_UI, 10),
        )
        self._list.pack(fill="both", expand=True, padx=12, pady=(8, 0))
        self._list.bind("<Double-Button-1>", lambda _e: self._install())
        self._status = tk.Label(
            self, anchor="w", bg=t.floating_bg, fg=t.fg_muted, font=(FONT_UI, 9), wraplength=680, justify="left"
        )
        self._status.pack(fill="x", padx=12, pady=(6, 0))
        tk.Button(
            self, text=_t("extcompat.search_install", "Instalar selecionada"), command=self._install, relief="flat",
            cursor="hand2", padx=12, pady=4, bg=t.btn_bg, fg=t.btn_fg, font=(FONT_UI, 9),
        ).pack(anchor="e", padx=12, pady=10)
        self.bind("<Escape>", lambda _e: self._close())
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _close(self) -> None:
        self._token += 1  # respostas que chegarem depois são descartadas
        self.destroy()

    # --- busca ---------------------------------------------------------------------------------

    def _search(self) -> None:
        query = self._query.get().strip()
        chosen = [s for s in self._sources if self._vars[s.id].get()]
        if not query or not chosen:
            return
        self._token += 1
        token = self._token
        self._by_source, self._report = {}, {s.id: _t("extcompat.waiting", "aguardando...") for s in chosen}
        self._results = []
        self._list.delete(0, "end")
        self._render_status()

        def on_source(src: Any, items: list[Listing] | None, error: Exception | None) -> None:
            with contextlib.suppress(tk.TclError, RuntimeError):
                self.after(0, lambda: self._source_done(token, src, items, error))

        search_many(chosen, query, 25, on_source)
        self.after(self.SEARCH_DEADLINE_MS, lambda: self._deadline(token, chosen))

    def _source_done(self, token: int, src: Any, items: list[Listing] | None, error: Exception | None) -> None:
        if token != self._token or not self.winfo_exists():
            return
        if error is not None:
            logger.info("Busca em %s falhou: %s", src.id, error)
            self._report[src.id] = _t("extcompat.source_error", "erro: {e}", e=str(error))
        else:
            self._by_source[src.id] = items or []
            self._report[src.id] = _t("extcompat.source_count", "{n} resultado(s)", n=len(items or []))
        self._refill()

    def _deadline(self, token: int, chosen: list[Any]) -> None:
        if token != self._token or not self.winfo_exists():
            return
        for src in chosen:
            if src.id not in self._by_source and not self._report.get(src.id, "").startswith(_t("extcompat.source_error", "erro: {e}", e="")):
                self._report[src.id] = _t("extcompat.source_timeout", "sem resposta a tempo")
        self._refill()

    def _refill(self) -> None:
        self._results = [item for s in self._sources for item in self._by_source.get(s.id, [])]
        self._list.delete(0, "end")
        for item in self._results:
            label = next((s.label for s in self._sources if s.id == item.source), item.source)
            stars = f"  ({item.downloads:,})" if item.downloads else ""
            self._list.insert("end", f"[{label}] {item.title} {item.version}{stars}  -  {item.description[:70]}")
        self._render_status()

    def _render_status(self) -> None:
        parts = [f"{next((s.label for s in self._sources if s.id == sid), sid)}: {text}" for sid, text in self._report.items()]
        hint = _t("extcompat.results_hint", "Duplo clique para instalar.") if self._results else ""
        self._status.configure(text="\n".join([*parts, hint]).strip())

    # --- instalação ----------------------------------------------------------------------------

    def _install(self) -> None:
        sel = self._list.curselection()
        if not sel or self._busy:
            return
        item = self._results[sel[0]]
        src = next(s for s in self._sources if s.id == item.source)
        if self._code is not None and self._code.state.enabled and not messagebox.askokcancel(
            _t("extcode.download_title", "Antes de baixar"),
            _t(
                "extcode.download_warning",
                "{id} é código de terceiros e, com a execução de código ligada, você poderá executá-lo.\n\n"
                "Audite-o ANTES de baixar: leia o repositório, as dependências e o histórico do autor.\n"
                "Página: {page}\n\nBaixar mesmo assim?",
                id=item.title, page=item.page or "-",
            ),
            parent=self,
        ):
            return
        self._busy = True
        token = self._token
        self._status.configure(text=_t("extcompat.downloading", "Baixando {id}...", id=item.title))

        def work() -> Extension:
            archive = src.download(item)
            try:
                return self._store.install(archive)
            finally:
                archive.unlink(missing_ok=True)
                with contextlib.suppress(OSError):
                    archive.parent.rmdir()

        def done(ext: Extension | None, error: Exception | None) -> None:
            self._busy = False
            if token != self._token or not self.winfo_exists():
                return
            self._on_done(ext, error)
            if error is None:
                self.destroy()
            else:
                self._status.configure(text=str(error))

        _run_bg(self, work, done)
        self.after(self.INSTALL_DEADLINE_MS, lambda: self._install_deadline(token))

    def _install_deadline(self, token: int) -> None:
        if token == self._token and self._busy and self.winfo_exists():
            self._busy = False
            self._status.configure(text=_t("extcompat.install_timeout", "O download demorou demais; tente de novo."))


def open_dialog(
    parent: tk.Misc, tmgr: Any, store: ExtensionStore, runtime: ExtensionRuntime, app: Any = None, code: Any = None
) -> ExtCompatDialog:
    return ExtCompatDialog(parent, tmgr, store, runtime, app, code)
