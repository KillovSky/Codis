"""Tabelas de hooks e comandos usadas pelo app e pelos plugins. Sem Tkinter.

Tudo que um plugin registra carrega o id do dono, o que permite desfazer o registro
inteiro quando o plugin é desativado, e consultar depois quem registrou o quê.
"""

from __future__ import annotations

import inspect
import itertools
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("Codis")


def call_flexible(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Chama ``fn`` só com os argumentos posicionais que ela declara aceitar.

    Assim ``lambda: ...`` e ``lambda path: ...`` servem para o mesmo evento.
    """
    try:
        params = inspect.signature(fn).parameters.values()
    except (TypeError, ValueError):
        return fn(*args, **kwargs)
    if any(p.kind is inspect.Parameter.VAR_POSITIONAL for p in params):
        return fn(*args, **kwargs)
    slots = sum(1 for p in params if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD))
    return fn(*args[:slots], **kwargs)


@dataclass(order=True)
class _Hook:
    sort_key: tuple[int, int] = field(compare=True)
    handler: Callable[..., Any] = field(compare=False)
    owner: str = field(compare=False, default="")
    lang: str = field(compare=False, default="")


class HookTable:
    """Assinaturas de eventos, ordenadas por prioridade (maior primeiro) e depois por registro."""

    def __init__(self) -> None:
        self._hooks: dict[str, list[_Hook]] = {}
        self._seq = itertools.count()
        self._lock = threading.RLock()

    def add(
        self,
        event: str,
        handler: Callable[..., Any],
        *,
        priority: int = 0,
        owner: str = "",
        lang: str = "",
    ) -> None:
        """Registra ``handler``; com ``lang``, só roda quando o evento traz essa linguagem."""
        with self._lock:
            items = self._hooks.setdefault(event, [])
            items.append(_Hook((-priority, next(self._seq)), handler, owner, lang))
            items.sort()

    def remove(self, event: str, handler: Callable[..., Any]) -> bool:
        """Remove a primeira assinatura de ``handler`` em ``event``."""
        with self._lock:
            items = self._hooks.get(event, [])
            for i, hook in enumerate(items):
                if hook.handler is handler:
                    del items[i]
                    return True
        return False

    def remove_owner(self, owner: str) -> int:
        """Remove tudo o que ``owner`` registrou; retorna quantas assinaturas saíram."""
        removed = 0
        with self._lock:
            for event, items in self._hooks.items():
                keep = [h for h in items if h.owner != owner]
                removed += len(items) - len(keep)
                self._hooks[event] = keep
        return removed

    def handlers(self, event: str) -> list[Callable[..., Any]]:
        """Cópia dos handlers de ``event`` na ordem de execução."""
        with self._lock:
            return [h.handler for h in self._hooks.get(event, [])]

    def get(self, event: str, default: Any = None) -> list[Callable[..., Any]]:
        """Compatível com ``dict.get``: lista (cópia) dos handlers."""
        found = self.handlers(event)
        return found if found else (default if default is not None else [])

    def owners(self, event: str) -> list[str]:
        """Donos das assinaturas de ``event``, na ordem de execução."""
        with self._lock:
            return [h.owner for h in self._hooks.get(event, [])]

    def events(self) -> list[str]:
        """Eventos que têm pelo menos uma assinatura."""
        with self._lock:
            return sorted(e for e, items in self._hooks.items() if items)

    def fire(self, event: str, *args: Any, lang: str = "", **kwargs: Any) -> int:
        """Chama os handlers de ``event``. Uma exceção é registrada e os demais continuam."""
        with self._lock:
            snapshot = list(self._hooks.get(event, []))
        called = 0
        for hook in snapshot:
            if hook.lang and hook.lang != lang:
                continue
            try:
                call_flexible(hook.handler, *args, **kwargs)
                called += 1
            except Exception as exc:
                logger.warning("Hook '%s' de %s falhou: %s", event, hook.owner or "app", exc)
        return called

    def veto(self, event: str, *args: Any, lang: str = "", **kwargs: Any) -> bool:
        """Roda os handlers de ``event`` até um devolver ``False``; ``True`` significa cancelar."""
        with self._lock:
            snapshot = list(self._hooks.get(event, []))
        for hook in snapshot:
            if hook.lang and hook.lang != lang:
                continue
            try:
                if call_flexible(hook.handler, *args, **kwargs) is False:
                    return True
            except Exception as exc:
                logger.warning("Hook '%s' de %s falhou: %s", event, hook.owner or "app", exc)
        return False


@dataclass
class CommandInfo:
    """Um comando registrado, seja do núcleo ou de um plugin."""

    id: str
    label: str
    handler: Callable[..., Any]
    owner: str = "core"
    doc: str = ""
    category: str = ""
    when: Callable[[], bool] | None = None
    keys: list[str] = field(default_factory=list)

    def available(self) -> bool:
        if self.when is None:
            return True
        try:
            return bool(self.when())
        except Exception:
            return False


@dataclass
class _Advice:
    kind: str
    fn: Callable[..., Any]
    owner: str
    priority: int
    seq: int


class CommandTable:
    """Comandos por id, com ``before``/``after``/``around`` e consulta de documentação."""

    def __init__(self) -> None:
        self._commands: dict[str, CommandInfo] = {}
        self._advice: dict[str, list[_Advice]] = {}
        self._seq = itertools.count()
        self._lock = threading.RLock()

    def register(self, info: CommandInfo) -> None:
        with self._lock:
            self._commands[info.id] = info

    def unregister(self, cmd_id: str, owner: str | None = None) -> bool:
        with self._lock:
            info = self._commands.get(cmd_id)
            if info is None or (owner is not None and info.owner != owner):
                return False
            del self._commands[cmd_id]
            return True

    def remove_owner(self, owner: str) -> None:
        with self._lock:
            for cmd_id in [k for k, v in self._commands.items() if v.owner == owner]:
                del self._commands[cmd_id]
            for cmd_id, items in self._advice.items():
                self._advice[cmd_id] = [a for a in items if a.owner != owner]

    def get(self, cmd_id: str) -> CommandInfo | None:
        with self._lock:
            return self._commands.get(cmd_id)

    def all(self, *, only_available: bool = False) -> list[CommandInfo]:
        with self._lock:
            items = sorted(self._commands.values(), key=lambda c: (c.category, c.label.lower()))
        return [c for c in items if c.available()] if only_available else items

    def add_key(self, cmd_id: str, key: str) -> None:
        with self._lock:
            info = self._commands.get(cmd_id)
            if info is not None and key not in info.keys:
                info.keys.append(key)

    def wrap(
        self, cmd_id: str, kind: str, fn: Callable[..., Any], *, owner: str = "", priority: int = 0
    ) -> Callable[[], None]:
        """Envolve um comando. Devolve uma função que desfaz o ``wrap``.

        ``kind``: ``"before"`` (``fn(*args)``; devolver ``False`` cancela), ``"after"``
        (``fn(resultado, *args)``) ou ``"around"`` (``fn(proximo, *args)``).
        """
        if kind not in ("before", "after", "around"):
            raise ValueError(f"tipo de wrap inválido: {kind!r}")
        advice = _Advice(kind, fn, owner, priority, next(self._seq))
        with self._lock:
            items = self._advice.setdefault(cmd_id, [])
            items.append(advice)
            items.sort(key=lambda a: (-a.priority, a.seq))

        def undo() -> None:
            with self._lock:
                items = self._advice.get(cmd_id, [])
                if advice in items:
                    items.remove(advice)

        return undo

    def run(self, cmd_id: str, *args: Any, **kwargs: Any) -> Any:
        """Executa o comando passando pelos ``wrap`` registrados.

        Retorna ``None`` se o comando não existe, não está disponível ou foi cancelado.
        """
        info = self.get(cmd_id)
        if info is None or not info.available():
            return None
        with self._lock:
            chain = list(self._advice.get(cmd_id, []))

        for a in (x for x in chain if x.kind == "before"):
            try:
                if call_flexible(a.fn, *args, **kwargs) is False:
                    return None
            except Exception as exc:
                logger.warning("before de '%s' (%s) falhou: %s", cmd_id, a.owner, exc)

        def core(*a: Any, **kw: Any) -> Any:
            return call_flexible(info.handler, *a, **kw)

        runner: Callable[..., Any] = core
        for adv in reversed([x for x in chain if x.kind == "around"]):
            runner = _bind_around(adv, runner, cmd_id)
        result = runner(*args, **kwargs)

        for a in (x for x in chain if x.kind == "after"):
            try:
                call_flexible(a.fn, result, *args, **kwargs)
            except Exception as exc:
                logger.warning("after de '%s' (%s) falhou: %s", cmd_id, a.owner, exc)
        return result

    def describe(self, cmd_id: str) -> dict[str, Any] | None:
        """Dados de um comando para exibir ao usuário: rótulo, dono, atalhos, documentação."""
        info = self.get(cmd_id)
        if info is None:
            return None
        with self._lock:
            wrappers = [(a.kind, a.owner) for a in self._advice.get(cmd_id, [])]
        return {
            "id": info.id,
            "label": info.label,
            "owner": info.owner,
            "doc": info.doc,
            "category": info.category,
            "keys": list(info.keys),
            "available": info.available(),
            "wrappers": wrappers,
        }


def _bind_around(adv: _Advice, nxt: Callable[..., Any], cmd_id: str) -> Callable[..., Any]:
    def runner(*args: Any, **kwargs: Any) -> Any:
        state = {"called": False, "result": None}

        def proximo(*a: Any, **kw: Any) -> Any:
            state["called"] = True
            state["result"] = nxt(*(a or args), **(kw or kwargs))
            return state["result"]

        try:
            return adv.fn(proximo, *args, **kwargs)
        except Exception as exc:
            logger.warning("around de '%s' (%s) falhou: %s", cmd_id, adv.owner, exc)
            return state["result"] if state["called"] else nxt(*args, **kwargs)

    return runner


@dataclass
class Extension:
    """Contribuição de um plugin a um ponto de extensão (formatador, menu de contexto...)."""

    kind: str
    key: str
    fn: Callable[..., Any]
    owner: str = ""
    priority: int = 0
    label: str = ""
    when: Callable[[], bool] | None = None


class ExtensionPoints:
    """Contribuições agrupadas por tipo e chave (linguagem ou contexto), com dono."""

    def __init__(self) -> None:
        self._items: list[Extension] = []
        self._lock = threading.RLock()

    def add(self, ext: Extension) -> None:
        with self._lock:
            self._items.append(ext)

    def remove(self, ext: Extension) -> None:
        with self._lock:
            if ext in self._items:
                self._items.remove(ext)

    def remove_owner(self, owner: str) -> None:
        with self._lock:
            self._items = [e for e in self._items if e.owner != owner]

    def get(self, kind: str, key: str) -> list[Extension]:
        """Contribuições de ``kind`` para ``key``, da maior para a menor prioridade."""
        with self._lock:
            found = [e for e in self._items if e.kind == kind and e.key == key]
        found.sort(key=lambda e: -e.priority)
        return found
