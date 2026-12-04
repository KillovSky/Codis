"""Traduz as permissões concedidas a uma extensão nos argumentos do runtime que a executa."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from . import permissions as perms_mod
from .locate import RuntimeInfo

# Cada permissão do Codis e as flags do modelo de permissões do Node que a liberam.
_NODE_FLAGS = {
    perms_mod.PROCESS: ("--allow-child-process", "--allow-worker"),
    perms_mod.NATIVE: ("--allow-addons",),
}


@dataclass(frozen=True)
class LaunchPlan:
    flags: tuple[str, ...]  # argumentos do runtime, antes do script do host
    isolated: bool  # o runtime impõe os limites sozinho (Node com permissões, Python com auditoria)
    notes: tuple[str, ...] = ()  # avisos para mostrar ao usuário antes de confirmar


def plan(
    runtime: RuntimeInfo,
    granted: Iterable[str],
    read: Iterable[Path] = (),
    write: Iterable[Path] = (),
) -> LaunchPlan:
    """``read`` e ``write`` são as pastas do isolamento básico (extensão, host e dados)."""
    perms = perms_mod.parse(granted)
    wide = perms_mod.UNRESTRICTED in perms
    if runtime.kind != "node":
        return LaunchPlan(("-B",) if wide else ("-I", "-B"), not wide)
    if wide:
        return LaunchPlan((), False)
    if not runtime.isolation:
        why = f" (o teste com o modelo de permissões falhou aqui: {runtime.note})" if runtime.note else ""
        return LaunchPlan((), False, (f"Este Node.js roda SEM o modelo de permissões{why}: o código pode ler e gravar arquivos livremente.",))

    flags = [runtime.isolation[0]]
    if perms_mod.FILES in perms:
        flags += ["--allow-fs-read=*", "--allow-fs-write=*"]
    else:
        flags += [f"--allow-fs-read={p}" for p in read] + [f"--allow-fs-write={p}" for p in write]
    for perm, needed in _NODE_FLAGS.items():
        if perm not in perms:
            continue
        missing = [f for f in needed if f not in runtime.allows]
        if missing:
            label = perms_mod.BY_ID[perm].label
            return LaunchPlan((), False, (
                f"Este Node.js (v{runtime.version}) não consegue liberar só \"{label}\" ({', '.join(missing)} ausente): "
                "para atender a permissão ele rodará SEM o modelo de permissões, com acesso livre a arquivos. "
                "Use um Node.js mais novo ou desmarque a permissão.",
            ))
        flags += needed
    return LaunchPlan(tuple(flags), True)
