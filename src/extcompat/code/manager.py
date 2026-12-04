"""Coordena a execução de código das extensões: confirmações, runtimes, processos e comandos na paleta."""

from __future__ import annotations

import dataclasses
import logging
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from ..model import Extension
from ..store import ExtensionStore
from . import consent, locate, permissions, sandbox
from .host import ExtensionHost, HostError, HostSpec

logger = logging.getLogger("Codis")

HOSTS_DIR = Path(__file__).parent / "hosts"
_HOST_FILES = {"node": "node_host.js", "python": "py_host.py"}
RUNTIME_LABEL = {"node": "Node.js", "python": "Python"}


class CodeBridge(Protocol):
    """O que a interface oferece ao código da extensão. Os métodos rodam em threads de apoio."""

    def context(self) -> dict[str, Any]: ...

    def request(self, ext_id: str, op: str, payload: dict[str, Any]) -> Any: ...

    def event(self, ext_id: str, op: str, payload: dict[str, Any]) -> None: ...


class CommandSink(Protocol):
    def add(self, owner: str, cmd_id: str, label: str, category: str, handler: Callable[[], Any]) -> None: ...

    def remove(self, owner: str) -> None: ...


@dataclass(frozen=True)
class RuntimeCheck:
    """Resultado do autoteste de um runtime: o que de fato vale (talvez sem isolamento) e o problema, se houver."""

    runtime: locate.RuntimeInfo
    problem: str = ""


@dataclass(frozen=True)
class CodeStatus:
    state: str  # none, off, no_runtime, unconfirmed, changed, ready, active, running
    text: str
    runtime: locate.RuntimeInfo | None = None

    @property
    def can_confirm(self) -> bool:
        return self.state in ("unconfirmed", "changed")


class CodeManager:
    def __init__(
        self,
        state: consent.CodeState,
        store: ExtensionStore,
        sink: CommandSink,
        bridge: CodeBridge,
        data_root: Path | None = None,
    ) -> None:
        self.state = state
        self.store = store
        self.sink = sink
        self.bridge = bridge
        self.data_root = data_root or store.root.parent / "extension_data"
        self._hosts: dict[str, ExtensionHost] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._last_output: dict[str, list[str]] = {}
        self._checks: dict[str, RuntimeCheck] = {}
        self._guard = threading.Lock()

    # --- consulta ------------------------------------------------------------------------

    def runtime_for(self, ext: Extension) -> locate.RuntimeInfo | None:
        if ext.code is None:
            return None
        return locate.find(ext.code.runtime, self.state.runtime_path(ext.code.runtime))

    def fingerprint(self, ext: Extension) -> tuple[str, int, int] | None:
        return consent.fingerprint(ext.path)

    def permissions(self, ext: Extension) -> frozenset[str]:
        return self.state.permissions(ext.id)

    def launch_plan(self, runtime: locate.RuntimeInfo, granted: frozenset[str]) -> sandbox.LaunchPlan:
        """O que o runtime vai impor a uma extensão com estas permissões (para avisar antes de confirmar)."""
        return sandbox.plan(runtime, granted)

    def status(self, ext: Extension) -> CodeStatus:
        if ext.code is None:
            return CodeStatus("none", "sem código executável")
        label = RUNTIME_LABEL.get(ext.code.runtime, ext.code.runtime)
        if not self.state.enabled:
            return CodeStatus("off", "execução de código desligada")
        runtime = self.runtime_for(ext)
        if runtime is None:
            return CodeStatus("no_runtime", f"{label} não encontrado (escolha o executável)")
        digest = self.fingerprint(ext)
        if digest is None:
            return CodeStatus("changed", "código grande demais para auditar; recusado", runtime)
        if not self.state.granted(ext.id, digest[0]):
            known = ext.id in self.state._data["extensions"]
            return CodeStatus("changed" if known else "unconfirmed",
                              "o código mudou desde a sua confirmação" if known else "aguardando a sua confirmação", runtime)
        host = self._hosts.get(ext.id)
        if host is not None and host.alive:
            return CodeStatus("running", f"em execução ({label} {runtime.version})", runtime)
        if self.state.active(ext.id):
            return CodeStatus("active", f"ativo, inicia ao usar um comando ({label} {runtime.version})", runtime)
        return CodeStatus("ready", f"confirmado, mas desligado ({label} {runtime.version})", runtime)

    def output(self, ext_id: str) -> list[str]:
        host = self._hosts.get(ext_id)
        return list(host.output) if host is not None else list(self._last_output.get(ext_id, []))

    # --- confirmação e ativação ------------------------------------------------------------

    def confirm(self, ext: Extension, granted: frozenset[str] | set[str] = frozenset()) -> None:
        """Registra a confirmação do usuário e as permissões extras (a interface já exibiu os avisos e conferiu as frases).

        Se as permissões mudaram, o processo em execução é encerrado: ele sobe de novo, já com as novas, no próximo comando.
        """
        digest = self.fingerprint(ext)
        if digest is None:
            raise HostError("o código é grande demais para ser auditado")
        wanted = permissions.parse(granted)
        changed = wanted != self.state.permissions(ext.id)
        self.state.grant(ext.id, digest[0], ext.version, wanted)
        if changed:
            self._stop_host(ext.id)

    def activate(self, ext: Extension) -> None:
        status = self.status(ext)
        if status.state not in ("ready", "active", "running"):
            raise HostError(status.text)
        assert ext.code is not None
        self._register_commands(ext)
        self.state.set_active(ext.id, True)

    def deactivate(self, ext_id: str) -> None:
        self._stop_host(ext_id)
        self.sink.remove(f"ext:{ext_id}")
        self.state.set_active(ext_id, False)

    def revoke(self, ext_id: str) -> None:
        self.deactivate(ext_id)
        self.state.revoke(ext_id)

    def forget(self, ext_id: str) -> None:
        """Extensão removida: pára o processo e apaga a confirmação."""
        self.revoke(ext_id)

    def restore(self) -> list[str]:
        """Na abertura do Codis: recoloca na paleta os comandos das extensões ativas e ainda confirmadas.

        Nenhum processo é iniciado aqui; isso só acontece quando o usuário usa um comando.
        """
        restored = []
        if not self.state.enabled:
            return restored
        by_id = {e.id: e for e in self.store.installed()}
        for ext_id in self.state.active_ids():
            ext = by_id.get(ext_id)
            if ext is None or ext.code is None:
                continue
            if self.status(ext).state in ("ready", "active"):
                self._register_commands(ext)
                restored.append(ext_id)
        return restored

    def _register_commands(self, ext: Extension) -> None:
        owner = f"ext:{ext.id}"
        self.sink.remove(owner)
        assert ext.code is not None
        for cmd in ext.code.commands:
            cmd_id = f"ext.{ext.id}.{cmd.id}"
            self.sink.add(owner, cmd_id, cmd.title, cmd.category or ext.name, self._handler(ext, cmd.id, cmd.args))

    def _handler(self, ext: Extension, command: str, args: dict[str, Any]) -> Callable[[], Any]:
        def run() -> None:
            threading.Thread(target=self._run_safely, args=(ext, command, args), daemon=True, name=f"ext-cmd-{ext.id}").start()

        return run

    def _run_safely(self, ext: Extension, command: str, args: dict[str, Any]) -> None:
        try:
            self.run(ext, command, args)
        except HostError as exc:
            self.bridge.event(ext.id, "error", {"text": str(exc)})
        except Exception:
            logger.exception("Falha inesperada ao executar o comando %s da extensão %s", command, ext.id)
            self.bridge.event(ext.id, "error", {"text": "falha inesperada (veja o registro do Codis)"})

    # --- execução ---------------------------------------------------------------------------

    def run(self, ext: Extension, command: str, args: dict[str, Any] | None = None) -> Any:
        """Executa um comando da extensão, iniciando o processo se for preciso. Bloqueia até terminar."""
        status = self.status(ext)
        if status.state not in ("ready", "active", "running"):
            raise HostError(status.text)
        with self._lock_for(ext.id):
            host = self._ensure_host(ext, status.runtime)
            payload = [args] if args else []
            return host.execute(command, payload, self.bridge.context())

    def _lock_for(self, ext_id: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(ext_id, threading.Lock())

    def _spec(
        self, kind: str, ext_dir: Path, storage: Path, runtime: locate.RuntimeInfo, granted: frozenset[str] = frozenset()
    ) -> HostSpec:
        host_file = str(HOSTS_DIR / _HOST_FILES[kind])
        ext_dir, storage = ext_dir.resolve(), storage.resolve()
        launch = sandbox.plan(runtime, granted, read=(ext_dir, HOSTS_DIR, storage), write=(storage,))
        argv = [runtime.path, *launch.flags]
        if kind == "node":
            argv += ["--max-old-space-size=256", host_file, str(ext_dir), str(storage)]
        else:
            argv += [host_file, str(ext_dir), str(storage), ",".join(permissions.ordered(granted))]
        return HostSpec(argv=argv, cwd=storage, home=storage, permissions=granted)

    # --- autoteste do runtime ----------------------------------------------------------------

    def check_runtime(self, runtime: locate.RuntimeInfo) -> RuntimeCheck:
        """Sobe o host com uma extensão vazia para ver se este runtime funciona de verdade aqui.

        Se o Node falha só com o modelo de permissões ligado (acontece em algumas versões e
        sistemas), o resultado devolve o runtime sem isolamento e a razão em ``note``, para que a
        confirmação mostre isso ao usuário. O resultado fica em cache por executável.
        """
        key = f"{runtime.path}|{runtime.isolation}"
        cached = self._checks.get(key)
        if cached is not None:
            return cached
        problem = self._selftest(runtime)
        if not problem:
            result = RuntimeCheck(runtime)
        elif runtime.kind == "node" and runtime.isolation:
            bare = dataclasses.replace(runtime, isolation=())
            if not self._selftest(bare):
                result = RuntimeCheck(dataclasses.replace(bare, note=problem.splitlines()[0][:300]))
            else:
                result = RuntimeCheck(runtime, problem)
        else:
            result = RuntimeCheck(runtime, problem)
        self._checks[key] = result
        return result

    def _selftest(self, runtime: locate.RuntimeInfo) -> str:
        with tempfile.TemporaryDirectory(prefix="codis-selftest-", ignore_cleanup_errors=True) as tmp:
            ext_dir, storage = Path(tmp) / "ext", Path(tmp) / "data"
            ext_dir.mkdir()
            if runtime.kind == "node":
                (ext_dir / "package.json").write_text('{"name": "selftest", "publisher": "codis", "version": "0"}', encoding="utf-8")
                (ext_dir / "extension.js").write_text("exports.activate = function () {};\n", encoding="utf-8")
                main = "extension.js"
            else:
                (ext_dir / "plugin.py").write_text(
                    "import sublime_plugin\n\n\nclass PingCommand(sublime_plugin.ApplicationCommand):\n    def run(self):\n        pass\n",
                    encoding="utf-8",
                )
                main = "."
            host = ExtensionHost("selftest", self._spec(runtime.kind, ext_dir, storage, runtime), lambda op, m: None, lambda op, m: None)
            try:
                host.start({"t": "init", "main": main, "workspace": [], "settings": {}}, timeout=25)
                return ""
            except HostError as exc:
                return str(exc) or "falha sem mensagem"
            finally:
                host.stop()

    def _ensure_host(self, ext: Extension, runtime: locate.RuntimeInfo | None) -> ExtensionHost:
        host = self._hosts.get(ext.id)
        if host is not None and host.alive:
            return host
        if host is not None:
            self._last_output[ext.id] = list(host.output)
        assert ext.code is not None and runtime is not None
        check = self.check_runtime(runtime)
        if check.problem:
            label = RUNTIME_LABEL.get(runtime.kind, runtime.kind)
            raise HostError(f"O {label} em {runtime.path} não conseguiu iniciar o host das extensões:\n\n{check.problem}")
        runtime = check.runtime
        # O código pode ter mudado entre a confirmação e este início: confere de novo.
        digest = self.fingerprint(ext)
        if digest is None or not self.state.granted(ext.id, digest[0]):
            raise HostError("o código mudou desde a sua confirmação")
        (self.data_root / ext.id).mkdir(parents=True, exist_ok=True)
        granted = self.state.permissions(ext.id)
        host = ExtensionHost(
            ext.id,
            self._spec(ext.code.runtime, ext.path, self.data_root / ext.id, runtime, granted),
            on_request=lambda op, msg, eid=ext.id: self.bridge.request(eid, op, msg),
            on_event=lambda op, msg, eid=ext.id: self.bridge.event(eid, op, msg),
        )
        ctx = self.bridge.context()
        host.start({
            "t": "init", "main": ext.code.entry, "workspace": ctx.get("workspace", []), "settings": {},
            "permissions": permissions.ordered(granted),
        })
        self._hosts[ext.id] = host
        return host

    def _stop_host(self, ext_id: str) -> None:
        host = self._hosts.pop(ext_id, None)
        if host is not None:
            self._last_output[ext_id] = list(host.output)
            host.stop()

    def stop(self, ext_id: str) -> None:
        self._stop_host(ext_id)

    def stop_all(self) -> None:
        for ext_id in list(self._hosts):
            self._stop_host(ext_id)
