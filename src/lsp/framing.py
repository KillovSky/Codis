"""Enquadramento de mensagens JSON-RPC por ``Content-Length`` (LSP e DAP).

Os dois protocolos usam o mesmo formato: um cabeçalho ``Content-Length: N``, uma
linha em branco e ``N`` bytes de JSON em UTF-8. Aqui ficam a codificação e a
decodificação incremental, para que o cliente LSP e o cliente DAP não mantenham
cada um a sua cópia.
"""

from __future__ import annotations

import json
import re
from typing import Any

MAX_MESSAGE_BYTES = 256 * 1024 * 1024

_SEPARATOR = b"\r\n\r\n"
_LENGTH = re.compile(rb"Content-Length:\s*(\d+)", re.IGNORECASE)


class MessageTooLarge(Exception):
    """O cabeçalho anuncia uma mensagem maior que o limite aceito."""

    def __init__(self, length: int) -> None:
        super().__init__(f"mensagem de {length} bytes")
        self.length = length


def encode_frame(message: Any) -> bytes:
    """Serializa ``message`` como JSON e antepõe o cabeçalho ``Content-Length``."""
    body = json.dumps(message, ensure_ascii=False).encode("utf-8")
    return f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body


class FrameDecoder:
    """Remonta mensagens a partir de pedaços de bytes de tamanho qualquer.

    Cabeçalhos sem ``Content-Length`` e corpos que não são JSON válido são
    descartados sem interromper o fluxo.
    """

    def __init__(self, max_bytes: int = MAX_MESSAGE_BYTES) -> None:
        self._buffer = b""
        self._max_bytes = max_bytes

    def feed(self, data: bytes) -> list[Any]:
        """Acrescenta ``data`` e devolve as mensagens que ficaram completas.

        Raises:
            MessageTooLarge: se um cabeçalho anunciar mais que o limite.
        """
        self._buffer += data
        messages: list[Any] = []
        while (separator := self._buffer.find(_SEPARATOR)) != -1:
            header = self._buffer[:separator]
            match = _LENGTH.search(header)
            if match is None:
                self._buffer = self._buffer[separator + len(_SEPARATOR) :]
                continue
            length = int(match.group(1))
            if length > self._max_bytes:
                raise MessageTooLarge(length)
            start = separator + len(_SEPARATOR)
            end = start + length
            if len(self._buffer) < end:
                break
            body = self._buffer[start:end]
            self._buffer = self._buffer[end:]
            try:
                messages.append(json.loads(body.decode("utf-8", errors="replace")))
            except json.JSONDecodeError:
                continue
        return messages
