"""Escolha dos assets de uma release e extração segura do executável.

Os nomes seguem o que o pipeline publica (``.github/scripts/plan.py``)::

    Codis-vX.Y.Z-linux-x64.tar.gz      Codis-vX.Y.Z-windows-x64.zip
    Codis-vX.Y.Z-macos-arm64.zip       Codis-vX.Y.Z-source.zip
    SHA256SUMS.txt

Os binários são publicados **compactados** (``tar.gz`` no Linux, ``zip`` nos
demais); o executável é extraído do arquivo depois de ele ser verificado.
"""

from __future__ import annotations

import platform
import shutil
import struct
import tarfile
import zipfile
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath
from typing import Any

SOURCE_SUFFIX = "-source.zip"
ARCHIVE_SUFFIXES = (".tar.gz", ".zip")
MAX_EXECUTABLE_BYTES = 1024 * 1024 * 1024

_ARCH = {
    "x86_64": "x64",
    "amd64": "x64",
    "aarch64": "arm64",
    "arm64": "arm64",
    "x86": "x86",
    "i386": "x86",
    "i686": "x86",
}
_OS = {"linux": "linux", "windows": "windows", "darwin": "macos"}

_MAGIC = {
    "linux": (b"\x7fELF",),
    "windows": (b"MZ",),
    "macos": (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca"),
}


def platform_suffix(
    system: str | None = None, machine: str | None = None, pointer_bits: int | None = None
) -> str | None:
    """Sufixo de plataforma dos assets (``linux-x64``, ``windows-arm64``...).

    Um Python de 32 bits em Windows de 64 bits informa ``AMD64``; o tamanho do
    ponteiro desfaz a ambiguidade e escolhe o build ``x86``.

    Returns:
        O sufixo, ou ``None`` se não houver build para essa combinação.
    """
    os_name = _OS.get((system or platform.system()).lower())
    arch = _ARCH.get((machine or platform.machine()).lower())
    bits = pointer_bits or struct.calcsize("P") * 8
    if os_name == "windows" and arch == "x64" and bits == 32:
        arch = "x86"
    if os_name is None or arch is None:
        return None
    return f"{os_name}-{arch}"


def find_binary_asset(
    assets: Iterable[Mapping[str, Any]], suffix: str | None
) -> Mapping[str, Any] | None:
    """Asset compactado do executável para ``suffix`` (ex.: ``linux-x64``)."""
    if not suffix:
        return None
    for asset in assets:
        name = str(asset.get("name", "")).lower()
        if f"-{suffix}." in name and name.endswith(ARCHIVE_SUFFIXES):
            return asset
    return None


def find_source_asset(assets: Iterable[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    """ZIP do código-fonte da release (o único que o pipeline publica com checksum)."""
    for asset in assets:
        if str(asset.get("name", "")).lower().endswith(SOURCE_SUFFIX):
            return asset
    return None


def looks_like_executable(path: Path, suffix: str) -> bool:
    """Confere os primeiros bytes do arquivo com o formato esperado para a plataforma.

    Barra o pior engano possível ao trocar o executável em uso: instalar um
    arquivo que não é um programa (um ZIP, uma página de erro HTML...).
    """
    os_name = suffix.split("-", 1)[0]
    try:
        with path.open("rb") as fh:
            head = fh.read(4)
    except OSError:
        return False
    return any(head.startswith(magic) for magic in _MAGIC.get(os_name, ()))


def _pick(names: Iterable[str], exe_name: str) -> str | None:
    """Entre os caminhos de um arquivo compactado, o do executável (o mais raso)."""
    matches = [n for n in names if PurePosixPath(n).name == exe_name]
    return min(matches, key=lambda n: len(PurePosixPath(n).parts)) if matches else None


def extract_executable(archive: Path, exe_name: str, dest_dir: Path) -> Path:
    """Extrai de ``archive`` apenas o arquivo regular chamado ``exe_name``.

    Nunca usa ``extractall``: só esse membro é lido, sem seguir caminhos do
    arquivo (zip-slip) nem links, e com limite de tamanho.

    Raises:
        RuntimeError: se o arquivo não contém o executável ou excede o limite.
    """
    dest = dest_dir / exe_name
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as zf:
            member = _pick((i.filename for i in zf.infolist() if not i.is_dir()), exe_name)
            if member is None:
                raise RuntimeError(f"O arquivo baixado não contém '{exe_name}'.")
            if zf.getinfo(member).file_size > MAX_EXECUTABLE_BYTES:
                raise RuntimeError("O executável no arquivo excede o tamanho máximo permitido.")
            with zf.open(member) as src, dest.open("wb") as out:
                shutil.copyfileobj(src, out)
        return dest
    try:
        tar = tarfile.open(archive, "r:*")  # noqa: SIM115 - fechado abaixo
    except tarfile.TarError as exc:
        raise RuntimeError(f"Arquivo de atualização ilegível: {exc}") from exc
    with tar:
        files = {m.name: m for m in tar.getmembers() if m.isfile()}
        member = _pick(files, exe_name)
        if member is None:
            raise RuntimeError(f"O arquivo baixado não contém '{exe_name}'.")
        if files[member].size > MAX_EXECUTABLE_BYTES:
            raise RuntimeError("O executável no arquivo excede o tamanho máximo permitido.")
        src = tar.extractfile(files[member])
        if src is None:
            raise RuntimeError(f"Não foi possível ler '{exe_name}' do arquivo.")
        with src, dest.open("wb") as out:
            shutil.copyfileobj(src, out)
    return dest
