"""Funções puras dos utilitários da tela inicial: codificadores, geradores e visualizador hex.

Nada aqui depende de Tkinter, para que a lógica seja testada sem interface.
"""

from __future__ import annotations

import base64
import binascii
import datetime as dt
import hashlib
import html
import json
import os
import re
import secrets
import string
import time
import uuid
from collections.abc import Callable
from urllib.parse import quote, unquote

# Codificação


class ConversionError(ValueError):
    """Entrada que não pode ser convertida pela operação escolhida."""


def b64_encode(text: str, *, urlsafe: bool = False) -> str:
    """Base64 de ``text`` (UTF-8)."""
    raw = text.encode("utf-8")
    return (base64.urlsafe_b64encode(raw) if urlsafe else base64.b64encode(raw)).decode("ascii")


def b64_decode(text: str, *, urlsafe: bool = False) -> str:
    """Decodifica Base64, tolerando espaços, quebras de linha e ``=`` faltando."""
    cleaned = "".join(text.split())
    alphabet = r"[A-Za-z0-9_-]*" if urlsafe else r"[A-Za-z0-9+/]*"
    if not re.fullmatch(alphabet + "={0,2}", cleaned):
        raise ConversionError("Base64 inválido")
    cleaned += "=" * (-len(cleaned) % 4)
    try:
        raw = (base64.urlsafe_b64decode if urlsafe else base64.b64decode)(cleaned)
    except (binascii.Error, ValueError) as exc:
        raise ConversionError("Base64 inválido") from exc
    return raw.decode("utf-8", errors="replace")


def url_encode(text: str) -> str:
    """Codifica ``text`` como componente de URL (tudo fora de ``A-Za-z0-9-._~`` vira ``%XX``)."""
    return quote(text, safe="")


def url_decode(text: str) -> str:
    """Decodifica sequências ``%XX`` (``+`` é preservado)."""
    return unquote(text)


def html_escape(text: str) -> str:
    """Escapa ``& < > " '`` para HTML."""
    return html.escape(text, quote=True)


def html_unescape(text: str) -> str:
    """Converte entidades HTML (``&amp;``, ``&#39;``...) de volta em caracteres."""
    return html.unescape(text)


def hex_encode(text: str) -> str:
    """Bytes UTF-8 de ``text`` em hexadecimal, separados por espaço."""
    return " ".join(f"{b:02x}" for b in text.encode("utf-8"))


def hex_decode(text: str) -> str:
    """Texto UTF-8 a partir de pares hexadecimais (espaços e ``0x`` são ignorados)."""
    cleaned = text.replace("0x", "").replace("0X", "")
    cleaned = "".join(ch for ch in cleaned if ch not in " \t\r\n:,-")
    if len(cleaned) % 2:
        raise ConversionError("Número ímpar de dígitos hexadecimais")
    try:
        return bytes.fromhex(cleaned).decode("utf-8", errors="replace")
    except ValueError as exc:
        raise ConversionError("Hexadecimal inválido") from exc


HASH_ALGORITHMS: tuple[str, ...] = ("md5", "sha1", "sha256", "sha512", "sha3_256", "blake2b")


def hash_all(data: bytes) -> dict[str, str]:
    """Resumo de ``data`` em cada algoritmo de :data:`HASH_ALGORITHMS`."""
    return {name: hashlib.new(name, data).hexdigest() for name in HASH_ALGORITHMS}


def hashes_text(text: str) -> str:
    """Versão em texto de :func:`hash_all`, uma linha por algoritmo."""
    return "\n".join(f"{name:<9} {digest}" for name, digest in hash_all(text.encode("utf-8")).items())


def _b64url_json(part: str) -> dict:
    padded = part + "=" * (-len(part) % 4)
    try:
        value = json.loads(base64.urlsafe_b64decode(padded))
    except (binascii.Error, ValueError) as exc:
        raise ConversionError("JWT inválido: parte não é Base64/JSON") from exc
    if not isinstance(value, dict):
        raise ConversionError("JWT inválido: parte não é um objeto JSON")
    return value


def jwt_decode(token: str) -> str:
    """Mostra cabeçalho e carga de um JWT. A assinatura **não** é verificada."""
    parts = token.strip().split(".")
    if len(parts) != 3:
        raise ConversionError("Um JWT tem três partes separadas por ponto")
    header, payload = _b64url_json(parts[0]), _b64url_json(parts[1])
    lines = [
        "Cabeçalho:",
        json.dumps(header, indent=2, ensure_ascii=False),
        "",
        "Carga:",
        json.dumps(payload, indent=2, ensure_ascii=False),
    ]
    for claim, label in (("iat", "Emitido em"), ("nbf", "Válido a partir de"), ("exp", "Expira em")):
        value = payload.get(claim)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            lines.append(f"{label}: {timestamp_to_iso(value)}")
    exp = payload.get("exp")
    if isinstance(exp, (int, float)) and not isinstance(exp, bool):
        lines.append("Situação: " + ("expirado" if exp < time.time() else "dentro da validade"))
    lines += ["", "A assinatura não foi verificada."]
    return "\n".join(lines)


OPERATIONS: dict[str, Callable[[str], str]] = {
    "Base64 - codificar": b64_encode,
    "Base64 - decodificar": b64_decode,
    "Base64 URL - codificar": lambda t: b64_encode(t, urlsafe=True),
    "Base64 URL - decodificar": lambda t: b64_decode(t, urlsafe=True),
    "URL - codificar": url_encode,
    "URL - decodificar": url_decode,
    "HTML - escapar": html_escape,
    "HTML - desescapar": html_unescape,
    "Hexadecimal - codificar": hex_encode,
    "Hexadecimal - decodificar": hex_decode,
    "Hashes (MD5, SHA, BLAKE2)": hashes_text,
    "JWT - decodificar": jwt_decode,
}


def convert(operation: str, text: str) -> str:
    """Aplica a operação de :data:`OPERATIONS` chamada ``operation``."""
    try:
        func = OPERATIONS[operation]
    except KeyError as exc:
        raise ConversionError(f"Operação desconhecida: {operation}") from exc
    return func(text)


# Geradores


def uuid4() -> str:
    """UUID versão 4 (aleatório)."""
    return str(uuid.uuid4())


def uuid7(now_ms: int | None = None) -> str:
    """UUID versão 7: 48 bits de milissegundos Unix seguidos de bits aleatórios (ordenável por tempo)."""
    millis = int(time.time() * 1000) if now_ms is None else now_ms
    rand = int.from_bytes(os.urandom(10), "big")
    value = (millis & ((1 << 48) - 1)) << 80
    value |= 0x7 << 76
    value |= ((rand >> 62) & 0xFFF) << 64
    value |= 0b10 << 62
    value |= rand & ((1 << 62) - 1)
    return str(uuid.UUID(int=value))


def generate_password(
    length: int = 20,
    *,
    lower: bool = True,
    upper: bool = True,
    digits: bool = True,
    symbols: bool = True,
    avoid_ambiguous: bool = True,
) -> str:
    """Senha aleatória com ``secrets``; garante ao menos um caractere de cada grupo marcado."""
    ambiguous = set("Il1O0o")
    groups = [
        (lower, string.ascii_lowercase),
        (upper, string.ascii_uppercase),
        (digits, string.digits),
        (symbols, "!@#$%^&*()-_=+[]{};:,.?"),
    ]
    pools = [
        "".join(c for c in chars if not (avoid_ambiguous and c in ambiguous))
        for enabled, chars in groups
        if enabled
    ]
    if not pools:
        raise ValueError("Marque ao menos um tipo de caractere")
    if length < len(pools):
        raise ValueError(f"O tamanho mínimo é {len(pools)}")
    chars = [secrets.choice(pool) for pool in pools]
    everything = "".join(pools)
    chars += [secrets.choice(everything) for _ in range(length - len(chars))]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def password_entropy_bits(password: str, pool_size: int) -> float:
    """Estimativa de entropia em bits para uma senha escolhida de um alfabeto de ``pool_size`` símbolos."""
    import math

    return len(password) * math.log2(pool_size) if pool_size > 1 else 0.0


_LOREM = (
    "lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor incididunt ut labore "
    "et dolore magna aliqua enim ad minim veniam quis nostrud exercitation ullamco laboris nisi aliquip "
    "ex ea commodo consequat duis aute irure in reprehenderit voluptate velit esse cillum fugiat nulla "
    "pariatur excepteur sint occaecat cupidatat non proident sunt culpa qui officia deserunt mollit anim id est laborum"
).split()


def lorem_ipsum(paragraphs: int = 3, sentences: int = 4) -> str:
    """Texto de preenchimento. Determinístico: os mesmos parâmetros geram sempre o mesmo texto."""
    out = []
    index = 0
    for p in range(max(1, paragraphs)):
        built = []
        for s in range(max(1, sentences)):
            size = 7 + (p * 3 + s * 5) % 8
            words = [_LOREM[(index + k) % len(_LOREM)] for k in range(size)]
            index += size
            built.append(" ".join(words).capitalize() + ".")
        out.append(" ".join(built))
    return "\n\n".join(out)


def timestamp_to_iso(value: float) -> str:
    """Data/hora UTC de um timestamp Unix em segundos, ou em milissegundos (valores acima de 1e11)."""
    seconds = value / 1000 if abs(value) > 1e11 else value
    try:
        moment = dt.datetime.fromtimestamp(seconds, tz=dt.timezone.utc)
    except (OverflowError, OSError, ValueError) as exc:
        raise ConversionError("Timestamp fora do intervalo") from exc
    return moment.strftime("%Y-%m-%d %H:%M:%S UTC")


def parse_timestamp(text: str) -> float:
    """Timestamp Unix (segundos) a partir de um número ou de uma data ISO 8601 (``Z`` = UTC; sem fuso = UTC)."""
    cleaned = text.strip()
    if not cleaned:
        raise ConversionError("Informe um timestamp ou uma data")
    try:
        return float(cleaned)
    except ValueError:
        pass
    try:
        moment = dt.datetime.fromisoformat(cleaned.replace("Z", "+00:00").replace(" UTC", "+00:00"))
    except ValueError as exc:
        raise ConversionError("Use um número ou uma data como 2026-11-23 14:30:00") from exc
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    return moment.timestamp()


def describe_timestamp(text: str) -> str:
    """Mostra um timestamp em segundos, milissegundos e datas UTC e local."""
    seconds = parse_timestamp(text)
    if abs(seconds) > 1e11:
        seconds /= 1000
    iso = timestamp_to_iso(seconds)
    local = dt.datetime.fromtimestamp(seconds).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    return f"Segundos:      {int(seconds)}\nMilissegundos: {int(seconds * 1000)}\nUTC:           {iso}\nLocal:         {local}"


# Hex


def hexdump_lines(data: bytes, base: int = 0, width: int = 16) -> list[str]:
    """Linhas ``offset  bytes  ascii`` para ``data``, com offsets a partir de ``base``."""
    lines = []
    for i in range(0, len(data), width):
        chunk = data[i : i + width]
        hexes = " ".join(f"{b:02x}" for b in chunk).ljust(width * 3 - 1)
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"{base + i:08x}  {hexes}  |{text}|")
    return lines


def parse_search_bytes(query: str, *, as_hex: bool) -> bytes:
    """Bytes a procurar: texto UTF-8 ou pares hexadecimais (``de ad be ef``)."""
    if not query:
        raise ConversionError("Informe o que procurar")
    if as_hex:
        cleaned = "".join(ch for ch in query if ch not in " \t:,-")
        try:
            return bytes.fromhex(cleaned)
        except ValueError as exc:
            raise ConversionError("Hexadecimal inválido") from exc
    return query.encode("utf-8")


def find_bytes(path: str, needle: bytes, start: int = 0, chunk: int = 1 << 20) -> int:
    """Primeiro offset de ``needle`` em ``path`` a partir de ``start``; ``-1`` se não houver.

    Lê o arquivo em blocos (sem carregá-lo inteiro), cobrindo padrões que cruzam o limite entre blocos.
    """
    if not needle:
        return -1
    overlap = len(needle) - 1
    with open(path, "rb") as handle:
        handle.seek(start)
        pos = start
        tail = b""
        while True:
            block = handle.read(chunk)
            if not block:
                return -1
            data = tail + block
            hit = data.find(needle)
            if hit >= 0:
                return pos - len(tail) + hit
            tail = data[-overlap:] if overlap else b""
            pos += len(block)
