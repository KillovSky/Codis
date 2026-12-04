"""Aplica ao Codis o que as extensões importadas declaram, e desfaz ao desligar."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, cast

from .model import Extension
from .store import ExtensionStore

logger = logging.getLogger("Codis.ExtCompat")


@dataclass
class _Active:
    api: Any
    themes: bool = False
    rest: bool = False
    snippets: list[tuple[str, Any]] = field(default_factory=list)


class ExtensionRuntime:
    """Liga e desliga extensões usando as tabelas que a ``PluginAPI`` já mantém.

    Temas e linguagens passam pela mesma API dos plugins (e o desfazer vem junto); snippets
    entram no ``SnippetEngine`` do app. Nada da extensão é executado.
    """

    def __init__(self, store: ExtensionStore, snippets: Any = None) -> None:
        self.store = store
        self.snippets = snippets
        self.errors: dict[str, str] = {}
        self._active: dict[str, _Active] = {}

    def _entry(self, ext: Extension) -> _Active:
        entry = self._active.get(ext.id)
        if entry is None:
            from src.plugins.api import PluginAPI

            entry = _Active(api=PluginAPI(None, plugin_id=f"ext:{ext.id}"))
            self._active[ext.id] = entry
        return entry

    def _apply_themes(self, ext: Extension, entry: _Active) -> None:
        from src.theme.base import Theme

        for spec in ext.themes:
            try:
                theme = Theme(name=spec.id, dark=spec.dark, **cast(Any, spec.fields))
                entry.api.register_theme(spec.id, theme)
            except Exception as exc:
                self.errors[ext.id] = f"tema '{spec.name}': {exc}"
                logger.warning("Extensão %s: tema %s falhou: %s", ext.id, spec.name, exc)
        entry.themes = True

    def _apply_rest(self, ext: Extension, entry: _Active) -> None:
        from src.constants import EXT_LANG
        from src.editor.snippets import Snippet

        for lang in ext.languages:
            exts = [e for e in lang.extensions if e not in EXT_LANG]
            try:
                entry.api.register_language(
                    lang.id,
                    patterns=lang.patterns or None,
                    keywords=lang.keywords or None,
                    label=lang.label,
                    extensions=exts,
                    comment=lang.comment,
                    comment_block=lang.comment_block,
                    bracket_pairs=lang.bracket_pairs or None,
                )
            except Exception as exc:
                self.errors[ext.id] = f"linguagem '{lang.id}': {exc}"
                logger.warning("Extensão %s: linguagem %s falhou: %s", ext.id, lang.id, exc)
        if self.snippets is not None:
            for spec in ext.snippets:
                snippet = Snippet(spec.prefix, spec.body, spec.description, [spec.lang])
                self.snippets.register(spec.lang, snippet)
                entry.snippets.append((spec.lang, snippet))
        entry.rest = True

    def activate_themes(self) -> None:
        """Só os temas: chamado cedo, para que o tema salvo exista quando o app o carregar."""
        for ext in self.store.installed():
            if self.store.is_enabled(ext.id):
                entry = self._entry(ext)
                if not entry.themes:
                    self._apply_themes(ext, entry)

    def activate_all(self) -> None:
        """Liga tudo o que está habilitado e desliga o que foi desabilitado."""
        installed = {e.id: e for e in self.store.installed()}
        for ext_id in list(self._active):
            if ext_id not in installed or not self.store.is_enabled(ext_id):
                self.deactivate(ext_id)
        for ext_id, ext in installed.items():
            if not self.store.is_enabled(ext_id):
                continue
            entry = self._entry(ext)
            if not entry.themes:
                self._apply_themes(ext, entry)
            if not entry.rest:
                self._apply_rest(ext, entry)

    def deactivate(self, ext_id: str) -> None:
        entry = self._active.pop(ext_id, None)
        if entry is None:
            return
        for lang, snippet in entry.snippets:
            items = self.snippets.get_for_lang(lang) if self.snippets is not None else []
            if snippet in items:
                items.remove(snippet)
        entry.api._teardown()

    def is_active(self, ext_id: str) -> bool:
        return ext_id in self._active

    def shutdown(self) -> None:
        for ext_id in list(self._active):
            self.deactivate(ext_id)
