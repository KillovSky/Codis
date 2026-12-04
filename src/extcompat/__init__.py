"""Camada de compatibilidade com extensões declarativas de outros editores.

Lê o que uma extensão *declara* (temas, snippets, linguagens e gramáticas) e traduz para
as estruturas do Codis. Não executa código da extensão: nada de JavaScript, WASM, Lua ou
Vimscript. Extensões que dependem de código (comandos, painéis, servidores embutidos) são
importadas só na parte declarativa e o restante é listado como ignorado.

Formatos lidos: VS Code (pasta ou ``.vsix``, também do Open VSX), Zed, Vim/Neovim, Sublime Text e
TextMate, JetBrains, Eclipse, Emacs, Pulsar/Atom, Brackets/CodeMirror, IDLE e Thonny. Cada formato
se registra em ``registry`` e traduz para o mesmo modelo (``Extension``).
"""

from __future__ import annotations

from .manager import ExtensionRuntime
from .model import Extension
from .store import ExtensionStore, InstallError

__all__ = ["Extension", "ExtensionRuntime", "ExtensionStore", "InstallError"]
