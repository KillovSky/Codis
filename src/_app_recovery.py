"""Recuperação de alterações não salvas: cópias periódicas e restauração na abertura."""

from __future__ import annotations

import contextlib
import logging
import threading
import tkinter as tk
from pathlib import Path
from typing import Any

from src import recovery
from src.constants import APP_VERSION, RECOVERY_DIR
from src.i18n import _t

logger = logging.getLogger("Codis")

_MIN_INTERVAL_S = 5


class _AppRecoveryMixin:
    """Cópias de segurança dos buffers modificados e oferta de restauração após uma queda."""

    _recovery: recovery.RecoveryStore | None = None
    _recovery_orphans: list[recovery.Orphan]
    _recovery_job: str | None = None
    _recovery_writer: threading.Thread | None = None

    def _recovery_start(self) -> None:
        """Abre a sessão de recuperação e separa o que sobrou de sessões que caíram."""
        self._recovery_orphans = []
        if not self._cfg.get("recovery_enabled", True):
            self._recovery = None
            return
        store = recovery.RecoveryStore(RECOVERY_DIR)
        try:
            self._recovery_orphans = store.orphans()
        except OSError as exc:
            logger.debug("Não foi possível listar sessões a recuperar: %s", exc)
        store.begin(APP_VERSION)
        self._recovery = store
        self._schedule_recovery_tick()

    def _schedule_recovery_tick(self) -> None:
        store = self._recovery
        if store is None:
            return
        seconds = max(_MIN_INTERVAL_S, int(self._cfg.get("recovery_interval", 20) or 20))
        with contextlib.suppress(tk.TclError):
            self._recovery_job = self._root.after(seconds * 1000, self._recovery_tick)

    def _recovery_collect(self) -> list[recovery.Snapshot]:
        """Copia o texto dos editores com alterações pendentes (precisa rodar na thread da interface)."""
        snaps: list[recovery.Snapshot] = []
        for ed in self._editors:
            if not getattr(ed, "modified", False):
                continue
            if getattr(ed, "_is_giant_mode", False):
                # O widget só guarda a janela visível; restaurá-la sobre o arquivo o truncaria.
                continue
            try:
                text = ed.text.get("1.0", "end-1c")
            except tk.TclError:
                continue
            path = getattr(ed, "path", None)
            if not path and not text.strip():
                continue
            mtime = None
            if path:
                with contextlib.suppress(OSError):
                    mtime = Path(path).stat().st_mtime
            snaps.append(
                recovery.Snapshot(
                    key=str(path) if path else f"untitled:{id(ed)}",
                    title=Path(path).name if path else _t("ui.tab_untitled"),
                    text=text,
                    path=str(path) if path else None,
                    disk_mtime=mtime,
                )
            )
        return snaps

    def _recovery_tick(self) -> None:
        """Grava as cópias em segundo plano e agenda a próxima rodada."""
        self._recovery_job = None
        store = self._recovery
        if store is None:
            return
        try:
            if not (self._recovery_writer and self._recovery_writer.is_alive()):
                snaps = self._recovery_collect()
                self._recovery_writer = threading.Thread(
                    target=store.sync, args=(snaps,), daemon=True, name="codis-recovery"
                )
                self._recovery_writer.start()
        except Exception:
            logger.debug("Falha ao copiar alterações pendentes", exc_info=True)
        self._save_session_periodically()
        self._schedule_recovery_tick()

    def _save_session_periodically(self) -> None:
        """Mantém em disco a lista de abas abertas, para que uma queda não a perca."""
        if not self._editors or not self._cfg.get("session_save_on_exit", True):
            return
        with contextlib.suppress(Exception):
            self._save_session()

    def _recovery_end(self, keep: bool = False) -> None:
        """Encerra as cópias periódicas.

        Na saída normal apaga a pasta da sessão. Com ``keep`` (o usuário saiu mesmo sem
        conseguir salvar) faz uma última cópia e deixa a pasta, para a próxima abertura
        oferecer a recuperação.
        """
        store, self._recovery = self._recovery, None
        if self._recovery_job:
            with contextlib.suppress(tk.TclError):
                self._root.after_cancel(self._recovery_job)
            self._recovery_job = None
        writer = self._recovery_writer
        if writer and writer.is_alive():
            writer.join(timeout=1.0)
        if store is None:
            return
        if keep:
            with contextlib.suppress(Exception):
                store.sync(self._recovery_collect())
        else:
            store.end()

    def _recovery_offer(self) -> None:
        """Mostra o diálogo de restauração se a sessão anterior deixou alterações."""
        orphans = getattr(self, "_recovery_orphans", [])
        if not orphans or self._recovery is None:
            return
        from src.ui.recovery_dialog import RecoveryDialog  # noqa: PLC0415

        def _restore(chosen: list[recovery.Snapshot]) -> None:
            count = self._recovery_restore(chosen)
            self._recovery_forget(orphans)
            if count:
                self._status.notify(
                    _t("recovery.done", "{n} arquivo(s) recuperado(s). Revise e salve.", n=count), level="info"
                )

        def _discard() -> None:
            self._recovery_forget(orphans)

        with contextlib.suppress(tk.TclError):
            RecoveryDialog(self._root, self._tmgr, orphans, _restore, _discard)

    def _recovery_forget(self, orphans: list[recovery.Orphan]) -> None:
        store = self._recovery
        if store is None:
            return
        for orphan in orphans:
            store.discard(orphan.session_id)
        self._recovery_orphans = []

    def _recovery_restore(self, snapshots: list[recovery.Snapshot]) -> int:
        """Devolve o texto guardado às abas. Nunca sobrescreve um arquivo que mudou no disco."""
        restored = 0
        for snap in snapshots:
            try:
                same_file = bool(snap.path) and not recovery.file_missing(snap) and not recovery.disk_changed(snap)
                if same_file:
                    self._open_file(Path(str(snap.path)))
                    idx = self._find_editor_for_path(Path(str(snap.path)))
                    editor = self._editors[idx] if idx is not None else None
                else:
                    editor = self._create_editor()
                if editor is None:
                    continue
                self._fill_recovered(editor, snap, as_copy=not same_file)
                restored += 1
            except (tk.TclError, OSError, IndexError):
                logger.debug("Falha ao restaurar %s", snap.key, exc_info=True)
        return restored

    def _fill_recovered(self, editor: Any, snap: recovery.Snapshot, as_copy: bool) -> None:
        editor.text.delete("1.0", "end")
        editor.text.insert("1.0", snap.text)
        editor.modified = True
        title = snap.title or _t("ui.tab_untitled")
        if as_copy and snap.path:
            title = _t("recovery.copy_title", "{name} (recuperado)", name=title)
        with contextlib.suppress(ValueError, tk.TclError):
            idx = self._editors.index(editor)
            self._tabbar.update_tab(idx, title, True)
