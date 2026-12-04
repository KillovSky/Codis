"""Canal de comunicação com a API do GitHub para o sistema de atualização."""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, BinaryIO

from .result import ReleaseInfo

logger = logging.getLogger("Codis.updater")

_GITHUB_OWNER = "KillovSky"
_GITHUB_REPO = "Codis"
_API_BASE = "https://api.github.com"
_TIMEOUT = 15
_CHUNK = 64 * 1024

MAX_DOWNLOAD_BYTES = 512 * 1024 * 1024
MAX_TEXT_BYTES = 16 * 1024 * 1024
_TOKEN_HOSTS = ("github.com", "githubusercontent.com")
_NAME = re.compile(r"[A-Za-z0-9_.-]+")

ProgressCallback = Callable[[int, int], None]


def _assert_https_url(url: str) -> None:
    """Garante que ``url`` usa HTTPS antes de repassá-la a ``urlopen``.

    Bloqueia esquemas como ``file://`` (que fariam ``urlopen`` ler um arquivo
    local) e ``http://`` (que expõe o conteúdo baixado e o token a quem estiver
    na rede).
    """
    scheme = urllib.parse.urlparse(url).scheme.lower()
    if scheme != "https":
        raise ValueError(f"Esquema de URL não suportado para download: {scheme!r}")


def _is_token_host(url: str) -> bool:
    """Indica se ``url`` pertence a um host do GitHub autorizado a receber o token."""
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in _TOKEN_HOSTS)


class UpdateChannel:
    """Gerencia comunicação com a API REST do GitHub (zero dependências externas).

    Todos os métodos são síncronos - execute-os em thread dedicada.
    """

    def __init__(
        self,
        owner: str = _GITHUB_OWNER,
        repo: str = _GITHUB_REPO,
        token: str = "",
    ) -> None:
        if not (_NAME.fullmatch(owner) and _NAME.fullmatch(repo)):
            raise ValueError(f"Repositório inválido: {owner!r}/{repo!r}")
        self._owner = owner
        self._repo = repo
        self._token = token

    @classmethod
    def from_slug(cls, slug: str, token: str = "") -> UpdateChannel:
        """Cria o canal a partir de ``dono/repositório`` (vazio ou inválido: o padrão)."""
        owner, sep, repo = slug.strip().partition("/")
        if not sep or not (_NAME.fullmatch(owner) and _NAME.fullmatch(repo)):
            return cls(token=token)
        return cls(owner=owner, repo=repo, token=token)

    def fetch_latest_release(self) -> ReleaseInfo:
        """Busca os metadados da release mais recente."""
        return ReleaseInfo.from_api(self._get_json(self._repo_url("releases/latest")))

    def fetch_release_by_tag(self, tag: str) -> ReleaseInfo:
        """Busca a release de uma tag específica."""
        quoted = urllib.parse.quote(tag, safe="")
        return ReleaseInfo.from_api(self._get_json(self._repo_url(f"releases/tags/{quoted}")))

    def fetch_changed_files(self, base_tag: str, head_tag: str) -> list[dict]:
        """Retorna os arquivos modificados entre duas tags/commits.

        Returns:
            Lista de dicts com ``filename``, ``status``, ``raw_url`` e ``sha``
            (o SHA-1 de blob do Git do arquivo novo).
        """
        base = urllib.parse.quote(base_tag, safe="")
        head = urllib.parse.quote(head_tag, safe="")
        data = self._get_json(self._repo_url(f"compare/{base}...{head}"))
        return [
            {
                "filename": f["filename"],
                "status": f["status"],
                "raw_url": f.get("raw_url", ""),
                "sha": f.get("sha", ""),
            }
            for f in data.get("files", [])
        ]

    def download_to_file(
        self,
        url: str,
        dest: Path,
        progress_cb: ProgressCallback | None = None,
        max_bytes: int = MAX_DOWNLOAD_BYTES,
    ) -> str:
        """Baixa ``url`` para ``dest`` em streaming e devolve o SHA-256 do que foi gravado.

        O hash é calculado enquanto os bytes chegam, então o arquivo nunca
        precisa caber na memória e a verificação não relê o disco.

        Raises:
            RuntimeError: falha de rede, resposta incompleta ou acima de ``max_bytes``.
        """
        digest = hashlib.sha256()
        with dest.open("wb") as out:

            def sink(chunk: bytes) -> None:
                digest.update(chunk)
                out.write(chunk)

            self._stream(url, sink, progress_cb, max_bytes, accept_binary=True)
        return digest.hexdigest()

    def download_file(self, url: str) -> bytes:
        """Baixa um arquivo de texto/fonte (checksums, arquivos do repositório)."""
        buf = bytearray()
        self._stream(url, buf.extend, None, MAX_TEXT_BYTES, accept_binary=False)
        return bytes(buf)

    def _repo_url(self, path: str) -> str:
        return f"{_API_BASE}/repos/{self._owner}/{self._repo}/{path}"

    def _get_json(self, url: str) -> Any:
        """Faz GET JSON com tratamento de erros."""
        try:
            with self._open(url, accept_binary=False) as resp:
                return json.loads(resp.read(MAX_TEXT_BYTES).decode("utf-8"))
        except urllib.error.HTTPError as exc:
            msg = f"GitHub API HTTP {exc.code} em {url}"
            if exc.code == 404:
                msg = f"Release não encontrada em {url}"
            elif exc.code == 403:
                msg = "GitHub API rate limit atingido - tente mais tarde"
            raise RuntimeError(msg) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Sem conexão com o GitHub: {exc.reason}") from exc

    def _stream(
        self,
        url: str,
        sink: Callable[[bytes], object],
        progress_cb: ProgressCallback | None,
        max_bytes: int,
        accept_binary: bool,
    ) -> int:
        """Lê ``url`` em blocos entregando cada um a ``sink``; devolve o total lido."""
        received = declared = 0
        too_big = "O arquivo de atualização excede o tamanho máximo permitido."
        try:
            with self._open(url, accept_binary) as resp:
                declared = int(resp.headers.get("Content-Length", 0) or 0)
                if declared > max_bytes:
                    raise RuntimeError(too_big)
                while chunk := resp.read(_CHUNK):
                    received += len(chunk)
                    if received > max_bytes:
                        raise RuntimeError(too_big)
                    sink(chunk)
                    if progress_cb:
                        progress_cb(received, declared)
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"A conexão caiu durante o download: {exc.reason}. Tente novamente."
            ) from exc
        except OSError as exc:
            raise RuntimeError(f"A conexão caiu durante o download: {exc}. Tente novamente.") from exc
        if declared and received != declared:
            raise RuntimeError(
                f"Download incompleto ({received} de {declared} bytes). Tente novamente."
            )
        return received

    @contextlib.contextmanager
    def _open(self, url: str, accept_binary: bool) -> Iterator[BinaryIO]:
        """Abre ``url`` (somente HTTPS) com os cabeçalhos do canal."""
        _assert_https_url(url)
        with urllib.request.urlopen(self._new_request(url, accept_binary), timeout=_TIMEOUT) as resp:
            yield resp

    def _new_request(self, url: str, accept_zip: bool = False) -> urllib.request.Request:
        """Cria a requisição sem deixar o token seguir redirecionamentos.

        O ``Authorization`` entra como cabeçalho não redirecionável e só para
        hosts do GitHub; assim ele não é reenviado ao CDN de assets para o qual
        o GitHub redireciona os downloads.
        """
        headers = self._build_headers(accept_zip=accept_zip)
        auth = headers.pop("Authorization", None)
        req = urllib.request.Request(url, headers=headers)
        if auth and _is_token_host(url):
            req.add_unredirected_header("Authorization", auth)
        return req

    def _build_headers(self, accept_zip: bool = False) -> dict[str, str]:
        headers: dict[str, str] = {
            "User-Agent": f"Codis-Updater/{_GITHUB_REPO}",
            "Accept": "application/octet-stream" if accept_zip else "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers
