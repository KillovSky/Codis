"""Codis - executar o Codis (inclusive compilado) em cima de um ambiente virtual.

Problema que isto resolve
-------------------------
Num executável do PyInstaller o Codis carrega os módulos que foram empacotados
junto (Pillow, markdown, psutil, websockets...) e ignora de propósito qualquer
``VIRTUAL_ENV``. Quem criava um venv pelo Gerenciador Pip e instalava pacotes
nele não via o Codis usá-los: o pip, o LSP e o executor de código usavam o
Python do sistema, e os módulos do próprio Codis continuavam sendo os do bundle.

O que este módulo faz
---------------------
*Adotar* um venv significa duas coisas, aplicadas em momentos diferentes:

1. **Ambiente** (``apply_environment``, imediato e reversível): o ``python`` do
   venv passa a ser o Python de todos os subprocessos (pip, venv, LSP, code
   runner, terminal), ``VIRTUAL_ENV`` é definido e ``bin``/``Scripts`` entra à
   frente do ``PATH``.
2. **Imports** (``activate``, só na partida do processo): o ``site-packages`` do
   venv entra no ``sys.path`` *antes* das cópias embutidas, então ``import PIL``
   passa a carregar o Pillow do venv, e o ``pip`` do venv fica importável. Um
   módulo já importado não troca, por isso a escolha feita com o Codis aberto
   só vale por inteiro depois de reiniciar.

Salvaguardas
------------
* Pacotes com extensão compilada só funcionam na mesma versão menor do Python
  que o Codis embutiu. Se o venv for de outra versão, os imports **não** são
  trocados (só o ambiente é); o motivo fica em :func:`status`.
* Nomes da biblioteca padrão e o pacote ``src`` do Codis nunca são
  sobrescritos por algo que esteja no venv (um backport antigo ou um ``src``
  mal empacotado quebraria o editor).
* Se o venv for inválido ou o Python dele for o próprio Codis, nada é adotado e
  o Codis inicia normalmente.

Origem do ambiente, da maior para a menor prioridade
----------------------------------------------------
``--no-venv`` · ``--venv CAMINHO`` · ``CODIS_VENV`` · escolha salva pelo
Gerenciador Pip (``~/.codis/runtime_venv.json``) · venv ativado no shell
(``VIRTUAL_ENV`` ou, no executável, o ``PATH``).
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.abc
import importlib.machinery
import json
import logging
import os
import re
import site
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from src.pyexec import is_self, same_file

logger = logging.getLogger("Codis.VenvRuntime")

ENV_VENV = "CODIS_VENV"
STATE_FILENAME = "runtime_venv.json"
FLAG_VENV = "--venv"
FLAG_NO_VENV = "--no-venv"

SRC_FLAG = "flag"
SRC_ENV = "env"
SRC_SAVED = "saved"
SRC_SHELL = "shell"

_OFF_WORDS = frozenset({"", "0", "off", "none", "false", "no", "system"})
_OWN_TOP_LEVEL = frozenset({"src", "run"})


@dataclass(frozen=True)
class VenvInfo:
    """Um ambiente virtual validado."""

    root: Path
    python: Path
    site_dirs: tuple[Path, ...]
    version: tuple[int, int] | None

    @property
    def bin_dir(self) -> Path:
        """Diretório dos executáveis (``bin`` ou ``Scripts``)."""
        return self.python.parent

    @property
    def abi_compatible(self) -> bool:
        """``True`` se o venv é da mesma versão menor do Python embutido."""
        return self.version is not None and self.version == tuple(sys.version_info[:2])


@dataclass
class _State:
    """Estado do processo: o que já foi aplicado."""

    env_info: VenvInfo | None = None
    import_info: VenvInfo | None = None
    source: str = ""
    import_reason: str = ""
    saved_env: dict[str, str | None] = field(default_factory=dict)
    finder: _GuardFinder | None = None


_state = _State()
_listeners: list[Callable[[], None]] = []


def add_change_listener(callback: Callable[[], None]) -> None:
    """Registra ``callback`` para ser chamado quando o ambiente adotado mudar.

    Serve para limpar caches que dependem de qual Python é o do ambiente (ex.:
    a busca de servidores LSP).
    """
    if callback not in _listeners:
        _listeners.append(callback)


def _notify() -> None:
    for callback in list(_listeners):
        with contextlib.suppress(Exception):
            callback()


# Inspeção de um venv


def _read_cfg(root: Path) -> dict[str, str]:
    """Lê ``pyvenv.cfg`` (``chave = valor``)."""
    out: dict[str, str] = {}
    try:
        text = (root / "pyvenv.cfg").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            out[key.strip().lower()] = value.strip()
    return out


def _parse_version(text: str) -> tuple[int, int] | None:
    m = re.match(r"\s*(\d+)\.(\d+)", text or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def python_of(root: Path) -> Path | None:
    """Caminho do ``python`` dentro de ``root`` (ou ``None`` se não existir)."""
    for rel in (("bin", "python"), ("bin", "python3"), ("Scripts", "python.exe")):
        candidate = root.joinpath(*rel)
        if candidate.exists():
            return candidate
    return None


def site_packages_of(root: Path) -> list[Path]:
    """Diretórios ``site-packages`` existentes de ``root`` (a versão atual primeiro)."""
    found: list[Path] = []
    win = root / "Lib" / "site-packages"
    if win.is_dir():
        found.append(win)
    want = f"python{sys.version_info[0]}.{sys.version_info[1]}"
    posix: list[Path] = []
    for lib in ("lib", "lib64"):
        base = root / lib
        if base.is_dir():
            posix += sorted(p for p in base.glob("python3*/site-packages") if p.is_dir())
    posix.sort(key=lambda p: p.parent.name != want)
    for p in posix:
        if p not in found:
            found.append(p)
    return found


def inspect_venv(root: str | Path) -> VenvInfo | None:
    """Valida ``root`` como venv e devolve seus dados, ou ``None`` se inutilizável."""
    try:
        path = Path(root).expanduser().resolve()
    except (OSError, RuntimeError):
        return None
    if not (path / "pyvenv.cfg").is_file():
        return None
    python = python_of(path)
    if python is None:
        return None
    if is_self(str(python)):
        return None
    cfg = _read_cfg(path)
    version = _parse_version(cfg.get("version_info", "")) or _parse_version(cfg.get("version", ""))
    sites = site_packages_of(path)
    if version is None and sites:
        m = re.search(r"python(\d+)\.(\d+)$", sites[0].parent.name)
        if m:
            version = (int(m.group(1)), int(m.group(2)))
    return VenvInfo(path, python, tuple(sites), version)


# Escolha salva e resolução da origem


def state_file() -> Path:
    """Arquivo da escolha salva (fora do ``config.json`` para ser lido na partida)."""
    from src.constants import CONFIG_DIR

    return CONFIG_DIR / STATE_FILENAME


def load_choice() -> Path | None:
    """Venv salvo pelo Gerenciador Pip, ou ``None``."""
    try:
        data = json.loads(state_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    raw = data.get("venv") if isinstance(data, dict) else None
    return Path(raw) if isinstance(raw, str) and raw else None


def save_choice(root: Path | None) -> None:
    """Salva (ou apaga, com ``None``) a escolha de venv."""
    path = state_file()
    try:
        if root is None:
            path.unlink(missing_ok=True)
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"venv": str(root), "python": f"{sys.version_info[0]}.{sys.version_info[1]}"}
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        logger.warning("Não foi possível salvar a escolha do venv: %s", exc)


def parse_argv(argv: Sequence[str]) -> tuple[list[str], str | None, bool]:
    """Separa as flags de venv dos demais argumentos.

    Returns:
        ``(argv_sem_as_flags, caminho_de_--venv, --no-venv_presente)``. As flags
        são removidas para não serem confundidas com arquivos a abrir.
    """
    cleaned: list[str] = []
    override: str | None = None
    disabled = False
    items = list(argv)
    i = 0
    while i < len(items):
        arg = items[i]
        if arg == FLAG_NO_VENV:
            disabled = True
        elif arg == FLAG_VENV and i + 1 < len(items):
            override = items[i + 1]
            i += 1
        elif arg.startswith(FLAG_VENV + "="):
            override = arg.split("=", 1)[1]
        else:
            cleaned.append(arg)
        i += 1
    return cleaned, override, disabled


def resolve_target(
    override: str | None = None,
    disabled: bool = False,
    env: Mapping[str, str] | None = None,
) -> tuple[Path, str] | None:
    """Decide qual venv adotar na partida e de onde veio a decisão."""
    env = os.environ if env is None else env
    if disabled:
        return None
    if override is not None:
        return (Path(override), SRC_FLAG) if override.strip().lower() not in _OFF_WORDS else None
    if ENV_VENV in env:
        value = env[ENV_VENV].strip()
        return (Path(value), SRC_ENV) if value.lower() not in _OFF_WORDS else None
    saved = load_choice()
    if saved is not None:
        return saved, SRC_SAVED
    shell = shell_venv(env)
    if shell is not None:
        return shell, SRC_SHELL
    return None


def shell_venv(env: Mapping[str, str] | None = None) -> Path | None:
    """Venv ativado no shell que lançou o Codis.

    ``VIRTUAL_ENV`` é a fonte óbvia, mas o bootloader do PyInstaller a remove do
    ambiente antes de qualquer código nosso rodar. Como o script de ativação
    sempre põe ``<venv>/bin`` (``Scripts`` no Windows) à frente do ``PATH``, o
    primeiro item do ``PATH`` que pertence a um venv também o identifica.
    """
    env = os.environ if env is None else env
    declared = env.get("VIRTUAL_ENV", "").strip()
    if declared:
        return Path(declared)
    for entry in env.get("PATH", "").split(os.pathsep):
        if not entry:
            continue
        folder = Path(entry)
        if folder.name.lower() not in ("bin", "scripts"):
            continue
        with contextlib.suppress(OSError):
            if (folder.parent / "pyvenv.cfg").is_file():
                return folder.parent
    return None


# Ambiente (imediato e reversível)


def restore_environment() -> None:
    """Desfaz o que :func:`apply_environment` mudou em ``os.environ``."""
    for var, original in _state.saved_env.items():
        if original is None:
            os.environ.pop(var, None)
        else:
            os.environ[var] = original
    _state.saved_env.clear()
    _state.env_info = None
    _notify()


def apply_environment(info: VenvInfo, source: str = "") -> None:
    """Faz de ``info`` o Python dos subprocessos e do terminal (idempotente)."""
    restore_environment()
    for var in ("PATH", "VIRTUAL_ENV", "PYTHONHOME"):
        _state.saved_env[var] = os.environ.get(var)
    bin_dir = str(info.bin_dir)
    parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    parts = [p for p in parts if not _same_path_safe(p, bin_dir)]
    os.environ["PATH"] = os.pathsep.join([bin_dir, *parts])
    os.environ["VIRTUAL_ENV"] = str(info.root)
    os.environ.pop("PYTHONHOME", None)
    _state.env_info = info
    _state.source = source or _state.source
    _notify()


def _same_path_safe(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


# Imports (só na partida)


class _GuardFinder(importlib.abc.MetaPathFinder):
    """Impede que algo do venv sobrescreva a biblioteca padrão ou o ``src`` do Codis."""

    def __init__(self, venv_dirs: Sequence[str]) -> None:
        self._venv = tuple(os.path.normcase(os.path.realpath(d)) for d in venv_dirs)
        self._protected = frozenset(sys.stdlib_module_names) | _OWN_TOP_LEVEL

    def _is_venv_path(self, entry: str) -> bool:
        try:
            real = os.path.normcase(os.path.realpath(entry or os.getcwd()))
        except OSError:
            return False
        return any(real == v or real.startswith(v + os.sep) for v in self._venv)

    def find_spec(self, fullname, path=None, target=None):
        if path is not None or fullname not in self._protected:
            return None
        safe = [p for p in sys.path if not self._is_venv_path(p)]
        return importlib.machinery.PathFinder.find_spec(fullname, safe)


def _activate_imports(info: VenvInfo) -> str:
    """Põe o ``site-packages`` do venv à frente do bundle. Devolve o motivo se não puder."""
    if _state.import_info is not None:
        return "" if same_file(_state.import_info.root, info.root) else "outro venv já ativo"
    if _already_running_in(info.root):
        _state.import_info = info
        return ""
    if not info.site_dirs:
        return "o venv não tem site-packages"
    if not info.abi_compatible:
        have = f"{sys.version_info[0]}.{sys.version_info[1]}"
        got = "{}.{}".format(*info.version) if info.version else "?"
        return (
            f"venv é Python {got} e o Codis embutiu {have}: pacotes com extensão compilada "
            "não são compatíveis; só o ambiente (pip, LSP, terminal) usa o venv"
        )
    before = list(sys.path)
    added: list[str] = []
    for directory in info.site_dirs:
        snapshot = list(sys.path)
        with contextlib.suppress(OSError, ValueError):
            site.addsitedir(str(directory))
        added += [p for p in sys.path if p not in snapshot and p not in added]
    sys.path[:] = [*added, *[p for p in before if p not in added]]
    guard = _GuardFinder([str(d) for d in info.site_dirs])
    sys.meta_path.insert(0, guard)
    _state.finder = guard
    _state.import_info = info
    importlib.invalidate_caches()
    return ""


def activate(info: VenvInfo, source: str = "") -> bool:
    """Adota ``info`` por inteiro (ambiente + imports). Chamado na partida do processo.

    Returns:
        ``True`` se os imports também passaram a vir do venv.
    """
    apply_environment(info, source)
    reason = _activate_imports(info)
    _state.import_reason = reason
    if reason:
        logger.warning("Venv %s adotado só como ambiente: %s", info.root, reason)
    return not reason


def startup(argv: Sequence[str] | None = None) -> list[str]:
    """Resolve e adota o venv na partida. Remove as flags de venv de ``sys.argv``.

    Nunca levanta: um venv quebrado não pode impedir o Codis de abrir.

    Returns:
        ``argv`` sem as flags de venv.
    """
    source_argv = list(sys.argv if argv is None else argv)
    cleaned, override, disabled = parse_argv(source_argv[1:])
    result = [*source_argv[:1], *cleaned]
    if argv is None or argv is sys.argv:
        sys.argv[:] = result
    try:
        target = resolve_target(override, disabled)
        if target is None:
            return result
        root, source = target
        info = inspect_venv(root)
        if info is None:
            if source != SRC_SHELL:
                sys.stderr.write(f"Codis: venv inválido ou sem Python utilizável: {root}\n")
            return result
        activate(info, source)
    except Exception as exc:
        logger.warning("Falha ao adotar o venv: %s", exc)
    return result


def _already_running_in(root: Path) -> bool:
    """``True`` se o próprio interpretador já é o desse venv (execução a partir do código)."""
    return bool(getattr(sys, "base_prefix", sys.prefix) != sys.prefix and same_file(sys.prefix, root))


# Consultas e mudança em tempo de execução


def current() -> VenvInfo | None:
    """Venv adotado como ambiente neste processo (ou ``None``)."""
    return _state.env_info


def env_python() -> str | None:
    """Python do venv adotado, validado a cada chamada (``None`` se sumiu)."""
    info = _state.env_info
    if info is None:
        return None
    return str(info.python) if info.python.exists() else None


def status() -> dict[str, object]:
    """Resumo para a interface: o que está adotado e o que ainda falta reiniciar."""
    info = _state.env_info
    return {
        "root": str(info.root) if info else None,
        "source": _state.source if info else "",
        "imports_from_venv": _state.import_info is not None,
        "import_reason": _state.import_reason,
        "needs_restart": needs_restart(),
        "saved": str(load_choice() or "") or None,
    }


def needs_restart() -> bool:
    """``True`` se os imports deste processo divergem do ambiente adotado."""
    env_info, imp = _state.env_info, _state.import_info
    if env_info is None:
        return imp is not None
    if imp is None:
        return env_info.abi_compatible and bool(env_info.site_dirs)
    return not same_file(env_info.root, imp.root)


def launch_args() -> list[str]:
    """Argumentos para relançar o Codis no mesmo venv quando ele veio de ``--venv``.

    As demais origens (``CODIS_VENV``, escolha salva, ``VIRTUAL_ENV``) se
    repetem sozinhas no processo novo, mas a flag é removida de ``sys.argv``.
    """
    info = _state.env_info
    if info is not None and _state.source == SRC_FLAG:
        return [FLAG_VENV, str(info.root)]
    return []


def set_choice(root: str | Path) -> VenvInfo:
    """Escolhe ``root`` como ambiente do Codis: salva e aplica o que for imediato.

    Raises:
        ValueError: se ``root`` não for um venv utilizável.
    """
    info = inspect_venv(root)
    if info is None:
        raise ValueError(f"Ambiente virtual inválido: {root}")
    save_choice(info.root)
    apply_environment(info, SRC_SAVED)
    return info


def clear_choice() -> None:
    """Volta ao Python do sistema: apaga a escolha e desfaz o ambiente."""
    save_choice(None)
    restore_environment()
    _state.source = ""


def reset_for_tests() -> None:
    """Desfaz tudo (apenas testes)."""
    restore_environment()
    if _state.finder is not None and _state.finder in sys.meta_path:
        sys.meta_path.remove(_state.finder)
    _state.finder = None
    _state.import_info = None
    _state.import_reason = ""
    _state.source = ""
