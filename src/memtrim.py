"""Liberação de memória do processo.

Coletar o lixo do Python não basta: o alocador (glibc, Windows, macOS) costuma manter
as páginas já livres no processo, e é isso que aparece no gerenciador de tarefas. Este
módulo faz a coleta, esvazia os caches reconstruíveis e pede ao sistema que devolva o
que sobrou.
"""

from __future__ import annotations

import contextlib
import gc
import linecache
import logging
import os
import re
import sys
import threading

logger = logging.getLogger("Codis")

_MB = 1024 * 1024


def rss_mb() -> float | None:
    """Memória residente do processo em MB, ou ``None`` se não der para medir."""
    try:
        import psutil  # noqa: PLC0415

        return psutil.Process().memory_info().rss / _MB
    except Exception:
        pass
    try:
        with open("/proc/self/statm", encoding="ascii") as fh:
            return int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / _MB
    except (OSError, ValueError, IndexError):
        return None


def trim_allocator() -> bool:
    """Pede ao alocador do sistema que devolva as páginas livres. ``True`` se conseguiu pedir."""
    try:
        if sys.platform.startswith("linux"):
            import ctypes  # noqa: PLC0415

            return bool(ctypes.CDLL("libc.so.6").malloc_trim(0) is not None)
        if sys.platform == "win32":
            import ctypes  # noqa: PLC0415

            kernel32 = ctypes.windll.kernel32
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            handle = kernel32.GetCurrentProcess()
            return bool(ctypes.windll.psapi.EmptyWorkingSet(ctypes.c_void_p(handle)))
        if sys.platform == "darwin":
            import ctypes  # noqa: PLC0415

            ctypes.CDLL("/usr/lib/libSystem.B.dylib").malloc_zone_pressure_relief(None, 0)
            return True
    except (OSError, AttributeError):
        logger.debug("Alocador não suporta devolução de memória.", exc_info=True)
    return False


def trim_allocator_async() -> None:
    """Como :func:`trim_allocator`, sem bloquear quem chama (a chamada nativa solta o GIL)."""
    threading.Thread(target=trim_allocator, daemon=True, name="codis-memtrim").start()


def clear_caches() -> None:
    """Esvazia caches que o Codis reconstrói sob demanda."""
    highlighter = sys.modules.get("src.syntax.highlighter")
    if highlighter is not None:
        with contextlib.suppress(Exception):
            highlighter._OM_CACHE.clear()
    with contextlib.suppress(Exception):
        re.purge()
    linecache.clearcache()


def release_memory() -> tuple[float | None, float | None]:
    """Libera tudo o que dá e devolve ``(antes, depois)`` em MB.

    Deve rodar na thread principal: a coleta pode finalizar objetos do Tk.
    """
    before = rss_mb()
    clear_caches()
    for _ in range(3):
        if not gc.collect():
            break
    trim_allocator()
    return before, rss_mb()
