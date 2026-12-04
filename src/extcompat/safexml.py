"""Leitura de XML de terceiros sem entidades declaradas (proteção contra expansão de entidades)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET  # noqa: S405 - entradas com ENTITY são recusadas antes de ler

_ENTITY = re.compile(rb"<!ENTITY", re.IGNORECASE)


def parse_xml(raw: bytes) -> ET.Element | None:
    """Raiz do documento, ou ``None`` se for inválido ou declarar entidades."""
    if _ENTITY.search(raw):
        return None
    try:
        return ET.fromstring(raw)  # noqa: S314 - ver acima
    except (ET.ParseError, ValueError, RecursionError):
        return None


def local(tag: str) -> str:
    """Nome do elemento sem o espaço de nomes (``{ns}tag`` vira ``tag``)."""
    return tag.rsplit("}", 1)[-1]


def children(el: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in el if local(c.tag) == name]


def child(el: ET.Element, name: str) -> ET.Element | None:
    return next((c for c in el if local(c.tag) == name), None)


def descendants(el: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in el.iter() if local(c.tag) == name]


_DOCTYPE = re.compile(rb"<!DOCTYPE[^\[>]*(?:\[(.*?)\])?\s*>", re.DOTALL | re.IGNORECASE)
_ENTITY_DECL = re.compile(rb"<!ENTITY\s+([\w.-]+)\s+(?:\"([^\"]*)\"|'([^']*)')\s*>")
MAX_EXPANDED = 8 * 1024 * 1024


def parse_xml_entities(raw: bytes) -> ET.Element | None:
    """Como ``parse_xml``, mas aceita entidades simples declaradas no DOCTYPE (as sintaxes do Kate usam).

    A expansão é feita aqui, em uma passada só e sem entidades dentro de entidades, com limite de
    tamanho; o analisador de XML nunca vê a declaração.
    """
    m = _DOCTYPE.search(raw)
    if m is None:
        return parse_xml(raw)
    table: dict[bytes, bytes] = {}
    for decl in _ENTITY_DECL.finditer(m.group(1) or b""):
        value = decl.group(2) if decl.group(2) is not None else decl.group(3)
        if b"&" in value or len(table) >= 2000:
            return None
        table[decl.group(1)] = value
    body = raw[: m.start()] + raw[m.end() :]
    if table:
        body = re.sub(rb"&([\w.-]+);", lambda x: table.get(x.group(1), x.group(0)), body)
    if len(body) > MAX_EXPANDED:
        return None
    return parse_xml(body)
