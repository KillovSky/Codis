"""GNU nano: arquivos ``.nanorc`` com ``syntax`` e ``color``. A cor em si não diz o papel; ele é deduzido do regex."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

from .. import registry, textmate
from ..common import decode, title_of
from ..model import Extension, LanguageSpec
from ..registry import Format
from ..sources import Bundle
from ..themes import slug

_MAX_FILES = 300
_WORDS = re.compile(r"^\\[<b]\(?[\w|\\.\-]+(?:\|[\w|\\.\-]+)*\)?\\[>b]$")
_EXT = re.compile(r"\\\.\(?([\w|]+)\)?\$")


def _files(bundle: Bundle) -> list[str]:
    out = []
    for rel in bundle.with_suffix(".nanorc", ".nanorc.in")[:_MAX_FILES]:
        if b"syntax" in (bundle.read(rel) or b""):
            out.append(rel)
    return out


def _is_nano(root: Path) -> bool:
    return bool(_files(Bundle(root)))


def _posix(regex: str) -> str:
    """Do regex estendido do nano (``\\<``, ``\\>``, classes POSIX) para o do Python."""
    regex = regex.replace("\\<", "\\b").replace("\\>", "\\b")
    for name, cls in (("alpha", "A-Za-z"), ("digit", "0-9"), ("alnum", "A-Za-z0-9"), ("upper", "A-Z"), ("lower", "a-z"), ("space", r"\s"), ("blank", r" \t")):
        regex = regex.replace(f"[:{name}:]", cls)
    return regex


def _scope(regex: str, comment: str) -> str | None:
    if _WORDS.match(regex):
        return "keyword.control"
    if comment and regex.startswith(re.escape(comment)[:2]):
        return "comment.line"
    if regex.startswith(("#", "//", "--", "/\\*", "\\/\\/")):
        return "comment.line"
    if regex.startswith(('"', "'", '\\"', "\\'")) or "\\\"" in regex[:6]:
        return "string.quoted"
    if re.fullmatch(r"[\\\[\]0-9a-zA-Z.+*?()|_\-x ]*(?:0-9|\\d)[\\\[\]0-9a-zA-Z.+*?()|_\-x ]*", regex) and "[0-9" in regex + "[":
        return "constant.numeric"
    return None


def language_from_nanorc(text: str, known: set[str]) -> LanguageSpec | None:
    name, exts, comment = "", [], ""
    patterns: list[dict[str, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            parts = shlex.split(line, posix=True)
        except ValueError:
            continue
        if not parts:
            continue
        head = parts[0]
        if head == "syntax" and len(parts) >= 2 and not name:
            name = parts[1]
            for rx in parts[2:]:
                for e in _EXT.findall(rx):
                    exts.extend(f".{x.lower()}" for x in e.split("|"))
        elif head == "comment" and len(parts) >= 2:
            comment = parts[1].strip()
        elif head in ("color", "icolor") and len(parts) >= 3:
            rest = parts[2:]
            if rest[0].startswith("start="):
                start = rest[0][6:].strip('"')
                end = next((r[4:].strip('"') for r in rest if r.startswith("end=")), "")
                scope = _scope(start, comment) or None
                if scope and end:
                    patterns.append({"name": scope, "begin": _posix(start), "end": _posix(end)})
                continue
            for rx in rest:
                scope = _scope(rx, comment)
                if scope:
                    patterns.append({"name": scope, "match": _posix(rx)})
    lid = slug(name).replace("_", "-")
    if not lid or lid in known or not exts or lid == "default":
        return None
    spec = LanguageSpec(id=lid, label=name or title_of(lid), extensions=sorted(set(exts)), comment=comment or None)
    spec.patterns, spec.keywords = textmate.grammar_to_tokens({"patterns": patterns})
    return spec


def load_nano(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    ext = Extension(id=f"nano.{slug(root.name)}", name=root.name, version="0", kind="nano", path=root)
    for rel in _files(bundle):
        lang = language_from_nanorc(decode(bundle.read(rel) or b""), known)
        if lang and not any(x.id == lang.id for x in ext.languages):
            ext.languages.append(lang)
        elif lang is None:
            ext.warnings.append(f"{Path(rel).name}: sem extensões de arquivo ou realce reconhecível")
    return ext


registry.register(Format(
    "nano", "GNU nano", _is_nano, load_nano, priority=67, suffixes=(".nanorc",), provides="sintaxes (realce por regex)",
))
