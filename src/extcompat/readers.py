"""Leitores de extensões: VS Code, Zed e Vim/Neovim. Só lê dados; nada é executado."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

from . import registry, textmate
from .common import (
    MAX_FILE_BYTES,
    lang_id,
    parse_language_configuration,
    parse_snippets,
    read_bytes,
    read_json,
)
from .jsonc import as_dict
from .model import CodeCommand, CodeInfo, Extension, LanguageSpec
from .registry import Format
from .themes import from_nvim_lua, from_vim, from_vscode, from_zed, slug

__all__ = [
    "detect_kind", "lang_id", "load_vim", "load_vscode", "load_zed",
    "parse_language_configuration", "parse_snippets", "read_extension",
]

# Chaves de ``contributes`` que dependem de código ou de partes do VS Code que o Codis não tem.
_UNSUPPORTED = {
    "commands": "comandos", "keybindings": "atalhos", "menus": "menus", "views": "painéis",
    "viewsContainers": "contêineres de painéis", "debuggers": "adaptadores de depuração",
    "taskDefinitions": "definições de tarefas", "customEditors": "editores customizados",
    "problemMatchers": "problem matchers", "walkthroughs": "tutoriais",
    "iconThemes": "temas de ícones de arquivo", "productIconThemes": "temas de ícones do produto",
    "colors": "cores novas para o VS Code", "semanticTokenTypes": "tipos de token semântico",
    "authentication": "autenticação", "notebooks": "notebooks", "terminal": "perfis de terminal",
    "jsonValidation": "validação de JSON", "typescriptServerPlugins": "plugins do servidor TypeScript",
    "languageModelTools": "ferramentas de modelo de linguagem", "chatParticipants": "participantes de chat",
}


def _nls(root: Path) -> dict[str, str]:
    data = read_json(root, "package.nls.json")
    if not isinstance(data, dict):
        return {}
    return {k: (v.get("message", "") if isinstance(v, dict) else str(v)) for k, v in data.items()}


def _resolve(value: Any, table: dict[str, str]) -> str:
    text = str(value or "")
    m = re.fullmatch(r"%([^%]+)%", text)
    return table.get(m.group(1), m.group(1)) if m else text


def _vscode_theme(root: Path, rel: str, depth: int = 0) -> dict[str, Any] | None:
    data = read_json(root, rel)
    if not isinstance(data, dict):
        return None
    inc = data.get("include")
    if isinstance(inc, str) and depth < 3:
        base_rel = (Path(rel).parent / inc).as_posix()
        base = _vscode_theme(root, base_rel, depth + 1)
        if base:
            merged = dict(base)
            merged["colors"] = {**(base.get("colors") or {}), **(data.get("colors") or {})}
            merged["tokenColors"] = [*(base.get("tokenColors") or []), *(data.get("tokenColors") or [])]
            merged.update({k: v for k, v in data.items() if k not in ("colors", "tokenColors", "include")})
            return merged
    return data


def load_vscode(root: Path, known: set[str]) -> Extension:
    pkg = read_json(root, "package.json")
    if not isinstance(pkg, dict):
        raise ValueError("package.json ausente ou inválido")
    nls = _nls(root)
    name = str(pkg.get("name") or root.name)
    publisher = str(pkg.get("publisher") or "local")
    ext = Extension(
        id=re.sub(r"[^a-z0-9._-]+", "-", f"{publisher}.{name}".lower()),
        name=_resolve(pkg.get("displayName"), nls) or name,
        version=str(pkg.get("version") or "0"),
        kind="vscode",
        path=root,
        publisher=publisher,
        description=_resolve(pkg.get("description"), nls),
    )
    contributes = as_dict(pkg.get("contributes"))

    for entry in contributes.get("themes") or []:
        if not isinstance(entry, dict) or not entry.get("path"):
            continue
        data = _vscode_theme(root, str(entry["path"]))
        if data is None:
            ext.warnings.append(f"tema ilegível: {entry.get('path')}")
            continue
        label = _resolve(entry.get("label"), nls) or Path(str(entry["path"])).stem
        ext.themes.append(
            from_vscode(
                data, theme_id=f"{slug(name)}_{slug(label)}", name=label,
                ui_theme=str(entry.get("uiTheme") or ""),
            )
        )

    for entry in contributes.get("snippets") or []:
        if isinstance(entry, dict) and entry.get("path") and entry.get("language"):
            ext.snippets.extend(
                parse_snippets(read_json(root, str(entry["path"])), lang_id(str(entry["language"])))
            )

    grammars: dict[str, list[dict[str, Any]]] = {}
    for g in contributes.get("grammars") or []:
        if isinstance(g, dict) and g.get("language") and g.get("path"):
            grammars.setdefault(lang_id(str(g["language"])), []).append(g)

    for entry in contributes.get("languages") or []:
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        lid = lang_id(str(entry["id"]))
        if lid in known:
            ext.ignored.append(f"linguagem '{lid}' já existe no Codis (realce nativo mantido)")
            continue
        exts = [e if e.startswith(".") else f".{e}" for e in entry.get("extensions") or [] if isinstance(e, str)]
        if entry.get("filenames"):
            ext.warnings.append(f"'{lid}': nomes de arquivo sem extensão não são associados")
        if not exts:
            continue
        aliases = entry.get("aliases")
        label = str(aliases[0]) if isinstance(aliases, list) and aliases else lid
        spec = LanguageSpec(id=lid, label=label, extensions=[e.lower() for e in exts])
        if entry.get("configuration"):
            conf = read_json(root, str(entry["configuration"]))
            if isinstance(conf, dict):
                spec.comment, spec.comment_block, spec.bracket_pairs = parse_language_configuration(conf)
        for g in grammars.get(lid, [])[:1]:
            raw = read_bytes(root, str(g["path"]))
            if raw is None:
                continue
            try:
                spec.patterns, spec.keywords = textmate.grammar_to_tokens(textmate.load_grammar(raw))
            except Exception as exc:
                ext.warnings.append(f"gramática de '{lid}' não pôde ser lida: {type(exc).__name__}")
        ext.languages.append(spec)

    for key, label in _UNSUPPORTED.items():
        if contributes.get(key):
            ext.ignored.append(label)
    if pkg.get("main") or pkg.get("browser"):
        ext.ignored.append("código JavaScript da extensão (só roda se a execução de código for liberada)")
    ext.code = _vscode_code(root, pkg, nls)
    if pkg.get("extensionPack"):
        ext.ignored.append("pacote de extensões (instale cada uma separadamente)")
    return ext


def _vscode_code(root: Path, pkg: dict[str, Any], nls: dict[str, str]) -> CodeInfo | None:
    """Entrada Node e comandos declarados, para quem liberar a execução de código."""
    main = pkg.get("main")
    if not isinstance(main, str) or not main:
        return None
    entry = main.removeprefix("./")
    if not any(read_bytes(root, cand) is not None for cand in (entry, entry + ".js", entry + "/index.js")):
        return None
    commands = []
    for item in as_dict(pkg.get("contributes")).get("commands") or []:
        if isinstance(item, dict) and isinstance(item.get("command"), str):
            title = _resolve(item.get("title"), nls) or item["command"]
            commands.append(CodeCommand(item["command"], title, _resolve(item.get("category"), nls)))
    return CodeInfo(runtime="node", entry=entry, commands=commands)


def _scm_tokens(
    scm: str, line_comments: list[str], block: tuple[str, str] | None
) -> tuple[list[tuple[str, str]], list[str]]:
    """Extrai de um ``highlights.scm`` do Tree-sitter só as palavras literais capturadas."""
    buckets: dict[str, list[str]] = {}
    for body, cap in re.findall(r'\[\s*((?:"[^"\n]*"\s*)+)\]\s*@([\w.]+)', scm):
        buckets.setdefault(cap, []).extend(re.findall(r'"([^"\n]*)"', body))
    for word, cap in re.findall(r'(?m)^\s*"([^"\n]+)"\s*@([\w.]+)', scm):
        buckets.setdefault(cap, []).append(word)

    def regex_for(words: list[str]) -> str | None:
        uniq = sorted({w for w in words if w and len(w) <= 40}, key=lambda w: (-len(w), w))
        if not uniq:
            return None
        alt = "|".join(re.escape(w) for w in uniq)
        return rf"\b(?:{alt})\b" if all(re.fullmatch(r"\w+", w) for w in uniq) else f"(?:{alt})"

    tokens: list[tuple[str, str]] = []
    keywords: list[str] = []
    for prefix in line_comments:
        p = prefix.strip()
        if p:
            tokens.append(("comment_line", re.escape(p) + r"[^\n]*"))
            break
    if block:
        tokens.append(("comment_block", re.escape(block[0].strip()) + r"[\s\S]{0,8000}?" + re.escape(block[1].strip())))
    if any(c.startswith("string") for c in buckets) or re.search(r"@string\b", scm):
        tokens.append(("string", r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\''))
    if re.search(r"@number\b", scm):
        tokens.append(("number", r"\b\d[\d_]*(?:\.\d+)?\b"))
    wanted = (
        ("keyword", ("keyword", "keyword.control", "keyword.function", "keyword.return", "conditional", "repeat", "include")),
        ("operator", ("operator",)),
        ("class_name", ("type", "type.builtin")),
        ("bool", ("constant.builtin", "boolean", "constant")),
        ("builtin", ("function.builtin", "variable.builtin")),
    )
    for tag, caps in wanted:
        words = [w for c in caps for w in buckets.get(c, [])]
        pattern = regex_for(words)
        if pattern:
            tokens.append((tag, pattern))
            if tag in ("keyword", "bool", "builtin"):
                keywords.extend(w for w in words if w.isidentifier())
    return tokens, sorted(set(keywords))[:500]


def load_zed(root: Path, known: set[str]) -> Extension:
    raw = read_bytes(root, "extension.toml")
    if raw is None:
        raise ValueError("extension.toml ausente")
    meta = tomllib.loads(raw.decode("utf-8", errors="replace"))
    ext_id = str(meta.get("id") or root.name)
    ext = Extension(
        id=re.sub(r"[^a-z0-9._-]+", "-", f"zed.{ext_id}".lower()), name=str(meta.get("name") or ext_id),
        version=str(meta.get("version") or "0"), kind="zed", path=root,
        publisher=", ".join(meta.get("authors") or []) if isinstance(meta.get("authors"), list) else "",
        description=str(meta.get("description") or ""),
    )
    themes_dir = root / "themes"
    if themes_dir.is_dir():
        for f in sorted(themes_dir.glob("*.json")):
            doc = read_json(root, f"themes/{f.name}")
            if isinstance(doc, dict):
                ext.themes.extend(from_zed(doc, prefix=f"zed_{slug(ext_id)}"))
            else:
                ext.warnings.append(f"tema ilegível: {f.name}")
    snippets_dir = root / "snippets"
    if snippets_dir.is_dir():
        for f in sorted(snippets_dir.glob("*.json")):
            ext.snippets.extend(parse_snippets(read_json(root, f"snippets/{f.name}"), lang_id(f.stem)))
    langs_dir = root / "languages"
    if langs_dir.is_dir():
        for conf in sorted(langs_dir.glob("*/config.toml")):
            try:
                cfg = tomllib.loads(conf.read_text(encoding="utf-8", errors="replace"))
            except (OSError, tomllib.TOMLDecodeError):
                ext.warnings.append(f"linguagem ilegível: {conf.parent.name}")
                continue
            name = str(cfg.get("name") or conf.parent.name)
            lid = lang_id(name)
            if lid in known:
                ext.ignored.append(f"linguagem '{lid}' já existe no Codis (realce nativo mantido)")
                continue
            suffixes = [f".{s.lstrip('.')}".lower() for s in cfg.get("path_suffixes") or [] if isinstance(s, str)]
            if not suffixes:
                continue
            line_c = [c for c in cfg.get("line_comments") or [] if isinstance(c, str)]
            bc = cfg.get("block_comment")
            block = (str(bc[0]).strip(), str(bc[-1]).strip()) if isinstance(bc, list) and len(bc) >= 2 else None
            brackets = [
                (str(b["start"]), str(b["end"])) for b in cfg.get("brackets") or []
                if isinstance(b, dict) and "start" in b and "end" in b
            ]
            spec = LanguageSpec(
                id=lid, label=name, extensions=suffixes,
                comment=line_c[0].strip() if line_c else None, comment_block=block, bracket_pairs=brackets,
            )
            scm = conf.parent / "highlights.scm"
            if scm.is_file() and scm.stat().st_size <= MAX_FILE_BYTES:
                spec.patterns, spec.keywords = _scm_tokens(
                    scm.read_text(encoding="utf-8", errors="replace"), line_c, block
                )
            elif line_c or block:
                spec.patterns, spec.keywords = _scm_tokens("", line_c, block)
            ext.languages.append(spec)
    for section, label in (
        ("grammars", "gramáticas Tree-sitter (WASM)"),
        ("language_servers", "servidores de linguagem"),
        ("context_servers", "servidores de contexto"),
        ("slash_commands", "comandos de barra"),
        ("indexed_docs_providers", "provedores de documentação"),
    ):
        if meta.get(section):
            ext.ignored.append(label)
    return ext


def load_vim(path: Path) -> Extension:
    """Esquema de cores avulso (``.vim``/``.lua``) ou pasta com ``colors/``."""
    files: list[Path]
    if path.is_file():
        files, base = [path], path.stem
    else:
        files = sorted([*path.glob("colors/*.vim"), *path.glob("colors/*.lua")])[:60]
        base = path.name
    ext = Extension(id=f"vim.{slug(base)}", name=base, version="0", kind="vim", path=path)
    for f in files:
        try:
            if f.stat().st_size > MAX_FILE_BYTES:
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        theme_id = f"vim_{slug(f.stem)}"
        spec = (from_nvim_lua if f.suffix == ".lua" else from_vim)(text, theme_id=theme_id, name=f.stem)
        if spec is None:
            ext.warnings.append(f"{f.name}: nenhuma cor literal encontrada")
        else:
            ext.themes.append(spec)
    return ext


def _is_vscode(path: Path) -> bool:
    return (path / "package.json").is_file()


def _is_zed(path: Path) -> bool:
    return (path / "extension.toml").is_file()


def _is_vim(path: Path) -> bool:
    return any((path / "colors").glob("*.vim")) or any((path / "colors").glob("*.lua"))


registry.register(Format(
    "vscode", "VS Code", _is_vscode, lambda p, k: load_vscode(p, k), priority=20,
    suffixes=(".vsix",), provides="temas, snippets, linguagens e gramáticas",
))
registry.register(Format(
    "zed", "Zed", _is_zed, lambda p, k: load_zed(p, k), priority=21,
    provides="temas, snippets e linguagens",
))
registry.register(Format(
    "vim", "Vim/Neovim", _is_vim, lambda p, k: load_vim(p), priority=90,
    suffixes=(".vim", ".lua"), provides="esquemas de cores",
))


def detect_kind(path: Path) -> str | None:
    """Tipo da extensão na pasta (ou no arquivo avulso) dada, ou ``None`` se não for reconhecida."""
    fmt = registry.detect(path)
    return fmt.kind if fmt else None


def read_extension(path: Path, known: set[str]) -> Extension:
    fmt = registry.detect(path)
    if fmt is None:
        raise ValueError(
            "formato não reconhecido (esperado: extensão ou tema de VS Code, Zed, Vim/Neovim, "
            "Sublime Text, JetBrains, Emacs, Eclipse, Pulsar/Atom, Brackets, IDLE ou Thonny)"
        )
    ext = fmt.load(path, known)
    if ext.empty and fmt.kind != "generic":
        # O formato foi reconhecido mas não rendeu nada (tema montado por funções, por exemplo):
        # a leitura heurística ainda pode achar as cores.
        generic = registry.get("generic")
        if generic is not None and generic.detect(path):
            return generic.load(path, known)
    return ext
