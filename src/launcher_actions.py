"""Ações dos atalhos da tela inicial que não são ferramentas: clonar, abrir pastas, recentes.

Fica fora de ``src.ui.launcher`` para ser testado sem Tkinter.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import webbrowser
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.constants import CONFIG_DIR, PLUGINS_DIR

DOCS_FALLBACK_URL = "https://killovsky.github.io/Codis/"

_URL_RE = re.compile(r"^(?:https?://|ssh://|git://|git@[\w.-]+:)[^\s]+$")


class CloneError(RuntimeError):
    """O repositório não pôde ser clonado; a mensagem já é própria para mostrar ao usuário."""


def repo_name_from_url(url: str) -> str:
    """Nome da pasta que ``git clone`` criaria para ``url`` (sem ``.git`` e sem barras finais)."""
    cleaned = url.strip().rstrip("/\\")
    cleaned = re.sub(r"\.git$", "", cleaned)
    name = re.split(r"[/:\\]", cleaned)[-1]
    return name if re.fullmatch(r"[\w.-]+", name or "") else ""


def validate_clone_source(source: str) -> str:
    """Devolve ``source`` limpo, ou levanta :class:`CloneError` se não parece um repositório."""
    cleaned = source.strip()
    if not cleaned:
        raise CloneError("Informe o endereço do repositório.")
    if cleaned.startswith("-"):
        raise CloneError("Endereço inválido.")
    if _URL_RE.match(cleaned) or Path(cleaned).expanduser().is_dir():
        if not repo_name_from_url(cleaned):
            raise CloneError("Não foi possível descobrir o nome do repositório nesse endereço.")
        return cleaned
    raise CloneError("Use um endereço https://, ssh://, git@servidor:caminho ou uma pasta local.")


def git_clone(source: str, parent: Path, *, timeout: float = 900.0) -> Path:
    """Clona ``source`` dentro de ``parent`` e devolve a pasta criada.

    Raises:
        CloneError: ``git`` ausente, endereço inválido, pasta de destino ocupada, falha ou tempo esgotado.
    """
    source = validate_clone_source(source)
    git = shutil.which("git")
    if git is None:
        raise CloneError("O Git não está instalado (ou não está no PATH).")
    dest = Path(parent) / repo_name_from_url(source)
    if dest.exists() and any(dest.iterdir()):
        raise CloneError(f"A pasta {dest} já existe e não está vazia.")
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        result = subprocess.run(
            [git, "clone", "--", source, str(dest)],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise CloneError("O clone demorou demais e foi interrompido.") from exc
    except OSError as exc:
        raise CloneError(str(exc)) from exc
    if result.returncode != 0:
        lines = [ln for ln in (result.stderr or result.stdout).strip().splitlines() if ln.strip()]
        raise CloneError(lines[-1] if lines else f"git terminou com código {result.returncode}.")
    return dest


def reveal_in_file_manager(path: Path) -> None:
    """Abre ``path`` (criando a pasta se não existir) no gerenciador de arquivos do sistema."""
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606
        return
    command = ["open" if sys.platform == "darwin" else "xdg-open", str(path)]
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    threading.Thread(target=process.wait, daemon=True, name="codis-reaper").start()


def config_dir() -> Path:
    """Pasta de configuração do Codis."""
    return CONFIG_DIR


def plugins_dir() -> Path:
    """Pasta onde os plugins ficam instalados."""
    return PLUGINS_DIR


def ensure_startup_script() -> Path:
    """Caminho de ``startup.py``, criado a partir do modelo se ainda não existir."""
    from src.plugins.startup import STARTUP_FILE, TEMPLATE

    if not STARTUP_FILE.exists():
        STARTUP_FILE.parent.mkdir(parents=True, exist_ok=True)
        STARTUP_FILE.write_text(TEMPLATE, "utf-8")
    return STARTUP_FILE


def docs_target(root: Path | None = None) -> str:
    """Endereço da documentação: a cópia local (``docs/index.html``) se existir, senão a online."""
    base = root or Path(__file__).resolve().parent.parent
    local = base / "docs" / "index.html"
    return local.as_uri() if local.is_file() else DOCS_FALLBACK_URL


def open_docs(root: Path | None = None) -> None:
    """Abre a documentação no navegador."""
    webbrowser.open(docs_target(root))


@dataclass(frozen=True)
class RecentItem:
    """Uma pasta ou arquivo aberto recentemente."""

    kind: str
    path: Path

    @property
    def name(self) -> str:
        return self.path.name or str(self.path)


def recent_items(cfg: Any, limit: int = 6) -> list[RecentItem]:
    """Pastas e depois arquivos recentes que ainda existem, no máximo ``limit`` ao todo.

    Intercala para que uma lista longa de arquivos não esconda as pastas: até metade
    do limite para cada tipo quando os dois existem.
    """
    folders = [Path(p) for p in cfg.get("recent_folders", []) if Path(p).is_dir()]
    files = [Path(p) for p in cfg.get("recent_files", []) if Path(p).is_file()]
    half = max(1, limit // 2)
    take_folders = folders[: max(half, limit - len(files))]
    take_files = files[: max(0, limit - len(take_folders))]
    items = [RecentItem("dir", p) for p in take_folders] + [RecentItem("file", p) for p in take_files]
    seen: set[Path] = set()
    unique = []
    for item in items:
        if item.path not in seen:
            seen.add(item.path)
            unique.append(item)
    return unique[:limit]


# Barra de tarefas

DOCK_LIMIT = 8


def clean_dock(saved: Any, known: Sequence[str], default: Sequence[str]) -> list[str]:
    """Chaves válidas da barra de tarefas: sem repetição, só atalhos conhecidos, no máximo ``DOCK_LIMIT``."""
    if not isinstance(saved, list):
        return list(default)
    seen: list[str] = []
    for key in saved:
        if isinstance(key, str) and key in known and key not in seen:
            seen.append(key)
    return seen[:DOCK_LIMIT]


def toggle_dock(current: Sequence[str], key: str) -> list[str]:
    """Remove ``key`` da barra se estiver nela; senão acrescenta (se couber)."""
    items = list(current)
    if key in items:
        items.remove(key)
    elif len(items) < DOCK_LIMIT:
        items.append(key)
    return items


__all__ = [
    "CloneError",
    "RecentItem",
    "clean_dock",
    "config_dir",
    "docs_target",
    "ensure_startup_script",
    "git_clone",
    "open_docs",
    "plugins_dir",
    "recent_items",
    "repo_name_from_url",
    "reveal_in_file_manager",
    "toggle_dock",
    "validate_clone_source",
]
