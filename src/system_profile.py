"""Detecção das características do sistema e valores recomendados para o Codis.

O assistente de primeira execução usa este módulo para que os valores já marcados
(idioma, tema, fonte, tamanho, escala da interface e opções de acessibilidade)
correspondam à tela e às preferências do sistema do usuário.

``detect_profile`` coleta os dados (cada consulta ao sistema falha em silêncio e vira
"desconhecido") e ``recommend`` converte o perfil em configurações, sem tocar em Tk,
o que mantém a regra fácil de testar.
"""

from __future__ import annotations

import contextlib
import locale
import logging
import os
import subprocess
import sys
import tkinter as tk
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger("Codis.SystemProfile")

_QUERY_TIMEOUT = 1.5
_LOCALES_DIR = Path(__file__).resolve().parent / "locales"

# Atalhos de idioma: código do sistema -> locale do Codis.
_LANGUAGE_ALIASES = {"pt": "pt-BR", "zh": "zh-CN"}

# Monoespaçadas preferidas por plataforma, da melhor para a pior.
_MONO_PREFERENCE: dict[str, tuple[str, ...]] = {
    "win32": ("Cascadia Code", "Cascadia Mono", "JetBrains Mono", "Fira Code", "Consolas", "Courier New"),
    "darwin": ("SF Mono", "JetBrains Mono", "Fira Code", "Menlo", "Monaco", "Courier New"),
    "linux": (
        "JetBrains Mono",
        "Fira Code",
        "Cascadia Code",
        "Source Code Pro",
        "Ubuntu Mono",
        "DejaVu Sans Mono",
        "Liberation Mono",
        "Noto Sans Mono",
    ),
}

LOW_MEMORY_MB = 4096
LOW_CPU_COUNT = 2
BASE_FONT_SIZE = 13
MIN_FONT_SIZE = 10
MAX_FONT_SIZE = 20


@dataclass(frozen=True)
class SystemProfile:
    """Retrato do sistema no momento da detecção; ``None`` significa "não foi possível saber"."""

    platform: str = "linux"
    screen_width: int = 1920
    screen_height: int = 1080
    dpi: float = 96.0
    text_scale: float = 1.0
    dark_mode: bool | None = None
    high_contrast: bool = False
    reduce_motion: bool = False
    locale_code: str = "en"
    memory_mb: int | None = None
    cpu_count: int | None = None
    fonts: tuple[str, ...] = field(default_factory=tuple)

    @property
    def os_scale(self) -> float:
        """Zoom do sistema operacional (1.0 = 96 DPI)."""
        return max(0.75, self.dpi / 96.0)

    @property
    def logical_width(self) -> int:
        """Largura da tela em pixels lógicos (já descontado o zoom do sistema)."""
        return int(self.screen_width / self.os_scale)

    @property
    def logical_height(self) -> int:
        """Altura da tela em pixels lógicos (já descontado o zoom do sistema)."""
        return int(self.screen_height / self.os_scale)

    @property
    def low_end(self) -> bool:
        """Máquina com pouca memória ou poucos núcleos."""
        few_cores = self.cpu_count is not None and self.cpu_count <= LOW_CPU_COUNT
        little_ram = self.memory_mb is not None and self.memory_mb < LOW_MEMORY_MB
        return few_cores or little_ram


@dataclass(frozen=True)
class Recommendation:
    """Configurações sugeridas para um ``SystemProfile``."""

    language: str
    theme: str
    font_family: str
    font_size: int
    ui_scale: int
    tab_size: int
    toggles: dict[str, bool]
    reasons: dict[str, str]


def _run(args: Sequence[str]) -> str | None:
    """Executa um comando de consulta e devolve a saída, ou ``None`` se falhar."""
    try:
        done = subprocess.run(  # noqa: S603
            list(args), capture_output=True, text=True, timeout=_QUERY_TIMEOUT, check=False
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def _gsettings(schema: str, key: str) -> str | None:
    return _run(["gsettings", "get", schema, key])


def _windows_dword(path: str, name: str) -> int | None:
    try:
        import winreg  # noqa: PLC0415

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            value, _kind = winreg.QueryValueEx(key, name)
        return int(value)
    except (ImportError, OSError, ValueError):
        return None


def _windows_spi_bool(action: int) -> bool | None:
    """Lê uma opção booleana de ``SystemParametersInfoW``."""
    try:
        import ctypes  # noqa: PLC0415

        flag = ctypes.c_int(0)
        ok = ctypes.windll.user32.SystemParametersInfoW(action, 0, ctypes.byref(flag), 0)
    except (ImportError, AttributeError, OSError):
        return None
    return bool(flag.value) if ok else None


def detect_dark_mode() -> bool | None:
    """``True`` se o sistema usa tema escuro, ``False`` se claro, ``None`` se desconhecido."""
    if sys.platform == "win32":
        value = _windows_dword(
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme"
        )
        return None if value is None else value == 0
    if sys.platform == "darwin":
        style = _run(["defaults", "read", "-g", "AppleInterfaceStyle"])
        return bool(style and "dark" in style.lower())
    scheme = _gsettings("org.gnome.desktop.interface", "color-scheme")
    if scheme:
        if "dark" in scheme:
            return True
        if "light" in scheme:
            return False
    theme = _gsettings("org.gnome.desktop.interface", "gtk-theme") or os.environ.get("GTK_THEME", "")
    if theme:
        return "dark" in theme.lower()
    return None


def detect_high_contrast() -> bool:
    """Indica se o sistema está em modo de alto contraste."""
    if sys.platform == "win32":
        try:
            import ctypes  # noqa: PLC0415
            from ctypes import wintypes  # noqa: PLC0415

            class HighContrast(ctypes.Structure):
                _fields_ = (
                    ("cbSize", wintypes.UINT),
                    ("dwFlags", wintypes.DWORD),
                    ("lpszDefaultScheme", wintypes.LPWSTR),
                )

            info = HighContrast(ctypes.sizeof(HighContrast), 0, None)
            ok = ctypes.windll.user32.SystemParametersInfoW(0x42, info.cbSize, ctypes.byref(info), 0)
            return bool(ok and info.dwFlags & 1)
        except (ImportError, AttributeError, OSError):
            return False
    if sys.platform == "darwin":
        return _run(["defaults", "read", "com.apple.universalaccess", "increaseContrast"]) == "1"
    return _gsettings("org.gnome.desktop.a11y.interface", "high-contrast") == "true"


def detect_reduce_motion() -> bool:
    """Indica se o usuário pediu menos animações ao sistema."""
    if sys.platform == "win32":
        enabled = _windows_spi_bool(0x1042)  # SPI_GETCLIENTAREAANIMATION
        return enabled is False
    if sys.platform == "darwin":
        return _run(["defaults", "read", "com.apple.universalaccess", "reduceMotion"]) == "1"
    return _gsettings("org.gnome.desktop.interface", "enable-animations") == "false"


def detect_text_scale() -> float:
    """Fator de aumento de texto definido na acessibilidade do sistema (1.0 = normal)."""
    scale: float | None = None
    if sys.platform == "win32":
        percent = _windows_dword(r"Software\Microsoft\Accessibility", "TextScaleFactor")
        scale = None if percent is None else percent / 100.0
    elif sys.platform != "darwin":
        raw = _gsettings("org.gnome.desktop.interface", "text-scaling-factor")
        with contextlib.suppress(TypeError, ValueError):
            scale = float(raw) if raw else None
    return min(2.5, max(1.0, scale)) if scale else 1.0


def available_locales() -> list[str]:
    """Códigos de idioma que têm arquivo em ``src/locales``."""
    try:
        return sorted(p.stem for p in _LOCALES_DIR.glob("*.json") if not p.name.startswith("."))
    except OSError:
        return []


def _raw_system_locale() -> str:
    if sys.platform == "win32":
        try:
            import ctypes  # noqa: PLC0415

            buffer = ctypes.create_unicode_buffer(85)
            if ctypes.windll.kernel32.GetUserDefaultLocaleName(buffer, len(buffer)):
                return buffer.value
        except (ImportError, AttributeError, OSError):
            pass
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        value = os.environ.get(var, "")
        if value and value not in ("C", "POSIX"):
            return value.split(":")[0]
    with contextlib.suppress(ValueError, TypeError):
        code = locale.getlocale()[0]
        if code:
            return code
    return ""


def match_locale(raw: str, supported: Iterable[str]) -> str:
    """Escolhe o idioma do Codis mais próximo de ``raw`` (ex.: ``pt_BR.UTF-8`` -> ``pt-BR``)."""
    supported = list(supported)
    cleaned = raw.split(".")[0].split("@")[0].replace("_", "-").strip()
    if not cleaned:
        return "en"
    lowered = {code.lower(): code for code in supported}
    if cleaned.lower() in lowered:
        return lowered[cleaned.lower()]
    base = cleaned.split("-")[0].lower()
    alias = _LANGUAGE_ALIASES.get(base)
    if alias and alias in supported:
        return alias
    return lowered.get(base, "en")


def detect_locale() -> str:
    """Idioma do Codis que melhor corresponde ao idioma do sistema."""
    return match_locale(_raw_system_locale(), available_locales())


def detect_memory_mb() -> int | None:
    """Memória física total em MB, ou ``None`` se não for possível descobrir."""
    try:
        import psutil  # noqa: PLC0415

        return int(psutil.virtual_memory().total / (1024 * 1024))
    except (ImportError, OSError):
        pass
    if sys.platform.startswith("linux"):
        with contextlib.suppress(OSError, ValueError, IndexError):
            for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) // 1024
    if sys.platform == "darwin":
        raw = _run(["sysctl", "-n", "hw.memsize"])
        with contextlib.suppress(TypeError, ValueError):
            return int(raw) // (1024 * 1024) if raw else None
    if sys.platform == "win32":
        try:
            import ctypes  # noqa: PLC0415

            class MemoryStatus(ctypes.Structure):
                _fields_ = (
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                )

            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(MemoryStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullTotalPhys // (1024 * 1024))
        except (ImportError, AttributeError, OSError):
            pass
    return None


def _installed_fonts(root: tk.Misc | None) -> tuple[str, ...]:
    if root is None:
        return ()
    try:
        from tkinter import font as tkfont  # noqa: PLC0415

        return tuple(sorted(set(tkfont.families(root))))
    except tk.TclError:
        return ()


def detect_profile(root: tk.Misc | None = None) -> SystemProfile:
    """Coleta o perfil do sistema; com ``root`` também lê tela, DPI e fontes instaladas."""
    width, height, dpi = 1920, 1080, 96.0
    if root is not None:
        with contextlib.suppress(tk.TclError):
            width = int(root.winfo_screenwidth())
            height = int(root.winfo_screenheight())
            dpi = float(root.winfo_fpixels("1i"))
    platform = "win32" if sys.platform == "win32" else "darwin" if sys.platform == "darwin" else "linux"
    return SystemProfile(
        platform=platform,
        screen_width=width,
        screen_height=height,
        dpi=dpi,
        text_scale=detect_text_scale(),
        dark_mode=detect_dark_mode(),
        high_contrast=detect_high_contrast(),
        reduce_motion=detect_reduce_motion(),
        locale_code=detect_locale(),
        memory_mb=detect_memory_mb(),
        cpu_count=os.cpu_count(),
        fonts=_installed_fonts(root),
    )


def pick_monospace(profile: SystemProfile, fallback: str) -> str:
    """Melhor fonte monoespaçada instalada para a plataforma, ou ``fallback``."""
    installed = {name.lower(): name for name in profile.fonts}
    for name in _MONO_PREFERENCE.get(profile.platform, ()):
        if name.lower() in installed:
            return installed[name.lower()]
    return fallback


def recommended_font_size(profile: SystemProfile) -> int:
    """Tamanho de fonte do editor para a altura lógica da tela e o aumento de texto do sistema."""
    height = profile.logical_height
    if height <= 800:
        base = BASE_FONT_SIZE - 1
    elif height >= 2000:
        base = BASE_FONT_SIZE + 2
    elif height >= 1300:
        base = BASE_FONT_SIZE + 1
    else:
        base = BASE_FONT_SIZE
    return max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, round(base * profile.text_scale)))


def recommended_theme(profile: SystemProfile) -> str:
    """Tema que acompanha o modo claro/escuro (ou alto contraste) do sistema."""
    if profile.high_contrast:
        return "high_contrast"
    return "fluent_light" if profile.dark_mode is False else "fluent_dark"


def recommend(profile: SystemProfile, default_font: str, default_tab: int = 4) -> Recommendation:
    """Converte o perfil do sistema nas configurações iniciais sugeridas."""
    supported = available_locales()
    language = profile.locale_code if profile.locale_code in supported else "en"
    family = pick_monospace(profile, default_font)
    size = recommended_font_size(profile)
    narrow = profile.logical_width < 1280
    motion_off = profile.reduce_motion or profile.low_end
    toggles = {
        "minimap": not (narrow or profile.low_end),
        "word_wrap": True,
        "a11y_reduce_motion": motion_off,
        "a11y_high_contrast": profile.high_contrast,
        "a11y_large_ui_font": profile.text_scale >= 1.25,
    }
    reasons = {
        "language": "locale",
        "theme": "contrast" if profile.high_contrast else "appearance" if profile.dark_mode is not None else "default",
        "font_family": "installed" if family != default_font else "default",
        "font_size": "text_scale" if profile.text_scale > 1.0 else "screen",
        "ui_scale": "auto",
    }
    return Recommendation(
        language=language,
        theme=recommended_theme(profile),
        font_family=family,
        font_size=size,
        ui_scale=0,
        tab_size=default_tab,
        toggles=toggles,
        reasons=reasons,
    )


def auto_ui_percent(profile: SystemProfile) -> int:
    """Percentual que o modo automático de escala da interface vai usar para este perfil."""
    from src.ui.ui_scale import AUTO_MAX, AUTO_MIN  # noqa: PLC0415

    pct = round(profile.logical_height / 1080.0 * 100.0 / 5.0) * 5
    return int(max(AUTO_MIN, min(AUTO_MAX, pct)))


def describe(profile: SystemProfile) -> dict[str, Any]:
    """Dados do perfil prontos para exibir ao usuário."""
    return {
        "resolution": f"{profile.screen_width}\u00d7{profile.screen_height}",
        "dpi": round(profile.dpi),
        "os_zoom": round(profile.os_scale * 100),
        "text_scale": round(profile.text_scale * 100),
        "dark": profile.dark_mode,
        "memory_gb": None if profile.memory_mb is None else round(profile.memory_mb / 1024, 1),
        "cpus": profile.cpu_count,
        "low_end": profile.low_end,
    }
