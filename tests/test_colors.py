"""Testes de src/theme/colors.py e do formatador único de tamanhos."""

from __future__ import annotations

import pytest

from src.textfmt import format_size
from src.theme.colors import hex_to_rgb, lighten, mix, rgb_to_hex


def test_hex_to_rgb_accepts_short_long_and_no_hash():
    assert hex_to_rgb("#fff") == (255, 255, 255)
    assert hex_to_rgb("1e1e2e") == (30, 30, 46)
    assert hex_to_rgb("#A6E3A1") == (166, 227, 161)


@pytest.mark.parametrize("bad", ["", "#12", "#12345", "#1234567", "#gggggg"])
def test_hex_to_rgb_rejects_invalid(bad):
    with pytest.raises(ValueError):
        hex_to_rgb(bad)


def test_rgb_roundtrip():
    assert rgb_to_hex(*hex_to_rgb("#0a1b2c")) == "#0a1b2c"


def test_mix_endpoints_midpoint_and_clamping():
    assert mix("#000000", "#ffffff", 0) == "#000000"
    assert mix("#000000", "#ffffff", 1) == "#ffffff"
    assert mix("#000000", "#ffffff", 0.5) == "#808080"
    assert mix("#000000", "#ffffff", 7) == "#ffffff"
    assert mix("#000000", "#ffffff", -3) == "#000000"


def test_mix_returns_start_on_invalid_input():
    assert mix("#123456", "lixo", 0.5) == "#123456"
    assert mix("lixo", "#ffffff", 0.5) == "lixo"


def test_lighten_caps_at_255_and_keeps_invalid():
    assert lighten("#000000", 20) == "#141414"
    assert lighten("#f0f0f0", 40) == "#ffffff"
    assert lighten("nao-e-cor") == "nao-e-cor"


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0, "0 B"), (512, "512 B"), (1536, "1.5 KB"), (3 * 1024**2, "3.0 MB"),
     (2 * 1024**3, "2.0 GB"), (5 * 1024**4, "5.0 TB"), (5 * 1024**5, "5120.0 TB")],
)
def test_format_size(value, expected):
    assert format_size(value) == expected


def test_format_size_unknown():
    assert format_size(None) == ""
    assert format_size(None, unknown="…") == "…"
