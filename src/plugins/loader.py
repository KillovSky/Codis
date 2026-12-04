"""Codis - PluginLoader.

Descobre, valida, carrega e descarrega plugins (``.py``, ``.zip`` ou pasta com
``plugin.py``). Cada plugin recebe a sua própria instância de :class:`PluginAPI`,
que é desfeita por completo quando o plugin é desativado.
"""

from __future__ import annotations

import contextlib
import importlib.util
import logging
import shutil
import sys
import traceback
import types
import zipfile
from pathlib import Path
from typing import Any

from src.constants import APP_VERSION, PLUGINS_DIR
from src.i18n import _t
from src.plugins.api import (
    PluginAPI,
    PluginManifest,
    _get_plugin_readme,
    _get_plugin_source,
    _load_trusted_plugins,
    _normalize_manifest,
    _save_trusted_plugins,
)
from src.plugins.safety import (
    UnsafeArchiveError,
    compat_problem,
    extract_zip,
    fingerprint,
    read_manifest_static,
    scan_plugin,
)

logger = logging.getLogger("Codis")

PLUGIN_API_VERSION = "4.0"


def _is_inside(path: Path, root: Path) -> bool:
    """Indica se ``path``, já resolvido, está dentro de ``root`` (ou é o próprio ``root``)."""
    return path == root or root in path.parents


def plugin_id_of(path: Path) -> str:
    """Id do plugin: nome da pasta, ou o nome do arquivo sem extensão."""
    return path.name if path.is_dir() else path.stem


class PluginLoader:
    """Carrega plugins e mantém o estado de cada um.

    Interface do plugin::

        MANIFEST = PluginManifest(name="...", version="...", ...)
        def activate(api: PluginAPI) -> None: ...
        def deactivate() -> None: ...

    Antes de executar qualquer código, o loader lê o manifesto sem importar o módulo,
    confere a compatibilidade e analisa todos os arquivos Python do plugin. A confiança
    fica ligada ao hash do plugin inteiro: mudou qualquer arquivo, a análise é refeita.
    """

    def __init__(self, app_api: PluginAPI) -> None:
        self._app_api = app_api
        self._t = _t
        self._loaded: dict[str, Any] = {}
        self._apis: dict[str, PluginAPI] = {}
        self._errors: dict[str, str] = {}
        self._active: set[str] = set()
        self._disabled: set[str] = set()
        self._paths: dict[str, Path] = {}
        self._trusted: dict[str, str] = _load_trusted_plugins()
        self._proc_mgr: Any | None = None
        self._loading: list[str] = []

    # Descoberta

    def _discover(self) -> list[Path]:
        """Plugins instalados: pastas com ``plugin.py`` primeiro, depois ``.zip`` e ``.py``."""
        PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
        found: list[Path] = []
        seen: set[str] = set()
        for entry in sorted(PLUGINS_DIR.iterdir(), key=lambda p: (not p.is_dir(), p.name)):
            if entry.name.startswith(("_", ".")):
                continue
            pid = plugin_id_of(entry)
            if pid in seen:
                continue
            if (entry.is_dir() and (entry / "plugin.py").exists()) or entry.suffix in (".zip", ".py"):
                found.append(entry)
                seen.add(pid)
        return found

    def load_all(self) -> None:
        """Carrega todos os plugins instalados, respeitando as dependências entre eles."""
        for path in self._discover():
            if plugin_id_of(path) not in self._loaded:
                self._load_one(path)

    def _static_manifest(self, path: Path) -> PluginManifest:
        """Manifesto lido da fonte, sem executar o plugin."""
        data = read_manifest_static(_get_plugin_source(path))
        manifest = _normalize_manifest(data) if data else PluginManifest(name="")
        if not manifest.name:
            manifest.name = plugin_id_of(path)
        return manifest

    # Carga

    def _fail(self, plugin_id: str, message: str) -> bool:
        self._errors[plugin_id] = message
        logger.warning("Plugin %s: %s", plugin_id, message)
        return False

    def _load_one(self, path: Path) -> bool:
        """Valida, carrega e ativa o plugin em ``path``. Retorna ``True`` se ficou ativo."""
        plugin_id = plugin_id_of(path)
        if plugin_id in self._loaded:
            return True
        if plugin_id in self._disabled:
            return False
        if plugin_id in self._loading:
            return self._fail(plugin_id, "Dependência circular: " + " -> ".join([*self._loading, plugin_id]))

        self._loading.append(plugin_id)
        try:
            return self._load_checked(path, plugin_id)
        finally:
            self._loading.remove(plugin_id)

    def _load_checked(self, path: Path, plugin_id: str) -> bool:
        manifest = self._static_manifest(path)

        problem = compat_problem(manifest, APP_VERSION, PLUGIN_API_VERSION)
        if problem:
            return self._fail(plugin_id, f"Plugin '{plugin_id}' {problem}.")

        for dep in manifest.dependencies:
            dep_id = str(dep).strip()
            if not dep_id or dep_id in self._loaded:
                continue
            dep_path = self._descobrir_caminho(dep_id)
            if dep_path is None or not self._load_one(dep_path):
                return self._fail(plugin_id, f"Depende do plugin '{dep_id}', que não pôde ser carregado.")

        digest = fingerprint(path)
        if digest is None or self._trusted.get(plugin_id) != digest:
            findings = scan_plugin(path)
            if findings.flagged:
                return self._fail(
                    plugin_id,
                    f"Plugin '{plugin_id}' recusado: {', '.join(findings.flagged)}. "
                    "Instale-o pelo painel de Plugins para revisar e aceitar.",
                )

        app = getattr(self._app_api, "_app", None)
        if app is None:
            # Gerenciador de plugins aberto fora do editor (tela inicial): não há app para
            # o plugin usar, então ele fica instalado e é ativado quando o editor abrir.
            return True
        cfg = getattr(app, "_cfg", None)
        isolate = bool(manifest.isolated and (cfg.get("plugin_isolation", True) if cfg else True))

        plugin_api: PluginAPI | None = None
        try:
            entry, search = self._resolve_entry(path, plugin_id)
            if isolate:
                mod: Any = types.SimpleNamespace(MANIFEST=manifest, _isolated_process=True, _entry=entry)
                if not self._start_isolated(plugin_id, entry):
                    return self._fail(plugin_id, "Não foi possível iniciar o processo isolado do plugin.")
            else:
                mod = self._exec_module(entry, search, plugin_id)
                plugin_api = PluginAPI(app, plugin_id)
                if hasattr(mod, "activate"):
                    mod.activate(plugin_api)
            mod._enabled = True
            mod._plugin_path = path
            if plugin_api is not None:
                mod._plugin_api = plugin_api
                self._apis[plugin_id] = plugin_api
        except Exception:
            err = traceback.format_exc()
            if plugin_api is not None:
                with contextlib.suppress(Exception):
                    plugin_api._teardown()
            self._drop_modules(plugin_id)
            self._apis.pop(plugin_id, None)
            return self._fail(plugin_id, err)

        self._loaded[plugin_id] = mod
        self._paths[plugin_id] = path
        self._active.add(plugin_id)
        self._errors.pop(plugin_id, None)
        if digest is not None and self._trusted.get(plugin_id) != digest:
            self._trusted[plugin_id] = digest
            _save_trusted_plugins(self._trusted)
        logger.info("Plugin carregado: %s", manifest.name or plugin_id)
        self._emit_event("plugin_loaded", plugin_id)
        return True

    def _emit_event(self, event: str, *args: Any) -> None:
        """Avisa os handlers de ``event``; erro de um handler não afeta o plugin nem os outros."""
        try:
            hooks = self._app_api._app._plugin_hooks
            fire = getattr(hooks, "fire", None)
            if fire is not None:
                fire(event, *args)
            else:
                for handler in list(hooks.get(event, [])):
                    handler(*args)
        except Exception as exc:
            logger.warning("Handler de '%s' falhou: %s", event, exc)

    def _start_isolated(self, plugin_id: str, entry: Path) -> bool:
        from src.plugins.process_runner import IsolatedPluginManager

        if self._proc_mgr is None:
            app = self._app_api._app
            self._proc_mgr = IsolatedPluginManager(app, cfg=getattr(app, "_cfg", None))
        if not self._proc_mgr.launch(plugin_id, entry):
            return False
        self._forward_events(plugin_id)
        return True

    def _forward_events(self, plugin_id: str) -> None:
        """Entrega os eventos do núcleo ao plugin isolado como ``on_<evento>(dados)``."""
        hooks = self._app_api._app._plugin_hooks
        manager = self._proc_mgr

        def make(event: str) -> Any:
            def forward(*args: Any) -> None:
                manager.send_event(plugin_id, event, {"args": [str(a) for a in args]})

            return forward

        for event in sorted(PluginAPI.CORE_EVENTS):
            hooks.add(event, make(event), owner=plugin_id)

    def _stop_isolated(self, plugin_id: str) -> None:
        with contextlib.suppress(Exception):
            self._app_api._app._plugin_hooks.remove_owner(plugin_id)
        if self._proc_mgr is not None:
            with contextlib.suppress(Exception):
                self._proc_mgr.shutdown(plugin_id)

    def _resolve_entry(self, path: Path, plugin_id: str) -> tuple[Path, list[str] | None]:
        """Arquivo de entrada e pasta de busca de submódulos. ZIPs são extraídos antes."""
        if path.suffix == ".py" and path.is_file():
            return path, None
        folder = path
        if path.suffix == ".zip":
            folder = self._extract(path)
        entry = folder / "plugin.py"
        if not entry.exists():
            raise ImportError(f"plugin.py não encontrado em {path.name}")
        return entry, [str(folder)]

    @staticmethod
    def _extract(path: Path) -> Path:
        """Extrai o ZIP ao lado dele, substituindo a extração anterior só se a nova der certo."""
        if not zipfile.is_zipfile(path):
            raise ImportError(f"Arquivo inválido ou corrompido: {path.name}")
        dest = path.parent / path.stem
        staging = path.parent / f"_{path.stem}.novo"
        shutil.rmtree(staging, ignore_errors=True)
        try:
            with zipfile.ZipFile(path) as zf:
                extract_zip(zf, staging)
            if not (staging / "plugin.py").exists():
                raise ImportError(f"plugin.py não encontrado em {path.name}")
        except (OSError, zipfile.BadZipFile, UnsafeArchiveError) as exc:
            shutil.rmtree(staging, ignore_errors=True)
            raise ImportError(f"Erro ao extrair {path.name}: {exc}") from exc
        except ImportError:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        shutil.rmtree(dest, ignore_errors=True)
        staging.replace(dest)
        return dest

    @staticmethod
    def _module_name(plugin_id: str) -> str:
        return f"codis_plugin_{plugin_id.replace('.', '_').replace('-', '_')}"

    def _exec_module(self, entry: Path, search: list[str] | None, plugin_id: str) -> Any:
        """Importa o módulo do plugin; imports relativos entre arquivos do plugin funcionam."""
        name = self._module_name(plugin_id)
        spec = importlib.util.spec_from_file_location(name, entry, submodule_search_locations=search)
        if spec is None or spec.loader is None:
            raise ImportError(f"Não foi possível carregar {entry}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            self._drop_modules(plugin_id)
            raise
        return mod

    def _drop_modules(self, plugin_id: str) -> None:
        name = self._module_name(plugin_id)
        for key in [k for k in sys.modules if k == name or k.startswith(name + ".")]:
            sys.modules.pop(key, None)

    # Instalação

    def load_file(self, path: Path, confirm_cb: Any | None = None) -> bool:
        """Carrega um plugin de fora da pasta de plugins (instalação manual).

        ``confirm_cb(plugin_id, bloqueados, avisos) -> bool`` pergunta ao usuário se aceita
        um plugin com pontos de atenção. Sem ``confirm_cb``, nada que esteja bloqueado entra.
        """
        plugin_id = plugin_id_of(path)
        digest = fingerprint(path)
        trusted = digest is not None and self._trusted.get(plugin_id) == digest
        if not trusted:
            findings = scan_plugin(path)
            if findings.flagged and confirm_cb is None:
                return self._fail(plugin_id, f"Plugin '{plugin_id}' recusado: {', '.join(findings.flagged)}.")
            if (findings.flagged or findings.warned) and confirm_cb is not None:
                if not confirm_cb(plugin_id, findings.flagged, findings.warned):
                    return False
            if digest is not None:
                self._trusted[plugin_id] = digest
                _save_trusted_plugins(self._trusted)
        return self._load_one(path)

    def install_from_path(
        self,
        src_path: Path,
        confirm_cb: Any | None = None,
        plugin_id: str | None = None,
    ) -> bool:
        """Instala um plugin em ``PLUGINS_DIR`` e o ativa.

        O conteúdo novo é preparado ao lado e só troca o antigo quando está íntegro; se
        algo falhar, a versão instalada continua como estava.

        Args:
            src_path: Arquivo ``.py``, ``.zip`` ou pasta do plugin.
            confirm_cb: Pergunta ao usuário se os pontos de atenção devem ser aceitos.
            plugin_id: Id de instalação. Sem ele vale o nome do arquivo (sem extensão);
                quem baixa para um arquivo temporário (a loja) precisa informá-lo.

        Raises:
            RuntimeError: id inválido, ZIP inseguro ou falha ao copiar os arquivos.
        """
        plugin_id = plugin_id if plugin_id is not None else src_path.stem
        if plugin_id in ("", ".", "..") or Path(plugin_id).name != plugin_id or "\\" in plugin_id:
            raise RuntimeError(f"Nome de plugin inválido: {plugin_id!r}")

        PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
        staging = PLUGINS_DIR / f"_{plugin_id}.novo"
        shutil.rmtree(staging, ignore_errors=True)
        staging.unlink(missing_ok=True)
        single_file = not (src_path.is_dir() or (src_path.suffix == ".zip" and zipfile.is_zipfile(src_path)))
        dest = PLUGINS_DIR / (f"{plugin_id}.py" if single_file else plugin_id)

        try:
            if single_file:
                shutil.copy2(src_path, staging)
            elif src_path.is_dir():
                shutil.copytree(src_path, staging)
            else:
                with zipfile.ZipFile(src_path) as zf:
                    extract_zip(zf, staging)
            if not single_file and not (staging / "plugin.py").exists():
                raise RuntimeError("plugin.py não encontrado no pacote.")
        except (OSError, shutil.Error, zipfile.BadZipFile, UnsafeArchiveError, RuntimeError) as exc:
            shutil.rmtree(staging, ignore_errors=True)
            staging.unlink(missing_ok=True)
            raise RuntimeError(f"Falha ao instalar plugin: {exc}") from exc

        self._desativar_plugin(plugin_id)
        self._errors.pop(plugin_id, None)
        for old in (PLUGINS_DIR / plugin_id, PLUGINS_DIR / f"{plugin_id}.py", PLUGINS_DIR / f"{plugin_id}.zip"):
            if old == dest:
                continue
            if old.is_dir():
                shutil.rmtree(old, ignore_errors=True)
            else:
                old.unlink(missing_ok=True)
        if dest.is_dir():
            shutil.rmtree(dest, ignore_errors=True)
        staging.replace(dest)
        return self.load_file(dest, confirm_cb)

    # Ciclo de vida

    def _deactivate(self, plugin_id: str, mod: Any, api: PluginAPI | None) -> None:
        """Chama ``deactivate()``, desfaz tudo o que o plugin registrou e para o processo isolado."""
        if hasattr(mod, "deactivate"):
            try:
                mod.deactivate()
            except Exception as exc:
                logger.warning("deactivate() de '%s' falhou: %s", plugin_id, exc)
        if api is not None:
            try:
                api._teardown()
            except Exception as exc:
                logger.warning("Limpeza de '%s' falhou: %s", plugin_id, exc)
        if getattr(mod, "_isolated_process", False):
            self._stop_isolated(plugin_id)

    def _desativar_plugin(self, plugin_id: str) -> None:
        """Desativa e remove um plugin da memória sem apagar do disco."""
        mod = self._loaded.pop(plugin_id, None)
        api = self._apis.pop(plugin_id, None)
        if mod is not None:
            self._deactivate(plugin_id, mod, api)
        self._drop_modules(plugin_id)
        self._active.discard(plugin_id)
        self._emit_event("plugin_unloaded", plugin_id)

    def unload(self, plugin_id: str) -> bool:
        """Descarrega um plugin da memória (não apaga do disco)."""
        if plugin_id not in self._loaded:
            return False
        self._desativar_plugin(plugin_id)
        return True

    def uninstall(self, plugin_id: str) -> bool:
        """Desativa o plugin e apaga os arquivos, os dados e a confiança dele."""
        self.unload(plugin_id)
        path = self._paths.pop(plugin_id, None) or self._descobrir_caminho(plugin_id)
        if path is None or not path.exists():
            return False
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            if path.suffix == ".zip":
                shutil.rmtree(path.parent / path.stem, ignore_errors=True)
        except OSError as exc:
            logger.warning("Erro ao desinstalar plugin %s: %s", plugin_id, exc)
            return False
        cache = PLUGINS_DIR / "__pycache__"
        if cache.exists():
            for f in cache.glob(f"codis_plugin_{plugin_id}*"):
                with contextlib.suppress(OSError):
                    f.unlink()
        if self._trusted.pop(plugin_id, None) is not None:
            _save_trusted_plugins(self._trusted)
        self._errors.pop(plugin_id, None)
        self._disabled.discard(plugin_id)
        return True

    def toggle(self, plugin_id: str) -> bool:
        """Ativa ou desativa um plugin. Retorna o novo estado (``True`` = ativo)."""
        mod = self._loaded.get(plugin_id)
        if mod is None:
            path = self._paths.get(plugin_id) or self._descobrir_caminho(plugin_id)
            if path and path.exists():
                self._disabled.discard(plugin_id)
                return self._load_one(path)
            return False

        if getattr(mod, "_enabled", True):
            self._deactivate(plugin_id, mod, self._apis.pop(plugin_id, None))
            mod._enabled = False
            self._disabled.add(plugin_id)
            self._active.discard(plugin_id)
            return False

        self._disabled.discard(plugin_id)
        path = self._paths.get(plugin_id)
        if getattr(mod, "_isolated_process", False):
            ok = bool(path) and self._start_isolated(plugin_id, mod._entry)
            mod._enabled = ok
            if ok:
                self._active.add(plugin_id)
            return ok
        plugin_api = PluginAPI(self._app_api._app, plugin_id)
        try:
            if hasattr(mod, "activate"):
                mod.activate(plugin_api)
        except Exception:
            self._fail(plugin_id, traceback.format_exc())
            with contextlib.suppress(Exception):
                plugin_api._teardown()
            self._disabled.add(plugin_id)
            return False
        mod._enabled = True
        mod._plugin_api = plugin_api
        self._apis[plugin_id] = plugin_api
        self._active.add(plugin_id)
        self._errors.pop(plugin_id, None)
        return True

    def reload(self, plugin_id: str) -> bool:
        """Recarrega um plugin do disco."""
        path = self._paths.get(plugin_id) or self._descobrir_caminho(plugin_id)
        if path is None:
            return False
        self.unload(plugin_id)
        self._disabled.discard(plugin_id)
        return self._load_one(path)

    # Consulta

    def get_readme(self, plugin_id: str) -> str:
        """Retorna o README do plugin em Markdown."""
        mod = self._loaded.get(plugin_id)
        path = self._paths.get(plugin_id) or self._descobrir_caminho(plugin_id)
        return _get_plugin_readme(path, mod) if path else "*(Plugin não encontrado)*"

    def get_security_info(self, plugin_id: str) -> tuple[list[str], list[str]]:
        """Retorna (pontos_bloqueados, imports_com_aviso) de todos os arquivos do plugin."""
        path = self._paths.get(plugin_id) or self._descobrir_caminho(plugin_id)
        if path:
            found = scan_plugin(path)
            return found.flagged, found.warned
        return [], []

    @staticmethod
    def _descobrir_caminho(plugin_id: str) -> Path | None:
        """Localiza o plugin no disco pelo id."""
        for candidate in (PLUGINS_DIR / plugin_id, PLUGINS_DIR / f"{plugin_id}.py", PLUGINS_DIR / f"{plugin_id}.zip"):
            if candidate.is_dir() and (candidate / "plugin.py").exists():
                return candidate
            if candidate.is_file():
                return candidate
        return None

    def all_plugin_ids(self) -> list[str]:
        """Ids de todos os plugins conhecidos: carregados, com erro ou apenas instalados."""
        ids = set(self._loaded) | set(self._errors)
        if PLUGINS_DIR.exists():
            ids.update(plugin_id_of(e) for e in self._discover())
        return sorted(ids)

    def get_plugin_weight(self, plugin_id: str) -> int:
        """Tamanho aproximado do plugin em disco, em KB."""
        path = self._paths.get(plugin_id) or self._descobrir_caminho(plugin_id)
        if path is None:
            return 0
        try:
            if path.is_dir():
                return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) // 1024
            return path.stat().st_size // 1024
        except OSError:
            return 0

    @property
    def plugins(self) -> dict[str, Any]:
        """Plugins carregados, indexados por id."""
        return dict(self._loaded)

    @property
    def errors(self) -> dict[str, str]:
        """Erros de carregamento, indexados por id."""
        return dict(self._errors)

    def get_manifest(self, plugin_id: str) -> PluginManifest:
        """Manifesto do plugin; para plugins não carregados, o que dá para ler da fonte."""
        mod = self._loaded.get(plugin_id)
        if mod:
            return _normalize_manifest(getattr(mod, "MANIFEST", None))
        path = self._descobrir_caminho(plugin_id)
        return self._static_manifest(path) if path else PluginManifest(name=plugin_id)


__all__ = ["PluginLoader", "plugin_id_of"]
