"""Verificação de integridade dos arquivos baixados pelo atualizador.

A release publica um ``SHA256SUMS.txt`` (gerado por ``sha256sum``) junto dos
binários e do ZIP do código-fonte. Nada baixado é instalado antes de o SHA-256
do arquivo conferir com o publicado; a ausência do arquivo de checksums, de uma
linha para o asset ou qualquer divergência **aborta** a atualização.

Duas fontes independentes são cruzadas quando existem: o ``SHA256SUMS.txt`` e o
campo ``digest`` que a API do GitHub calcula para cada asset. Se discordarem,
algo está errado e a atualização é recusada.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import Iterable, Mapping
from typing import Any

CHECKSUM_ASSET_NAMES = ("sha256sums.txt", "sha256sums", "checksums.txt")

_GNU_LINE = re.compile(r"^([0-9a-fA-F]{64}) [ *](.+)$")
_BSD_LINE = re.compile(r"^SHA256 \((.+)\) = ([0-9a-fA-F]{64})$")


class IntegrityError(RuntimeError):
    """O arquivo baixado não é o que a release publicou."""


def git_blob_sha1(data: bytes) -> str:
    """SHA-1 que o Git atribui ao conteúdo de um arquivo (``git hash-object``)."""
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data, usedforsecurity=False).hexdigest()


def parse_checksums(text: str) -> dict[str, str]:
    """Lê um arquivo de checksums nos formatos GNU (``hash  nome``) e BSD.

    Linhas que não seguem nenhum dos formatos são ignoradas. Os nomes não podem
    conter diretórios: ``../x`` ou ``a/b`` nunca casam com um asset.
    """
    sums: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if match := _GNU_LINE.match(line):
            digest, name = match.group(1), match.group(2)
        elif match := _BSD_LINE.match(line):
            name, digest = match.group(1), match.group(2)
        else:
            continue
        if "/" not in name and "\\" not in name:
            sums[name] = digest.lower()
    return sums


def find_checksum_asset(assets: Iterable[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    """Asset de checksums da release, se houver."""
    for asset in assets:
        if str(asset.get("name", "")).lower() in CHECKSUM_ASSET_NAMES:
            return asset
    return None


def api_digest(asset: Mapping[str, Any]) -> str | None:
    """SHA-256 que a API do GitHub informa para o asset (``sha256:<hex>``)."""
    value = str(asset.get("digest") or "")
    algo, _, hexa = value.partition(":")
    if algo.lower() == "sha256" and re.fullmatch(r"[0-9a-fA-F]{64}", hexa):
        return hexa.lower()
    return None


def same_digest(a: str, b: str) -> bool:
    """Comparação de digests em tempo constante, sem diferenciar maiúsculas."""
    return hmac.compare_digest(a.lower().encode("ascii", "replace"), b.lower().encode("ascii", "replace"))


def verify_download(
    name: str,
    actual: str,
    published: Mapping[str, str],
    api_value: str | None = None,
) -> None:
    """Confere o SHA-256 de ``name`` com o publicado e levanta se algo não bater.

    Args:
        name: Nome do asset.
        actual: SHA-256 calculado sobre o que foi baixado.
        published: Conteúdo já interpretado do ``SHA256SUMS.txt``.
        api_value: Digest informado pela API para o mesmo asset (opcional).

    Raises:
        IntegrityError: sem linha para o asset, fontes discordantes ou hash diferente.
    """
    expected = published.get(name)
    if expected is None:
        raise IntegrityError(
            f"O arquivo de checksums da release não lista '{name}'. "
            "A atualização foi abortada por segurança."
        )
    if api_value is not None and not same_digest(api_value, expected):
        raise IntegrityError(
            f"O hash de '{name}' no SHA256SUMS.txt difere do informado pelo GitHub. "
            "A atualização foi abortada por segurança."
        )
    if not same_digest(actual, expected):
        raise IntegrityError(
            f"Falha de integridade: o SHA-256 de '{name}' não confere com o publicado "
            "(download corrompido ou adulterado). A atualização foi abortada por segurança."
        )
