"""Detecção do sistema e recomendações usadas pelo assistente de primeira execução."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import system_profile as sp

LOCALES = Path(__file__).resolve().parent.parent / "src" / "locales"


def _profile(**kw) -> sp.SystemProfile:
    return sp.SystemProfile(**kw)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("pt_BR.UTF-8", "pt-BR"),
        ("pt-PT", "pt-BR"),
        ("pt", "pt-BR"),
        ("en_US.UTF-8", "en"),
        ("zh_CN", "zh-CN"),
        ("zh-TW", "zh-CN"),
        ("de_DE@euro", "de"),
        ("uk_UA", "uk"),
        ("xx_YY", "en"),
        ("", "en"),
    ],
)
def test_match_locale(raw, expected):
    assert sp.match_locale(raw, sp.available_locales()) == expected


def test_available_locales_match_files():
    files = {p.stem for p in LOCALES.glob("*.json") if not p.name.startswith(".")}
    assert set(sp.available_locales()) == files


def test_logical_size_discounts_os_zoom():
    prof = _profile(screen_width=3840, screen_height=2160, dpi=192.0)
    assert (prof.logical_width, prof.logical_height) == (1920, 1080)


@pytest.mark.parametrize(
    ("height", "dpi", "scale", "expected"),
    [
        (768, 96.0, 1.0, 12),
        (1080, 96.0, 1.0, 13),
        (1440, 96.0, 1.0, 14),
        (2160, 96.0, 1.0, 15),
        (2160, 192.0, 1.0, 13),
        (1080, 96.0, 1.5, 20),
        (768, 96.0, 1.0, 12),
    ],
)
def test_recommended_font_size(height, dpi, scale, expected):
    prof = _profile(screen_height=height, dpi=dpi, text_scale=scale)
    assert sp.recommended_font_size(prof) == expected


def test_font_size_stays_within_limits():
    huge = _profile(screen_height=4000, text_scale=2.5)
    tiny = _profile(screen_height=400, text_scale=1.0)
    assert sp.MIN_FONT_SIZE <= sp.recommended_font_size(tiny) <= sp.MAX_FONT_SIZE
    assert sp.recommended_font_size(huge) == sp.MAX_FONT_SIZE


@pytest.mark.parametrize(
    ("dark", "contrast", "expected"),
    [
        (True, False, "fluent_dark"),
        (False, False, "fluent_light"),
        (None, False, "fluent_dark"),
        (False, True, "high_contrast"),
    ],
)
def test_recommended_theme(dark, contrast, expected):
    assert sp.recommended_theme(_profile(dark_mode=dark, high_contrast=contrast)) == expected


def test_pick_monospace_prefers_best_installed_font():
    prof = _profile(platform="linux", fonts=("DejaVu Sans Mono", "fira code", "Arial"))
    assert sp.pick_monospace(prof, "Fallback") == "fira code"


def test_pick_monospace_falls_back_when_nothing_matches():
    assert sp.pick_monospace(_profile(fonts=("Arial",)), "DejaVu Sans Mono") == "DejaVu Sans Mono"
    assert sp.pick_monospace(_profile(), "Menlo") == "Menlo"


def test_low_end_detection():
    assert _profile(memory_mb=2048, cpu_count=8).low_end
    assert _profile(memory_mb=16384, cpu_count=2).low_end
    assert not _profile(memory_mb=16384, cpu_count=8).low_end
    assert not _profile().low_end


def test_recommend_for_a_comfortable_desktop():
    rec = sp.recommend(
        _profile(memory_mb=16384, cpu_count=8, dark_mode=True, locale_code="pt-BR"), "Consolas"
    )
    assert rec.language == "pt-BR" and rec.theme == "fluent_dark"
    assert rec.ui_scale == 0 and rec.font_size == 13
    assert rec.toggles["minimap"] is True
    assert rec.toggles["a11y_reduce_motion"] is False


def test_recommend_lightens_the_editor_on_weak_or_small_screens():
    weak = sp.recommend(_profile(memory_mb=2048, cpu_count=2), "Consolas")
    assert weak.toggles["minimap"] is False and weak.toggles["a11y_reduce_motion"] is True
    small = sp.recommend(_profile(screen_width=1024, screen_height=768), "Consolas")
    assert small.toggles["minimap"] is False


def test_recommend_follows_system_accessibility_settings():
    rec = sp.recommend(_profile(high_contrast=True, reduce_motion=True, text_scale=1.5), "Consolas")
    assert rec.theme == "high_contrast"
    assert rec.toggles["a11y_high_contrast"] and rec.toggles["a11y_reduce_motion"]
    assert rec.toggles["a11y_large_ui_font"]


def test_recommended_toggle_keys_exist_in_the_wizard():
    from src.ui import wizard

    known = {tg.key for tg in wizard.ALL_TOGGLES}
    rec = sp.recommend(_profile(), "Consolas")
    assert set(rec.toggles) <= known


def test_unknown_language_falls_back_to_english():
    assert sp.recommend(_profile(locale_code="xx"), "Consolas").language == "en"


def test_auto_ui_percent_matches_the_scaler():
    from src.ui import ui_scale

    class Fake:
        def winfo_screenheight(self):
            return 1440

        def winfo_fpixels(self, _unit):
            return 96.0

    prof = _profile(screen_height=1440, dpi=96.0)
    assert sp.auto_ui_percent(prof) == ui_scale.auto_percent(Fake())


def test_describe_reports_basic_numbers():
    info = sp.describe(_profile(screen_width=1920, screen_height=1080, memory_mb=8192, cpu_count=4))
    assert info["resolution"] == "1920\u00d71080" and info["memory_gb"] == 8.0 and info["cpus"] == 4


def test_detect_profile_survives_failing_queries(monkeypatch):
    monkeypatch.setattr(sp, "_run", lambda *_a, **_k: None)
    prof = sp.detect_profile(None)
    assert prof.screen_width > 0 and prof.text_scale >= 1.0


def test_new_wizard_texts_exist_in_every_locale():
    keys = [k for k in json.loads((LOCALES / "en.json").read_text(encoding="utf-8")) if k.startswith("wiz.display_")]
    assert len(keys) >= 10
    for path in LOCALES.glob("*.json"):
        if path.name.startswith("."):
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        assert all(data.get(k) for k in [*keys, "wiz.nav_display", "wiz.sum_scale"]), path.name
        assert "{pct}" in data["wiz.display_scale_auto"], path.name
        assert "{gb}" in data["wiz.display_hw_value"] and "{cpus}" in data["wiz.display_hw_value"], path.name
