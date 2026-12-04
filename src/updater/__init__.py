"""Módulo de atualização do Codis.

Expõe :class:`UpdateManager` como ponto de entrada principal.
"""

from .channel import UpdateChannel
from .integrity import IntegrityError
from .manager import UpdateManager
from .result import UpdateMode, UpdateResult

__all__ = ["IntegrityError", "UpdateChannel", "UpdateManager", "UpdateMode", "UpdateResult"]
