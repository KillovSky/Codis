"""Recuperação de edições não salvas depois de uma queda, travamento ou falta de energia.

Enquanto o Codis roda, o conteúdo dos arquivos com alterações pendentes (inclusive abas
sem nome) é copiado periodicamente para ``~/.codis/recovery/<sessão>/``. Ao sair de forma
normal, a pasta da sessão é apagada. Se o processo morrer, a pasta fica para trás; na
próxima abertura ela é reconhecida como "órfã" (o processo dono não existe mais) e as
alterações podem ser restauradas.

Cada instância do Codis usa uma pasta própria, então duas janelas abertas ao mesmo tempo
não mexem nos arquivos uma da outra.

Este módulo não depende de Tk: quem chama entrega os textos já lidos do editor.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import secrets
import shutil
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger("Codis.Recovery")

MAX_ENTRY_CHARS = 5_000_000
MAX_TOTAL_CHARS = 40_000_000
ORPHAN_MAX_AGE_DAYS = 30
SESSION_FILE = "session.json"


@dataclass(frozen=True)
class Snapshot:
    """Cópia de um buffer com alterações pendentes."""

    key: str
    """Identificador estável: o caminho do arquivo, ou ``untitled:<n>`` para abas sem nome."""
    title: str
    text: str
    path: str | None = None
    disk_mtime: float | None = None
    """``mtime`` do arquivo no disco quando a cópia foi feita (para detectar mudança externa)."""
    saved_at: float = 0.0


@dataclass(frozen=True)
class Orphan:
    """Sessão que terminou sem fechar normalmente e ainda tem alterações guardadas."""

    session_id: str
    started: float
    snapshots: tuple[Snapshot, ...]


def pid_alive(pid: int) -> bool:
    """O processo ``pid`` ainda existe?"""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            import ctypes  # noqa: PLC0415

            process_query_limited = 0x1000
            still_active = 259
            handle = ctypes.windll.kernel32.OpenProcess(process_query_limited, False, pid)
            if not handle:
                return False
            try:
                code = ctypes.c_ulong()
                ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
                return bool(ok) and code.value == still_active
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)
        except (ImportError, AttributeError, OSError):
            return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _atomic_write(path: Path, data: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(data, encoding="utf-8")
    os.replace(tmp, path)


def _entry_name(key: str) -> str:
    # Nome curto e seguro para qualquer sistema de arquivos, estável para a mesma chave.
    import hashlib  # noqa: PLC0415

    return hashlib.blake2b(key.encode("utf-8", "surrogatepass"), digest_size=10).hexdigest() + ".json"


def _read_snapshot(path: Path) -> Snapshot | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return Snapshot(
            key=str(data["key"]),
            title=str(data.get("title", "")),
            text=str(data["text"]),
            path=data.get("path"),
            disk_mtime=data.get("disk_mtime"),
            saved_at=float(data.get("saved_at", 0.0)),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


class RecoveryStore:
    """Guarda e recupera as cópias de segurança de uma sessão do Codis."""

    def __init__(
        self,
        root: Path,
        pid: int | None = None,
        clock: Callable[[], float] = time.time,
        alive: Callable[[int], bool] = pid_alive,
    ) -> None:
        self._root = Path(root)
        self._pid = pid if pid is not None else os.getpid()
        self._clock = clock
        self._alive = alive
        self._started = clock()
        # O sufixo evita colisão se o sistema reaproveitar o PID de uma sessão que caiu.
        self._session_id = f"{self._pid}-{int(self._started)}-{secrets.token_hex(3)}"
        self._written: dict[str, int] = {}
        self._active = False

    @property
    def session_dir(self) -> Path:
        return self._root / self._session_id

    def begin(self, version: str = "") -> None:
        """Cria a pasta da sessão. Só depois disso ``sync`` grava."""
        try:
            self.session_dir.mkdir(parents=True, exist_ok=True)
            _atomic_write(
                self.session_dir / SESSION_FILE,
                json.dumps({"pid": self._pid, "started": self._started, "version": version}),
            )
            self._active = True
        except OSError as exc:
            logger.warning("Recuperação desativada nesta sessão: %s", exc)
            self._active = False

    def sync(self, snapshots: Iterable[Snapshot]) -> int:
        """Alinha o disco com ``snapshots``: grava o que mudou e apaga o que deixou de ser pendente.

        Devolve quantos arquivos foram gravados. Falhas de disco não interrompem o editor.
        """
        if not self._active:
            return 0
        wanted: dict[str, Snapshot] = {}
        total = 0
        for snap in snapshots:
            size = len(snap.text)
            if size > MAX_ENTRY_CHARS or total + size > MAX_TOTAL_CHARS:
                continue
            total += size
            wanted[_entry_name(snap.key)] = snap

        written = 0
        now = self._clock()
        for name, snap in wanted.items():
            digest = hash((snap.text, snap.title, snap.path))
            if self._written.get(name) == digest:
                continue
            payload = {
                "key": snap.key, "title": snap.title, "text": snap.text, "path": snap.path,
                "disk_mtime": snap.disk_mtime, "saved_at": now,
            }
            try:
                _atomic_write(self.session_dir / name, json.dumps(payload, ensure_ascii=False))
            except OSError as exc:
                logger.debug("Falha ao gravar cópia de recuperação: %s", exc)
                continue
            self._written[name] = digest
            written += 1

        for name in list(self._written):
            if name not in wanted:
                with contextlib.suppress(OSError):
                    (self.session_dir / name).unlink()
                del self._written[name]
        with contextlib.suppress(OSError):
            os.utime(self.session_dir / SESSION_FILE)  # sinal de vida da sessão
        return written

    def end(self) -> None:
        """Saída normal: apaga as cópias desta sessão."""
        self._active = False
        shutil.rmtree(self.session_dir, ignore_errors=True)

    def orphans(self) -> list[Orphan]:
        """Sessões de processos que não existem mais e que deixaram alterações guardadas."""
        found: list[Orphan] = []
        if not self._root.is_dir():
            return found
        cutoff = self._clock() - ORPHAN_MAX_AGE_DAYS * 86400
        for folder in sorted(self._root.iterdir()):
            if not folder.is_dir() or folder.name == self._session_id:
                continue
            meta = self._read_meta(folder)
            if meta is None:
                shutil.rmtree(folder, ignore_errors=True)
                continue
            pid, started = meta
            if pid != self._pid and self._alive(pid):
                continue
            if started < cutoff:
                shutil.rmtree(folder, ignore_errors=True)
                continue
            snaps = tuple(s for s in (_read_snapshot(p) for p in sorted(folder.glob("*.json"))
                                      if p.name != SESSION_FILE) if s)
            if not snaps:
                shutil.rmtree(folder, ignore_errors=True)
                continue
            found.append(Orphan(folder.name, started, snaps))
        return found

    @staticmethod
    def _read_meta(folder: Path) -> tuple[int, float] | None:
        try:
            data = json.loads((folder / SESSION_FILE).read_text(encoding="utf-8"))
            return int(data["pid"]), float(data.get("started", 0.0))
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def discard(self, session_id: str) -> None:
        """Apaga uma sessão órfã (restaurada ou descartada pelo usuário)."""
        if session_id and session_id != self._session_id and "/" not in session_id and "\\" not in session_id:
            shutil.rmtree(self._root / session_id, ignore_errors=True)


def disk_changed(snapshot: Snapshot) -> bool:
    """O arquivo no disco mudou depois que a cópia foi feita? (então restaurar por cima perderia dados)"""
    if not snapshot.path:
        return False
    try:
        current = Path(snapshot.path).stat().st_mtime
    except OSError:
        return False
    return snapshot.disk_mtime is not None and abs(current - snapshot.disk_mtime) > 1.0


def file_missing(snapshot: Snapshot) -> bool:
    """A cópia é de um arquivo que não existe mais?"""
    return bool(snapshot.path) and not Path(str(snapshot.path)).exists()
