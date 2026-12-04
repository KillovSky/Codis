"""Acesso de leitura ao conteúdo de uma extensão: a pasta e, se pedido, os ``.jar`` dentro dela.

Plugins do JetBrains e do Eclipse guardam temas, templates e gramáticas dentro de ``.jar``
(um zip). O ``Bundle`` apresenta tudo como um conjunto único de caminhos relativos, sem extrair
nada para o disco: só as entradas pedidas são lidas, e com limite de tamanho.
"""

from __future__ import annotations

import fnmatch
import os
import zipfile
from pathlib import Path

from .common import MAX_FILE_BYTES, decode

MAX_ENTRIES = 20000
MAX_JARS = 40
_SKIP_DIRS = {"node_modules", ".git", "__pycache__"}


class Bundle:
    def __init__(self, root: Path, *, jars: bool = False) -> None:
        self.root = root
        self._files: dict[str, Path] = {}
        self._jar_entries: dict[str, tuple[Path, str]] = {}
        self._scan(jars)

    def _scan(self, with_jars: bool) -> None:
        jar_paths: list[Path] = []
        for base, dirs, files in os.walk(self.root, followlinks=False):
            dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
            for name in files:
                path = Path(base) / name
                if path.is_symlink():
                    continue
                if len(self._files) >= MAX_ENTRIES:
                    return
                rel = path.relative_to(self.root).as_posix()
                self._files[rel] = path
                if with_jars and name.lower().endswith(".jar") and len(jar_paths) < MAX_JARS:
                    jar_paths.append(path)
        for jar in jar_paths:
            self._index_jar(jar)

    def _index_jar(self, jar: Path) -> None:
        try:
            with zipfile.ZipFile(jar) as zf:
                for info in zf.infolist():
                    name = info.filename
                    if info.is_dir() or name.startswith(("/", "..")) or ".." in name.split("/"):
                        continue
                    if len(self._files) + len(self._jar_entries) >= MAX_ENTRIES:
                        return
                    self._jar_entries.setdefault(name, (jar, name))
        except (zipfile.BadZipFile, OSError):
            return

    def names(self) -> list[str]:
        return sorted({*self._files, *self._jar_entries})

    def has(self, rel: str) -> bool:
        return rel in self._files or rel in self._jar_entries

    def read(self, rel: str) -> bytes | None:
        path = self._files.get(rel)
        try:
            if path is not None:
                if path.stat().st_size > MAX_FILE_BYTES:
                    return None
                return path.read_bytes()
            entry = self._jar_entries.get(rel)
            if entry is None:
                return None
            with zipfile.ZipFile(entry[0]) as zf:
                info = zf.getinfo(entry[1])
                if info.file_size > MAX_FILE_BYTES:
                    return None
                with zf.open(info) as handle:
                    return handle.read(MAX_FILE_BYTES + 1)[:MAX_FILE_BYTES]
        except (OSError, KeyError, zipfile.BadZipFile):
            return None

    def text(self, rel: str) -> str | None:
        raw = self.read(rel)
        return None if raw is None else decode(raw)

    def glob(self, *patterns: str) -> list[str]:
        """Caminhos que casam com algum padrão ``fnmatch`` (sem diferenciar maiúsculas)."""
        lowered = [p.lower() for p in patterns]
        return [n for n in self.names() if any(fnmatch.fnmatchcase(n.lower(), p) for p in lowered)]

    def with_suffix(self, *suffixes: str) -> list[str]:
        wanted = tuple(s.lower() for s in suffixes)
        return [n for n in self.names() if n.lower().endswith(wanted)]

    def resolve(self, ref: str, *suffixes: str) -> str | None:
        """Caminho real para uma referência de plugin (``/themes/x`` ou ``themes/x.json``)."""
        ref = ref.strip().lstrip("/")
        if self.has(ref):
            return ref
        for suffix in suffixes:
            if self.has(ref + suffix):
                return ref + suffix
        return None
