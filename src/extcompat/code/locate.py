"""Localiza os runtimes externos (Node, Python) que executam o código das extensões."""

from __future__ import annotations

import functools
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

PROBE_TIMEOUT = 8


@dataclass(frozen=True)
class RuntimeInfo:
    kind: str  # "node" ou "python"
    path: str
    version: str
    # Flag de isolamento que este runtime aceita (modelo de permissões do Node 20+).
    isolation: tuple[str, ...] = ()
    # Por que o isolamento foi desligado (o autoteste do runtime falhou com ele), se for o caso.
    note: str = ""
    # Flags ``--allow-*`` que este Node aceita junto do modelo de permissões.
    allows: tuple[str, ...] = ()

    @property
    def isolated(self) -> bool:
        return bool(self.isolation)


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str] | None:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        return subprocess.run(  # noqa: S603 - executável escolhido pelo usuário, sem shell
            cmd, capture_output=True, text=True, timeout=PROBE_TIMEOUT, creationflags=flags, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _version(path: str, pattern: str) -> tuple[int, ...] | None:
    done = _run([path, "--version"])
    if done is None or done.returncode != 0:
        return None
    m = re.search(pattern, done.stdout + done.stderr)
    return tuple(int(x) for x in m.groups()) if m else None


@functools.lru_cache(maxsize=16)
def _permission_flag(node: str) -> str | None:
    """Flag do modelo de permissões do Node (``--permission`` desde a v23, experimental antes)."""
    for flag in ("--permission", "--experimental-permission"):
        done = _run([node, flag, "-e", "0"])
        if done is not None and done.returncode == 0:
            return flag
    return None


_ALLOW_FLAGS = ("--allow-child-process", "--allow-worker", "--allow-addons")


@functools.lru_cache(maxsize=16)
def _allow_flags(node: str, permission_flag: str) -> tuple[str, ...]:
    """Quais ``--allow-*`` o Node aceita; versões mais antigas do modelo de permissões não têm todas."""
    ok = []
    for flag in _ALLOW_FLAGS:
        done = _run([node, permission_flag, flag, "-e", "0"])
        if done is not None and done.returncode == 0:
            ok.append(flag)
    return tuple(ok)


def _candidates(kind: str, configured: str | None) -> list[str]:
    found: list[str] = [configured] if configured else []
    if kind == "node":
        found += [shutil.which(n) or "" for n in ("node", "node.exe")]
    else:
        if not getattr(sys, "frozen", False):
            found.append(sys.executable)
        found += [shutil.which(n) or "" for n in ("python3", "python", "python.exe")]
    return [c for c in dict.fromkeys(found) if c]


def find(kind: str, configured: str | None = None) -> RuntimeInfo | None:
    """Primeiro executável utilizável do tipo pedido, ou ``None``.

    ``configured`` (escolhido pelo usuário) tem prioridade. Node precisa ser 18 ou mais novo e
    Python 3.8 ou mais novo.
    """
    for cand in _candidates(kind, configured):
        if not Path(cand).is_file():
            continue
        if kind == "node":
            ver = _version(cand, r"v?(\d+)\.(\d+)")
            if ver is None or ver[0] < 18:
                continue
            flag = _permission_flag(cand) if ver[0] >= 20 else None
            allows = _allow_flags(cand, flag) if flag else ()
            return RuntimeInfo("node", cand, f"{ver[0]}.{ver[1]}", (flag,) if flag else (), allows=allows)
        ver = _version(cand, r"Python (\d+)\.(\d+)")
        if ver is not None and ver >= (3, 8):
            return RuntimeInfo("python", cand, f"{ver[0]}.{ver[1]}", ("-I", "-B"))
    return None
