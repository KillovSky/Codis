"""Catálogo das dependências opcionais do Codis e verificação do que está instalado.

Reúne em um só lugar tudo o que o Codis, o build e o desenvolvimento podem pedir
(``requirements.txt``, extras do ``pyproject.toml``, ferramentas de build) para que o
gerenciador de pacotes mostre o quadro completo antes de algo falhar.

A verificação **não importa** os pacotes. Importar ``python-mpv`` ou ``python-vlc`` sem a
biblioteca nativa levanta ``OSError``/``NotImplementedError`` (e uma DLL incompatível pode
derrubar o processo), então a presença é checada com ``importlib.util.find_spec`` e a
versão com ``importlib.metadata``. Bibliotecas do sistema (libmpv, libVLC) são procuradas
no disco, sem carregá-las.

Este módulo usa só a biblioteca padrão e não depende de Tk.
"""

from __future__ import annotations

import contextlib
import ctypes.util
import importlib.metadata
import importlib.util
import json
import platform as _platform
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

OK = "ok"
OUTDATED = "outdated"
MISSING = "missing"
NO_LIB = "no_lib"
BLOCKED = "blocked"
NOT_APPLICABLE = "n/a"

GROUPS: tuple[tuple[str, str], ...] = (
    ("trash", "Lixeira"),
    ("images", "Imagens"),
    ("preview", "Preview e exportação"),
    ("archives", "Arquivos compactados"),
    ("network", "Rede e colaboração"),
    ("terminal", "Terminal"),
    ("system", "Sistema e desempenho"),
    ("encoding", "Codificação de texto"),
    ("config", "Formatos de configuração"),
    ("media", "Mídia (Zen Player)"),
    ("lang", "Linguagens e depuração"),
    ("quality", "Qualidade de código"),
    ("data", "Bancos de dados"),
    ("build", "Compilar o Codis"),
    ("dev", "Desenvolver no Codis"),
)


@dataclass(frozen=True)
class SystemLib:
    """Biblioteca nativa que o pacote Python usa e que o pip não instala."""

    label: str
    names: tuple[str, ...]
    paths: tuple[str, ...] = ()
    help: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Dep:
    """Uma dependência opcional."""

    pkg: str
    min: str
    group: str
    desc: str
    module: str
    dist: str = ""
    platform: str = ""
    python_lt: tuple[int, ...] = ()
    lib: SystemLib | None = None
    manual: bool = False
    """``True`` impede a instalação em lote: só instala quando o usuário pedir esse pacote."""

    @property
    def spec(self) -> str:
        """Requisito para o pip (``pacote>=versão``)."""
        return f"{self.pkg}>={self.min}"

    @property
    def distribution(self) -> str:
        return self.dist or self.pkg


@dataclass(frozen=True)
class Probe:
    """Pacotes encontrados em um interpretador: ``modules`` (módulo -> existe) e ``versions`` (pacote -> versão)."""

    modules: dict[str, bool]
    versions: dict[str, str]


@dataclass(frozen=True)
class DepStatus:
    """Resultado da verificação de uma dependência."""

    dep: Dep
    state: str
    version: str = ""
    lib_path: str = ""


LIBMPV = SystemLib(
    label="libmpv",
    names=("mpv-2", "libmpv-2", "mpv-1", "libmpv", "mpv"),
    paths=(
        "/usr/lib/x86_64-linux-gnu/libmpv.so.2",
        "/usr/lib/libmpv.so.2",
        "/usr/local/lib/libmpv.dylib",
        "/opt/homebrew/lib/libmpv.dylib",
    ),
    help={
        "win32": "Baixe o libmpv (libmpv-2.dll) e coloque a DLL na pasta do Python ou em uma pasta do PATH.",
        "darwin": "Instale com: brew install mpv",
        "linux": "Instale o pacote do sistema (ex.: sudo apt install libmpv2).",
    },
)

LIBVLC = SystemLib(
    label="VLC (libvlc)",
    names=("vlc", "libvlc"),
    paths=(
        r"C:\Program Files\VideoLAN\VLC\libvlc.dll",
        r"C:\Program Files (x86)\VideoLAN\VLC\libvlc.dll",
        "/Applications/VLC.app/Contents/MacOS/lib/libvlc.dylib",
        "/usr/lib/x86_64-linux-gnu/libvlc.so.5",
    ),
    help={
        "win32": "Instale o VLC (a versão de 64 bits, igual ao seu Python) em vlc.org.",
        "darwin": "Instale o VLC (brew install --cask vlc).",
        "linux": "Instale o VLC (ex.: sudo apt install vlc).",
    },
)

CATALOG: tuple[Dep, ...] = (
    Dep("send2trash", "1.8.0", "trash", "Lixeira nativa do sistema; sem ele, usa a lixeira do projeto (.codis_trash/).", "send2trash"),
    Dep("Pillow", "10.0.0", "images", "Imagens no Paint, fundo do K-UI e miniaturas da árvore de arquivos.", "PIL", dist="pillow"),
    Dep("markdown", "3.4.0", "preview", "Preview de Markdown no painel de renderização.", "markdown", dist="Markdown"),
    Dep("Pygments", "2.17.0", "preview", "Realce de sintaxe na exportação para HTML.", "pygments"),
    Dep("tkinterweb", "3.24", "preview", "Preview de HTML e CSS real no painel de renderização.", "tkinterweb", manual=True),
    Dep("py7zr", "0.20.0", "archives", "Abre arquivos .7z no visualizador de pacotes.", "py7zr"),
    Dep("rarfile", "4.0", "archives", "Abre arquivos .rar no visualizador de pacotes (precisa de unrar ou bsdtar).", "rarfile"),
    Dep("websockets", "12.0", "network", "Colaboração em tempo real e chat.", "websockets"),
    Dep("defusedxml", "0.7.1", "network", "Leitura segura de XML (WebDAV).", "defusedxml"),
    Dep("pywinpty", "3.0.5", "terminal", "Terminal com PTY real no Windows (ConPTY).", "winpty", platform="win32"),
    Dep("psutil", "5.9.0", "system", "CPU e memória em tempo real no gerenciador de processos e no monitor de desempenho.", "psutil"),
    Dep("charset-normalizer", "3.0.0", "encoding", "Detecção automática de codificação (preferido).", "charset_normalizer", dist="charset-normalizer"),
    Dep("chardet", "5.0.0", "encoding", "Detecção de codificação quando o charset-normalizer não está instalado.", "chardet"),
    Dep("tomli", "2.0.0", "config", "Leitura de TOML no Python anterior ao 3.11.", "tomli", python_lt=(3, 11)),
    Dep("tomli-w", "1.0.0", "config", "Escrita de TOML no formatador.", "tomli_w", dist="tomli_w"),
    Dep("PyYAML", "6.0", "config", "Formatação e validação de YAML.", "yaml", dist="PyYAML"),
    Dep("mutagen", "1.48.1", "media", "Capas e metadados no Zen Player.", "mutagen"),
    Dep(
        "python-mpv", "1.0.5", "media",
        "Player de vídeo via libmpv. O pip não instala a libmpv: sem ela o módulo não carrega.",
        "mpv", lib=LIBMPV, manual=True,
    ),
    Dep(
        "python-vlc", "3.0.20123", "media",
        "Player via libVLC. O pip não instala o VLC: sem ele o módulo não carrega.",
        "vlc", lib=LIBVLC, manual=True,
    ),
    Dep("python-lsp-server", "1.10.0", "lang", "Servidor LSP para Python (autocompletar, ir para definição).", "pylsp", dist="python-lsp-server"),
    Dep("debugpy", "1.8.0", "lang", "Depurador do painel de debug para Python.", "debugpy"),
    Dep("black", "24.0", "quality", "Formatador de código Python.", "black"),
    Dep("isort", "5.13", "quality", "Organiza os imports de Python.", "isort"),
    Dep("pyflakes", "3.0", "quality", "Verificador de erros do lint de Python.", "pyflakes"),
    Dep("pycodestyle", "2.11", "quality", "Verificador de estilo (PEP 8) do lint de Python.", "pycodestyle"),
    Dep("psycopg2-binary", "2.9", "data", "PostgreSQL no SQL Studio.", "psycopg2", dist="psycopg2-binary"),
    Dep("PyMySQL", "1.1", "data", "MySQL e MariaDB no SQL Studio.", "pymysql", dist="PyMySQL"),
    Dep("duckdb", "1.0", "data", "DuckDB no SQL Studio.", "duckdb"),
    Dep("pyinstaller", "6.0", "build", "Gera o executável do Codis (python package_codis.py pyinstaller).", "PyInstaller", dist="pyinstaller"),
    Dep("build", "1.0", "build", "Gera o pacote .whl/.tar.gz para publicar no PyPI.", "build"),
    Dep("twine", "5.0", "build", "Envia o pacote para o PyPI.", "twine"),
    Dep("pytest", "8.0", "dev", "Roda a suíte de testes (make test).", "pytest"),
    Dep("pytest-cov", "5.0", "dev", "Relatório de cobertura dos testes.", "pytest_cov", dist="pytest-cov"),
    Dep("ruff", "0.4", "dev", "Lint do projeto (make lint).", "ruff"),
    Dep("mypy", "1.8", "dev", "Verificação de tipos.", "mypy"),
)

# "Instalar ausentes" cobre só o que o uso comum do Codis aproveita; build, testes, linguagens,
# qualidade e bancos de dados são escolhidos por perfil ou pacote.
BATCH_GROUPS = frozenset({"trash", "images", "preview", "archives", "network", "terminal", "system", "encoding", "config", "media"})

# Conjuntos prontos: nome -> (título, pacotes).
PROFILES: dict[str, tuple[str, tuple[str, ...]]] = {
    "essential": (
        "Essenciais",
        ("send2trash", "Pillow", "markdown", "psutil", "charset-normalizer", "websockets", "Pygments", "pywinpty"),
    ),
    "build": ("Compilar o Codis", ("pyinstaller", "Pillow")),
    "dev": ("Desenvolver no Codis", ("pytest", "pytest-cov", "ruff", "black", "isort", "mypy", "pyinstaller")),
}


def _version_tuple(text: str) -> tuple[int, ...]:
    parts = []
    for chunk in re.split(r"[.\-+]", text):
        match = re.match(r"\d+", chunk)
        if not match:
            break
        parts.append(int(match.group()))
    return tuple(parts)


def version_at_least(found: str, minimum: str) -> bool:
    """``True`` se ``found`` >= ``minimum`` (compara só a parte numérica)."""
    return _version_tuple(found) >= _version_tuple(minimum)


def applies(dep: Dep, platform: str | None = None, py_version: Sequence[int] | None = None) -> bool:
    """A dependência vale para esta plataforma e versão do Python?"""
    platform = platform or sys.platform
    if dep.platform and dep.platform != platform:
        return False
    return not (dep.python_lt and tuple(py_version or sys.version_info[:2]) >= dep.python_lt)


def module_present(name: str) -> bool:
    """O módulo é encontrado no ``sys.path`` atual? (sem importá-lo)."""
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, AttributeError):
        return False


def installed_version(dep: Dep) -> str:
    """Versão instalada segundo os metadados; vazio se não houver metadados."""
    names = {dep.distribution, dep.pkg, dep.pkg.replace("-", "_"), dep.pkg.replace("_", "-")}
    for name in names:
        with contextlib.suppress(importlib.metadata.PackageNotFoundError, ValueError):
            return importlib.metadata.version(name)
    return ""


def _extra_dirs() -> list[Path]:
    dirs = [Path(sys.executable).resolve().parent, Path.cwd()]
    mpv = shutil.which("mpv")
    if mpv:
        dirs.append(Path(mpv).resolve().parent)
    return dirs


def find_system_lib(lib: SystemLib) -> str:
    """Caminho da biblioteca nativa, ou vazio se não foi encontrada (sem carregá-la)."""
    for raw in lib.paths:
        if Path(raw).exists():
            return raw
    for name in lib.names:
        with contextlib.suppress(OSError, ValueError, TypeError):
            found = ctypes.util.find_library(name)
            if found:
                return found
    if sys.platform == "win32":
        for folder in _extra_dirs():
            for name in lib.names:
                for candidate in (f"{name}.dll", f"lib{name}.dll"):
                    path = folder / candidate
                    if path.exists():
                        return str(path)
    return ""


_PROBE_SCRIPT = r"""
import importlib.metadata as md, importlib.util as iu, json, sys
req = json.loads(sys.argv[1])
out = {"modules": {}, "versions": {}}
for mod in req["modules"]:
    try:
        out["modules"][mod] = iu.find_spec(mod) is not None
    except Exception:
        out["modules"][mod] = False
for pkg, names in req["dists"].items():
    for name in names:
        try:
            out["versions"][pkg] = md.version(name)
            break
        except Exception:
            pass
print(json.dumps(out))
"""


def _dist_names(dep: Dep) -> list[str]:
    return sorted({dep.distribution, dep.pkg, dep.pkg.replace("-", "_"), dep.pkg.replace("_", "-")})


def probe_interpreter(python: str, deps: Iterable[Dep] = CATALOG, timeout: float = 25.0) -> Probe | None:
    """Pergunta a outro interpretador (um venv, por exemplo) o que ele tem instalado.

    Devolve ``None`` se o interpretador não responder; quem chama cai na checagem local.
    """
    deps = list(deps)
    request = {
        "modules": sorted({d.module for d in deps}),
        "dists": {d.pkg: _dist_names(d) for d in deps},
    }
    try:
        done = subprocess.run(  # noqa: S603
            [python, "-c", _PROBE_SCRIPT, json.dumps(request)],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=tempfile.gettempdir(),
            check=False,
        )
        data = json.loads(done.stdout.strip().splitlines()[-1])
        return Probe(dict(data["modules"]), dict(data["versions"]))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError):
        return None


def check(dep: Dep, platform: str | None = None, probe: Probe | None = None) -> DepStatus:
    """Estado de uma dependência: instalada, desatualizada, ausente ou sem a biblioteca nativa.

    Com ``probe``, usa o que outro interpretador relatou em vez de olhar o processo atual.
    """
    if not applies(dep, platform):
        return DepStatus(dep, NOT_APPLICABLE)
    lib_path = find_system_lib(dep.lib) if dep.lib else ""
    present = probe.modules.get(dep.module, False) if probe else module_present(dep.module)
    if not present:
        state = BLOCKED if dep.lib and not lib_path else MISSING
        return DepStatus(dep, state, lib_path=lib_path)
    version = probe.versions.get(dep.pkg, "") if probe else installed_version(dep)
    if dep.lib and not lib_path:
        return DepStatus(dep, NO_LIB, version)
    if version and not version_at_least(version, dep.min):
        return DepStatus(dep, OUTDATED, version, lib_path)
    return DepStatus(dep, OK, version, lib_path)


def check_all(
    deps: Iterable[Dep] = CATALOG, platform: str | None = None, python: str | None = None
) -> list[DepStatus]:
    """Verifica todas as dependências aplicáveis, na ordem do catálogo.

    ``python`` é o interpretador onde o pip instala; se for outro que o do processo, ele é
    consultado em um subprocesso para que o resultado reflita aquele ambiente.
    """
    deps = [d for d in deps if applies(d, platform)]
    probe = None
    if python and Path(python).resolve() != Path(sys.executable).resolve():
        probe = probe_interpreter(python, deps)
    return [s for s in (check(d, platform, probe) for d in deps) if s.state != NOT_APPLICABLE]


def by_group(statuses: Iterable[DepStatus]) -> list[tuple[str, list[DepStatus]]]:
    """Agrupa os resultados na ordem de ``GROUPS``; grupos vazios são omitidos."""
    buckets: dict[str, list[DepStatus]] = {}
    for status in statuses:
        buckets.setdefault(status.dep.group, []).append(status)
    return [(title, buckets[key]) for key, title in GROUPS if key in buckets]


def needs_install(status: DepStatus) -> bool:
    """Falta instalar ou atualizar, e o pip consegue resolver."""
    return status.state in (MISSING, OUTDATED)


def batch_specs(statuses: Iterable[DepStatus], names: Iterable[str] | None = None) -> list[str]:
    """Requisitos que podem ser instalados em lote.

    Pacotes ``manual`` (mpv, VLC, tkinterweb) nunca entram. Sem ``names``, valem só os grupos
    de ``BATCH_GROUPS``; com ``names`` (um perfil), vale a lista pedida.
    """
    wanted = {n.lower() for n in names} if names is not None else None
    chosen = []
    for status in statuses:
        if not needs_install(status) or status.dep.manual:
            continue
        in_scope = status.dep.pkg.lower() in wanted if wanted is not None else status.dep.group in BATCH_GROUPS
        if in_scope:
            chosen.append(status.dep.spec)
    return chosen


def profile_specs(profile: str, statuses: Iterable[DepStatus]) -> list[str]:
    """Requisitos pendentes de um perfil (``essential``, ``build`` ou ``dev``)."""
    return batch_specs(statuses, PROFILES[profile][1])


def summary(statuses: Sequence[DepStatus]) -> tuple[int, int]:
    """``(prontas, total)``: bibliotecas sem a parte nativa não contam como prontas."""
    return sum(1 for s in statuses if s.state == OK), len(statuses)


def lib_help(dep: Dep, platform: str | None = None) -> str:
    """Como obter a biblioteca nativa do pacote, na plataforma indicada."""
    if not dep.lib:
        return ""
    return dep.lib.help.get(platform or sys.platform, dep.lib.help.get("linux", ""))


def environment_info() -> list[tuple[str, str]]:
    """Dados do ambiente que ajudam a entender um problema (Python, pip, Tk, Git)."""
    info = [
        ("Python", f"{platform_python()} ({sys.executable})"),
        ("Sistema", f"{_platform.system()} {_platform.release()} ({_platform.machine()})"),
        ("pip", "disponível" if module_present("pip") else "não encontrado neste Python"),
        ("Git", shutil.which("git") or "não encontrado no PATH"),
    ]
    try:
        import tkinter

        info.append(("Tcl/Tk", str(tkinter.TkVersion)))
    except (ImportError, AttributeError):
        info.append(("Tcl/Tk", "tkinter não disponível"))
    return info


def platform_python() -> str:
    return _platform.python_version()


_STATE_TEXT = {
    OK: "ok",
    OUTDATED: "desatualizado",
    MISSING: "ausente",
    NO_LIB: "pacote instalado, falta a biblioteca do sistema",
    BLOCKED: "ausente (falta a biblioteca do sistema)",
}


def build_report(statuses: Sequence[DepStatus], app_version: str = "") -> str:
    """Texto pronto para colar em um relatório de problema."""
    lines = [f"Codis {app_version}".strip(), ""]
    lines += [f"{label}: {value}" for label, value in environment_info()]
    ready, total = summary(statuses)
    lines += ["", f"Dependências: {ready}/{total} prontas", ""]
    for title, items in by_group(statuses):
        lines.append(f"[{title}]")
        for status in items:
            version = f" {status.version}" if status.version else ""
            lines.append(f"  {status.dep.pkg}{version}: {_STATE_TEXT[status.state]}")
    return "\n".join(lines) + "\n"
