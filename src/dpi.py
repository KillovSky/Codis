"""Ajuste de DPI no Windows, compartilhado pelo editor e pelos modos standalone."""

from __future__ import annotations

import contextlib
import sys
import tkinter as tk

if sys.platform == "win32":
    try:
        from ctypes import windll as _WINDLL
    except ImportError:
        _WINDLL = None
else:
    _WINDLL = None


def apply_windows_dpi_fix(root: tk.Tk) -> None:
    """Ativa DPI awareness e ajusta ``tk scaling`` ao DPI real do monitor (só no Windows).

    A escala escolhida pelo usuário é aplicada depois por ``UIScaler``.
    """
    if sys.platform != "win32":
        return
    if _WINDLL is not None:
        with contextlib.suppress(OSError, AttributeError):
            _WINDLL.shcore.SetProcessDpiAwareness(1)
    with contextlib.suppress(tk.TclError):
        dpi = float(root.winfo_fpixels("1i"))
        root.tk.call("tk", "scaling", max(1.0, min(4.0, dpi / 72.0)))
