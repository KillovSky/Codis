"""Acesso à rede dos catálogos de extensões: hosts permitidos, limites e falhas explicadas.

Só é usado quando o usuário pede uma busca ou um download. Cada pedido valida o host (também
nos redirecionamentos), tem limite de tamanho e prazo total, tenta primeiro os IPv4 (um IPv6
sem rota não deixa mais a busca presa) e, se o certificado do servidor não puder ser verificado
pelo Python (comum no Windows com certificados raiz desatualizados), tenta o pacote ``certifi``
e depois o ``curl`` do sistema, que usa o repositório de certificados do próprio sistema. A
verificação do certificado nunca é desligada.
"""

from __future__ import annotations

import contextlib
import functools
import http.client
import json
import os
import shutil
import socket
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from .store import InstallError

USER_AGENT = "Codis-ExtCompat/1.1"
MAX_JSON_BYTES = 8 * 1024 * 1024
_LOCAL = ("127.0.0.1", "localhost")


class NetError(InstallError):
    """Falha de rede explicada em linguagem simples."""


def host_allowed(url: str, hosts: tuple[str, ...]) -> bool:
    parsed = urllib.parse.urlparse(url)
    host = parsed.hostname or ""
    if not host:
        return False
    if parsed.scheme != "https" and not (parsed.scheme == "http" and host in _LOCAL):
        return False
    return any(host == h or host.endswith("." + h) for h in hosts)


class _Connection(http.client.HTTPSConnection):
    """Conexão que tenta IPv4 antes de IPv6 e limita o tempo de cada tentativa."""

    def __init__(self, *args: Any, connect_timeout: float = 6.0, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._connect_timeout = connect_timeout

    def connect(self) -> None:
        last: OSError | None = None
        infos = socket.getaddrinfo(self.host, self.port, 0, socket.SOCK_STREAM)
        infos.sort(key=lambda i: 0 if i[0] == socket.AF_INET else 1)
        sock: socket.socket | None = None
        for family, kind, proto, _, addr in infos:
            candidate = socket.socket(family, kind, proto)
            try:
                candidate.settimeout(self._connect_timeout)
                candidate.connect(addr)
                candidate.settimeout(self.timeout if isinstance(self.timeout, (int, float)) else None)
                sock = candidate
                break
            except OSError as exc:
                last = exc
                candidate.close()
        if sock is None:
            raise last or OSError("nenhum endereço para conectar")
        self.sock = sock
        if self._tunnel_host:
            self._tunnel()
        self.sock = self._context.wrap_socket(self.sock, server_hostname=self._tunnel_host or self.host)  # type: ignore[attr-defined]


class _HTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, context: ssl.SSLContext) -> None:
        super().__init__(context=context)
        self._ctx = context

    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(functools.partial(_Connection, context=self._ctx), req)


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Cada redirecionamento também precisa cair em um host permitido."""

    def __init__(self, hosts: tuple[str, ...]) -> None:
        self._hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        if not host_allowed(newurl, self._hosts):
            raise NetError(f"redirecionamento para endereço não permitido: {urllib.parse.urlparse(newurl).hostname}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _is_certificate_problem(exc: BaseException) -> bool:
    reason = getattr(exc, "reason", exc)
    return isinstance(reason, ssl.SSLError) or isinstance(exc, ssl.SSLError) or "CERTIFICATE_VERIFY_FAILED" in str(exc)


class Net:
    def __init__(self, hosts: tuple[str, ...], *, timeout: float = 15.0, deadline: float = 45.0) -> None:
        self.hosts = hosts
        self.timeout = timeout
        self.deadline = deadline

    # --- API -----------------------------------------------------------------------------

    def check(self, url: str) -> None:
        if not host_allowed(url, self.hosts):
            host = urllib.parse.urlparse(url).hostname or url
            raise NetError(f"endereço não permitido: {host} (fora da lista deste catálogo: {', '.join(self.hosts)})")

    def get_json(self, url: str, limit: int = MAX_JSON_BYTES) -> Any:
        raw = self.fetch(url, limit, accept="application/json")
        try:
            return json.loads(raw.decode("utf-8-sig"))
        except ValueError as exc:
            raise NetError(f"resposta inválida de {urllib.parse.urlparse(url).hostname}") from exc

    def get_text(self, url: str, limit: int = MAX_JSON_BYTES) -> str:
        return self.fetch(url, limit).decode("utf-8", errors="replace")

    def download(self, url: str, dest: Path, limit: int) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self.fetch(url, limit, accept="application/octet-stream"))
        return dest

    def fetch(self, url: str, limit: int, accept: str = "*/*") -> bytes:
        self.check(url)
        problem: BaseException | None = None
        for ctx in self._contexts():
            try:
                return self._read(url, ctx, limit, accept)
            except NetError:
                raise
            except urllib.error.HTTPError as exc:
                raise NetError(f"{urllib.parse.urlparse(url).hostname} respondeu HTTP {exc.code}") from exc
            except (urllib.error.URLError, ssl.SSLError, OSError, http.client.HTTPException) as exc:
                if not _is_certificate_problem(exc):
                    raise NetError(self._describe(url, exc)) from exc
                problem = exc
        data = self._curl(url, limit, accept)
        if data is not None:
            return data
        raise NetError(self._describe(url, problem)) from problem

    # --- implementação -----------------------------------------------------------------

    @staticmethod
    def _contexts() -> list[ssl.SSLContext]:
        contexts = [ssl.create_default_context()]
        with contextlib.suppress(ImportError, OSError, ssl.SSLError):
            import certifi  # opcional

            contexts.append(ssl.create_default_context(cafile=certifi.where()))
        return contexts

    def _read(self, url: str, ctx: ssl.SSLContext, limit: int, accept: str) -> bytes:
        opener = urllib.request.build_opener(_HTTPSHandler(ctx), _Redirects(self.hosts))
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
        started = time.monotonic()
        with opener.open(request, timeout=self.timeout) as resp:
            self.check(resp.geturl())
            chunks: list[bytes] = []
            total = 0
            while chunk := resp.read(65536):
                total += len(chunk)
                if total > limit:
                    raise NetError("o arquivo excede o limite de tamanho")
                if time.monotonic() - started > self.deadline:
                    raise NetError(f"tempo esgotado ao baixar de {urllib.parse.urlparse(url).hostname}")
                chunks.append(chunk)
        return b"".join(chunks)

    def _curl(self, url: str, limit: int, accept: str) -> bytes | None:
        """Último recurso para falhas de certificado: o ``curl`` do sistema, que confia nos certificados dele."""
        curl = shutil.which("curl")
        if curl is None or not url.startswith("https://"):
            return None
        with tempfile.TemporaryDirectory(prefix="codis-curl-", ignore_cleanup_errors=True) as tmp:
            out = Path(tmp) / "body"
            cmd = [curl, "-fsSL", "--max-time", str(int(self.deadline)), "--max-filesize", str(limit),
                   "--proto", "=https", "--proto-redir", "=https", "--max-redirs", "5", "-A", USER_AGENT,
                   "-H", f"Accept: {accept}", "-o", str(out), "-w", "%{url_effective}"]
            if os.name == "nt":
                cmd.append("--ssl-no-revoke")  # servidor de revogação inacessível é comum em redes corporativas
            cmd.append(url)
            try:
                done = subprocess.run(  # noqa: S603 - argv fixo, sem shell
                    cmd, capture_output=True, text=True, timeout=self.deadline + 5, check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except (OSError, subprocess.SubprocessError):
                return None
            if done.returncode != 0 or not out.is_file():
                return None
            if done.stdout.strip() and not host_allowed(done.stdout.strip(), self.hosts):
                raise NetError("redirecionamento para endereço não permitido")
            if out.stat().st_size > limit:
                raise NetError("o arquivo excede o limite de tamanho")
            return out.read_bytes()

    @staticmethod
    def _describe(url: str, exc: BaseException | None) -> str:
        host = urllib.parse.urlparse(url).hostname or url
        reason = getattr(exc, "reason", exc)
        if exc is not None and _is_certificate_problem(exc):
            return (
                f"não consegui verificar o certificado SSL de {host} ({reason}). Causas comuns: certificados raiz do "
                "Windows desatualizados (rode o Windows Update ou abra o site uma vez no navegador), antivírus ou "
                "firewall que inspeciona HTTPS, ou proxy corporativo. Instalar o pacote 'certifi' (pip install certifi) "
                "também costuma resolver. A verificação não foi desativada."
            )
        if isinstance(reason, socket.gaierror):
            return f"não encontrei o endereço {host}: sem internet ou DNS bloqueado?"
        if isinstance(reason, (TimeoutError, socket.timeout)):
            return f"tempo esgotado ao falar com {host}"
        if isinstance(reason, ConnectionRefusedError):
            return f"{host} recusou a conexão"
        return f"não consegui acessar {host}: {reason}"
