"""Escrita de arquivos que não corrompe nem descaracteriza o destino.

O padrão "grava em um temporário e renomeia" evita arquivos pela metade, mas sozinho tem
três efeitos colaterais que este módulo corrige:

* o temporário nasce com permissões padrão, então um script executável perderia o bit
  de execução (e ficaria sem dono/modo originais);
* trocar o caminho por um arquivo novo desfaz um link simbólico em vez de gravar no alvo;
* sem ``fsync``, uma queda de energia logo após o renomear pode deixar o arquivo vazio.

A escrita é feita em bytes, sem a tradução de ``\\n`` que o modo texto faz no Windows.
"""

from __future__ import annotations

import contextlib
import os
import shutil
from pathlib import Path

TEMP_SUFFIX = ".codis_tmp"


def resolve_target(path: str | os.PathLike[str]) -> Path:
    """Arquivo que realmente será gravado: segue links simbólicos."""
    return Path(os.path.realpath(path))


def temp_path_for(target: Path) -> Path:
    """Caminho do temporário, na mesma pasta do destino (o renomear precisa ser no mesmo volume)."""
    return target.with_suffix(target.suffix + TEMP_SUFFIX)


def _fsync_dir(folder: Path) -> None:
    if os.name == "nt":
        return
    with contextlib.suppress(OSError):
        fd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def commit_temp(tmp: Path, target: Path, mode: int | None = None) -> None:
    """Torna ``tmp`` o conteúdo de ``target``, preservando modo e dono do arquivo original.

    ``mode`` só vale para um arquivo novo (ex.: ``0o600`` para segredos); um arquivo que
    já existe mantém as permissões que tinha.
    """
    if mode is not None and not target.exists():
        with contextlib.suppress(OSError):
            os.chmod(tmp, mode)
    if target.exists():
        with contextlib.suppress(OSError):
            shutil.copymode(target, tmp)
        if os.name != "nt":
            with contextlib.suppress(OSError, AttributeError):
                info = target.stat()
                os.chown(tmp, info.st_uid, info.st_gid)
    with contextlib.suppress(OSError):
        fd = os.open(tmp, os.O_RDWR | getattr(os, "O_BINARY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    os.replace(tmp, target)
    _fsync_dir(target.parent)


def write_atomic(path: str | os.PathLike[str], data: bytes, mode: int | None = None) -> None:
    """Grava ``data`` em ``path`` de forma atômica.

    ``mode`` define as permissões de um arquivo novo (um arquivo existente mantém as suas).

    Se o renomear não for possível (pasta sem permissão de criar arquivos, destino aberto
    por outro programa no Windows), grava no próprio arquivo, como um editor simples faria.
    Levanta ``OSError`` se nem isso funcionar.
    """
    target = resolve_target(path)
    tmp = temp_path_for(target)
    try:
        with open(tmp, "wb") as handle:
            handle.write(data)
        commit_temp(tmp, target, mode)
    except OSError:
        with contextlib.suppress(OSError):
            tmp.unlink()
        existed = target.exists()
        with open(target, "wb") as handle:
            handle.write(data)
        if mode is not None and not existed:
            with contextlib.suppress(OSError):
                os.chmod(target, mode)
