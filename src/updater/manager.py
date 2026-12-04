"""Gerenciador central do sistema de atualização do Codis.

Modos
-----
Instalação por código-fonte (``python run.py``):

- :attr:`UpdateMode.SMART` - aplica somente os arquivos modificados
- :attr:`UpdateMode.ZIP` - baixa o ZIP do código-fonte e sobrescreve
- :attr:`UpdateMode.REINSTALL` - remove a instalação e instala do zero
- :attr:`UpdateMode.FORCE` - reinstala mesmo estando na versão atual

Executável empacotado (PyInstaller):

- :attr:`UpdateMode.BINARY` - baixa o executável da plataforma e o substitui

Integridade
-----------
Nada é instalado sem verificação. ZIP e executável só são usados depois de o
SHA-256 do arquivo conferir com o ``SHA256SUMS.txt`` da release (e com o digest
da API do GitHub, quando existe); no modo inteligente, cada arquivo é conferido
com o hash de blob que o Git atribuiu a ele. A falta de qualquer um desses
dados **aborta** a atualização. Ver :mod:`src.updater.integrity`.
"""

from __future__ import annotations

import contextlib
import logging
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any

from src import proc_registry
from src.pyexec import is_frozen, restart_command
from src.textfmt import format_size

from .assets import (
    extract_executable,
    find_binary_asset,
    find_source_asset,
    looks_like_executable,
    platform_suffix,
)
from .backup import BackupManager
from .channel import UpdateChannel
from .integrity import (
    IntegrityError,
    api_digest,
    find_checksum_asset,
    git_blob_sha1,
    parse_checksums,
    verify_download,
)
from .result import ReleaseInfo, UpdateMode, UpdateResult, UpdateStatus

logger = logging.getLogger("Codis.updater")

_PROTECTED = frozenset(
    {
        "config.json",
        ".codis",
        "logs",
        "plugins",
        "themes",
        "snippets",
        "session.json",
        "keybindings.json",
    }
)

_DEFAULT_APP_DIR = Path(__file__).resolve().parents[2]

_SOURCE_MODES = (UpdateMode.SMART, UpdateMode.ZIP, UpdateMode.REINSTALL, UpdateMode.FORCE)
_COMPARE_FILE_LIMIT = 300
_SMART_MAX_BYTES = 64 * 1024 * 1024


class UpdateCancelled(Exception):
    """O usuário cancelou a atualização."""


def version_tuple(version: str) -> tuple[int, ...]:
    """Converte ``"1.2.3"`` em ``(1, 2, 3)``; sufixos como ``-beta`` são ignorados."""
    numbers: list[int] = []
    for part in version.lstrip("v").split("."):
        digits = ""
        for ch in part:
            if not ch.isdigit():
                break
            digits += ch
        numbers.append(int(digits) if digits else 0)
    return tuple(numbers)


def is_newer(candidate: str, installed: str) -> bool:
    """``True`` se ``candidate`` é uma versão mais nova que ``installed``.

    Os componentes são alinhados com zeros: ``1.0`` e ``1.0.0`` são iguais.
    """
    a, b = version_tuple(candidate), version_tuple(installed)
    size = max(len(a), len(b))
    return a + (0,) * (size - len(a)) > b + (0,) * (size - len(b))


def _safe_extractall(zf: zipfile.ZipFile, dest: Path) -> None:
    """Extrai um ZIP para ``dest`` validando cada entrada contra path traversal.

    Sem essa validação, uma entrada como ``../../etc/cron.d/evil`` escreveria
    fora do diretório temporário de extração (zip-slip).
    """
    resolved_dest = dest.resolve()
    safe_members = []
    for info in zf.infolist():
        try:
            resolved_target = (dest / info.filename).resolve()
        except (OSError, ValueError):
            continue
        if resolved_target == resolved_dest or resolved_dest in resolved_target.parents:
            safe_members.append(info)
        else:
            logger.warning("Updater: ignorando entrada insegura no ZIP: %r", info.filename)
    zf.extractall(dest, members=safe_members)


class UpdateManager:
    """Orquestra todos os modos de atualização do Codis.

    Parâmetros
    ----------
    current_version:
        Versão instalada (ex. ``"1.0.0"``).
    app_dir:
        Diretório raiz da instalação por código-fonte. Se omitido, autodetecta.
    channel:
        Canal de comunicação com o GitHub. Se omitido, usa o padrão.
    github_token:
        Token pessoal do GitHub (opcional, aumenta rate limit).
    on_progress:
        Callback ``(message: str, percent: float)`` chamado durante operações.
    """

    def __init__(
        self,
        current_version: str,
        app_dir: Path | None = None,
        channel: UpdateChannel | None = None,
        github_token: str = "",
        on_progress: Callable[[str, float], None] | None = None,
    ) -> None:
        self._current_version = current_version.lstrip("v")
        self._app_dir = app_dir or _DEFAULT_APP_DIR
        self._channel = channel or UpdateChannel(token=github_token)
        self._on_progress = on_progress
        self._lock = threading.Lock()
        self._cancelled = threading.Event()

    @classmethod
    def from_config(cls, cfg: Any, current_version: str) -> UpdateManager:
        """Cria o gerenciador com o repositório (``updater_url``) e o token da configuração."""
        token = str(cfg.get("github_token", "") or "")
        slug = str(cfg.get("updater_url", "") or "")
        return cls(current_version, channel=UpdateChannel.from_slug(slug, token))

    # API

    @staticmethod
    def available_modes() -> list[UpdateMode]:
        """Modos que fazem sentido para esta instalação.

        Num executável empacotado o código roda de uma pasta temporária: só a
        troca do executável persiste. Pelo código-fonte, o oposto.
        """
        return [UpdateMode.BINARY] if is_frozen() else list(_SOURCE_MODES)

    @classmethod
    def default_mode(cls) -> UpdateMode:
        """Modo pré-selecionado na interface."""
        return cls.available_modes()[0]

    def set_progress_callback(self, callback: Callable[[str, float], None] | None) -> None:
        """Define o callback de progresso (``None`` remove)."""
        self._on_progress = callback

    def check(self) -> UpdateResult:
        """Verifica se há uma versão mais nova sem instalar nada."""
        return self._run_check(mode=UpdateMode.CHECK_ONLY)

    def update(
        self,
        mode: UpdateMode | None = None,
        *,
        target_tag: str = "",
        dry_run: bool = False,
    ) -> UpdateResult:
        """Executa a atualização no modo especificado.

        Parâmetros
        ----------
        mode:
            Modo desejado; omitido usa :meth:`default_mode`.
        target_tag:
            Se fornecido, usa essa tag em vez da release mais recente.
        dry_run:
            Se ``True``, apenas simula a operação sem modificar nada.
        """
        with self._lock:
            self._cancelled.clear()
            return self._dispatch(mode or self.default_mode(), target_tag, dry_run)

    def cancel(self) -> None:
        """Sinaliza para cancelar a operação em andamento."""
        self._cancelled.set()

    def run_in_thread(
        self,
        mode: UpdateMode | None = None,
        *,
        target_tag: str = "",
        callback: Callable[[UpdateResult], None] | None = None,
    ) -> threading.Thread:
        """Executa a atualização em thread separada (não bloqueia a UI).

        Retorna a thread criada (já iniciada).
        """

        def _worker() -> None:
            result = self.update(mode, target_tag=target_tag)
            if callback:
                callback(result)

        thread = threading.Thread(target=_worker, daemon=True, name="codis-updater")
        thread.start()
        return thread

    @staticmethod
    def restart_app() -> None:
        """Reinicia o Codis (uso sem a interface; o app tem o próprio reinício)."""
        cmd = restart_command()
        logger.info("Reiniciando Codis: %s", cmd)
        with contextlib.suppress(Exception):
            proc_registry.stop_all(grace=1.5)
        if sys.platform == "win32":
            flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
            subprocess.Popen(cmd, creationflags=flags, close_fds=True)  # pylint: disable=consider-using-with
            os._exit(0)
        os.execv(cmd[0], cmd)

    @staticmethod
    def cleanup_leftovers(exe: Path | None = None) -> None:
        """Remove os restos de uma troca de executável anterior (``.old``/``.new``)."""
        target = exe or Path(sys.executable)
        for suffix in (".old", ".new"):
            with contextlib.suppress(OSError):
                target.with_name(target.name + suffix).unlink(missing_ok=True)

    # Dispatch

    def _fail(
        self,
        mode: UpdateMode,
        message: str,
        release: ReleaseInfo | None = None,
        error: Exception | None = None,
    ) -> UpdateResult:
        return UpdateResult(
            status=UpdateStatus.ERROR,
            mode=mode,
            current_version=self._current_version,
            latest_version=release.version if release else "",
            release=release,
            message=message,
            error=error,
        )

    def _done(
        self,
        mode: UpdateMode,
        release: ReleaseInfo,
        message: str,
        *,
        status: UpdateStatus = UpdateStatus.SUCCESS,
        files: list[str] | None = None,
        backed_up: list[str] | None = None,
        restart: bool = False,
    ) -> UpdateResult:
        return UpdateResult(
            status=status,
            mode=mode,
            current_version=self._current_version,
            latest_version=release.version,
            release=release,
            message=message,
            files_updated=files or [],
            files_backed_up=backed_up or [],
            restart_required=restart,
        )

    def _dispatch(self, mode: UpdateMode, target_tag: str, dry_run: bool) -> UpdateResult:
        if mode != UpdateMode.CHECK_ONLY and mode not in self.available_modes():
            hint = "Use o modo de executável." if is_frozen() else "Use ZIP ou SMART."
            return self._fail(mode, f"O modo '{mode.value}' não se aplica a esta instalação. {hint}")
        try:
            result = self._run_check(mode)
        except Exception as exc:  # pylint: disable=broad-except
            return self._fail(mode, str(exc), error=exc)

        if mode == UpdateMode.CHECK_ONLY:
            return result
        forced = mode in (UpdateMode.FORCE, UpdateMode.BINARY) or bool(target_tag)
        if result.status == UpdateStatus.UP_TO_DATE and not forced:
            return result
        if result.release is None:
            return self._fail(mode, "Nenhuma release encontrada no GitHub.")

        release = result.release
        if target_tag:
            try:
                release = self._channel.fetch_release_by_tag(target_tag)
            except Exception as exc:  # pylint: disable=broad-except
                return self._fail(mode, f"Tag '{target_tag}' não encontrada: {exc}", error=exc)

        handlers: dict[UpdateMode, Callable[..., UpdateResult]] = {
            UpdateMode.SMART: self._update_smart,
            UpdateMode.ZIP: self._update_zip,
            UpdateMode.REINSTALL: self._update_reinstall,
            UpdateMode.FORCE: self._update_reinstall,
            UpdateMode.BINARY: self._update_binary,
        }
        try:
            return handlers[mode](release=release, dry_run=dry_run)
        except UpdateCancelled:
            return UpdateResult(status=UpdateStatus.CANCELLED, mode=mode)
        except Exception as exc:  # pylint: disable=broad-except
            logger.exception("Erro durante atualização no modo %s", mode)
            return self._fail(mode, f"Erro durante atualização: {exc}", release, exc)

    def _run_check(self, mode: UpdateMode) -> UpdateResult:
        """Busca a release mais recente e compara com a versão instalada."""
        self._progress("Verificando atualizações…", 0.0)
        release = self._channel.fetch_latest_release()
        self._progress(f"Release mais recente: {release.tag}", 0.5)

        if is_newer(release.version, self._current_version):
            status = UpdateStatus.UPDATE_AVAILABLE
            message = f"Nova versão disponível: {release.tag}"
        else:
            status = UpdateStatus.UP_TO_DATE
            message = f"Codis está atualizado ({self._current_version})"

        self._progress(message, 1.0)
        return UpdateResult(
            status=status,
            mode=mode,
            current_version=self._current_version,
            latest_version=release.version,
            release=release,
            message=message,
        )

    def _check_cancelled(self) -> None:
        if self._cancelled.is_set():
            raise UpdateCancelled

    # Download verificado

    def _published_checksums(self, release: ReleaseInfo) -> dict[str, str]:
        """Baixa e interpreta o ``SHA256SUMS.txt`` da release (obrigatório)."""
        asset = find_checksum_asset(release.assets)
        if asset is None:
            raise IntegrityError(
                f"A release {release.tag} não publica o SHA256SUMS.txt, então o download "
                "não pode ser verificado. A atualização foi abortada por segurança."
            )
        try:
            text = self._channel.download_file(asset["browser_download_url"]).decode(
                "utf-8", errors="replace"
            )
        except (RuntimeError, OSError, ValueError) as exc:
            raise IntegrityError(
                f"Falha ao baixar o arquivo de checksums: {exc}. "
                "A atualização foi abortada por segurança."
            ) from exc
        sums = parse_checksums(text)
        if not sums:
            raise IntegrityError("O arquivo de checksums da release está vazio ou ilegível.")
        return sums

    def _download_verified(
        self,
        release: ReleaseInfo,
        asset: Any,
        workdir: Path,
        span: tuple[float, float],
    ) -> Path:
        """Baixa ``asset`` para ``workdir`` e só o devolve com o SHA-256 conferido."""
        name = str(asset["name"])
        if PurePosixPath(name).name != name:
            raise IntegrityError(f"Nome de asset inválido: {name!r}")
        start, end = span
        published = self._published_checksums(release)
        self._check_cancelled()

        dest = workdir / name
        digest = self._channel.download_to_file(
            asset["browser_download_url"],
            dest,
            progress_cb=lambda done, total: self._progress(
                f"Baixando {name}… {format_size(done)}/{format_size(total)}",
                start + (end - start) * (done / max(total, 1)),
            ),
        )
        self._check_cancelled()

        self._progress("Verificando integridade (SHA-256)…", end)
        expected_size = asset.get("size")
        if expected_size and dest.stat().st_size != expected_size:
            raise IntegrityError(
                f"O tamanho de '{name}' ({dest.stat().st_size} bytes) difere do publicado "
                f"({expected_size} bytes)."
            )
        verify_download(name, digest, published, api_digest(asset))
        logger.info("Updater: SHA-256 de %s verificado.", name)
        return dest

    # Modo inteligente

    def _target_path(self, relative: str) -> Path:
        """Caminho dentro da instalação para um arquivo da release (sem escapar dela)."""
        base = self._app_dir.resolve()
        target = (base / relative).resolve()
        if base not in target.parents:
            raise IntegrityError(f"Caminho inseguro na lista de arquivos da release: {relative!r}")
        return target

    def _update_smart(self, release: ReleaseInfo, dry_run: bool) -> UpdateResult:
        """Baixa só os arquivos alterados e confere o hash Git de cada um."""
        self._progress("Identificando arquivos modificados…", 0.05)
        base_tag, head_tag = f"v{self._current_version}", release.tag
        try:
            changed = self._channel.fetch_changed_files(base_tag, head_tag)
        except RuntimeError:
            logger.warning("Compare API falhou entre %s...%s, usando o ZIP.", base_tag, head_tag)
            return self._update_zip(release=release, dry_run=dry_run)
        self._check_cancelled()

        if len(changed) >= _COMPARE_FILE_LIMIT:
            logger.warning("Lista de arquivos truncada pela API; usando o ZIP.")
            return self._update_zip(release=release, dry_run=dry_run)

        todo = [f for f in changed if not self._is_protected(f["filename"])]
        upserts = [f for f in todo if f["status"] != "removed" and f["raw_url"]]
        removed = [f for f in todo if f["status"] == "removed"]
        if any(not f["sha"] for f in upserts):
            logger.warning("A API não informou o hash de algum arquivo; usando o ZIP verificado.")
            return self._update_zip(release=release, dry_run=dry_run)

        self._progress(f"{len(upserts)} arquivos a atualizar, {len(removed)} a remover", 0.1)
        if dry_run:
            return self._done(
                UpdateMode.SMART,
                release,
                f"[dry-run] {len(upserts)} modificados, {len(removed)} removidos",
                files=[f["filename"] for f in upserts],
            )

        with tempfile.TemporaryDirectory(prefix="codis_smart_") as tmp:
            staged = self._stage_files(upserts, Path(tmp))
            backed_up: list[str] = []
            updated: list[str] = []
            with BackupManager(self._app_dir) as backup:
                backup.create(label=f"{self._current_version}_smart")
                backed_up = backup.list_tracked_files()
                for finfo, source in staged:
                    dest = self._target_path(finfo["filename"])
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    self._replace_file(source, dest)
                    updated.append(finfo["filename"])
                for finfo in removed:
                    with contextlib.suppress(FileNotFoundError):
                        self._target_path(finfo["filename"]).unlink()
                        updated.append(f"[removed] {finfo['filename']}")
                self._clear_pycache()
        self._progress("Atualização inteligente concluída!", 1.0)
        return self._done(
            UpdateMode.SMART,
            release,
            f"Atualização aplicada: {len(updated)} arquivo(s) modificado(s)",
            files=updated,
            backed_up=backed_up,
            restart=True,
        )

    def _stage_files(self, upserts: list[dict], stage: Path) -> list[tuple[dict, Path]]:
        """Baixa e verifica todos os arquivos antes de tocar na instalação."""
        staged: list[tuple[dict, Path]] = []
        total_bytes = 0
        for idx, finfo in enumerate(upserts):
            self._check_cancelled()
            self._target_path(finfo["filename"])
            self._progress(f"Baixando {finfo['filename']}…", 0.1 + 0.7 * idx / max(len(upserts), 1))
            raw = self._channel.download_file(finfo["raw_url"])
            total_bytes += len(raw)
            if total_bytes > _SMART_MAX_BYTES:
                raise RuntimeError("Atualização grande demais para o modo inteligente; use o ZIP.")
            if git_blob_sha1(raw) != finfo["sha"].lower():
                raise IntegrityError(
                    f"Falha de integridade: '{finfo['filename']}' não confere com o hash do Git. "
                    "A atualização foi abortada por segurança."
                )
            path = stage / f"{idx}.bin"
            path.write_bytes(raw)
            staged.append((finfo, path))
        return staged

    # Modos por ZIP

    def _update_zip(self, release: ReleaseInfo, dry_run: bool) -> UpdateResult:
        """Baixa o ZIP do código-fonte e sobrescreve os arquivos existentes."""
        return self._install_source(release, dry_run, UpdateMode.ZIP, wipe=False)

    def _update_reinstall(self, release: ReleaseInfo, dry_run: bool) -> UpdateResult:
        """Remove a instalação existente e instala do zero via ZIP."""
        return self._install_source(release, dry_run, UpdateMode.REINSTALL, wipe=True)

    def _install_source(
        self, release: ReleaseInfo, dry_run: bool, mode: UpdateMode, wipe: bool
    ) -> UpdateResult:
        """Instala o ZIP do código-fonte (verificado); ``wipe`` apaga a instalação antes."""
        asset = find_source_asset(release.assets)
        if asset is None:
            raise RuntimeError(
                f"A release {release.tag} não publica o ZIP do código-fonte "
                "(*-source.zip), então não há como instalá-la com verificação."
            )
        if dry_run:
            return self._done(mode, release, f"[dry-run] Baixaria {asset['name']}")

        updated: list[str] = []
        with tempfile.TemporaryDirectory(prefix="codis_update_") as tmp:
            workdir = Path(tmp)
            archive = self._download_verified(release, asset, workdir, (0.05, 0.55))

            self._progress("Extraindo ZIP…", 0.58)
            with zipfile.ZipFile(archive) as zf:
                _safe_extractall(zf, workdir / "extracted")
            root = self._find_zip_root(workdir / "extracted")

            self._progress("Criando backup de segurança…", 0.62)
            with BackupManager(self._app_dir) as backup:
                backup.create(label=f"{self._current_version}_{mode.value}")
                backed_up = backup.list_tracked_files()
                if wipe:
                    self._progress("Removendo instalação anterior…", 0.66)
                    self._remove_app_files()
                self._overwrite_from_dir(root, self._app_dir, updated, progress_base=0.7)
                self._clear_pycache()
        self._progress("Instalação concluída!", 1.0)
        return self._done(
            mode,
            release,
            f"Atualização concluída ({len(updated)} arquivo(s)); SHA-256 verificado",
            files=updated,
            backed_up=backed_up,
            restart=True,
        )

    # Executável

    def _update_binary(self, release: ReleaseInfo, dry_run: bool) -> UpdateResult:
        """Baixa o executável da plataforma (verificado) e substitui o atual.

        1. Escolhe o asset ``*-<so>-<arq>.(tar.gz|zip)`` da plataforma.
        2. Baixa e confere o SHA-256 contra o ``SHA256SUMS.txt``.
        3. Extrai só o executável e confere que é mesmo um programa.
        4. Troca por renomeação, com retorno ao anterior se algo falhar.
        """
        if not is_frozen():
            raise RuntimeError(
                "O modo de executável requer o Codis empacotado. "
                "Pelo código-fonte, use ZIP ou SMART."
            )
        suffix = platform_suffix()
        asset = find_binary_asset(release.assets, suffix)
        if asset is None:
            raise RuntimeError(
                f"A release {release.tag} não tem executável para "
                f"{suffix or platform.system() + '/' + platform.machine()}."
            )
        if dry_run:
            return self._done(
                UpdateMode.BINARY,
                release,
                f"[dry-run] Baixaria {asset['name']} ({format_size(asset.get('size'), '?')})",
            )

        exe = Path(sys.executable)
        with tempfile.TemporaryDirectory(prefix="codis_bin_") as tmp:
            workdir = Path(tmp)
            archive = self._download_verified(release, asset, workdir, (0.05, 0.80))
            self._progress("Extraindo o executável…", 0.84)
            new_exe = self._extract_new_executable(archive, exe, workdir)
            if not looks_like_executable(new_exe, str(suffix)):
                raise IntegrityError(
                    "O arquivo extraído não é um executável válido para esta plataforma."
                )
            self._progress("Substituindo o executável…", 0.92)
            self._swap_executable(exe, new_exe)
        self._progress("Executável atualizado!", 1.0)
        return self._done(
            UpdateMode.BINARY,
            release,
            "Executável verificado (SHA-256) e atualizado. Reinicie o Codis para usar a nova versão.",
            status=UpdateStatus.PENDING_RESTART,
            restart=True,
        )

    @staticmethod
    def _extract_new_executable(archive: Path, exe: Path, workdir: Path) -> Path:
        """Extrai do arquivo baixado o executável (pelo nome atual ou o nome padrão)."""
        default = "Codis.exe" if sys.platform == "win32" else "Codis"
        error: RuntimeError | None = None
        for name in dict.fromkeys((exe.name, default)):
            try:
                return extract_executable(archive, name, workdir)
            except RuntimeError as exc:
                error = exc
        raise error or RuntimeError("Executável não encontrado no arquivo baixado.")

    @staticmethod
    def _swap_executable(exe: Path, new_exe: Path) -> None:
        """Troca ``exe`` por ``new_exe`` sem janela em que o programa fique ausente.

        O executável em uso pode ser *renomeado* (inclusive no Windows), só não
        apagado: o antigo vira ``<nome>.old`` e é removido na próxima partida
        (:meth:`cleanup_leftovers`). Se a segunda troca falhar, volta ao antigo.
        """
        staged = exe.with_name(exe.name + ".new")
        old = exe.with_name(exe.name + ".old")
        shutil.copyfile(new_exe, staged)
        shutil.copymode(exe, staged)
        if sys.platform != "win32":
            staged.chmod(staged.stat().st_mode | 0o111)
        try:
            os.replace(exe, old)
            try:
                os.replace(staged, exe)
            except OSError:
                os.replace(old, exe)
                raise
        finally:
            with contextlib.suppress(OSError):
                staged.unlink(missing_ok=True)

    # Utilidades

    def _overwrite_from_dir(
        self, src: Path, dst: Path, updated: list[str], progress_base: float = 0.65
    ) -> None:
        """Copia recursivamente src -> dst, respeitando _PROTECTED."""
        all_files = [p for p in src.rglob("*") if p.is_file()]
        for idx, src_file in enumerate(all_files):
            self._check_cancelled()
            rel = src_file.relative_to(src)
            if self._is_protected(str(rel)):
                continue
            dest_file = dst / rel
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, dest_file)
            updated.append(str(rel))
            self._progress(
                f"Copiando {rel}…",
                progress_base + (1.0 - progress_base) * (idx / max(len(all_files), 1)),
            )

    @staticmethod
    def _replace_file(source: Path, dest: Path) -> None:
        """Move ``source`` para ``dest`` de forma atômica (via arquivo temporário vizinho)."""
        tmp = dest.with_name(dest.name + ".codis-tmp")
        shutil.copyfile(source, tmp)
        os.replace(tmp, dest)

    def _remove_app_files(self) -> None:
        """Remove os arquivos da instalação atual, preservando os protegidos."""
        for item in self._app_dir.iterdir():
            if self._is_protected(item.name):
                continue
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()

    def _clear_pycache(self) -> None:
        """Remove todos os __pycache__ e .pyc após update."""
        for cache_dir in self._app_dir.rglob("__pycache__"):
            shutil.rmtree(cache_dir, ignore_errors=True)
        for pyc in self._app_dir.rglob("*.pyc"):
            with contextlib.suppress(OSError):
                pyc.unlink()

    @staticmethod
    def _is_protected(relative_path: str) -> bool:
        """Retorna True se o caminho relativo está na lista de proteção."""
        parts = Path(relative_path).parts
        return bool(parts and parts[0] in _PROTECTED)

    @staticmethod
    def _find_zip_root(extracted: Path) -> Path:
        """Raiz da instalação num ZIP extraído: a única pasta, se for a única entrada."""
        entries = list(extracted.iterdir())
        if len(entries) == 1 and entries[0].is_dir():
            return entries[0]
        return extracted

    def _progress(self, message: str, percent: float) -> None:
        """Emite progresso para o callback registrado."""
        logger.debug("[%.0f%%] %s", percent * 100, message)
        if self._on_progress:
            with contextlib.suppress(Exception):
                self._on_progress(message, percent)
