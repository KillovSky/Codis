"""Interpretação das edições que um servidor LSP devolve (rename, quick fix, refactor).

Funções puras, sem Tk: aceitam tanto os dicionários do protocolo quanto os objetos de
``src.lsp.protocol`` (``TextEdit``, ``WorkspaceEdit``).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

Edit = tuple[int, int, int, int, str]
"""``(linha_inicial, coluna_inicial, linha_final, coluna_final, novo_texto)``, base 0, colunas em UTF-16."""


def edit_fields(edit: Any) -> Edit:
    """Extrai ``(sl, sc, el, ec, texto)`` de um ``TextEdit`` (objeto ou dicionário)."""
    if hasattr(edit, "range"):
        rng = edit.range
        return (rng.start.line, rng.start.character, rng.end.line, rng.end.character, edit.new_text)
    rng = edit.get("range") or {}
    start, end = rng.get("start") or {}, rng.get("end") or {}
    return (
        int(start.get("line", 0)),
        int(start.get("character", 0)),
        int(end.get("line", 0)),
        int(end.get("character", 0)),
        edit.get("newText", ""),
    )


def sort_for_apply(edits: Iterable[Any]) -> list[Edit]:
    """Edições em ordem segura para aplicar uma a uma: de trás para frente.

    Ordenar só pela linha deixava as edições de uma mesma linha na ordem original, e a
    primeira deslocava as colunas das seguintes (ex.: renomear dois usos na mesma linha).
    """
    return sorted((edit_fields(e) for e in edits), key=lambda e: (e[0], e[1], e[2], e[3]), reverse=True)


def utf16_to_index(line_text: str, units: int) -> int:
    """Converte uma coluna em unidades UTF-16 (como o LSP conta) para o índice no texto Python/Tk.

    Caracteres fora do plano básico (emoji, por exemplo) ocupam 2 unidades no LSP e 1 no Tk.
    """
    if units <= 0:
        return 0
    used = 0
    for index, char in enumerate(line_text):
        if used >= units:
            return index
        used += 2 if ord(char) > 0xFFFF else 1
    return len(line_text)


def normalize_workspace_edit(edit: Any) -> dict[str, list[Any]]:
    """Reduz um ``WorkspaceEdit`` (dicionário ou objeto) a ``{uri: [TextEdit, ...]}``.

    Cobre ``changes`` e ``documentChanges`` (apenas ``TextDocumentEdit``; criar, renomear e
    apagar arquivos não são aplicados aqui). Devolve ``{}`` para ``None`` ou formatos desconhecidos.
    """
    if not edit:
        return {}
    if isinstance(edit, dict):
        changes = edit.get("changes") or {}
        document_changes = edit.get("documentChanges") or []
    else:
        changes = getattr(edit, "changes", None) or {}
        document_changes = getattr(edit, "document_changes", None) or []

    merged: dict[str, list[Any]] = {}
    if isinstance(changes, dict):
        for uri, edits in changes.items():
            if uri and edits:
                merged.setdefault(uri, []).extend(edits)
    if isinstance(document_changes, list):
        for change in document_changes:
            if not isinstance(change, dict) or "kind" in change:
                continue  # CreateFile/RenameFile/DeleteFile
            uri = (change.get("textDocument") or {}).get("uri", "")
            edits = change.get("edits") or []
            if uri and edits:
                merged.setdefault(uri, []).extend(edits)
    return merged
