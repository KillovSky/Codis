"""Execução opcional do código de extensões, em um runtime externo e só com confirmação expressa."""

from __future__ import annotations

from . import permissions
from .consent import RISK_PHRASE, RUN_PHRASE, UNRESTRICTED_PHRASE, CodeState, phrase_for, phrase_ok
from .host import ExtensionHost, HostError
from .manager import CodeBridge, CodeManager, CodeStatus, CommandSink

__all__ = [
    "RISK_PHRASE", "RUN_PHRASE", "UNRESTRICTED_PHRASE", "CodeBridge", "CodeManager", "CodeState", "CodeStatus",
    "CommandSink", "ExtensionHost", "HostError", "permissions", "phrase_for", "phrase_ok",
]
