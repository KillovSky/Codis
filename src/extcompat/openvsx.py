"""Busca e download de extensões no Open VSX (open-vsx.org), só quando o usuário pede."""

from __future__ import annotations

import tempfile
import urllib.parse
from pathlib import Path
from typing import Any

from .net import Net
from .store import InstallError

BASE_URL = "https://open-vsx.org/api"
# Os arquivos das extensões ficam em um armazenamento separado, para onde o download é redirecionado:
# openvsx.eclipsecontent.org hoje, e o blob do Azure em versões antigas do serviço.
ALLOWED_HOSTS = ("open-vsx.org", "openvsx.eclipsecontent.org", "openvsxorg.blob.core.windows.net")
MAX_DOWNLOAD_BYTES = 60 * 1024 * 1024


class OpenVSX:
    def __init__(
        self,
        base_url: str = BASE_URL,
        allowed_hosts: tuple[str, ...] = ALLOWED_HOSTS,
        timeout: float = 15.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.net = Net(allowed_hosts, timeout=timeout)

    def search(self, query: str, size: int = 20) -> list[dict[str, Any]]:
        qs = urllib.parse.urlencode({"query": query, "size": max(1, min(size, 50)), "sortBy": "relevance"})
        data = self.net.get_json(f"{self.base_url}/-/search?{qs}")
        out: list[dict[str, Any]] = []
        for item in data.get("extensions") or [] if isinstance(data, dict) else []:
            if isinstance(item, dict) and item.get("namespace") and item.get("name"):
                files = item.get("files") if isinstance(item.get("files"), dict) else {}
                out.append(
                    {
                        "id": f"{item['namespace']}.{item['name']}",
                        "namespace": item["namespace"],
                        "name": item["name"],
                        "title": item.get("displayName") or item["name"],
                        "version": item.get("version", ""),
                        "description": item.get("description", ""),
                        "downloads": item.get("downloadCount", 0),
                        "download_url": files.get("download", ""),
                    }
                )
        return out

    def download(self, namespace: str, name: str, version: str | None = None, url: str = "") -> Path:
        """Baixa o ``.vsix`` para uma pasta temporária e devolve o caminho."""
        for part in (namespace, name, version or ""):
            if part and not all(c.isalnum() or c in "._-" for c in part):
                raise InstallError("identificador de extensão inválido")
        if not url:
            path = f"{self.base_url}/{namespace}/{name}" + (f"/{version}" if version else "")
            meta = self.net.get_json(path)
            url = (meta.get("files") or {}).get("download") if isinstance(meta, dict) else ""
        if not isinstance(url, str) or not url:
            raise InstallError("o Open VSX não informou o arquivo de download")
        tmp = Path(tempfile.mkdtemp(prefix="codis-ovsx-")) / f"{namespace}.{name}.vsix"
        return self.net.download(url, tmp, MAX_DOWNLOAD_BYTES)
