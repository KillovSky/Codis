"""Script pessoal de inicialização e comandos de apoio a quem escreve plugins.

O arquivo ``~/.codis/startup.py`` roda depois que os plugins carregam, com um objeto
``api`` (a mesma :class:`PluginAPI` dos plugins) no escopo. Serve para ajustes pessoais
pequenos demais para virar um plugin.
"""

from __future__ import annotations

import ast
import logging
import time
from pathlib import Path
from typing import Any

from src.constants import CONFIG_DIR, PLUGINS_DIR
from src.plugins.api import PluginAPI
from src.plugins.registry import CommandInfo
from src.workspace_state import is_restricted

logger = logging.getLogger("Codis")

STARTUP_FILE = CONFIG_DIR / "startup.py"
OWNER = "plugins"

# O script roda na thread da interface, durante a abertura do app: acima disso vale avisar.
SLOW_SCRIPT_MS = 250

TEMPLATE = '''"""Script de inicialização do Codis.

Roda uma vez por sessão, depois que os plugins carregam. O objeto ``api`` é o mesmo
que os plugins recebem em ``activate``. Salvar este arquivo no editor o recarrega.

Se você já passou uma tarde ajustando este arquivo em vez de programar, o Codis entende.
"""

# Exemplos (descomente para usar):
#
# api.on("before_save", lambda path: api.show_message(f"Salvando {path.name}"))
#
# api.register_command("meu.ola", "Dizer olá", lambda: api.show_message("Olá!"))
# api.add_keybinding("<Control-Alt-o>", "meu.ola")
'''


def run(app: Any) -> None:
    """Registra os comandos de apoio e executa o script do usuário, se existir."""
    _register_commands(app)
    _watch_saves(app)
    run_startup_script(app)


def run_startup_script(app: Any, *, interactive: bool = False) -> None:
    """(Re)executa ``startup.py``, desfazendo antes o que a execução anterior registrou.

    Um arquivo sem código (só comentários e docstring, como o modelo recém-criado) nem
    chega a criar a ``PluginAPI``. Com ``interactive`` o erro aparece numa janela; na
    abertura do app ele só vai para o log, para um script quebrado não travar o início.
    """
    previous = getattr(app, "_startup_api", None)
    if previous is not None:
        previous._teardown()
        app._startup_api = None
    try:
        source = STARTUP_FILE.read_text("utf-8")
    except FileNotFoundError:
        return
    except OSError as exc:
        logger.warning("Não foi possível ler startup.py: %s", exc)
        return
    try:
        code = compile(source, str(STARTUP_FILE), "exec")
        if not _has_statements(source):
            return
    except SyntaxError as exc:
        _report_failure(app, interactive, f"{exc.msg} (linha {exc.lineno})")
        return

    api = PluginAPI(app, "startup")
    app._startup_api = api
    started = time.perf_counter()
    try:
        exec(code, {"api": api, "__name__": "codis_startup"})
    except Exception as exc:
        logger.warning("startup.py falhou: %s", exc, exc_info=True)
        api._teardown()
        app._startup_api = None
        _report_failure(app, interactive, f"{type(exc).__name__}: {exc}")
        return
    elapsed_ms = (time.perf_counter() - started) * 1000
    if elapsed_ms > SLOW_SCRIPT_MS:
        logger.warning("startup.py levou %.0f ms; isso atrasa a abertura do Codis.", elapsed_ms)


def _has_statements(source: str) -> bool:
    """``True`` se o script tem algo além de comentários e da docstring de abertura."""
    body = ast.parse(source).body
    if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]
    return bool(body)


def _report_failure(app: Any, interactive: bool, detail: str) -> None:
    logger.warning("startup.py não foi executado: %s", detail)
    if interactive:
        PluginAPI(app, OWNER).show_error("Script de inicialização", detail)


def _register_commands(app: Any) -> None:
    api = PluginAPI(app, OWNER)
    app._plugins_api = api
    table = app._commands

    def reg(cmd_id: str, label: str, handler: Any, doc: str) -> None:
        table.register(
            CommandInfo(id=cmd_id, label=label, handler=handler, owner=OWNER, doc=doc, category="Plugins")
        )

    reg("plugins.open_startup", "Abrir script de inicialização", lambda: _open_startup(app),
        "Abre ~/.codis/startup.py, criando-o com um modelo se ainda não existir.")
    reg("plugins.reload_startup", "Recarregar script de inicialização",
        lambda: run_startup_script(app, interactive=True), "Executa startup.py de novo.")
    reg("plugins.describe_command", "Descrever comando…", lambda: _describe(app, api),
        "Mostra dono, atalhos e documentação de um comando.")
    reg("plugins.eval", "Avaliar expressão…", lambda: _evaluate(app, api),
        "Avalia uma expressão Python com 'api' no escopo e mostra o resultado.")


def _open_startup(app: Any) -> None:
    if not STARTUP_FILE.exists():
        STARTUP_FILE.parent.mkdir(parents=True, exist_ok=True)
        STARTUP_FILE.write_text(TEMPLATE, "utf-8")
    app.open_file(STARTUP_FILE)


def _describe(app: Any, api: PluginAPI) -> None:
    cmd_id = api.ask_input("Descrever comando", "Id do comando (ex.: plugins.eval):")
    if not cmd_id:
        return
    info = api.describe_command(cmd_id.strip())
    if info is None:
        api.show_warning("Descrever comando", f"Não há comando com o id '{cmd_id}'.")
        return
    lines = [
        f"{info['label']}  ({info['id']})",
        f"Origem: {info['owner']}",
        f"Atalhos: {', '.join(info['keys']) or '(nenhum)'}",
        f"Disponível agora: {'sim' if info['available'] else 'não'}",
    ]
    if info["wrappers"]:
        lines.append("Acoplado por: " + ", ".join(f"{o or 'app'} ({k})" for k, o in info["wrappers"]))
    if info["doc"]:
        lines += ["", info["doc"]]
    api.show_info("Descrever comando", "\n".join(lines))


def _evaluate(app: Any, api: PluginAPI) -> None:
    if is_restricted():
        api.show_warning("Avaliar expressão", "Indisponível em workspace restrito.")
        return
    expr = api.ask_input("Avaliar expressão", "Expressão Python (use 'api'):")
    if not expr:
        return
    try:
        result = eval(expr, {"api": api})
    except Exception as exc:
        api.show_error("Avaliar expressão", f"{type(exc).__name__}: {exc}")
        return
    api.show_info("Resultado", repr(result))


def _watch_saves(app: Any) -> None:
    """Recarrega o plugin (ou o script) quando o arquivo dele é salvo no editor."""
    startup_path = STARTUP_FILE.resolve()
    plugins_root = PLUGINS_DIR.resolve()

    def after_save(path: Path) -> None:
        if path is None or not app._cfg.get("plugin_reload_on_save", True):
            return
        path = Path(path).resolve()
        if path == startup_path:
            run_startup_script(app, interactive=True)
            return
        try:
            rel = path.relative_to(plugins_root)
        except ValueError:
            return
        plugin_id = rel.parts[0].removesuffix(".py").removesuffix(".zip")
        loader = app._plugin_loader
        if plugin_id in loader.all_plugin_ids() and plugin_id not in loader._disabled:
            ok = loader.reload(plugin_id)
            logger.info("Plugin '%s' recarregado após salvar: %s", plugin_id, "ok" if ok else "falhou")

    app._plugin_hooks.add("after_save", after_save, owner=OWNER)
