"""Camada de compatibilidade com extensões do VS Code, do Zed e do Vim/Neovim."""

from __future__ import annotations

import http.server
import json
import threading
import zipfile
from pathlib import Path

import pytest

from src.constants import EXT_LANG
from src.editor.snippets import SnippetEngine
from src.extcompat import ExtensionRuntime, ExtensionStore, InstallError, textmate
from src.extcompat import colors as col
from src.extcompat.jsonc import loads_jsonc
from src.extcompat.openvsx import OpenVSX
from src.extcompat.readers import parse_language_configuration, parse_snippets
from src.extcompat.themes import from_nvim_lua, from_vim, from_vscode, from_zed
from src.syntax.patterns import LANG_RE
from src.theme.base import THEME_ORDER, THEMES

# --- JSONC e cores -----------------------------------------------------------------------


def test_jsonc_aceita_comentarios_virgulas_finais_e_bom():
    text = '\ufeff{\n // c "x"\n "a": "http://x/*n*/", /* b */ "b": [1, 2,], "c": {"d": "e,}",},\n}'
    assert loads_jsonc(text) == {"a": "http://x/*n*/", "b": [1, 2], "c": {"d": "e,}"}}


def test_cores_com_alfa_sao_misturadas_sobre_o_fundo():
    assert col.normalize("#fff") == "#ffffff"
    assert col.normalize("#ffffff80", "#000000") == "#808080"
    assert col.normalize("nao-e-cor") is None
    assert col.is_dark("#1e1e1e") and not col.is_dark("#ffffff")


# --- temas ---------------------------------------------------------------------------------

VSCODE_THEME = {
    "colors": {
        "editor.background": "#101820",
        "editor.foreground": "#d0d8e0",
        "sideBar.background": "#0b1118",
        "editor.selectionBackground": "#ffffff33",
    },
    "tokenColors": [
        {"scope": ["comment"], "settings": {"foreground": "#667788"}},
        {"scope": "string, string.quoted", "settings": {"foreground": "#aadd88"}},
        {"scope": "keyword", "settings": {"foreground": "#111111"}},
        {"scope": "keyword.control", "settings": {"foreground": "#ff8899"}},
        {"scope": "keyword.operator", "settings": {"foreground": "#99aabb"}},
    ],
}


def test_tema_vscode_mapeia_cores_e_escopo_mais_especifico():
    spec = from_vscode(VSCODE_THEME, theme_id="x_night", name="Night")
    f = spec.fields
    assert spec.dark and f["editor_bg"] == "#101820" and f["sidebar_bg"] == "#0b1118"
    assert f["t_comment"] == "#667788" and f["t_string"] == "#aadd88"
    assert f["t_keyword"] == "#ff8899"  # keyword.control vence o keyword genérico
    assert f["t_operator"] == "#99aabb"
    assert f["sel_bg"] == "#40464d"  # alfa misturado sobre o fundo


def test_tema_vscode_completa_campos_ausentes_a_partir_do_fundo():
    spec = from_vscode({"colors": {"editor.background": "#ffffff"}}, theme_id="l", name="L")
    assert not spec.dark
    assert spec.fields["panel_bg"] != "#181825"  # não herda o padrão escuro do Codis
    assert all(col.parse(v) for v in spec.fields.values())


def test_tema_vscode_detecta_claro_pelo_fundo():
    spec = from_vscode({"colors": {"editor.background": "#fafafa"}}, theme_id="l", name="L", ui_theme="vs-dark")
    assert not spec.dark


def test_tema_zed_gera_um_tema_por_item():
    doc = {
        "name": "Fam",
        "themes": [
            {
                "name": "Zed Dark", "appearance": "dark",
                "style": {
                    "editor.background": "#1a1b26ff", "text": "#c0caf5",
                    "players": [{"cursor": "#7aa2f7", "selection": "#7aa2f740"}],
                    "syntax": {"keyword": {"color": "#bb9af7"}, "string": {"color": "#9ece6a"}},
                },
            },
            {"name": "Zed Light", "appearance": "light", "style": {"editor.background": "#ffffff"}},
        ],
    }
    dark, light = from_zed(doc, prefix="zed_fam")
    assert dark.id == "zed_fam_zed_dark" and dark.dark and not light.dark
    assert dark.fields["t_keyword"] == "#bb9af7" and dark.fields["cursor"] == "#7aa2f7"


def test_tema_vim_resolve_links_e_background():
    text = (
        'set background=light\nhi Normal guifg=#202020 guibg=#fafafa\n"comentario\n'
        "hi String guifg=#008000\nhi link Character String\nhi Visual guibg=#cce0ff\n"
    )
    spec = from_vim(text, theme_id="vim_x", name="x")
    assert spec is not None and not spec.dark
    assert spec.fields["t_string"] == "#008000" and spec.fields["sel_bg"] == "#cce0ff"


def test_tema_vim_sem_cores_literais_devolve_none():
    assert from_vim("hi Normal ctermfg=15 ctermbg=0\n", theme_id="x", name="x") is None


def test_tema_nvim_lua_le_set_hl_com_cores_literais():
    lua = 'vim.o.background = "dark"\nvim.api.nvim_set_hl(0, "Normal", { fg = "#c0caf5", bg = "#1a1b26" })\nvim.api.nvim_set_hl(0, "Comment", { fg = "#565f89", italic = true })\n'
    spec = from_nvim_lua(lua, theme_id="n", name="n")
    assert spec is not None and spec.dark and spec.fields["t_comment"] == "#565f89"
    assert from_nvim_lua("local c = palette.x", theme_id="n", name="n") is None


# --- gramáticas TextMate ---------------------------------------------------------------------


def test_regex_oniguruma_e_traduzida_ou_recusada():
    assert textmate.translate_regex(r"(?<n>\+|-)") == r"(?:\+|-)"
    assert textmate.translate_regex(r"\h+") == "[0-9a-fA-F]+"
    assert "a-zA-Z" in textmate.translate_regex(r"[[:alpha:]]+")
    assert textmate.translate_regex(r"(a+)+b") is None  # risco de backtracking explosivo
    assert textmate.translate_regex("(") is None
    assert textmate.translate_regex("x" * 5000) is None
    assert textmate.translate_regex(r"(?i)abc") == "(?i:abc)"


def test_gramatica_vira_tokens_unicos_com_trechos_delimitados_primeiro():
    grammar = {
        "patterns": [{"include": "#a"}, {"include": "#b"}],
        "repository": {
            "a": {"name": "comment.line.hash", "match": "#.*$"},
            "b": {
                "patterns": [
                    {"name": "keyword.control", "match": r"\b(if|else)\b"},
                    {"name": "keyword.control", "match": r"\b(while|for)\b"},
                    {"name": "string.quoted", "begin": '"', "end": '"'},
                    {"name": "string.quoted", "begin": "'", "end": "\\1"},  # backreference: descartada
                    {"include": "#b"},  # ciclo
                ]
            },
        },
    }
    tokens, keywords = textmate.grammar_to_tokens(grammar)
    names = [n for n, _ in tokens]
    assert names[0] == "string" and len(set(names)) == len(names)
    assert {"keyword", "keyword_2", "comment_line"} <= set(names)
    assert {"if", "else", "while", "for"} <= set(keywords)


def test_trecho_delimitado_tem_tamanho_limitado():
    tokens, _ = textmate.grammar_to_tokens(
        {"patterns": [{"name": "string.quoted", "begin": '"', "end": '"'}]}
    )
    import re

    pat = re.compile(tokens[0][1])
    assert pat.search('"' + "a" * 100 + '"')
    assert not pat.search('"' + "a" * 50000)


def test_carrega_gramatica_em_plist_e_json():
    plist = b'<?xml version="1.0"?><plist version="1.0"><dict><key>patterns</key><array></array></dict></plist>'
    assert textmate.load_grammar(plist) == {"patterns": []}
    assert textmate.load_grammar('{"a": 1, // c\n}') == {"a": 1}


# --- snippets e configuração de linguagem ----------------------------------------------------


def test_snippets_expandem_prefixos_em_lista_e_corpo_em_linhas():
    out = parse_snippets(
        {"For": {"prefix": ["for", "forr"], "body": ["for x:", "\t$0"], "description": "loop"}, "Vazio": {"prefix": "v", "body": ""}},
        "python",
    )
    assert [(s.prefix, s.body) for s in out] == [("for", "for x:\n\t$0"), ("forr", "for x:\n\t$0")]


def test_configuracao_de_linguagem():
    line, block, pairs = parse_language_configuration(
        {"comments": {"lineComment": "//", "blockComment": ["/*", "*/"]}, "brackets": [["{", "}"], ["(", ")"]]}
    )
    assert (line, block, pairs) == ("//", ("/*", "*/"), [("{", "}"), ("(", ")")])


# --- instalação ------------------------------------------------------------------------------


def make_vscode_ext(root: Path, *, name: str = "zig-pack", main: bool = True) -> Path:
    (root / "themes").mkdir(parents=True)
    (root / "snippets").mkdir()
    (root / "syntaxes").mkdir()
    pkg = {
        "name": name, "publisher": "acme", "version": "1.2.3", "displayName": "Zig Pack",
        "contributes": {
            "themes": [{"label": "Zig Night", "uiTheme": "vs-dark", "path": "./themes/night.json"}],
            "snippets": [{"language": "zig", "path": "./snippets/zig.json"}, {"language": "python", "path": "./snippets/zig.json"}],
            "languages": [
                {"id": "zig", "aliases": ["Zig"], "extensions": [".zig"], "configuration": "./lc.json"},
                {"id": "python", "extensions": [".py", ".pyz"]},
            ],
            "grammars": [{"language": "zig", "scopeName": "source.zig", "path": "./syntaxes/zig.tmLanguage.json"}],
            "commands": [{"command": "x", "title": "X"}],
        },
    }
    if main:
        pkg["main"] = "./out/ext.js"
    (root / "package.json").write_text(json.dumps(pkg), encoding="utf-8")
    (root / "lc.json").write_text('{ // c\n "comments": {"lineComment": "//"}, "brackets": [["{","}"],],}', encoding="utf-8")
    (root / "themes" / "night.json").write_text(json.dumps(VSCODE_THEME), encoding="utf-8")
    (root / "snippets" / "zig.json").write_text(
        json.dumps({"For": {"prefix": ["for", "forr"], "body": ["for ($1) {", "}"]}}), encoding="utf-8"
    )
    (root / "syntaxes" / "zig.tmLanguage.json").write_text(
        json.dumps({"patterns": [
            {"name": "comment.line", "match": "//.*$"},
            {"name": "keyword.control", "match": r"\b(const|var|fn)\b"},
        ]}),
        encoding="utf-8",
    )
    return root


@pytest.fixture
def store(tmp_path):
    return ExtensionStore(tmp_path / "store", known=lambda: {"python", "javascript"})


def test_instala_pasta_vscode_e_lista_o_que_foi_ignorado(tmp_path, store):
    ext = store.install(make_vscode_ext(tmp_path / "src-ext"))
    assert ext.id == "acme.zig-pack" and ext.kind == "vscode" and ext.name == "Zig Pack"
    assert ext.counts() == {"themes": 1, "snippets": 4, "languages": 1}
    assert "comandos" in ext.ignored and any("JavaScript" in i for i in ext.ignored)
    assert any("python" in i for i in ext.ignored)  # linguagem nativa mantida
    assert [e.id for e in store.installed()] == ["acme.zig-pack"]


def test_instala_vsix_com_pasta_extension(tmp_path, store):
    src = make_vscode_ext(tmp_path / "src-ext")
    vsix = tmp_path / "a.vsix"
    with zipfile.ZipFile(vsix, "w") as zf:
        for p in src.rglob("*"):
            if p.is_file():
                zf.write(p, "extension/" + p.relative_to(src).as_posix())
        zf.writestr("extension.vsixmanifest", "<x/>")
    assert store.install(vsix).counts()["themes"] == 1


def test_zip_que_escapa_da_pasta_e_recusado(tmp_path, store):
    bad = tmp_path / "bad.vsix"
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("../fora.txt", "x")
    with pytest.raises(InstallError, match="fora da pasta"):
        store.install(bad)
    assert not (tmp_path / "fora.txt").exists() and not (tmp_path / "store" / "fora.txt").exists()


def test_zip_grande_demais_e_recusado(tmp_path, store, monkeypatch):
    from src.extcompat import store as store_mod

    monkeypatch.setattr(store_mod, "MAX_UNPACKED_BYTES", 1000)
    big = tmp_path / "big.zip"
    with zipfile.ZipFile(big, "w") as zf:
        zf.writestr("a.bin", b"0" * 5000)
    with pytest.raises(InstallError, match="grande demais"):
        store.install(big)


def test_extensao_so_de_codigo_e_recusada_com_motivo(tmp_path, store):
    d = tmp_path / "x"
    d.mkdir()
    (d / "package.json").write_text(json.dumps({"name": "n", "main": "a.js", "contributes": {"commands": [{"command": "c"}]}}))
    with pytest.raises(InstallError, match="nada que o Codis consiga usar"):
        store.install(d)
    assert store.installed() == []


def test_formato_desconhecido_e_arquivo_inexistente(tmp_path, store):
    (tmp_path / "a.txt").write_text("x")
    with pytest.raises(InstallError):
        store.install(tmp_path / "a.txt")
    with pytest.raises(InstallError):
        store.install(tmp_path / "nao-existe")


def test_reinstalar_substitui_e_remover_apaga(tmp_path, store):
    store.install(make_vscode_ext(tmp_path / "a"))
    ext = store.install(make_vscode_ext(tmp_path / "b"))
    assert len(store.installed()) == 1 and ext.id == "acme.zig-pack"
    assert store.remove("acme.zig-pack") and store.installed() == []
    assert not store.remove("acme.zig-pack")
    assert not [p for p in (tmp_path / "store").iterdir() if p.name.startswith(".")]


def test_esquema_vim_avulso_vira_extensao(tmp_path, store):
    f = tmp_path / "mine.vim"
    f.write_text("hi Normal guifg=#c0caf5 guibg=#1a1b26\nhi String guifg=#9ece6a\n")
    ext = store.install(f)
    assert ext.id == "vim.mine" and ext.kind == "vim" and ext.themes[0].fields["t_string"] == "#9ece6a"


def test_extensao_zed(tmp_path, store):
    z = tmp_path / "zed"
    (z / "themes").mkdir(parents=True)
    (z / "languages" / "nx").mkdir(parents=True)
    (z / "extension.toml").write_text('id = "nx"\nname = "Nx"\nversion = "0.1"\n[grammars.nx]\nrepository = "r"\n')
    (z / "themes" / "t.json").write_text(json.dumps({"themes": [{"name": "A", "appearance": "dark", "style": {"editor.background": "#111111"}}]}))
    (z / "languages" / "nx" / "config.toml").write_text('name = "Nx"\npath_suffixes = ["nx"]\nline_comments = ["# "]\n')
    (z / "languages" / "nx" / "highlights.scm").write_text('["if" "else"] @keyword\n(string) @string\n')
    ext = store.install(z)
    assert ext.id == "zed.nx" and ext.counts()["themes"] == 1
    lang = ext.languages[0]
    assert lang.extensions == [".nx"] and lang.comment == "#"
    assert {"keyword", "string", "comment_line"} <= {n for n, _ in lang.patterns}
    assert "gramáticas Tree-sitter (WASM)" in ext.ignored


# --- ligar e desligar ----------------------------------------------------------------------


@pytest.fixture
def runtime(store):
    engine = SnippetEngine()
    rt = ExtensionRuntime(store, engine)
    yield rt, engine
    rt.shutdown()


def test_ativar_registra_tema_linguagem_e_snippets_e_desligar_desfaz(tmp_path, store, runtime):
    rt, engine = runtime
    ext = store.install(make_vscode_ext(tmp_path / "e"))
    python_before = len(engine.get_for_lang("python"))
    order_before = list(THEME_ORDER)
    rt.activate_all()
    theme_id = ext.themes[0].id
    assert theme_id in THEMES and theme_id in THEME_ORDER and THEMES[theme_id].editor_bg == "#101820"
    assert EXT_LANG[".zig"] == "zig" and "zig" in LANG_RE
    assert [m.lastgroup for m in LANG_RE["zig"].finditer("const x // oi")] == ["keyword", "comment_line"]
    assert {s.prefix for s in engine.get_for_lang("zig")} == {"for", "forr"}
    assert len(engine.get_for_lang("python")) == python_before + 2
    assert ".pyz" not in EXT_LANG  # linguagem nativa não é alterada pela extensão

    store.set_enabled(ext.id, False)
    rt.activate_all()
    assert theme_id not in THEMES and ".zig" not in EXT_LANG and "zig" not in LANG_RE
    assert engine.get_for_lang("zig") == [] and len(engine.get_for_lang("python")) == python_before
    assert order_before == THEME_ORDER


def test_ativar_so_temas_e_ativar_duas_vezes_nao_duplica(tmp_path, store, runtime):
    rt, engine = runtime
    store.install(make_vscode_ext(tmp_path / "e"))
    rt.activate_themes()
    assert ".zig" not in EXT_LANG
    rt.activate_all()
    rt.activate_all()
    assert len(engine.get_for_lang("zig")) == 2


def test_extensao_nao_sequestra_extensao_de_arquivo_ja_mapeada(tmp_path, store, runtime):
    rt, _ = runtime
    ext_dir = make_vscode_ext(tmp_path / "e")
    pkg = json.loads((ext_dir / "package.json").read_text())
    pkg["contributes"]["languages"][0]["extensions"] = [".zig", ".js"]
    (ext_dir / "package.json").write_text(json.dumps(pkg))
    store.install(ext_dir)
    rt.activate_all()
    assert EXT_LANG[".js"] == "javascript" and EXT_LANG[".zig"] == "zig"


def test_estado_ligado_desligado_persiste(tmp_path):
    root = tmp_path / "s"
    a = ExtensionStore(root, known=lambda: set())
    a.set_enabled("x.y", False)
    assert not ExtensionStore(root).is_enabled("x.y")
    a.set_enabled("x.y", True)
    assert ExtensionStore(root).is_enabled("x.y")


# --- Open VSX ---------------------------------------------------------------------------------


@pytest.fixture
def fake_ovsx(tmp_path):
    vsix = tmp_path / "pkg.vsix"
    with zipfile.ZipFile(vsix, "w") as zf:
        zf.writestr("extension/package.json", "{}")

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, body: bytes, ctype="application/json"):
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            port = self.server.server_address[1]
            if self.path.startswith("/api/-/search"):
                self._send(json.dumps({"extensions": [
                    {"namespace": "acme", "name": "zig", "displayName": "Zig", "version": "1.0", "downloadCount": 5},
                    {"namespace": "", "name": "lixo"},
                ]}).encode())
            elif self.path == "/api/acme/zig":
                self._send(json.dumps({"files": {"download": f"http://127.0.0.1:{port}/file/pkg.vsix"}}).encode())
            elif self.path == "/file/pkg.vsix":
                self._send(vsix.read_bytes(), "application/octet-stream")
            else:
                self.send_error(404)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/api"
    server.shutdown()


def test_openvsx_busca_e_baixa(fake_ovsx):
    client = OpenVSX(fake_ovsx, allowed_hosts=("127.0.0.1",))
    results = client.search("zig")
    assert [r["id"] for r in results] == ["acme.zig"] and results[0]["title"] == "Zig"
    path = client.download("acme", "zig")
    assert path.name == "acme.zig.vsix" and zipfile.is_zipfile(path)


def test_openvsx_recusa_host_nao_permitido_e_ids_invalidos(fake_ovsx):
    with pytest.raises(InstallError, match="não permitido"):
        OpenVSX("https://exemplo.com/api").search("x")
    client = OpenVSX(fake_ovsx, allowed_hosts=("127.0.0.1",))
    with pytest.raises(InstallError, match="inválido"):
        client.download("../x", "y")
    with pytest.raises(InstallError):
        OpenVSX("http://127.0.0.1:9/api", allowed_hosts=("127.0.0.1",), timeout=1).search("x")


def test_openvsx_limita_tamanho_do_download(fake_ovsx, monkeypatch):
    from src.extcompat import openvsx

    monkeypatch.setattr(openvsx, "MAX_DOWNLOAD_BYTES", 10)
    with pytest.raises(InstallError, match="limite"):
        OpenVSX(fake_ovsx, allowed_hosts=("127.0.0.1",)).download("acme", "zig")
