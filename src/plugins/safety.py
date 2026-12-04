"""Verificações estáticas e extração segura de plugins. Sem Tkinter.

A análise aqui é um aviso ao usuário, não uma sandbox: um plugin roda no mesmo
processo do Codis e, no fim das contas, com as mesmas permissões dele. O que a
análise faz é apontar o que merece atenção antes de aceitar um plugin (imports
de rede, processos, chamadas dinâmicas) e garantir que a confiança dada a um
plugin vale para *todos* os arquivos dele, não só para o ponto de entrada.
"""

from __future__ import annotations

import ast
import hashlib
import io
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

BLOCKED_MODULES: frozenset[str] = frozenset(
    {
        "ctypes",
        "subprocess",
        "socket",
        "ssl",
        "multiprocessing",
        "pty",
        "termios",
        "tty",
        "winreg",
        "winrm",
        "_winapi",
        "msvcrt",
        "cffi",
        "os",
        "importlib",
        "runpy",
        "code",
        "codeop",
        "builtins",
        "posix",
        "nt",
    }
)

WARN_MODULES: frozenset[str] = frozenset(
    {
        "pathlib",
        "shutil",
        "requests",
        "urllib",
        "http",
        "ftplib",
        "smtplib",
        "imaplib",
        "threading",
        "concurrent",
        "asyncio",
        "pickle",
        "shelve",
        "marshal",
        "sys",
        "tempfile",
        "webbrowser",
        "sqlite3",
    }
)

DANGEROUS_CALLS: frozenset[str] = frozenset({"eval", "exec", "compile", "__import__"})
_REFLECTION_CALLS: frozenset[str] = frozenset({"getattr", "setattr", "delattr"})
_INTERNAL_ATTRS: frozenset[str] = frozenset(
    {
        "__subclasses__",
        "__globals__",
        "__builtins__",
        "__code__",
        "__closure__",
        "__bases__",
        "__mro__",
        "f_globals",
        "f_builtins",
        "gi_frame",
        "tb_frame",
    }
)

MAX_PLUGIN_BYTES = 50 * 1024 * 1024
MAX_PLUGIN_FILES = 2000
_IMPORT_FALLBACK = re.compile(r"^\s*(?:import|from)\s+([\w.]+)", re.MULTILINE)


@dataclass
class Findings:
    """Resultado da análise estática de um ou mais arquivos."""

    blocked: list[str] = field(default_factory=list)
    warned: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)

    def merge(self, other: Findings) -> None:
        for mine, theirs in (
            (self.blocked, other.blocked),
            (self.warned, other.warned),
            (self.calls, other.calls),
        ):
            mine.extend(x for x in theirs if x not in mine)

    @property
    def flagged(self) -> list[str]:
        """Tudo o que impede o carregamento silencioso (imports bloqueados e chamadas dinâmicas)."""
        return [*self.blocked, *self.calls]

    def __bool__(self) -> bool:
        return bool(self.blocked or self.warned or self.calls)


def _classify(module: str, out: Findings) -> None:
    root = module.split(".")[0]
    if module in BLOCKED_MODULES or root in BLOCKED_MODULES:
        if module not in out.blocked:
            out.blocked.append(module)
    elif (module in WARN_MODULES or root in WARN_MODULES) and module not in out.warned:
        out.warned.append(module)


def scan_source(source: str) -> Findings:
    """Analisa o código de um arquivo.

    Usa a AST; só cai para expressão regular quando o arquivo não compila, para
    que um arquivo ilegível não escape da verificação. Imports citados em
    comentários ou textos não contam.
    """
    out = Findings()
    try:
        tree = ast.parse(source, mode="exec")
    except (SyntaxError, ValueError):
        for match in _IMPORT_FALLBACK.finditer(source):
            _classify(match.group(1), out)
        return out

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                _classify(alias.name, out)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                _classify(node.module, out)
        elif isinstance(node, ast.Call):
            label = _dynamic_call_label(node)
            if label and label not in out.calls:
                out.calls.append(label)
        elif isinstance(node, ast.Attribute) and node.attr in _INTERNAL_ATTRS:
            label = f"acesso a .{node.attr}"
            if label not in out.calls:
                out.calls.append(label)
    return out


def _dynamic_call_label(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Name):
        if func.id in DANGEROUS_CALLS:
            return f"{func.id}()"
        if func.id in _REFLECTION_CALLS and len(node.args) >= 2:
            name = node.args[1]
            if isinstance(name, ast.Constant) and isinstance(name.value, str):
                if name.value.startswith("__") and name.value.endswith("__"):
                    return f"{func.id}(..., {name.value!r})"
            elif not isinstance(name, ast.Constant):
                return f"{func.id}() com nome dinâmico"
    elif isinstance(func, ast.Attribute) and func.attr in DANGEROUS_CALLS:
        return f".{func.attr}()"
    return ""


def plugin_sources(path: Path) -> dict[str, str]:
    """Texto de todos os ``.py`` de um plugin (arquivo, pasta ou ZIP), por caminho relativo.

    Arquivos acima do limite total são ignorados na leitura (o carregamento recusa
    esses plugins por outro caminho).
    """
    files: dict[str, str] = {}
    total = 0
    try:
        if path.is_dir():
            for item in sorted(path.rglob("*.py")):
                if "__pycache__" in item.parts or not item.is_file():
                    continue
                total += item.stat().st_size
                if total > MAX_PLUGIN_BYTES or len(files) >= MAX_PLUGIN_FILES:
                    break
                files[item.relative_to(path).as_posix()] = item.read_text("utf-8", errors="replace")
        elif path.suffix == ".zip":
            with zipfile.ZipFile(path) as zf:
                for info in sorted(zf.infolist(), key=lambda i: i.filename):
                    if info.is_dir() or not info.filename.endswith(".py"):
                        continue
                    total += info.file_size
                    if total > MAX_PLUGIN_BYTES or len(files) >= MAX_PLUGIN_FILES:
                        break
                    files[info.filename] = zf.read(info).decode("utf-8", errors="replace")
        elif path.suffix == ".py" and path.is_file():
            files[path.name] = path.read_text("utf-8", errors="replace")
    except (OSError, zipfile.BadZipFile, RuntimeError):
        return files
    return files


def scan_plugin(path: Path) -> Findings:
    """Analisa todos os arquivos Python do plugin."""
    out = Findings()
    for source in plugin_sources(path).values():
        out.merge(scan_source(source))
    return out


def fingerprint(path: Path) -> str | None:
    """SHA-256 do conteúdo de todos os ``.py`` do plugin; ``None`` se não houver código.

    Qualquer arquivo alterado, incluindo módulos auxiliares, muda o resultado.
    """
    files = plugin_sources(path)
    if not files:
        return None
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(files[name].encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


# Manifesto


def read_manifest_static(source: str) -> dict[str, Any]:
    """Lê o ``MANIFEST`` de um plugin sem executá-lo.

    Aceita ``MANIFEST = PluginManifest(name=..., ...)`` ou um dicionário literal.
    Só valores literais são lidos; qualquer outra coisa é ignorada.
    """
    try:
        tree = ast.parse(source, mode="exec")
    except (SyntaxError, ValueError):
        return {}
    for node in tree.body:
        value: ast.expr | None = None
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "MANIFEST" for t in node.targets
        ):
            value = node.value
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "MANIFEST"
        ):
            value = node.value
        if value is None:
            continue
        if isinstance(value, ast.Call):
            return _literal_kwargs(value.keywords)
        try:
            data = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            return {}
        return data if isinstance(data, dict) else {}
    return {}


def _literal_kwargs(keywords: list[ast.keyword]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for kw in keywords:
        if kw.arg is None:
            continue
        try:
            out[kw.arg] = ast.literal_eval(kw.value)
        except (ValueError, SyntaxError):
            continue
    return out


def version_tuple(text: str) -> tuple[int, ...]:
    """``"1.2.3"`` -> ``(1, 2, 3)``; partes não numéricas viram 0."""
    parts: list[int] = []
    for chunk in str(text or "0").split("."):
        match = re.match(r"\d+", chunk.strip())
        parts.append(int(match.group()) if match else 0)
    return tuple(parts) or (0,)


def compat_problem(
    manifest: Any, app_version: str, api_version: str
) -> str:
    """Motivo pelo qual o plugin não pode rodar nesta versão do Codis, ou ``""``."""
    min_codis = getattr(manifest, "min_codis", "") or ""
    if min_codis and version_tuple(min_codis) > version_tuple(app_version):
        return f"exige o Codis {min_codis} ou mais novo (esta é a {app_version})"
    wanted = getattr(manifest, "api_version", "") or ""
    if wanted and version_tuple(wanted)[0] > version_tuple(api_version)[0]:
        return f"usa a API {wanted}, mais nova que a {api_version} deste Codis"
    return ""


# Extração


class UnsafeArchiveError(RuntimeError):
    """O ZIP tem uma entrada que escaparia da pasta de destino ou é grande demais."""


def common_prefix(names: list[str]) -> str:
    """Pasta única que contém tudo (``"plugin/"``), se houver, para ser descartada."""
    entries = [n for n in names if n and not n.startswith("__MACOSX/")]
    if not entries:
        return ""
    first = entries[0]
    if "/" not in first:
        return ""
    candidate = first.split("/", 1)[0] + "/"
    return candidate if all(n.startswith(candidate) for n in entries) else ""


def extract_zip(
    zf: zipfile.ZipFile,
    dest: Path,
    *,
    max_bytes: int = MAX_PLUGIN_BYTES,
    max_files: int = MAX_PLUGIN_FILES,
) -> None:
    """Extrai ``zf`` em ``dest`` recusando caminhos fora dele e arquivos desproporcionais.

    O tamanho é conferido durante a leitura, não pelo cabeçalho do ZIP, que pode mentir.
    """
    names = zf.namelist()
    if len(names) > max_files:
        raise UnsafeArchiveError("O plugin tem arquivos demais.")
    prefix = common_prefix(names)
    root = dest.resolve()
    written = 0
    for info in zf.infolist():
        name = info.filename
        if info.is_dir() or name.startswith("__MACOSX/"):
            continue
        rel = name[len(prefix):] if prefix and name.startswith(prefix) else name
        if not rel:
            continue
        target = (root / rel).resolve()
        if target != root and root not in target.parents:
            raise UnsafeArchiveError(f"Entrada insegura no ZIP do plugin: {name!r}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info) as src, open(target, "wb") as out:
            while chunk := src.read(65536):
                written += len(chunk)
                if written > max_bytes:
                    raise UnsafeArchiveError("O plugin excede o tamanho máximo permitido.")
                out.write(chunk)


def is_zip_bytes(data: bytes) -> bool:
    """``True`` se ``data`` parece um ZIP legível."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)):
            return True
    except zipfile.BadZipFile:
        return False
