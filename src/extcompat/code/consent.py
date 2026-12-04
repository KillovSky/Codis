"""Estado e consentimento da execução de código de extensões.

Nada executa sem duas confirmações expressas: uma geral, que liga o recurso, e uma por
extensão, atrelada ao conteúdo exato do código (impressão digital SHA-256). Se qualquer arquivo
muda, a confirmação daquela extensão deixa de valer. As permissões extras de cada extensão
(processos, arquivos, módulos nativos, ambiente, sem isolamento) são guardadas na mesma
confirmação e pedem uma frase tanto mais séria quanto maior o risco.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import tempfile
import threading
import time
from collections.abc import Iterable
from pathlib import Path

from . import permissions

RISK_PHRASE = "ASSUMO O RISCO"
RUN_PHRASE = "EXECUTAR"
UNRESTRICTED_PHRASE = "SEM ISOLAMENTO"
MAX_FILES = 6000
MAX_BYTES = 80 * 1024 * 1024


def phrase_ok(typed: str, expected: str) -> bool:
    return " ".join(typed.upper().split()) == expected


def phrase_for(granted: Iterable[str]) -> str:
    """Frase que o usuário digita para confirmar, conforme o maior risco entre as permissões pedidas."""
    return {
        permissions.CRITICAL: UNRESTRICTED_PHRASE,
        permissions.HIGH: RISK_PHRASE,
    }.get(permissions.level(granted), RUN_PHRASE)


def fingerprint(root: Path) -> tuple[str, int, int] | None:
    """``(sha256, arquivos, bytes)`` do conteúdo da pasta, ou ``None`` se for grande demais para auditar."""
    digest = hashlib.sha256()
    files = size = 0
    for base, dirs, names in os.walk(root, followlinks=False):
        dirs.sort()
        for name in sorted(names):
            path = Path(base) / name
            if path.is_symlink():
                continue
            files += 1
            if files > MAX_FILES:
                return None
            try:
                sha = hashlib.sha256()
                with open(path, "rb") as handle:
                    while chunk := handle.read(1 << 20):
                        size += len(chunk)
                        if size > MAX_BYTES:
                            return None
                        sha.update(chunk)
            except OSError:
                return None
            digest.update(f"{path.relative_to(root).as_posix()}\0{sha.hexdigest()}\n".encode())
    return digest.hexdigest(), files, size


class CodeState:
    """Arquivo ``extension_code.json``: liga geral, runtimes escolhidos e confirmações por extensão."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._data = self._load()

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data.setdefault("enabled", False)
        data.setdefault("runtimes", {})
        data.setdefault("extensions", {})
        return data

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".extension_code-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self._data, handle, indent=2)
            os.replace(tmp, self.path)
        except OSError:
            with contextlib.suppress(OSError):
                os.unlink(tmp)

    # --- liga geral

    @property
    def enabled(self) -> bool:
        return bool(self._data["enabled"])

    def set_enabled(self, value: bool) -> None:
        with self._lock:
            self._data["enabled"] = bool(value)
            if value:
                self._data["accepted_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            self._save()

    # --- runtimes

    def runtime_path(self, kind: str) -> str | None:
        return self._data["runtimes"].get(kind) or None

    def set_runtime_path(self, kind: str, path: str | None) -> None:
        with self._lock:
            if path:
                self._data["runtimes"][kind] = path
            else:
                self._data["runtimes"].pop(kind, None)
            self._save()

    # --- por extensão

    def granted(self, ext_id: str, digest: str) -> bool:
        entry = self._data["extensions"].get(ext_id)
        return bool(entry and entry.get("fingerprint") == digest)

    def grant(self, ext_id: str, digest: str, version: str, granted: Iterable[str] = ()) -> None:
        with self._lock:
            entry = self._data["extensions"].setdefault(ext_id, {})
            entry.update(
                fingerprint=digest, version=version, permissions=permissions.ordered(granted),
                accepted_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
            self._save()

    def permissions(self, ext_id: str) -> frozenset[str]:
        """Permissões extras concedidas; confirmações antigas, sem o campo, valem como nenhuma."""
        return permissions.parse(self._data["extensions"].get(ext_id, {}).get("permissions"))

    def revoke(self, ext_id: str) -> None:
        with self._lock:
            self._data["extensions"].pop(ext_id, None)
            self._save()

    def active(self, ext_id: str) -> bool:
        return bool(self._data["extensions"].get(ext_id, {}).get("active"))

    def set_active(self, ext_id: str, value: bool) -> None:
        with self._lock:
            entry = self._data["extensions"].get(ext_id)
            if entry is not None:
                entry["active"] = bool(value)
                self._save()

    def active_ids(self) -> list[str]:
        return [k for k, v in self._data["extensions"].items() if v.get("active")]
