"""Os catálogos conhecidos. Todos só leem e baixam; nada é instalado sem o usuário escolher."""

from __future__ import annotations

import re
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Any, ClassVar

from ..net import Net, NetError
from ..openvsx import ALLOWED_HOSTS as OPENVSX_HOSTS
from ..openvsx import OpenVSX
from . import Listing, Source

MAX_DOWNLOAD = 80 * 1024 * 1024
_SAFE = re.compile(r"^[\w.@+-]+$")


def _tmp(name: str) -> Path:
    safe = re.sub(r"[^\w.+-]", "_", name)[:80] or "extensao"
    return Path(tempfile.mkdtemp(prefix="codis-mkt-")) / safe


def _int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


class OpenVsxSource(Source):
    id = "openvsx"
    label = "Open VSX"
    formats = "VS Code (temas, snippets, linguagens, código)"
    hosts = OPENVSX_HOSTS

    base = "https://open-vsx.org/api"

    def __init__(self, net: Net | None = None, base: str | None = None) -> None:
        super().__init__(net, base)
        self._client = OpenVSX(self.base, self.hosts)
        self._client.net = self.net

    def search(self, query: str, limit: int = 20) -> list[Listing]:
        return [
            Listing(self.id, r["id"], r["title"], r["version"], r["description"], r["namespace"], _int(r["downloads"]),
                    f"https://open-vsx.org/extension/{r['namespace']}/{r['name']}", {"r": r})
            for r in self._client.search(query, limit)
        ]

    def download(self, item: Listing) -> Path:
        r = item.extra["r"]
        return self._client.download(r["namespace"], r["name"], None, r.get("download_url", ""))


class JetBrainsSource(Source):
    id = "jetbrains"
    label = "JetBrains Marketplace"
    formats = "IntelliJ IDEA, PyCharm e demais (temas, esquemas, live templates)"
    hosts = ("plugins.jetbrains.com", "downloads.marketplace.jetbrains.com")
    base = "https://plugins.jetbrains.com"

    def search(self, query: str, limit: int = 20) -> list[Listing]:
        qs = urllib.parse.urlencode({"search": query, "max": max(1, min(limit, 50)), "orderBy": "downloads"})
        data = self.net.get_json(f"{self.base}/api/search/plugins?{qs}")
        items = data.get("plugins") if isinstance(data, dict) else data
        out: list[Listing] = []
        for it in items if isinstance(items, list) else []:
            if not isinstance(it, dict) or not it.get("id"):
                continue
            out.append(Listing(
                self.id, str(it["id"]), str(it.get("name") or it["id"]), "", str(it.get("preview") or it.get("description") or ""),
                str(it.get("vendor") or it.get("organization") or ""), _int(it.get("downloads")),
                self.base + str(it.get("link") or f"/plugin/{it['id']}"), {"id": it["id"]},
            ))
        return out

    def download(self, item: Listing) -> Path:
        plugin_id = str(item.extra["id"])
        if not plugin_id.isdigit():
            raise NetError("identificador de plugin inválido")
        updates = self.net.get_json(f"{self.base}/api/plugins/{plugin_id}/updates?size=1")
        first = updates[0] if isinstance(updates, list) and updates else None
        if not isinstance(first, dict) or not first.get("id"):
            raise NetError("o Marketplace não listou versões deste plugin")
        url = f"{self.base}/plugin/download?updateId={int(first['id'])}"
        return self.net.download(url, _tmp(f"jetbrains-{plugin_id}.zip"), MAX_DOWNLOAD)


class PulsarSource(Source):
    id = "pulsar"
    label = "Pulsar Package Registry"
    formats = "Pulsar/Atom (temas, gramáticas, snippets)"
    hosts = ("api.pulsar-edit.dev", "web.pulsar-edit.dev", "github.com", "api.github.com", "codeload.github.com")
    base = "https://api.pulsar-edit.dev/api"

    def search(self, query: str, limit: int = 20) -> list[Listing]:
        data = self.net.get_json(f"{self.base}/packages/search?{urllib.parse.urlencode({'q': query})}")
        out: list[Listing] = []
        for it in (data if isinstance(data, list) else [])[:limit]:
            if not isinstance(it, dict) or not _SAFE.match(str(it.get("name") or "")):
                continue
            meta = it.get("metadata") if isinstance(it.get("metadata"), dict) else {}
            version = str((it.get("releases") or {}).get("latest") or meta.get("version") or "")
            out.append(Listing(
                self.id, it["name"], it["name"], version, str(meta.get("description") or ""), "", _int(it.get("downloads")),
                f"https://web.pulsar-edit.dev/packages/{it['name']}", {"name": it["name"], "version": version},
            ))
        return out

    def download(self, item: Listing) -> Path:
        name, version = item.extra["name"], item.extra.get("version") or ""
        if not version or not _SAFE.match(version):
            data = self.net.get_json(f"{self.base}/packages/{name}")
            version = str(((data or {}).get("releases") or {}).get("latest") or "")
        if not _SAFE.match(version):
            raise NetError("versão do pacote não informada pelo registro")
        url = f"{self.base}/packages/{name}/versions/{version}/tarball"
        return self.net.download(url, _tmp(f"{name}-{version}.tar.gz"), MAX_DOWNLOAD)


class MelpaSource(Source):
    id = "melpa"
    label = "MELPA (Emacs)"
    formats = "Emacs (temas, modos, snippets)"
    hosts = ("melpa.org", "stable.melpa.org")
    base = "https://melpa.org"
    _cache: ClassVar[tuple[float, dict[str, Any], str] | None] = None

    def _archive(self) -> dict[str, Any]:
        cached = MelpaSource._cache
        if cached and cached[2] == self.base and time.monotonic() - cached[0] < 600:
            return cached[1]
        data = self.net.get_json(f"{self.base}/archive.json", limit=16 * 1024 * 1024)
        if not isinstance(data, dict):
            raise NetError("resposta inválida do MELPA")
        MelpaSource._cache = (time.monotonic(), data, self.base)
        return data

    def search(self, query: str, limit: int = 20) -> list[Listing]:
        words = query.lower().split()
        out: list[Listing] = []
        for name, info in self._archive().items():
            if not isinstance(info, dict) or not _SAFE.match(name):
                continue
            desc = str(info.get("desc") or "")
            hay = f"{name} {desc}".lower()
            if all(w in hay for w in words):
                ver = ".".join(str(x) for x in info.get("ver") or [])
                kind = str((info.get("props") or {}).get("kind") or "single")
                out.append(Listing(self.id, name, name, ver, desc, "", 0, f"https://melpa.org/#/{name}", {"ver": ver, "kind": kind}))
        out.sort(key=lambda it: (not it.key.endswith("-theme"), len(it.key)))
        return out[:limit]

    def download(self, item: Listing) -> Path:
        ver = str(item.extra["ver"])
        if not _SAFE.match(ver):
            raise NetError("versão inválida")
        suffix = "tar" if item.extra.get("kind") == "tar" else "el"
        url = f"{self.base}/packages/{item.key}-{ver}.{suffix}"
        return self.net.download(url, _tmp(f"{item.key}-{ver}.{suffix}"), MAX_DOWNLOAD)


class GitHubSource(Source):
    """Repositórios do GitHub: serve a qualquer editor cujo tema ou extensão esteja publicado lá."""

    id = "github"
    label = "GitHub"
    formats = "qualquer formato reconhecido (Sublime, Zed, Vim, Geany, Notepad++, Kate...)"
    hosts = ("api.github.com", "codeload.github.com", "github.com")
    base = "https://api.github.com"
    download_base = "https://codeload.github.com"
    _REPO = re.compile(r"^(?:https?://github\.com/)?([\w-][\w.-]*/[\w-][\w.-]*?)(?:\.git)?/?$")

    def __init__(self, net: Net | None = None, base: str | None = None, download_base: str | None = None) -> None:
        super().__init__(net, base)
        if download_base:
            self.download_base = download_base.rstrip("/")

    def search(self, query: str, limit: int = 20) -> list[Listing]:
        direct = self._REPO.match(query.strip())
        if direct:
            data = self.net.get_json(f"{self.base}/repos/{direct.group(1)}")
            repos = [data] if isinstance(data, dict) else []
        else:
            qs = urllib.parse.urlencode({"q": query, "per_page": max(1, min(limit, 30)), "sort": "stars"})
            data = self.net.get_json(f"{self.base}/search/repositories?{qs}")
            repos = data.get("items") if isinstance(data, dict) else []
        out: list[Listing] = []
        for r in repos or []:
            if isinstance(r, dict) and self._REPO.match(str(r.get("full_name") or "")):
                out.append(Listing(
                    self.id, r["full_name"], r["full_name"], str(r.get("default_branch") or ""), str(r.get("description") or ""),
                    str((r.get("owner") or {}).get("login") or ""), _int(r.get("stargazers_count")),
                    str(r.get("html_url") or ""), {"branch": r.get("default_branch") or "main"},
                ))
        return out

    def download(self, item: Listing) -> Path:
        branch = str(item.extra.get("branch") or "main")
        parts = branch.split("/")
        if not _SAFE.match(branch.replace("/", "_")) or ".." in parts or "" in parts or not self._REPO.match(item.key):
            raise NetError("repositório ou ramo inválido")
        url = f"{self.download_base}/{item.key}/zip/refs/heads/{branch}"
        return self.net.download(url, _tmp(f"{item.key.replace('/', '_')}.zip"), MAX_DOWNLOAD)


def default_sources() -> list[Source]:
    return [OpenVsxSource(), JetBrainsSource(), PulsarSource(), MelpaSource(), GitHubSource()]
