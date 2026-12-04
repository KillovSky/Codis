"""Regras de nomes e caminhos para renomear, mover e copiar arquivos no explorador.

Funções puras (sem Tk): o explorador as usa para validar antes de mexer no disco e o app
para manter as abas abertas coerentes depois de um renomear.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

OK = ""
EMPTY = "empty"
INVALID = "invalid"
EXISTS = "exists"

_WINDOWS_FORBIDDEN = re.compile(r'[<>:"|?*\x00-\x1f]')
_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def check_new_name(name: str, parent: Path, current: str = "") -> str:
    """Valida ``name`` como novo nome de um item dentro de ``parent``.

    Devolve ``OK`` (vazio) ou o motivo: ``EMPTY``, ``INVALID`` (separadores, ``.``/``..``,
    caracteres proibidos) ou ``EXISTS`` (já há outro item com esse nome). Em sistemas de
    arquivos que ignoram maiúsculas, trocar só a caixa do próprio nome é permitido.
    """
    if not name or not name.strip():
        return EMPTY
    if name in (".", "..") or "/" in name or "\\" in name or "\x00" in name:
        return INVALID
    if os.name == "nt":
        stem = name.split(".")[0].upper()
        if _WINDOWS_FORBIDDEN.search(name) or name[-1] in " ." or stem in _WINDOWS_RESERVED:
            return INVALID
    target = parent / name
    if target.exists() or target.is_symlink():
        if current and _same_entry(parent / current, target) and name != current:
            return OK  # só mudou a caixa das letras
        return EXISTS
    return OK


def _same_entry(a: Path, b: Path) -> bool:
    try:
        return a.exists() and b.exists() and os.path.samefile(a, b)
    except OSError:
        return False


def remap_path(path: Path, old: Path, new: Path) -> Path | None:
    """Novo caminho de ``path`` depois de ``old`` virar ``new``; ``None`` se não foi afetado.

    Cobre o próprio item e tudo o que está dentro dele quando uma pasta é renomeada.
    """
    try:
        relative = Path(path).relative_to(old)
    except ValueError:
        return None
    return Path(new) / relative


def unique_copy_path(path: Path) -> Path:
    """Nome livre para uma cópia na mesma pasta: ``a.py`` -> ``a copy.py``, ``a copy 2.py``..."""
    suffix = "".join(path.suffixes[-1:]) if path.is_file() or path.suffix else ""
    stem = path.name[: -len(suffix)] if suffix else path.name
    candidate = path.with_name(f"{stem} copy{suffix}")
    number = 2
    while candidate.exists() or candidate.is_symlink():
        candidate = path.with_name(f"{stem} copy {number}{suffix}")
        number += 1
    return candidate


def decode_for_edit(raw: bytes) -> tuple[str, str] | None:
    """Decodifica um arquivo para edição em lote sem perder nada ao regravar.

    Devolve ``(texto, eol)`` com ``eol`` sendo ``"\\n"``, ``"\\r\\n"`` (o texto vem com ``\\n``
    e ``encode_text`` volta ao CRLF) ou ``""`` quando os finais de linha são mistos ou só
    ``\\r`` (o texto vem como está). Devolve ``None`` para o que não deve ser reescrito:
    bytes que não são UTF-8 válido (regravar trocaria os caracteres por ``U+FFFD``) e binários.
    """
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if "\x00" in text:
        return None
    if "\r" not in text:
        return text, "\n"
    crlf = text.count("\r\n")
    if text.count("\r") == crlf and text.count("\n") == crlf:
        return text.replace("\r\n", "\n"), "\r\n"
    return text, ""


def encode_text(text: str, eol: str) -> bytes:
    """Inverso de ``decode_for_edit``: devolve os bytes com o final de linha original."""
    if eol == "\r\n":
        text = text.replace("\n", "\r\n")
    return text.encode("utf-8")
