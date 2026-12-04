"""Dublês compartilhados dos testes do atualizador: releases e assets em memória."""

from __future__ import annotations

import hashlib
import io
import zipfile

from src.updater.result import ReleaseInfo

NEW_FILE = b"# arquivo novo\n"


def make_release_payload(**overrides) -> dict:
    """Payload mínimo válido de uma release do GitHub."""
    base = {
        "tag_name": "v2.0.0",
        "name": "Codis 2.0.0",
        "body": "Notas da release",
        "html_url": "https://github.com/KillovSky/Codis/releases/tag/v2.0.0",
        "published_at": "2026-01-01T00:00:00Z",
        "assets": [],
        "zipball_url": "https://api.github.com/repos/KillovSky/Codis/zipball/v2.0.0",
    }
    base.update(overrides)
    return base


def make_release(**overrides) -> ReleaseInfo:
    return ReleaseInfo.from_api(make_release_payload(**overrides))


def make_zip_bytes(files: dict[str, str] | None = None) -> bytes:
    """Cria um ZIP em memória com arquivos opcionais."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.mkdir("repo-root/")
        for name, content in (files or {"src/main.py": "# main"}).items():
            zf.writestr(f"repo-root/{name}", content)
    return buf.getvalue()


class FakeGitHub:
    """Servidor de releases em memória: publica assets e o SHA256SUMS.txt correspondente."""

    def __init__(self) -> None:
        self.blobs: dict[str, bytes] = {}
        self.assets: dict[str, bytes] = {}
        self.tamper: dict[str, bytes] = {}
        self.publish_sums = True
        self.sums_overrides: dict[str, str] = {}

    def add_asset(self, name: str, data: bytes) -> None:
        self.assets[name] = data

    def release(self, tag: str = "v2.0.0", **overrides) -> ReleaseInfo:
        assets = []
        for name, data in self.assets.items():
            url = f"https://github.com/KillovSky/Codis/releases/download/{tag}/{name}"
            self.blobs[url] = self.tamper.get(name, data)
            assets.append({"name": name, "browser_download_url": url, "size": len(data)})
        if self.publish_sums:
            lines = [
                f"{self.sums_overrides.get(n, hashlib.sha256(d).hexdigest())}  {n}"
                for n, d in self.assets.items()
            ]
            url = f"https://github.com/KillovSky/Codis/releases/download/{tag}/SHA256SUMS.txt"
            self.blobs[url] = ("\n".join(lines) + "\n").encode()
            assets.append({"name": "SHA256SUMS.txt", "browser_download_url": url})
        return make_release(tag_name=tag, assets=assets, **overrides)

    def download_to_file(self, url, dest, progress_cb=None, max_bytes=0):
        data = self.blobs[url]
        dest.write_bytes(data)
        if progress_cb:
            progress_cb(len(data), len(data))
        return hashlib.sha256(data).hexdigest()

    def download_file(self, url):
        return self.blobs[url]
