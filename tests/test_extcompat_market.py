"""Catálogos de extensões e cliente de rede: servidor HTTP local, falhas explicadas e limites."""

from __future__ import annotations

import io
import json
import threading
import time
import urllib.error
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from src.extcompat import ExtensionStore
from src.extcompat.market import Listing, search_many
from src.extcompat.market.sources import (
    GitHubSource,
    JetBrainsSource,
    MelpaSource,
    OpenVsxSource,
    PulsarSource,
)
from src.extcompat.net import Net, NetError, host_allowed


@pytest.fixture
def server():
    routes: dict[str, tuple[int, bytes, dict[str, str], float]] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            code, body, headers, delay = routes.get(self.path, (404, b"nao existe", {}, 0))
            if delay:
                time.sleep(delay)
            self.send_response(code)
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def add(path, body, code=200, headers=None, delay=0.0):
        routes[path] = (code, body if isinstance(body, bytes) else json.dumps(body).encode(), headers or {}, delay)

    yield base, add
    httpd.shutdown()


def local_net(**kw):
    return Net(("127.0.0.1",), **kw)


def zip_bytes(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, text in files.items():
            zf.writestr(name, text)
    return buf.getvalue()


# --- cliente de rede -------------------------------------------------------------------------------


def test_so_hosts_permitidos_e_https_ou_local():
    hosts = ("open-vsx.org",)
    assert host_allowed("https://open-vsx.org/api", hosts) and host_allowed("https://x.open-vsx.org/a", hosts)
    assert not host_allowed("https://evil-open-vsx.org/a", hosts) and not host_allowed("http://open-vsx.org/a", hosts)
    assert not host_allowed("https://open-vsx.org.evil.com/a", hosts) and not host_allowed("file:///etc/passwd", hosts)
    assert host_allowed("http://127.0.0.1:9/a", ("127.0.0.1",))


def test_http_de_erro_vira_mensagem_clara(server):
    base, add = server
    add("/x", b"boom", code=503)
    with pytest.raises(NetError, match="HTTP 503"):
        local_net().fetch(f"{base}/x", 1000)


def test_servidor_lento_estoura_o_tempo_em_vez_de_travar(server):
    base, add = server
    add("/lento", b"{}", delay=3)
    started = time.monotonic()
    with pytest.raises(NetError, match="tempo esgotado"):
        local_net(timeout=0.5).get_json(f"{base}/lento")
    assert time.monotonic() - started < 2.5


def test_resposta_grande_demais_e_recusada(server):
    base, add = server
    add("/grande", b"x" * 5000)
    with pytest.raises(NetError, match="limite"):
        local_net().fetch(f"{base}/grande", 1000)


def test_json_invalido_e_porta_fechada_sao_explicados(server):
    base, add = server
    add("/lixo", b"<html>")
    with pytest.raises(NetError, match="inválida"):
        local_net().get_json(f"{base}/lixo")
    with pytest.raises(NetError, match="recusou|acessar"):
        local_net().fetch("http://127.0.0.1:1/x", 10)


def test_redirecionamento_para_host_nao_permitido_e_bloqueado(server):
    base, add = server
    add("/r", b"", code=302, headers={"Location": "http://localhost:1/segredo"})
    with pytest.raises(NetError, match="não permitido"):
        local_net().fetch(f"{base}/r", 1000)


def test_redirecionamento_permitido_e_seguido(server):
    base, add = server
    add("/r", b"", code=302, headers={"Location": f"{base}/destino"})
    add("/destino", b"ok")
    assert local_net().fetch(f"{base}/r", 1000) == b"ok"


def test_falha_de_certificado_cai_no_curl_do_sistema(monkeypatch):
    import ssl

    net = Net(("open-vsx.org",))
    monkeypatch.setattr(net, "_read", lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError(ssl.SSLCertVerificationError("falhou"))))
    monkeypatch.setattr(net, "_curl", lambda *a, **k: b'{"ok": true}')
    assert net.get_json("https://open-vsx.org/api/x") == {"ok": True}


def test_falha_de_certificado_sem_curl_explica_sem_desligar_a_verificacao(monkeypatch):
    import ssl

    net = Net(("open-vsx.org",))
    monkeypatch.setattr(net, "_read", lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError(ssl.SSLCertVerificationError("unable to get local issuer certificate"))))
    monkeypatch.setattr(net, "_curl", lambda *a, **k: None)
    with pytest.raises(NetError) as err:
        net.fetch("https://open-vsx.org/api/x", 100)
    assert "certificado" in str(err.value) and "não foi desativada" in str(err.value)


def test_erro_de_dns_e_descrito(monkeypatch):
    import socket

    net = Net(("open-vsx.org",))
    monkeypatch.setattr(net, "_read", lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError(socket.gaierror(-2, "x"))))
    with pytest.raises(NetError, match="não encontrei o endereço"):
        net.fetch("https://open-vsx.org/a", 100)


# --- catálogos -------------------------------------------------------------------------------------


def test_open_vsx_busca_e_baixa_pelo_link_do_resultado(server):
    base, add = server
    vsix = zip_bytes({"extension/package.json": json.dumps({"name": "t", "publisher": "p", "version": "1", "contributes": {"themes": []}})})
    add("/-/search?query=tema&size=25&sortBy=relevance", {"extensions": [
        {"namespace": "acme", "name": "dark", "displayName": "Dark", "version": "2.0", "description": "tema", "downloadCount": 7,
         "files": {"download": f"{base}/file/dark.vsix"}}]})
    add("/file/dark.vsix", vsix)
    src = OpenVsxSource(local_net(), base)
    items = src.search("tema", 25)
    assert [(i.key, i.version, i.downloads) for i in items] == [("acme.dark", "2.0", 7)]
    assert src.download(items[0]).read_bytes() == vsix


def test_jetbrains_busca_e_baixa_a_ultima_versao(server):
    base, add = server
    add("/api/search/plugins?search=dracula&max=20&orderBy=downloads",
        {"plugins": [{"id": 12275, "name": "Dracula Theme", "preview": "tema", "downloads": 99, "vendor": "Dracula", "link": "/plugin/12275-dracula"}]})
    add("/api/plugins/12275/updates?size=1", [{"id": 555, "version": "1.2"}])
    add("/plugin/download?updateId=555", b"PK-jar")
    src = JetBrainsSource(local_net(), base)
    items = src.search("dracula", 20)
    assert items[0].title == "Dracula Theme" and items[0].page.endswith("/plugin/12275-dracula")
    assert src.download(items[0]).read_bytes() == b"PK-jar"


def test_jetbrains_recusa_id_de_plugin_suspeito(server):
    base, _ = server
    with pytest.raises(NetError, match="inválido"):
        JetBrainsSource(local_net(), base).download(Listing("jetbrains", "x", "x", extra={"id": "1/../../etc"}))


def test_pulsar_busca_e_baixa_o_tarball(server):
    base, add = server
    add("/packages/search?q=one", [{"name": "one-dark-syntax", "downloads": 5, "metadata": {"description": "tema"}, "releases": {"latest": "1.3.0"}}, {"name": "../ruim"}])
    add("/packages/one-dark-syntax/versions/1.3.0/tarball", b"tgz")
    src = PulsarSource(local_net(), base)
    items = src.search("one", 10)
    assert [(i.key, i.version) for i in items] == [("one-dark-syntax", "1.3.0")]
    assert src.download(items[0]).read_bytes() == b"tgz"


def test_melpa_filtra_ordena_temas_primeiro_e_baixa_tar_ou_el(server):
    base, add = server
    MelpaSource._cache = None
    add("/archive.json", {
        "zenburn-theme": {"ver": [20240101, 12], "desc": "A low contrast theme", "props": {"kind": "tar"}},
        "zig-mode": {"ver": [20230101, 1], "desc": "Major mode for Zig", "props": {"kind": "single"}},
        "../ruim": {"ver": [1], "desc": "x"},
    })
    add("/packages/zenburn-theme-20240101.12.tar", b"tar")
    src = MelpaSource(local_net(), base)
    assert [i.key for i in src.search("theme", 10)] == ["zenburn-theme"]
    assert [i.key for i in src.search("zig", 10)] == ["zig-mode"]
    assert src.download(src.search("zenburn", 5)[0]).read_bytes() == b"tar"
    MelpaSource._cache = None


def test_github_busca_repo_direto_e_baixa_zip_que_instala(server, tmp_path):
    base, add = server
    add("/repos/acme/sublime-night", {"full_name": "acme/sublime-night", "description": "tema", "default_branch": "main",
                                       "owner": {"login": "acme"}, "stargazers_count": 12, "html_url": "https://github.com/acme/sublime-night"})
    scheme = json.dumps({"name": "Night", "globals": {"background": "#101010", "foreground": "#eeeeee"},
                         "rules": [{"scope": "keyword", "foreground": "#ff8800"}]})
    add("/acme/sublime-night/zip/refs/heads/main", zip_bytes({"sublime-night-main/Night.sublime-color-scheme": scheme}))
    src = GitHubSource(local_net(), base, base)
    items = src.search("https://github.com/acme/sublime-night", 10)
    assert items[0].key == "acme/sublime-night" and items[0].downloads == 12
    store = ExtensionStore(tmp_path / "store", known=lambda: set())
    ext = store.install(src.download(items[0]))
    assert ext.kind == "sublime" and ext.themes[0].fields["t_keyword"] == "#ff8800"


def test_github_busca_por_texto_e_ramo_malicioso_recusado(server):
    base, add = server
    add("/search/repositories?q=nord+theme&per_page=20&sort=stars", {"items": [
        {"full_name": "a/b", "default_branch": "main", "owner": {"login": "a"}}, {"full_name": "../x"}]})
    src = GitHubSource(local_net(), base, base)
    items = src.search("nord theme", 20)
    assert [i.key for i in items] == ["a/b"]
    bad = Listing("github", "a/b", "b", extra={"branch": "main/../../x"})
    with pytest.raises(NetError, match="inválido"):
        src.download(bad)


def test_busca_paralela_isola_o_catalogo_que_falha(server):
    base, add = server
    add("/packages/search?q=x", [{"name": "ok-pkg", "metadata": {}, "releases": {"latest": "1.0.0"}}])
    good, bad = PulsarSource(local_net(), base), JetBrainsSource(local_net(), base)  # o do JetBrains cai em 404
    results: dict[str, object] = {}
    done = threading.Event()

    def on_done(src, items, error):
        results[src.id] = (items, error)
        if len(results) == 2:
            done.set()

    search_many([good, bad], "x", 5, on_done)
    assert done.wait(10)
    assert results["pulsar"][1] is None and results["pulsar"][0][0].key == "ok-pkg"
    assert isinstance(results["jetbrains"][1], NetError) and "404" in str(results["jetbrains"][1])


def test_open_vsx_aceita_o_armazenamento_atual_de_arquivos():
    from src.extcompat.openvsx import ALLOWED_HOSTS

    assert host_allowed("https://openvsx.eclipsecontent.org/files/a/b/c.vsix", ALLOWED_HOSTS)
    assert not host_allowed("https://eclipsecontent.org.evil.com/a", ALLOWED_HOSTS)
    assert not host_allowed("https://evil-openvsx.eclipsecontent.org.example/a", ALLOWED_HOSTS)
