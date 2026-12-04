"""Permissões por extensão: o que o código de uma extensão pode fazer além do padrão.

Sem nenhuma permissão a extensão roda no isolamento básico (lê só a própria pasta, grava só na
pasta de dados, não abre processos, não carrega código nativo e recebe um ambiente sem
credenciais). Cada permissão abaixo remove uma dessas restrições, e só para aquela extensão,
quando o usuário concede de forma consciente. ``unrestricted`` equivale a todas as outras e ainda
desliga o modelo de permissões do Node e o gancho de auditoria do Python.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

PROCESS = "process"
FILES = "files"
NATIVE = "native"
ENV = "env"
UNRESTRICTED = "unrestricted"

NONE, MEDIUM, HIGH, CRITICAL = "none", "medium", "high", "critical"
_RANK = {NONE: 0, MEDIUM: 1, HIGH: 2, CRITICAL: 3}


@dataclass(frozen=True)
class Permission:
    id: str
    label: str
    risk: str
    grants: str  # o que a permissão libera
    danger: str  # o que pode dar errado


CATALOG: tuple[Permission, ...] = (
    Permission(
        PROCESS, "Processos", HIGH,
        "Abrir outros programas e threads (child_process, worker_threads e cluster no Node; subprocess, "
        "os.system e multiprocessing no Python).",
        "Pode executar qualquer comando com os seus privilégios, inclusive baixar e rodar outros programas.",
    ),
    Permission(
        FILES, "Arquivos", HIGH,
        "Ler e gravar em qualquer pasta que o seu usuário alcança, e não só na pasta de dados da extensão.",
        "Pode ler chaves SSH, documentos e senhas salvas, e alterar ou apagar arquivos.",
    ),
    Permission(
        NATIVE, "Módulos nativos", HIGH,
        "Carregar código compilado (.node, DLL, .so; ctypes e registro do Windows no Python).",
        "Código nativo roda fora de qualquer verificação e pode travar o Codis ou corromper o sistema.",
    ),
    Permission(
        ENV, "Variáveis de ambiente", MEDIUM,
        "Receber todas as variáveis de ambiente do Codis. Por padrão a extensão recebe só um conjunto "
        "mínimo, sem tokens nem credenciais.",
        "Variáveis de ambiente costumam guardar tokens de API, senhas e chaves de acesso.",
    ),
    Permission(
        UNRESTRICTED, "Sem isolamento", CRITICAL,
        "Libera tudo o que está acima e desliga o modelo de permissões do Node e o gancho de auditoria do Python.",
        "A extensão passa a ter os mesmos poderes de qualquer programa que você abre. Não sobra nenhuma "
        "barreira entre ela e o seu computador.",
    ),
)
BY_ID = {p.id: p for p in CATALOG}
ALL = tuple(BY_ID)
LEVEL_LABEL = {NONE: "padrão (isolamento básico)", MEDIUM: "médio", HIGH: "alto", CRITICAL: "crítico"}


def parse(values: Iterable[object] | None) -> frozenset[str]:
    """Só os identificadores conhecidos; o que vier de um arquivo editado à mão é ignorado."""
    return frozenset(v for v in (values or ()) if isinstance(v, str) and v in BY_ID)


def effective(perms: Iterable[str]) -> frozenset[str]:
    granted = parse(perms)
    return frozenset(ALL) if UNRESTRICTED in granted else granted


def allows(perms: Iterable[str], perm: str) -> bool:
    return perm in effective(perms)


def ordered(perms: Iterable[str]) -> list[str]:
    granted = parse(perms)
    return [p for p in ALL if p in granted]


def level(perms: Iterable[str]) -> str:
    found = [BY_ID[p].risk for p in parse(perms)]
    return max(found, key=_RANK.__getitem__, default=NONE)


def describe(perms: Iterable[str]) -> str:
    names = [BY_ID[p].label for p in ordered(perms)]
    return ", ".join(names) if names else "nenhuma (isolamento básico)"


# --- sugestões a partir do código ----------------------------------------------------------------

_SCAN_FILES = 4000
_SCAN_BYTES = 512 * 1024
_SOURCE_SUFFIXES = {".js", ".cjs", ".mjs", ".py"}
_BINARY_SUFFIXES = {".node", ".dll", ".so", ".dylib", ".pyd"}
_PATTERNS = {
    PROCESS: re.compile(
        rb"child_process|worker_threads|require\(['\"]cluster|\bsubprocess\b|\bmultiprocessing\b"
        rb"|\bos\.(?:system|popen|exec\w*|spawn\w*|fork)\b"
    ),
    NATIVE: re.compile(rb"process\.dlopen|\bctypes\b|\bwinreg\b|\b_winreg\b|\bcffi\b"),
    ENV: re.compile(rb"process\.env\b(?!\.NODE_ENV)|\bos\.environ\b|\bos\.getenv\b"),
    FILES: re.compile(rb"\bhomedir\(|\bexpanduser\(|\bPath\.home\(|process\.env\.(?:HOME|USERPROFILE)|\.ssh\b"),
}


def detect(root: Path) -> dict[str, list[str]]:
    """Permissões que o código parece precisar, com até três arquivos de exemplo cada.

    É uma busca textual por nomes de API, então serve de pista para o usuário decidir e não prova
    nada: um nome citado em comentário aparece, e um acesso montado em tempo de execução não.
    """
    found: dict[str, list[str]] = {}

    def note(perm: str, rel: str) -> None:
        shown = found.setdefault(perm, [])
        if len(shown) < 3 and rel not in shown:
            shown.append(rel)

    seen = 0
    for base, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in names:
            path = Path(base) / name
            if path.is_symlink():
                continue
            seen += 1
            if seen > _SCAN_FILES:
                return found
            suffix = path.suffix.lower()
            rel = path.relative_to(root).as_posix()
            if suffix in _BINARY_SUFFIXES:
                note(NATIVE, rel)
            elif suffix in _SOURCE_SUFFIXES:
                try:
                    with open(path, "rb") as handle:
                        data = handle.read(_SCAN_BYTES)
                except OSError:
                    continue
                for perm, pattern in _PATTERNS.items():
                    if pattern.search(data):
                        note(perm, rel)
    return found
