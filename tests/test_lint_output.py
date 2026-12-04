"""Interpretação da saída JSON das ferramentas de lint."""

from __future__ import annotations

import pytest

from src.lint.manager import _json_array_from_output


def test_empty_output_means_no_findings():
    assert _json_array_from_output("") == []
    assert _json_array_from_output("  \n ") == []


def test_noise_before_the_array_is_ignored():
    assert _json_array_from_output('npm warn algo\n[{"a": 1}]') == [{"a": 1}]


def test_plain_array():
    assert _json_array_from_output("[1, 2]") == [1, 2]


def test_garbage_raises_so_the_caller_can_report_it():
    with pytest.raises(ValueError):
        _json_array_from_output("[quebrado")
