"""Codis - API pública de plugins: PluginManifest, PluginAPI e utilitários de suporte.

Fornece os tipos e classes usados por plugins para interagir com o editor:
:class:`OutputChannel`, :class:`PluginStorage`, :class:`ProgressHandle`,
:class:`PluginLogger` e a classe principal :class:`PluginAPI`.
"""

from __future__ import annotations

import contextlib
import json
import logging
import re
import threading
import time
import tkinter as tk
import zipfile
from dataclasses import dataclass, field, fields
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog
from typing import Any

from src.constants import (
    CONFIG_DIR,
    EXT_LANG,
    LANG_COMMENT,
    LANG_KEYWORDS,
    LANG_LABEL,
    LANG_META,
)
from src.i18n import I18n, _t
from src.plugins.registry import CommandInfo, Extension, call_flexible
from src.plugins.safety import (
    plugin_sources,
    scan_source,
)
from src.syntax.patterns import LANG_RE, _pat
from src.theme.base import THEME_ORDER, THEMES
from src.theme.manager import _patch_theme

logger = logging.getLogger("Codis")
_MISSING = object()


@dataclass
class PluginManifest:
    """Metadados completos de um plugin Codis."""

    name: str
    version: str = "1.0.0"
    author: str = ""
    description: str = ""
    homepage: str = ""
    repository: str = ""
    icon: str = "🔌"
    api_version: str = "4.0"
    tags: list[str] = field(default_factory=list)
    license: str = ""
    category: str = "Geral"
    min_codis: str = "1.0.0"
    trusted: bool = False
    readme: str = ""
    keywords: list[str] = field(default_factory=list)
    capabilities: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    engines: dict[str, str] = field(default_factory=dict)
    changelog: str = ""
    funding: str = ""
    preview: bool = False
    isolated: bool = False


_PRIVATE_KEY = re.compile(r"(token|secret|password|passwd|api[_-]?key|credential|private[_-]?key)", re.I)
_PROTECTED_KEYS = frozenset({"updater_url"})


def _is_private_key(key: str) -> bool:
    """Chaves que guardam credenciais não são visíveis para plugins."""
    return bool(_PRIVATE_KEY.search(key))


def _is_protected_key(key: str) -> bool:
    """Chaves que definem a política de segurança de plugins e atualizações."""
    return key in _PROTECTED_KEYS or key.startswith("plugin_")


def _glob_match(posix_path: str, pattern: str) -> bool:
    """Casa ``posix_path`` com um glob em que ``**`` atravessa pastas."""
    regex = ""
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if pattern.startswith("**/", i):
            regex += "(?:.*/)?"
            i += 3
            continue
        if pattern.startswith("**", i):
            regex += ".*"
            i += 2
            continue
        if ch == "*":
            regex += "[^/]*"
        elif ch == "?":
            regex += "[^/]"
        else:
            regex += re.escape(ch)
        i += 1
    return re.fullmatch(regex, posix_path) is not None


def run_on_ui(app: Any, fn: Any) -> None:
    """Executa ``fn`` na thread da interface; se já estiver nela, chama direto."""
    if threading.current_thread() is threading.main_thread():
        fn()
        return
    root = getattr(app, "_root", None)
    if root is not None:
        with contextlib.suppress(tk.TclError, RuntimeError):
            root.after(0, fn)


class OutputChannel:
    """Canal de saída com buffer, visível no painel Output do Codis."""

    def __init__(self, name: str, app: Any) -> None:
        """Cria um canal de saída nomeado.

        Args:
            name: Nome do canal no seletor do painel Output.
            app: Instância de ``CodisApp``.
        """
        self._nome = name
        self._app = app
        self._linhas: list[str] = []
        self._lock = threading.Lock()

    @property
    def name(self) -> str:
        """Nome do canal."""
        return self._nome

    def _panel(self) -> Any | None:
        return getattr(self._app, "_output_panel", None)

    def append(self, text: str, level: str = "info") -> None:
        """Adiciona texto ao canal; cada linha vira uma entrada."""
        lines = text.splitlines() or [""]
        with self._lock:
            self._linhas.extend(lines)
        level = "warn" if level == "warning" else level

        def _write() -> None:
            panel = self._panel()
            if panel is not None and hasattr(panel, "write"):
                for line in lines:
                    panel.write(line, channel=self._nome, level=level)

        run_on_ui(self._app, _write)

    def appendLine(self, text: str) -> None:
        """Adiciona exatamente uma linha."""
        self.append(text)

    def clear(self) -> None:
        """Limpa o canal."""
        with self._lock:
            self._linhas.clear()

        def _clear() -> None:
            panel = self._panel()
            if panel is not None and hasattr(panel, "clear_channel"):
                panel.clear_channel(self._nome)

        run_on_ui(self._app, _clear)

    def show(self) -> None:
        """Mostra este canal no painel Output."""

        def _show() -> None:
            panel = self._panel()
            if panel is not None and hasattr(panel, "show_channel"):
                panel.show_channel(self._nome)
            show_panel = getattr(self._app, "_show_panel", None)
            if callable(show_panel):
                show_panel("output")

        run_on_ui(self._app, _show)

    def get_all(self) -> str:
        """Todo o texto do canal."""
        with self._lock:
            return "\n".join(self._linhas)


_SAFE_ID = re.compile(r"[^\w.\-]+")


class PluginStorage:
    """Armazenamento chave-valor persistente por plugin.

    Fica em ``CONFIG_DIR/plugin_data/<plugin_id>.json``. As gravações são agrupadas
    (500 ms) e feitas em arquivo temporário, para não deixar JSON pela metade.
    """

    def __init__(self, plugin_id: str) -> None:
        """Carrega os dados do plugin.

        Args:
            plugin_id: Id do plugin; define o nome do arquivo.
        """
        self._plugin_id = plugin_id
        safe = _SAFE_ID.sub("_", plugin_id) or "plugin"
        self._caminho = CONFIG_DIR / "plugin_data" / f"{safe}.json"
        self._dados: dict[str, Any] = self._carregar()
        self._sujo = False
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None

    def get(self, key: str, default: Any = None) -> Any:
        """Valor guardado em ``key``, ou ``default`` se não existir."""
        with self._lock:
            return self._dados.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Guarda ``value`` em ``key`` e agenda a gravação."""
        with self._lock:
            self._dados[key] = value
            self._sujo = True
        self._agendar_flush()

    def delete(self, key: str) -> None:
        """Remove ``key``."""
        with self._lock:
            self._dados.pop(key, None)
            self._sujo = True
        self._agendar_flush()

    def keys(self) -> list[str]:
        """Chaves guardadas."""
        with self._lock:
            return list(self._dados.keys())

    def clear(self) -> None:
        """Remove tudo e agenda a gravação."""
        with self._lock:
            self._dados.clear()
            self._sujo = True
        self._agendar_flush()

    def flush(self) -> None:
        """Grava no disco agora, sem esperar o intervalo."""
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            if not self._sujo:
                return
            try:
                self._caminho.parent.mkdir(parents=True, exist_ok=True)
                tmp = self._caminho.with_suffix(".tmp")
                tmp.write_text(json.dumps(self._dados, indent=2, ensure_ascii=False), "utf-8")
                tmp.replace(self._caminho)
                self._sujo = False
            except (OSError, ValueError, TypeError) as exc:
                logger.warning("PluginStorage[%s]: flush falhou: %s", self._plugin_id, exc)

    def _carregar(self) -> dict[str, Any]:
        """Dados do arquivo; ``{}`` se ele não existir ou estiver inválido."""
        try:
            if self._caminho.exists():
                data = json.loads(self._caminho.read_text("utf-8"))
                if isinstance(data, dict):
                    return data
        except (OSError, ValueError) as exc:
            logger.warning("PluginStorage[%s]: falha ao carregar: %s", self._plugin_id, exc)
        return {}

    def _agendar_flush(self) -> None:
        """Reinicia o intervalo de 500 ms para a próxima gravação."""
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
            self._timer = threading.Timer(0.5, self.flush)
            self._timer.daemon = True
            self._timer.start()


class ProgressHandle:
    """Gerenciador de contexto para reportar progresso longo na status bar."""

    def __init__(self, title: str, app: Any, cancelavel: bool = False) -> None:
        """Cria um handle de progresso vinculado à status bar do app.

        Args:
            title:    Texto exibido na status bar durante a operação.
            app:       Instância de ``CodisApp`` com acesso à ``_status`` bar.
            cancelavel: Se ``True``, sinaliza que a operação pode ser cancelada.
        """
        self._titulo = title
        self._app = app
        self._cancelado = False
        self._ativo = False

    def __enter__(self) -> ProgressHandle:
        """Inicia o indicador de progresso na status bar."""
        self._ativo = True
        self._reportar(0, self._titulo)
        return self

    def __exit__(self, *_: Any) -> None:
        """Encerra o indicador e limpa a status bar."""
        self._ativo = False
        self._ocultar()

    def report(self, porcentagem: int, message: str = "") -> None:
        """Atualiza a status bar com a porcentagem e mensagem de progresso.

        Args:
            porcentagem: Valor de 0 a 100 indicando o progresso.
            message:    Texto descritivo; usa o título do handle se omitido.
        """
        if self._ativo:
            self._reportar(porcentagem, message or self._titulo)

    @property
    def is_cancelled(self) -> bool:
        """Retorna ``True`` se :meth:`cancel` foi chamado."""
        return self._cancelado

    def cancel(self) -> None:
        """Sinaliza que a operação foi cancelada (consultável via :attr:`is_cancelled`)."""
        self._cancelado = True

    def _reportar(self, pct: int, msg: str) -> None:
        with contextlib.suppress(tk.TclError):
            status = getattr(self._app, "_status", None)
            if status:
                status.notify(f"⏳ {msg} ({pct}%)", duration=0, level="info")

    def _ocultar(self) -> None:
        with contextlib.suppress(tk.TclError):
            status = getattr(self._app, "_status", None)
            if status:
                status.notify("", duration=1, level="info")


class PluginLogger:
    """Logger estruturado com escopo por plugin, espelhado no OutputChannel."""

    def __init__(self, plugin_id: str, canal: OutputChannel | None = None) -> None:
        """Cria um logger com namespace ``Codis.plugin.<plugin_id>``.

        Args:
            plugin_id: ID do plugin; define o namespace do logger.
            canal:     Canal de output opcional para espelhar as mensagens.
        """
        self._log = logging.getLogger(f"Codis.plugin.{plugin_id}")
        self._canal = canal

    def debug(self, msg: str, *args: Any) -> None:
        """Registra mensagem de nível DEBUG no logger do plugin."""
        self._log.debug(msg, *args)

    def info(self, msg: str, *args: Any) -> None:
        """Registra mensagem de nível INFO e espelha no OutputChannel, se configurado."""
        self._log.info(msg, *args)
        if self._canal:
            self._canal.appendLine(f"[INFO] {msg % args if args else msg}")

    def warning(self, msg: str, *args: Any) -> None:
        """Registra mensagem de nível WARNING e espelha no OutputChannel, se configurado."""
        self._log.warning(msg, *args)
        if self._canal:
            self._canal.appendLine(f"[AVISO] {msg % args if args else msg}")

    def error(self, msg: str, *args: Any) -> None:
        """Registra mensagem de nível ERROR e espelha no OutputChannel, se configurado."""
        self._log.error(msg, *args)
        if self._canal:
            self._canal.appendLine(f"[ERRO] {msg % args if args else msg}")

    def exception(self, msg: str, *args: Any) -> None:
        """Registra exceção com traceback e espelha no OutputChannel, se configurado."""
        self._log.exception(msg, *args)
        if self._canal:
            self._canal.appendLine(f"[EXCEÇÃO] {msg % args if args else msg}")


class PluginAPI:
    """Interface entre um plugin e o Codis.

    Cada plugin recebe a sua instância em ``activate(api)``. Tudo o que registrar por ela
    é desfeito na desativação (``_teardown``), sem deixar nada para trás.

    Início rápido
    -------------
    ::

        # ~/.codis/plugins/meu_plugin/plugin.py
        from src.plugins.api import PluginManifest

        MANIFEST = PluginManifest(
            name="Meu Plugin",
            version="1.0.0",
            author="Você",
            description="Faz algo incrível.",
            icon="",
            tags=["produtividade"],
        )

        def activate(api):
            api.register_command("meu_plugin.ola", "Dizer Olá",
                                 lambda: api.show_message("Olá!"))
            api.add_keybinding("<Control-shift-h>", "meu_plugin.ola")

        def deactivate():
            pass  # limpeza feita automaticamente pela API

    Superfície da API
    -----------------
    Temas            register_theme
    Comandos         register_command, run_command, wrap_command, list_commands,
                     describe_command, register_toggle, is_toggle_on
    Linguagens       register_language, register_formatter,
                     register_code_action_provider, register_symbol_provider
    Sidebar          add_sidebar_panel
    Status bar       add_status_item, update_status_item, remove_status_item
    Atalhos          add_keybinding / bind_key
    Menus            add_menu_item, add_context_menu_item
    Calha e hints    add_gutter_icon, add_inlay_hint
    Realces          add_highlight, remove_highlight
    Eventos          on, on_lang, once, off, emit
    Editor           get_active_editor, get_all_editors, get_text, set_text,
                     insert_at_cursor, get_selection, replace_selection,
                     get_cursor_position, set_cursor_position, get_line,
                     get_line_count, get_active_file, get_active_lang,
                     open_file, save_file, get_visible_range, scroll_to_line
    UI               show_message, show_error, show_info, show_warning,
                     ask_input, ask_yesno, ask_choice, open_file_dialog,
                     open_files_dialog, save_file_dialog, ask_directory,
                     with_progress
    i18n             extend_i18n, t
    Config           get_config, set_config, watch_config, migrate_config,
                     add_settings_section
    Workspace        get_workspace_folder, get_workspace_files, find_files
    Storage          get_storage
    Output           create_output_channel
    Logger           get_logger
    IPC              get_plugin, require, call_plugin
    Clipboard        read_clipboard, write_clipboard
    Timers           set_timeout, set_interval, clear_timer, debounce, throttle
    """

    CORE_EVENTS: frozenset[str] = frozenset(
        {
            "file_open",
            "file_save",
            "file_close",
            "text_change",
            "cursor_move",
            "theme_change",
            "lang_change",
            "app_ready",
            "app_exit",
            "before_save",
            "after_save",
            "before_format",
            "after_format",
            "lint_complete",
            "git_commit",
            "tab_change",
            "workspace_set",
            "workspace_close",
            "plugin_loaded",
            "plugin_unloaded",
        }
    )

    def __init__(self, app: Any, plugin_id: str = "") -> None:
        """Cria a API de um plugin.

        Args:
            app: Instância do ``CodisApp``.
            plugin_id: Id do plugin dono desta API. Tudo o que for registrado por ela é
                desfeito em ``_teardown``.
        """
        self._app = app
        self._plugin_id = plugin_id
        self._t = _t

        self._undo: list[Any] = []
        self._timers: dict[int, threading.Timer] = {}
        self._interval_stops: dict[int, threading.Event] = {}
        self._timer_counter: int = 0
        self._key_counter: int = 0
        self._lock = threading.Lock()
        self._cleanup_hooks: list[Any] = []
        self._output_channels: dict[str, OutputChannel] = {}
        self._storage: PluginStorage | None = None
        self._config_watchers: list[tuple[str, Any]] = []

    # Infra

    def _register_cleanup(self, fn: Any) -> None:
        self._cleanup_hooks.append(fn)

    def _remember(self, undo: Any) -> None:
        """Guarda como desfazer um registro; ``_teardown`` executa na ordem inversa."""
        self._undo.append(undo)

    def _hooks_table(self) -> Any:
        return self._app._plugin_hooks

    def _commands_table(self) -> Any:
        return self._app._commands

    def _extensions_table(self) -> Any:
        return self._app._extensions

    def _teardown(self) -> None:
        """Desfaz tudo o que este plugin registrou. Chamado pelo loader ao desativar."""
        with self._lock:
            for timer in self._timers.values():
                timer.cancel()
            for stop in self._interval_stops.values():
                stop.set()
            self._timers.clear()
            self._interval_stops.clear()
        for fn in reversed(self._undo):
            try:
                fn()
            except Exception as exc:
                logger.warning("Plugin %s: não foi possível desfazer um registro: %s", self._plugin_id, exc)
        self._undo.clear()
        for table, method in (
            ("_plugin_hooks", "remove_owner"),
            ("_commands", "remove_owner"),
            ("_extensions", "remove_owner"),
        ):
            with contextlib.suppress(Exception):
                getattr(getattr(self._app, table), method)(self._plugin_id)
        for fn in self._cleanup_hooks:
            try:
                fn()
            except Exception as exc:
                logger.warning("Plugin %s: limpeza falhou: %s", self._plugin_id, exc)
        self._cleanup_hooks.clear()
        if self._storage is not None:
            with contextlib.suppress(Exception):
                self._storage.flush()

    # Temas

    def register_theme(self, theme_id: Any, theme: Any = None) -> None:
        """Registra um tema de cores.

        Aceita ``register_theme("id", Theme(...))`` ou ``register_theme(Theme(...))``
        (o id é então ``theme.name``). Registrar de novo o mesmo id atualiza o tema.
        """
        if theme is None:
            theme, theme_id = theme_id, getattr(theme_id, "name", "")
        if not theme_id:
            raise ValueError("register_theme: informe um id para o tema")
        _patch_theme(theme)
        previous = THEMES.get(theme_id)
        was_listed = theme_id in THEME_ORDER
        THEMES[theme_id] = theme
        if not was_listed:
            THEME_ORDER.append(theme_id)

        def undo() -> None:
            if THEMES.get(theme_id) is theme:
                if previous is not None:
                    THEMES[theme_id] = previous
                else:
                    THEMES.pop(theme_id, None)
            if not was_listed and theme_id in THEME_ORDER:
                THEME_ORDER.remove(theme_id)

        self._remember(undo)

    # Comandos

    def register_command(
        self,
        cmd_id: str,
        label: str,
        handler: Any,
        category: str = "Plugin",
        *,
        when: Any | None = None,
        doc: str = "",
    ) -> None:
        """Registra um comando na paleta de comandos.

        ``cmd_id``   : id único com ponto (``meu_plugin.rodar``).
        ``label``    : texto da paleta.
        ``handler``  : função chamada ao executar; pode declarar os argumentos que quiser
                       receber de ``run_command``.
        ``category`` : prefixo na paleta.
        ``when``     : predicado; com ele falso, o comando some da paleta e não executa.
        ``doc``      : descrição exibida por ``describe_command``.
        """
        table = self._commands_table()
        table.register(
            CommandInfo(
                id=cmd_id,
                label=label,
                handler=handler,
                owner=self._plugin_id,
                doc=doc or (getattr(handler, "__doc__", "") or "").strip(),
                category=category,
                when=when,
            )
        )
        self._remember(lambda: table.unregister(cmd_id, self._plugin_id))

    def run_command(self, cmd_id: str, *args: Any, **kwargs: Any) -> Any:
        """Executa um comando (do núcleo ou de outro plugin) passando pelos ``wrap_command``."""
        return self._commands_table().run(cmd_id, *args, **kwargs)

    def wrap_command(self, cmd_id: str, *, before: Any = None, after: Any = None,
                     around: Any = None, priority: int = 0) -> None:
        """Acopla comportamento a um comando existente sem alterá-lo.

        ``before(*args)``         : roda antes; devolver ``False`` cancela o comando.
        ``after(resultado, *args)``: roda depois, com o resultado.
        ``around(proximo, *args)``: recebe ``proximo`` para chamar (ou não) o original.

        Vale para comandos executados por ``run_command``, pela paleta e por atalhos de
        plugin. O acoplamento é desfeito quando o plugin é desativado.
        """
        table = self._commands_table()
        for kind, fn in (("before", before), ("around", around), ("after", after)):
            if fn is not None:
                self._remember(table.wrap(cmd_id, kind, fn, owner=self._plugin_id, priority=priority))

    def list_commands(self) -> list[dict[str, Any]]:
        """Comandos disponíveis agora, com rótulo, dono, atalhos e documentação."""
        table = self._commands_table()
        return [d for c in table.all(only_available=True) if (d := table.describe(c.id))]

    def describe_command(self, cmd_id: str) -> dict[str, Any] | None:
        """Informações de um comando (rótulo, dono, atalhos, documentação), ou ``None``."""
        return self._commands_table().describe(cmd_id)

    def register_toggle(
        self,
        toggle_id: str,
        label: str,
        on_enable: Any,
        on_disable: Any = None,
        *,
        default: bool = False,
        doc: str = "",
    ) -> None:
        """Registra um recurso que o usuário liga e desliga, com o estado guardado entre sessões.

        Cria o comando ``<plugin>.<toggle_id>.toggle`` na paleta. ``on_enable`` roda ao
        ligar (e na ativação do plugin, se o estado salvo for ligado); ``on_disable``, ao
        desligar. Use ``is_toggle_on`` para consultar.
        """
        storage = self.get_storage()
        key = f"__toggle__{toggle_id}"
        state = {"on": bool(storage.get(key, default))}

        def _apply(value: bool) -> None:
            state["on"] = value
            storage.set(key, value)
            fn = on_enable if value else on_disable
            if fn is not None:
                call_flexible(fn)

        def _toggle() -> None:
            _apply(not state["on"])
            self.show_message(f"{label}: {'ligado' if state['on'] else 'desligado'}")

        self._toggles = getattr(self, "_toggles", {})
        self._toggles[toggle_id] = state
        self.register_command(
            f"{self._plugin_id or 'plugin'}.{toggle_id}.toggle",
            label,
            _toggle,
            doc=doc,
        )
        if state["on"] and on_enable is not None:
            call_flexible(on_enable)
        if on_disable is not None:
            self._register_cleanup(lambda: state["on"] and call_flexible(on_disable))

    def is_toggle_on(self, toggle_id: str) -> bool:
        """``True`` se o recurso registrado com ``register_toggle`` está ligado."""
        return bool(getattr(self, "_toggles", {}).get(toggle_id, {}).get("on", False))

    # Linguagens

    def register_language(
        self,
        lang_id: str,
        patterns: list[tuple[str, str]] | None = None,
        keywords: list[str] | None = None,
        label: str | None = None,
        extensions: list[str] | None = None,
        comment: str | None = None,
        comment_block: tuple[str, str] | None = None,
        *,
        indent_rules: dict[str, Any] | None = None,
        bracket_pairs: list[tuple[str, str]] | None = None,
        lsp_command: str | None = None,
    ) -> None:
        """Registra uma linguagem.

        ``lang_id``      : identificador único.
        ``patterns``     : lista de ``(tag, regex)`` para o realce.
        ``keywords``     : palavras reservadas.
        ``label``        : nome no seletor de linguagem.
        ``extensions``   : extensões (com ponto) para detecção automática.
        ``comment``      : prefixo de comentário de linha.
        ``comment_block``, ``indent_rules``, ``bracket_pairs``, ``lsp_command``: metadados
        guardados em ``LANG_META`` e consultáveis com ``get_language_meta``.
        """
        saved: list[tuple[dict, str, Any]] = []

        def _set(table: dict, key: str, value: Any) -> None:
            saved.append((table, key, table.get(key, _MISSING)))
            table[key] = value

        if patterns:
            _set(LANG_RE, lang_id, _pat(patterns))
        if keywords:
            _set(LANG_KEYWORDS, lang_id, keywords)
        if label:
            _set(LANG_LABEL, lang_id, label)
        for ext in extensions or []:
            _set(EXT_LANG, ext.lower(), lang_id)
        if comment:
            _set(LANG_COMMENT, lang_id, comment)
        meta = {
            k: v
            for k, v in (
                ("comment_block", comment_block),
                ("indent_rules", indent_rules),
                ("bracket_pairs", bracket_pairs),
                ("lsp_command", lsp_command),
            )
            if v
        }
        if meta:
            _set(LANG_META, lang_id, meta)

        def undo() -> None:
            for table, key, old in reversed(saved):
                if old is _MISSING:
                    table.pop(key, None)
                else:
                    table[key] = old

        self._remember(undo)

    @staticmethod
    def get_language_meta(lang_id: str) -> dict[str, Any]:
        """Metadados registrados para ``lang_id`` (cópia; vazio se não houver)."""
        return dict(LANG_META.get(lang_id, {}))

    def _add_extension(self, kind: str, key: str, fn: Any, **extra: Any) -> None:
        table = self._extensions_table()
        ext = Extension(kind=kind, key=key, fn=fn, owner=self._plugin_id, **extra)
        table.add(ext)
        self._remember(lambda: table.remove(ext))

    def register_formatter(self, lang_id: str, formatter: Any, *, priority: int = 0) -> None:
        """Registra um formatador: ``formatter(texto) -> texto`` (levante exceção se falhar).

        Entre vários formatadores da mesma linguagem, o de maior ``priority`` é tentado
        primeiro; se falhar, o próximo.
        """
        self._add_extension("formatter", lang_id, formatter, priority=priority)

    def register_code_action_provider(self, lang_id: str, provider: Any) -> None:
        """Registra um provedor de correções rápidas.

        ``provider(texto, linha, col) -> list[dict]``, cada dict com ``title`` e
        ``command`` (id de comando) e, opcionalmente, ``arguments``.
        """
        self._add_extension("code_action", lang_id, provider)

    def register_symbol_provider(self, lang_id: str, provider: Any) -> None:
        """Registra um provedor de símbolos para o esboço.

        ``provider(texto) -> list[dict]`` com ``name``, ``kind``, ``line`` e ``children``.
        """
        self._add_extension("symbols", lang_id, provider)

    # Interface

    def add_sidebar_panel(
        self,
        panel_id: str,
        icon: str,
        factory: Any,
        tooltip: str = "",
        *,
        title: str = "",
        position: str = "bottom",
    ) -> None:
        """Adiciona um painel à barra de atividades.

        ``factory(parent) -> tk.Widget`` constrói o widget. ``title`` serve de dica quando
        ``tooltip`` está vazio; ``position`` é aceito por compatibilidade e não muda nada.
        """
        del position
        app = self._app
        if hasattr(app, "_register_plugin_panel"):
            app._register_plugin_panel(panel_id, icon, factory, tooltip or title)
            self._remember(lambda: app._unregister_plugin_panel(panel_id))

    def add_status_item(
        self,
        item_id: str,
        text_fn: Any,
        click_fn: Any | None = None,
        side: str = "right",
        *,
        tooltip: str = "",
        priority: int = 0,
    ) -> None:
        """Adiciona um item à barra de status.

        ``text_fn()`` devolve o texto (reavaliado periodicamente e em ``update_status_item``).
        ``click_fn()`` roda ao clicar. ``side``: ``"left"`` ou ``"right"``. ``priority``:
        maior fica mais perto da borda.
        """
        status = self._status_bar()
        if status is not None and hasattr(status, "add_plugin_item"):
            status.add_plugin_item(item_id, text_fn, click_fn, side, tooltip=tooltip, priority=priority)
            self._remember(lambda: self.remove_status_item(item_id))

    def _status_bar(self) -> Any | None:
        return getattr(self._app, "_status", None)

    def update_status_item(self, item_id: str) -> None:
        """Reavalia o texto de um item da barra de status."""
        status = self._status_bar()
        if status is not None and hasattr(status, "refresh_item"):
            status.refresh_item(item_id)

    def remove_status_item(self, item_id: str) -> None:
        """Remove um item da barra de status."""
        status = self._status_bar()
        if status is not None and hasattr(status, "remove_plugin_item"):
            status.remove_plugin_item(item_id)

    def add_keybinding(
        self,
        key_combo: str,
        cmd_id_or_fn: str | Any,
        *,
        when: Any | None = None,
    ) -> None:
        """Vincula um atalho a um id de comando ou a uma função.

        ``key_combo``: sequência do Tkinter, ex. ``"<Control-Shift-H>"``.
        ``when``     : predicado; com ele falso, o atalho passa adiante para outros vínculos.
        """
        if isinstance(cmd_id_or_fn, str):
            cmd_id = cmd_id_or_fn
        else:
            self._key_counter += 1
            cmd_id = f"{self._plugin_id or 'plugin'}.__atalho{self._key_counter}"
            table = self._commands_table()
            table.register(
                CommandInfo(id=cmd_id, label=cmd_id, handler=cmd_id_or_fn, owner=self._plugin_id, category="")
            )
            self._remember(lambda: table.unregister(cmd_id, self._plugin_id))
        app = self._app
        if hasattr(app, "_bind_key"):
            app._bind_key(key_combo, cmd_id, when)
            self._commands_table().add_key(cmd_id, key_combo)
            self._remember(lambda: app._unbind_key(key_combo, cmd_id))

    bind_key = add_keybinding

    def add_menu_item(
        self,
        menu_path: str,
        label: str,
        handler: Any,
        *,
        accelerator: str = "",
        before: str = "",
        after: str = "",
    ) -> None:
        """Adiciona um item ao menu Plugins (ou a um submenu dele: ``"Plugins/Meu Plugin"``).

        ``accelerator``: texto de atalho exibido ao lado do item. ``before`` e ``after``
        são aceitos por compatibilidade; o item entra no fim do menu.
        """
        del before, after
        app = self._app
        if hasattr(app, "_add_plugin_menu_item"):
            app._add_plugin_menu_item(menu_path, label, handler, accelerator)
            self._remember(lambda: app._remove_plugin_menu_item(menu_path, label))

    def add_context_menu_item(
        self,
        context: str,
        label: str,
        handler: Any,
        *,
        when: Any | None = None,
    ) -> None:
        """Adiciona um item a um menu de contexto.

        ``context``: ``"editor"`` ou ``"file_tree"``. ``handler`` recebe o alvo do clique
        (o caminho, na árvore); no editor não recebe nada.
        ``when`` é avaliado a cada abertura do menu.
        """
        self._add_extension("context_menu", context, handler, label=label, when=when)

    def register_decorator(self, name: str, factory: Any) -> None:
        """Obsoleto: nunca teve efeito. Use ``add_highlight`` ou ``add_inlay_hint``."""
        del factory
        logger.warning("Plugin %s: register_decorator('%s') é obsoleto e não faz nada.", self._plugin_id, name)

    def add_gutter_icon(
        self,
        line: int,
        icon: str,
        tooltip: str = "",
        on_click: Any | None = None,
    ) -> None:
        """Adiciona um ícone na calha do editor ativo (linha base 1).

        Depende de suporte do editor, que ainda não existe: por ora a chamada não tem efeito.
        """
        pane = self.get_active_editor()
        if pane is not None and hasattr(pane, "add_gutter_icon"):
            pane.add_gutter_icon(line, icon, tooltip, on_click, owner=self._plugin_id)
            self._remember(lambda: pane.remove_plugin_marks(self._plugin_id))

    def add_inlay_hint(
        self,
        line: int,
        col: int,
        text: str,
        *,
        fg: str = "#888888",
    ) -> None:
        """Adiciona um texto fantasma após ``(line, col)`` do editor ativo.

        Depende de suporte do editor, que ainda não existe: por ora a chamada não tem efeito.
        """
        pane = self.get_active_editor()
        if pane is not None and hasattr(pane, "add_inlay_hint"):
            pane.add_inlay_hint(line, col, text, fg=fg, owner=self._plugin_id)
            self._remember(lambda: pane.remove_plugin_marks(self._plugin_id))

    def add_highlight(
        self,
        line_start: int,
        col_start: int,
        line_end: int,
        col_end: int,
        tag: str = "plugin_highlight",
        *,
        bg: str = "#ffff00",
        fg: str = "",
    ) -> None:
        """Realça uma região do editor ativo."""
        pane = self.get_active_editor()
        if pane:
            with contextlib.suppress(tk.TclError):
                kw: dict[str, str] = {"background": bg}
                if fg:
                    kw["foreground"] = fg
                pane.text.tag_configure(tag, **kw)
                pane.text.tag_add(tag, f"{line_start}.{col_start}", f"{line_end}.{col_end}")

    def remove_highlight(self, tag: str = "plugin_highlight") -> None:
        """Remove o realce de ``tag`` no editor ativo."""
        pane = self.get_active_editor()
        if pane:
            with contextlib.suppress(tk.TclError):
                pane.text.tag_remove(tag, "1.0", "end")

    # Eventos

    def on(self, event: str, handler: Any, *, priority: int = 0, lang: str = "") -> None:
        """Assina um evento do editor ou de outro plugin.

        Eventos do núcleo: ``CORE_EVENTS``. Eventos de plugins usam nomes com namespace
        (``"meu_plugin.pronto"``). Maior ``priority`` roda primeiro. O handler declara só
        os argumentos que quer receber. Em ``before_save`` e ``before_format``, devolver
        ``False`` cancela a ação. Com ``lang``, só roda para essa linguagem.
        """
        table = self._hooks_table()
        table.add(event, handler, priority=priority, owner=self._plugin_id, lang=lang)
        self._remember(lambda: table.remove(event, handler))

    def on_lang(self, lang: str, handler: Any, *, event: str = "file_open") -> None:
        """Roda ``handler`` quando um arquivo de ``lang`` é aberto (ou, com ``event``, no evento dado)."""
        self.on(event, handler, lang=lang)
        if event == "file_open":
            self.on("lang_change", handler, lang=lang)

    def once(self, event: str, handler: Any) -> None:
        """Assina um evento exatamente uma vez."""
        fired = [False]

        def _wrapper(*args: Any, **kwargs: Any) -> Any:
            if fired[0]:
                return None
            fired[0] = True
            self.off(event, _wrapper)
            return call_flexible(handler, *args, **kwargs)

        self.on(event, _wrapper)

    def off(self, event: str, handler: Any) -> None:
        """Cancela a assinatura de ``handler`` em ``event``."""
        self._hooks_table().remove(event, handler)

    def emit(self, event: str, *args: Any, **kwargs: Any) -> None:
        """Dispara um evento próprio. Use nomes com namespace: ``"meu_plugin.dados_prontos"``."""
        self._hooks_table().fire(event, *args, **kwargs)

    def require(self, plugin_id: str) -> Any:
        """Devolve o módulo de outro plugin ativo, ou levanta ``LookupError`` se não houver."""
        mod = self.get_plugin(plugin_id)
        if mod is None:
            raise LookupError(f"O plugin '{plugin_id}' não está ativo.")
        return mod


    def get_active_editor(self) -> Any | None:
        """Retorna o EditorPane ativo, ou None."""
        with contextlib.suppress(tk.TclError):
            if hasattr(self._app, "_e"):
                return self._app._e()
        return getattr(self._app, "_active_pane", None)

    def get_all_editors(self) -> list[Any]:
        """Retorna a lista de todos os painéis de editor abertos."""
        return list(getattr(self._app, "_editors", []))

    def get_text(self) -> str:
        """Retorna o texto completo do editor ativo."""
        pane = self.get_active_editor()
        if pane:
            with contextlib.suppress(tk.TclError):
                return pane.text.get("1.0", "end-1c")
        return ""

    def set_text(self, text: str) -> None:
        """Substitui todo o conteúdo do editor ativo pelo texto fornecido."""
        pane = self.get_active_editor()
        if pane:
            with contextlib.suppress(tk.TclError):
                pane.text.delete("1.0", "end")
                pane.text.insert("1.0", text)

    def insert_at_cursor(self, text: str) -> None:
        """Insere texto na posição atual do cursor."""
        pane = self.get_active_editor()
        if pane:
            with contextlib.suppress(tk.TclError):
                pane.text.insert(tk.INSERT, text)

    def get_selection(self) -> str:
        """Retorna o texto selecionado (string vazia se não houver seleção)."""
        pane = self.get_active_editor()
        if pane:
            with contextlib.suppress(tk.TclError):
                return pane.text.get(tk.SEL_FIRST, tk.SEL_LAST)
        return ""

    def replace_selection(self, text: str) -> None:
        """Substitui a seleção atual pelo texto informado."""
        pane = self.get_active_editor()
        if pane:
            with contextlib.suppress(tk.TclError, Exception):
                pane.text.delete(tk.SEL_FIRST, tk.SEL_LAST)
                pane.text.insert(tk.INSERT, text)

    def get_cursor_position(self) -> tuple[int, int]:
        """Retorna (linha, coluna) do cursor (linha base 1, coluna base 0)."""
        pane = self.get_active_editor()
        if pane:
            with contextlib.suppress(tk.TclError):
                idx = pane.text.index(tk.INSERT)
                ln, col = map(int, idx.split("."))
                return ln, col
        return (1, 0)

    def set_cursor_position(self, line: int, col: int = 0) -> None:
        """Move o cursor para (linha, coluna)."""
        pane = self.get_active_editor()
        if pane:
            with contextlib.suppress(tk.TclError):
                pane.text.mark_set(tk.INSERT, f"{line}.{col}")
                pane.text.see(tk.INSERT)

    def get_line(self, line: int) -> str:
        """Retorna o texto da linha ``line`` (base 1) no editor ativo."""
        pane = self.get_active_editor()
        if pane:
            with contextlib.suppress(tk.TclError):
                return pane.text.get(f"{line}.0", f"{line}.end")
        return ""

    def get_line_count(self) -> int:
        """Retorna o total de linhas do editor ativo."""
        pane = self.get_active_editor()
        if pane:
            with contextlib.suppress(tk.TclError):
                return int(pane.text.index("end-1c").split(".")[0])
        return 0

    def get_active_file(self) -> Path | None:
        """Retorna o Path do arquivo ativo, ou None."""
        pane = self.get_active_editor()
        return getattr(pane, "path", None) if pane else None

    def get_active_lang(self) -> str:
        """Retorna o ID de linguagem do editor ativo (ex: ``"python"``)."""
        pane = self.get_active_editor()
        return getattr(pane, "lang", "text") if pane else "text"

    def open_file(self, path: str | Path) -> None:
        """Solicita ao Codis que abra um arquivo em nova aba."""
        with contextlib.suppress(tk.TclError):
            if hasattr(self._app, "_open_file"):
                self._app._open_file(Path(path))

    def save_file(self) -> None:
        """Salva o arquivo ativo."""
        with contextlib.suppress(tk.TclError):
            if hasattr(self._app, "_save"):
                self._app._save()

    def get_visible_range(self) -> tuple[int, int]:
        """Retorna (primeira_linha_visível, última_linha_visível) no editor ativo."""
        pane = self.get_active_editor()
        if pane:
            with contextlib.suppress(tk.TclError):
                top = pane.text.index("@0,0")
                base = pane.text.index(f"@0,{pane.text.winfo_height()}")
                return int(top.split(".")[0]), int(base.split(".")[0])
        return (1, 1)

    def scroll_to_line(self, line: int) -> None:
        """Rola o editor ativo até a linha ``line`` ficar visível."""
        pane = self.get_active_editor()
        if pane:
            with contextlib.suppress(tk.TclError):
                pane.text.see(f"{line}.0")

    def show_message(
        self,
        message: str,
        duration: int = 3000,
        *,
        level: str = "info",
    ) -> None:
        """
        Exibe notificação transitória na status bar.

        ``duration``: tempo em ms antes de desaparecer (0 = permanente).
        ``level``   : ``"info"`` | ``"warning"`` | ``"error"``.
        """
        status = getattr(self._app, "_status", None)
        if status:
            with contextlib.suppress(tk.TclError):
                status.notify(message, duration=duration, level=level)

    @staticmethod
    def show_error(title: str, message: str) -> None:
        """Exibe diálogo modal de erro."""
        messagebox.showerror(title, message)

    @staticmethod
    def show_info(title: str, message: str) -> None:
        """Exibe diálogo modal informativo."""
        messagebox.showinfo(title, message)

    @staticmethod
    def show_warning(title: str, message: str) -> None:
        """Exibe diálogo modal de aviso."""
        messagebox.showwarning(title, message)

    def ask_input(
        self,
        prompt: str,
        title: str = "Input",
        *,
        initial: str = "",
    ) -> str | None:
        """Diálogo de entrada de texto. Retorna string ou None."""
        return simpledialog.askstring(title, prompt, initialvalue=initial)

    @staticmethod
    def ask_yesno(question: str, title: str = "Confirmar") -> bool:
        """Diálogo sim/não. Retorna True se o usuário clicou Sim."""
        return bool(messagebox.askyesno(title, question))

    def ask_choice(
        self,
        title: str,
        prompt: str,
        choices: list[str],
    ) -> str | None:
        """
        Diálogo de escolha. Retorna o item selecionado ou None.

        Usa seletor nativo da aplicação quando disponível;
        caso contrário faz fallback para entrada de texto.
        """
        with contextlib.suppress(tk.TclError):
            if hasattr(self._app, "_show_choice_dialog"):
                return self._app._show_choice_dialog(title, prompt, choices)
        options = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(choices))
        raw = simpledialog.askstring(
            title, f"{prompt}\n\n{options}\n\nDigite o número ou name:"
        )
        if raw is None:
            return None
        raw = raw.strip()
        if raw.isdigit():
            idx = int(raw) - 1
            return choices[idx] if 0 <= idx < len(choices) else None
        return raw if raw in choices else None

    @staticmethod
    def open_file_dialog(**kwargs: Any) -> Path | None:
        """Diálogo de abrir arquivo. Retorna Path ou None."""
        p = filedialog.askopenfilename(**kwargs)
        return Path(p) if p else None

    @staticmethod
    def open_files_dialog(**kwargs: Any) -> list[Path]:
        """Diálogo de abrir múltiplos arquivos. Retorna lista de Path."""
        paths = filedialog.askopenfilenames(**kwargs)
        return [Path(p) for p in paths] if paths else []

    @staticmethod
    def save_file_dialog(**kwargs: Any) -> Path | None:
        """Diálogo de salvar arquivo. Retorna Path ou None."""
        p = filedialog.asksaveasfilename(**kwargs)
        return Path(p) if p else None

    @staticmethod
    def ask_directory(**kwargs: Any) -> Path | None:
        """Diálogo de selecionar pasta. Retorna Path ou None."""
        p = filedialog.askdirectory(**kwargs)
        return Path(p) if p else None

    def with_progress(self, title: str, cancelavel: bool = False) -> ProgressHandle:
        """Retorna gerenciador de contexto que exibe indicador de progresso."""
        return ProgressHandle(title, self._app, cancelavel=cancelavel)

    @staticmethod
    def extend_i18n(locale: str, translations: dict[str, str], label: str = "") -> None:
        """
        Adiciona traduções para um locale.

        ``locale``  : tag BCP-47 (ex: ``"pt-BR"``, ``"tl"``, ``"ja"``).
        ``translations``: ``{chave: string_traduzida}``.
        ``label``   : nome legível exibido no seletor de idioma da UI
                      (ex: ``"Tagalog (Filipino)"``). Quando omitido, usa
                      o valor da chave ``"lang.name"`` nas translations,
                      ou o próprio código do locale.

        Se o locale ainda não existir, ele é automaticamente adicionado
        à lista de idiomas disponíveis no Settings.
        """
        I18n.get_instance().extend(locale, translations, label=label)

    @staticmethod
    def t(key: str, **kwargs: Any) -> str:
        """Traduz ``key`` no locale atual."""
        return _t(key, **kwargs)

    def get_config(self, key: str, default: Any = None) -> Any:
        """Lê um valor de configuração. Chaves com credenciais não são expostas a plugins."""
        if _is_private_key(key):
            return default
        return self._app._cfg.get(key, default)

    def set_config(self, key: str, value: Any) -> None:
        """Grava um valor de configuração e persiste no disco.

        Raises:
            PermissionError: a chave guarda credenciais ou controla a segurança dos plugins.
        """
        if _is_private_key(key) or _is_protected_key(key):
            raise PermissionError(f"Plugins não podem alterar a configuração '{key}'.")
        self._app._cfg.set(key, value)
        self._app._cfg.save()

    def watch_config(self, key: str, callback: Any) -> None:
        """Chama ``callback(novo_valor)`` quando ``key`` mudar. Cancelado ao desativar o plugin."""
        if _is_private_key(key):
            return
        cfg = self._app._cfg
        cfg.on_change(key, callback)
        self._config_watchers.append((key, callback))
        self._remember(lambda: cfg.off_change(key, callback))

    def migrate_config(self, migrations: dict[str, str]) -> None:
        """
        Renomeia chaves de configuração.

        ``migrations``: ``{chave_antiga: chave_nova}``.
        Útil quando o plugin é atualizado e suas chaves de config mudam.
        """
        for chave_antiga, chave_nova in migrations.items():
            _AUSENTE = object()
            value = self._app._cfg.get(chave_antiga, _AUSENTE)
            if value is not _AUSENTE:
                self._app._cfg.set(chave_nova, value)
                with contextlib.suppress(tk.TclError):
                    self._app._cfg._data.pop(chave_antiga, None)
        self._app._cfg.save()

    def add_settings_section(
        self,
        category: str,
        settings: list[Any],
    ) -> None:
        """
        Adiciona seção de configurações do plugin no painel de Settings.

        Cada entrada pode ser dict ou tupla de 8 campos:
        ``(key, label, desc, kind, default, opts, type_hint, example)``

        ``kind``: ``toggle`` | ``combo`` | ``slider`` | ``text`` | ``number`` | ``path``

        Forma dict (recomendada)::

            api.add_settings_section("Meu Plugin", [
                {
                    "key":         "meu_plugin.timeout",
                    "label":       "Timeout (segundos)",
                    "description": "Tempo máximo de espera.",
                    "kind":        "number",
                    "default":     30,
                },
            ])
        """
        from src.ui.settings_editor import SettingsEditor

        schema = SettingsEditor._EXTRA_SCHEMA
        added: list[tuple] = []
        for raw in settings:
            if isinstance(raw, dict):
                entry: tuple = (
                    raw.get("key", ""),
                    f"{category} \u203a " + raw.get("label", ""),
                    raw.get("description", raw.get("desc", "")),
                    raw.get("kind", raw.get("type", "text")),
                    raw.get("default"),
                    raw.get("opts", raw.get("choices")),
                    raw.get("type_hint"),
                    raw.get("example"),
                )
            else:
                entry = tuple(raw)
            if len(entry) < 4:
                continue
            padded = entry + (None,) * (8 - len(entry))
            if any(item[0] == padded[0] for item in schema):
                schema[:] = [item for item in schema if item[0] != padded[0]]
            schema.append(padded)
            added.append(padded)
            key, default = padded[0], padded[4]
            if key and default is not None and self._app._cfg.get(key, _MISSING) is _MISSING:
                self._app._cfg._data.setdefault(key, default)

        def undo() -> None:
            schema[:] = [item for item in schema if item not in added]

        self._remember(undo)

    def get_workspace_folder(self) -> Path | None:
        """Retorna a pasta raiz do workspace atual, ou None."""
        return getattr(self._app, "_workspace", None)

    _SKIP_DIRS = frozenset({".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".idea"})

    def get_workspace_files(
        self,
        pattern: str = "**/*",
        *,
        exclude: list[str] | None = None,
        max_results: int = 5000,
    ) -> list[Path]:
        """Arquivos do workspace que casam com o glob ``pattern``.

        ``exclude``: globs a ignorar (``["**/dist/**"]``). Pastas como ``.git`` e
        ``node_modules`` são sempre puladas, a menos que o próprio ``pattern`` as cite.
        """
        root = self.get_workspace_folder()
        if root is None:
            return []
        return self._glob_files(Path(root), pattern, exclude or [], max_results)

    def _glob_files(self, root: Path, pattern: str, exclude: list[str], limit: int) -> list[Path]:
        if Path(pattern).is_absolute() or ".." in Path(pattern).parts:
            raise ValueError("O padrão deve ficar dentro da pasta de busca.")
        explicit = any(part in self._SKIP_DIRS for part in Path(pattern).parts)
        out: list[Path] = []
        for p in root.glob(pattern):
            rel = p.relative_to(root)
            if not explicit and any(part in self._SKIP_DIRS for part in rel.parts[:-1]):
                continue
            if not p.is_file():
                continue
            posix = rel.as_posix()
            if any(_glob_match(posix, ex) for ex in exclude):
                continue
            out.append(p)
            if len(out) >= limit:
                break
        return out

    def find_files(
        self,
        pattern: str,
        *,
        root: Path | None = None,
        max_results: int = 1000,
    ) -> list[Path]:
        """Encontra arquivos por glob sob ``root`` (padrão: o workspace)."""
        base = root or self.get_workspace_folder()
        if base is None:
            return []
        return self._glob_files(Path(base), pattern, [], max_results)

    def get_storage(self) -> PluginStorage:
        """
        Retorna armazenamento persistente chave-valor para este plugin.

        Criado sob demanda; descarregado automaticamente na desativação.
        """
        if self._storage is None:
            self._storage = PluginStorage(self._plugin_id or "unknown")
        return self._storage

    def create_output_channel(self, name: str) -> OutputChannel:
        """Cria (ou recupera) um canal de saída nomeado, visível no painel Output."""
        if name not in self._output_channels:
            self._output_channels[name] = OutputChannel(name, self._app)
            panel = getattr(self._app, "_output_panel", None)
            if panel is not None and hasattr(panel, "add_channel"):
                run_on_ui(self._app, lambda: panel.add_channel(name))
        return self._output_channels[name]

    def get_logger(self, *, with_channel: bool = True) -> PluginLogger:
        """Logger do plugin; com ``with_channel`` (padrão) também escreve no canal do plugin."""
        canal: OutputChannel | None = None
        if with_channel and self._plugin_id:
            canal = self.create_output_channel(self._plugin_id)
        return PluginLogger(self._plugin_id or "plugin", canal)

    def get_plugin(self, plugin_id: str) -> Any | None:
        """
        Retorna o módulo de outro plugin carregado, ou None.

        Use para comunicação entre plugins. Prefira ``call_plugin``
        para uma fronteira de API mais segura.
        """
        loader = getattr(self._app, "_plugin_loader", None)
        if loader:
            with contextlib.suppress(tk.TclError):
                return loader.plugins.get(plugin_id)
        return None

    def call_plugin(
        self,
        plugin_id: str,
        method: str,
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Chama ``method`` de outro plugin ativo; ``None`` se o plugin ou o método não existir."""
        mod = self.get_plugin(plugin_id)
        if mod is None:
            return None
        fn = getattr(mod, method, None)
        if callable(fn):
            return fn(*args, **kwargs)
        return None

    def _clipboard_root(self) -> Any:
        return getattr(self._app, "_root", None) or self._app

    def read_clipboard(self) -> str:
        """Texto atual da área de transferência (vazio se não houver texto)."""
        try:
            return self._clipboard_root().clipboard_get()
        except (tk.TclError, AttributeError):
            return ""

    def write_clipboard(self, text: str) -> None:
        """Define o texto da área de transferência."""
        root = self._clipboard_root()
        with contextlib.suppress(tk.TclError, AttributeError):
            root.clipboard_clear()
            root.clipboard_append(text)

    def _call_on_ui(self, fn: Any) -> None:
        """Roda ``fn`` na thread da interface; o erro de um plugin é registrado, não propagado."""

        def _run() -> None:
            try:
                fn()
            except Exception as exc:
                logger.warning("Plugin %s: erro em timer: %s", self._plugin_id, exc)

        run_on_ui(self._app, _run)

    def set_timeout(self, delay_ms: int, fn: Any) -> int:
        """
        Chama ``fn()`` uma vez após ``delay_ms`` milissegundos.

        Retorna um handle para uso em ``clear_timer()``.
        """
        with self._lock:
            self._timer_counter += 1
            handle = self._timer_counter

        def _disparar() -> None:
            with self._lock:
                self._timers.pop(handle, None)
            self._call_on_ui(fn)

        timer = threading.Timer(delay_ms / 1000.0, _disparar)
        timer.daemon = True
        with self._lock:
            self._timers[handle] = timer
        timer.start()
        return handle

    def set_interval(self, interval_ms: int, fn: Any) -> int:
        """
        Chama ``fn()`` repetidamente a cada ``interval_ms`` milissegundos.

        Retorna um handle para uso em ``clear_timer()``.
        Para automaticamente quando o plugin é desativado.
        """
        with self._lock:
            self._timer_counter += 1
            handle = self._timer_counter
        parado = threading.Event()
        with self._lock:
            self._interval_stops[handle] = parado

        def _loop() -> None:
            if parado.is_set():
                return
            self._call_on_ui(fn)
            if not parado.is_set():
                t = threading.Timer(interval_ms / 1000.0, _loop)
                t.daemon = True
                with self._lock:
                    self._timers[handle] = t
                t.start()

        timer = threading.Timer(interval_ms / 1000.0, _loop)
        timer.daemon = True
        with self._lock:
            self._timers[handle] = timer
        self._register_cleanup(parado.set)
        timer.start()
        return handle

    def clear_timer(self, handle: int) -> None:
        """Cancela um timer criado com ``set_timeout`` ou ``set_interval``."""
        with self._lock:
            timer = self._timers.pop(handle, None)
            stop = self._interval_stops.pop(handle, None)
        if stop is not None:
            stop.set()  # vale também quando chamado de dentro do próprio callback do intervalo
        if timer is not None:
            timer.cancel()

    def debounce(self, delay_ms: int, fn: Any) -> Any:
        """
        Retorna versão debounced de ``fn``.

        Chamadas repetidas dentro de ``delay_ms`` ms reiniciam o timer;
        ``fn`` só é chamada uma vez após a última chamada.
        """
        state: dict[str, Any] = {"handle": None}
        lock = threading.Lock()

        def _debounced(*args: Any, **kwargs: Any) -> None:
            with lock:
                if state["handle"] is not None:
                    self.clear_timer(state["handle"])

                def _disparar() -> None:
                    with lock:
                        state["handle"] = None
                    fn(*args, **kwargs)

                state["handle"] = self.set_timeout(delay_ms, _disparar)

        return _debounced

    @staticmethod
    def throttle(interval_ms: int, fn: Any) -> Any:
        """
        Retorna versão throttled de ``fn``.

        ``fn`` é chamada no máximo uma vez a cada ``interval_ms`` ms,
        com os argumentos mais recentes.
        """
        ultima: dict[str, float] = {"t": 0.0}

        def _throttled(*args: Any, **kwargs: Any) -> None:
            agora = time.monotonic()
            if agora - ultima["t"] >= interval_ms / 1000.0:
                ultima["t"] = agora
                fn(*args, **kwargs)

        return _throttled


_TRUSTED_PLUGINS_FILE: Path = CONFIG_DIR / "trusted_plugins.json"


def _load_trusted_plugins() -> dict[str, str]:
    """Carrega o mapa de plugins confiáveis (plugin_id -> sha256 do código-fonte).

    Formato: ``{"trusted": {"meu_plugin": "<sha256>", ...}}``.
    """
    with contextlib.suppress(OSError, ValueError):
        if _TRUSTED_PLUGINS_FILE.exists():
            data = json.loads(_TRUSTED_PLUGINS_FILE.read_text("utf-8"))
            raw = data.get("trusted", {})
            if isinstance(raw, dict):
                return dict(raw)
    return {}


def _save_trusted_plugins(trusted: dict[str, str]) -> None:
    """Grava o mapa de plugins confiáveis (plugin_id -> sha256) sem deixar arquivo pela metade."""
    with contextlib.suppress(OSError):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        tmp = _TRUSTED_PLUGINS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"trusted": dict(sorted(trusted.items()))}, indent=2), "utf-8")
        tmp.replace(_TRUSTED_PLUGINS_FILE)


def _sandbox_check_imports(source: str) -> tuple[list[str], list[str]]:
    """Analisa o código de um plugin.

    Retorna ``(bloqueados, avisos)``. Em ``bloqueados`` entram imports proibidos e
    chamadas dinâmicas (``eval``, ``exec``, ``__import__``...); em ``avisos``, imports
    que só merecem atenção. É uma verificação estática, não uma sandbox.
    """
    found = scan_source(source)
    return found.flagged, found.warned


def _get_plugin_source(path: Path) -> str:
    """Código do ponto de entrada do plugin (``plugin.py``, ``__init__.py`` ou o próprio ``.py``)."""
    files = plugin_sources(path)
    if not files:
        return ""
    if path.suffix == ".py" and path.is_file():
        return next(iter(files.values()))
    for wanted in ("plugin.py", "__init__.py"):
        for name in sorted(files, key=len):
            if name == wanted or name.endswith("/" + wanted):
                return files[name]
    return ""


def _normalize_manifest(manifest: Any) -> PluginManifest:
    """
    Converte qualquer representação de manifesto para PluginManifest.

    Aceita: None, PluginManifest, dict, SimpleNamespace ou objeto com __dict__.
    """
    if manifest is None:
        return PluginManifest(name="")
    if isinstance(manifest, PluginManifest):
        return manifest
    chaves_validas = {f.name for f in fields(PluginManifest)}
    if isinstance(manifest, dict):
        filtrado = {k: v for k, v in manifest.items() if k in chaves_validas}
        return PluginManifest(**filtrado)
    if hasattr(manifest, "__dict__"):
        filtrado = {k: v for k, v in vars(
            manifest).items() if k in chaves_validas}
        return PluginManifest(**filtrado)
    return PluginManifest(name=str(manifest))


def _get_plugin_readme(path: Path | None, mod: Any = None) -> str:
    """
    Retorna o README do plugin em Markdown.

    Prioridade:
      1. ``MANIFEST.readme`` inline
      2. README.md / README.rst ao lado do arquivo ou dentro do ZIP
      3. Gerado a partir dos campos do MANIFEST (fallback)
    """
    if mod is not None:
        manifest = getattr(mod, "MANIFEST", None)
        if manifest and getattr(manifest, "readme", ""):
            return manifest.readme

    nomes_readme = [
        "README.md",
        "readme.md",
        "README.rst",
        "README.txt",
        "readme.txt",
        "README",
    ]

    if path is not None:
        if path.is_dir():
            for name in nomes_readme:
                f = path / name
                if f.exists():
                    with contextlib.suppress(OSError):
                        return f.read_text("utf-8", errors="replace")
        elif path.suffix == ".zip":
            with contextlib.suppress(tk.TclError), zipfile.ZipFile(path) as zf:
                for name in nomes_readme:
                    if name in zf.namelist():
                        return zf.read(name).decode("utf-8", errors="replace")
        elif path.suffix == ".py":
            for name in nomes_readme:
                f = path.parent / name
                if f.exists():
                    with contextlib.suppress(OSError):
                        return f.read_text("utf-8", errors="replace")

    if mod is not None:
        manifest = _normalize_manifest(getattr(mod, "MANIFEST", None))
        if manifest:
            lines = [f"# {manifest.name}"]
            if manifest.version:
                lines.append(f"**Versão:** {manifest.version}")
            if manifest.author:
                lines.append(f"**Autor:** {manifest.author}")
            if manifest.description:
                lines.append(f"\n{manifest.description}")
            if manifest.tags:
                lines.append("\n**Tags:** " + ", ".join(manifest.tags))
            if manifest.homepage:
                lines.append(f"\n[Homepage]({manifest.homepage})")
            if manifest.changelog:
                lines.append(f"\n---\n\n## Changelog\n\n{manifest.changelog}")
            return "\n\n".join(lines)
    return "*(Sem documentação disponível)*"
