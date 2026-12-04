"""Instalação, listagem e remoção de extensões importadas (``~/.codis/extensions``)."""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import shutil
import tarfile
import tempfile
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path

from . import formats, registry  # noqa: F401 - importar `formats` registra os leitores
from .model import Extension
from .readers import detect_kind, read_extension

logger = logging.getLogger("Codis.ExtCompat")

MAX_UNPACKED_BYTES = 120 * 1024 * 1024
MAX_FILES = 8000
_SKIP_DIRS = {"node_modules", ".git", ".github", "__pycache__"}
_ZIP_SUFFIXES = (".vsix", ".zip", ".sublime-package", ".jar")
_TAR_SUFFIXES = (".tar", ".tar.gz", ".tgz")


class InstallError(Exception):
    """Falha ao instalar; a mensagem é mostrada ao usuário."""


def _default_known() -> set[str]:
    from src.constants import EXT_LANG, LANG_KEYWORDS, LANG_LABEL

    return {*EXT_LANG.values(), *LANG_LABEL, *LANG_KEYWORDS}


def _safe_id(raw: str) -> str:
    cleaned = re.sub(r"[^a-z0-9._-]+", "-", raw.lower()).strip(".-")
    if not cleaned:
        raise InstallError("a extensão não tem um identificador utilizável")
    return cleaned


def _extract(archive: Path, dest: Path) -> None:
    """Extrai com proteção contra caminhos que escapam, links simbólicos e bombas de zip."""
    total = 0
    count = 0
    try:
        zf = zipfile.ZipFile(archive)
    except (zipfile.BadZipFile, OSError) as exc:
        raise InstallError(f"arquivo inválido: {exc}") from exc
    with zf:
        for info in zf.infolist():
            count += 1
            if count > MAX_FILES:
                raise InstallError("o pacote tem arquivos demais")
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                continue  # link simbólico
            target = (dest / info.filename).resolve()
            try:
                target.relative_to(dest.resolve())
            except ValueError as exc:
                raise InstallError("o pacote tenta gravar fora da pasta de destino") from exc
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                while chunk := src.read(65536):
                    total += len(chunk)
                    if total > MAX_UNPACKED_BYTES:
                        raise InstallError("o pacote descompactado é grande demais")
                    out.write(chunk)


def _extract_tar(archive: Path, dest: Path) -> None:
    """Extrai um ``.tar`` (pacotes do MELPA, por exemplo) só com arquivos e pastas comuns."""
    total = 0
    count = 0
    try:
        tf = tarfile.open(archive)  # noqa: SIM115 - fechado pelo ``with`` abaixo
    except (tarfile.TarError, OSError) as exc:
        raise InstallError(f"arquivo inválido: {exc}") from exc
    with tf:
        for member in tf:
            count += 1
            if count > MAX_FILES:
                raise InstallError("o pacote tem arquivos demais")
            if not (member.isfile() or member.isdir()):
                continue  # links, dispositivos e afins
            target = (dest / member.name).resolve()
            try:
                target.relative_to(dest.resolve())
            except ValueError as exc:
                raise InstallError("o pacote tenta gravar fora da pasta de destino") from exc
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            handle = tf.extractfile(member)
            if handle is None:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with handle, open(target, "wb") as out:
                while chunk := handle.read(65536):
                    total += len(chunk)
                    if total > MAX_UNPACKED_BYTES:
                        raise InstallError("o pacote descompactado é grande demais")
                    out.write(chunk)


def _copy_tree(src: Path, dest: Path) -> None:
    total = 0
    count = 0
    for base, dirs, files in os.walk(src, followlinks=False):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        rel = Path(base).relative_to(src)
        (dest / rel).mkdir(parents=True, exist_ok=True)
        for name in files:
            path = Path(base) / name
            if path.is_symlink():
                continue
            count += 1
            total += path.stat().st_size
            if count > MAX_FILES or total > MAX_UNPACKED_BYTES:
                raise InstallError("a pasta é grande demais para uma extensão")
            shutil.copy2(path, dest / rel / name)


def _locate_root(staging: Path) -> Path:
    """O ``.vsix`` guarda a extensão em ``extension/``; zips comuns podem ter uma pasta única.

    As pastas mais internas vêm primeiro: a detecção olha subpastas, e a pasta de staging
    sozinha reconheceria qualquer arquivo de tema que estivesse em um nível abaixo.
    """
    candidates = [staging / "extension"]
    entries = list(staging.iterdir())
    children = [c for c in entries if c.is_dir()]
    if len(children) == 1 and len(entries) == 1:  # pasta única: o zip veio embrulhado nela
        candidates += [children[0] / "extension", children[0]]
    candidates.append(staging)
    for cand in candidates:
        if cand.is_dir() and detect_kind(cand):
            return cand
    return staging


class ExtensionStore:
    """Guarda as extensões instaladas e quais estão ligadas."""

    def __init__(self, root: Path | None = None, known: Callable[[], set[str]] | None = None) -> None:
        if root is None:
            from src.constants import EXTENSIONS_DIR

            root = EXTENSIONS_DIR
        self.root = root
        self._known = known or _default_known
        self._cache: dict[str, Extension] = {}

    # --- estado ligado/desligado -------------------------------------------------

    @property
    def _state_file(self) -> Path:
        return self.root / "state.json"

    def _disabled(self) -> set[str]:
        try:
            data = json.loads(self._state_file.read_text(encoding="utf-8"))
            return {str(x) for x in data.get("disabled", [])}
        except (OSError, ValueError, AttributeError):
            return set()

    def is_enabled(self, ext_id: str) -> bool:
        return ext_id not in self._disabled()

    def set_enabled(self, ext_id: str, enabled: bool) -> None:
        disabled = self._disabled()
        disabled.discard(ext_id) if enabled else disabled.add(ext_id)
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self._state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"disabled": sorted(disabled)}, indent=2), encoding="utf-8")
        tmp.replace(self._state_file)

    # --- consulta ---------------------------------------------------------------------

    def _dirs(self) -> Iterator[Path]:
        if self.root.is_dir():
            for child in sorted(self.root.iterdir()):
                if child.is_dir() and not child.name.startswith("."):
                    yield child

    def installed(self) -> list[Extension]:
        result: list[Extension] = []
        for directory in self._dirs():
            ext = self._cache.get(directory.name)
            if ext is None:
                try:
                    ext = read_extension(directory, self._known())
                except Exception as exc:
                    logger.warning("Extensão %s ilegível: %s", directory.name, exc)
                    continue
                ext.id = directory.name
                self._cache[directory.name] = ext
            result.append(ext)
        return result

    def get(self, ext_id: str) -> Extension | None:
        return next((e for e in self.installed() if e.id == ext_id), None)

    # --- instalação -------------------------------------------------------------------

    def install(self, source: Path) -> Extension:
        """Instala de uma pasta, de um pacote compactado ou de um arquivo avulso (tema, esquema, snippets)."""
        source = Path(source)
        if not source.exists():
            raise InstallError(f"não encontrei: {source}")
        self.root.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=self.root))
        try:
            if source.is_dir():
                (staging / source.resolve().name).mkdir()
                _copy_tree(source, staging / source.resolve().name)
            elif source.name.lower().endswith(_ZIP_SUFFIXES):
                _extract(source, staging)
            elif source.name.lower().endswith(_TAR_SUFFIXES):
                _extract_tar(source, staging)
            elif source.suffix.lower() in (".vim", ".lua"):
                (staging / source.stem / "colors").mkdir(parents=True)
                shutil.copy2(source, staging / source.stem / "colors" / source.name)
            elif any(source.name.lower().endswith(sfx) for sfx in registry.file_suffixes()):
                wrapper = staging / (source.name.split(".")[0] or "extensao")
                wrapper.mkdir()
                shutil.copy2(source, wrapper / source.name)
            else:
                raise InstallError(
                    "formato não suportado (use uma pasta, um pacote .vsix/.zip/.jar/.sublime-package/.tar "
                    "ou um arquivo de tema, esquema de cores ou snippets)"
                )
            ext_root = _locate_root(staging)
            try:
                ext = read_extension(ext_root, self._known())
            except (ValueError, OSError) as exc:
                raise InstallError(str(exc)) from exc
            if ext.empty:
                detail = "; ".join(ext.ignored) or "nenhuma contribuição declarativa"
                raise InstallError(f"nada que o Codis consiga usar nesta extensão ({detail})")
            ext_id = _safe_id(ext.id)
            final = self.root / ext_id
            old = self.root / f".old-{ext_id}"
            if old.exists():
                shutil.rmtree(old, ignore_errors=True)
            if final.exists():
                final.rename(old)
            shutil.move(str(ext_root), str(final))
            shutil.rmtree(old, ignore_errors=True)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        self._cache.pop(ext_id, None)
        installed = self.get(ext_id)
        if installed is None:
            raise InstallError("a extensão foi copiada mas não pôde ser lida")
        return installed

    def remove(self, ext_id: str) -> bool:
        target = self.root / _safe_id(ext_id)
        if not target.is_dir():
            return False
        shutil.rmtree(target, ignore_errors=True)
        self._cache.pop(ext_id, None)
        with contextlib.suppress(OSError):
            disabled = self._disabled()
            if ext_id in disabled:
                self.set_enabled(ext_id, True)
        return True
