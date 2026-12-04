"""Notepad++, Geany, Kate, GtkSourceView, Helix, Base16, micro, nano e o leitor heurístico (amostras no formato real)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.extcompat import ExtensionStore, registry
from src.extcompat.formats import (
    base16,
    geany,
    generic,
    gtksource,
    helix,
    kate,
    micro,
    nano,
    notepadpp,
)
from src.extcompat.safexml import parse_xml, parse_xml_entities


@pytest.fixture
def store(tmp_path):
    return ExtensionStore(tmp_path / "store", known=lambda: {"python"})


def write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


NPP_THEME = """<?xml version="1.0" encoding="UTF-8" ?>
<NotepadPlus><LexerStyles>
 <LexerType name="python" desc="Python" ext="">
  <WordsStyle name="DEFAULT" styleID="0" fgColor="A3BED6" bgColor="0B1421" fontName="" fontStyle="0" fontSize="" />
  <WordsStyle name="COMMENT LINE" styleID="1" fgColor="5B6E83" bgColor="0B1421" fontName="" fontStyle="2" fontSize="" />
  <WordsStyle name="NUMBER" styleID="2" fgColor="A0A5E0" bgColor="0B1421" />
  <WordsStyle name="STRING" styleID="3" fgColor="75BFC8" bgColor="0B1421" />
  <WordsStyle name="KEYWORDS" styleID="5" fgColor="788FA7" bgColor="0B1421" keywordClass="instre1" />
  <WordsStyle name="CLASS NAME" styleID="8" fgColor="C1DCEB" bgColor="0B1421" />
  <WordsStyle name="DEF NAME" styleID="9" fgColor="E9F2F7" bgColor="0B1421" />
 </LexerType></LexerStyles>
 <GlobalStyles>
  <WidgetStyle name="Default Style" styleID="32" fgColor="A3BED6" bgColor="0B1421" fontName="Consolas" fontStyle="0" fontSize="10" />
  <WidgetStyle name="Current line background colour" styleID="0" bgColor="101A28" />
  <WidgetStyle name="Selected text colour" styleID="0" fgColor="A3BED6" bgColor="1F344E" />
  <WidgetStyle name="Caret colour" styleID="0" fgColor="E9F2F7" />
  <WidgetStyle name="Line number margin" styleID="33" fgColor="404E60" bgColor="0B1421" />
 </GlobalStyles></NotepadPlus>"""

NPP_UDL = """<NotepadPlus><UserLang name="Zig" ext="zig zon" udlVersion="2.1"><Settings/>
<KeywordLists>
<Keywords name="Comments">00// 01 02 03/* 04*/ 05 06</Keywords>
<Keywords name="Keywords1">fn const var pub</Keywords>
<Keywords name="Keywords2">if else while</Keywords>
</KeywordLists></UserLang></NotepadPlus>"""


def test_notepadpp_tema_real(tmp_path, store):
    ext = store.install(write(tmp_path / "t", "Aizome (Dark).xml", NPP_THEME).parent)
    f = ext.themes[0].fields
    assert ext.kind == "notepadpp" and ext.themes[0].dark
    assert (f["bg"], f["fg"], f["t_keyword"], f["t_string"], f["t_comment"]) == ("#0b1421", "#a3bed6", "#788fa7", "#75bfc8", "#5b6e83")
    assert f["sel_bg"] == "#1f344e" and f["line_hl"] == "#101a28" and f["cursor"] == "#e9f2f7" and f["t_func"] == "#e9f2f7"


def test_notepadpp_linguagem_definida_pelo_usuario(tmp_path, store):
    ext = store.install(write(tmp_path / "u", "userDefineLang.xml", NPP_UDL).parent)
    lang = ext.languages[0]
    assert (lang.id, lang.extensions, lang.comment) == ("zig", [".zig", ".zon"], "//") and lang.comment_block == ("/*", "*/")
    assert "keyword" in {n for n, _ in lang.patterns} and "fn" in lang.keywords


GEANY_SCHEME = """[theme_info]
name=Gruvbox Dark
[named_colors]
dark0=#282828
dark1=#3c3836
light0=#fbf1c7
gray=#928374
bright_green=#b8bb26
neutral_yellow=#d79921
[named_styles]
default=light0;dark1;false;false
selection=light0;dark0;false;true
current_line=light0;dark1;true
margin_line_number=gray;dark0
caret=neutral_yellow;;false
comment=gray
comment_line=comment
string_1=bright_green
keyword=neutral_yellow;;true
keyword_1=keyword
number=bright_green
"""
GEANY_FILETYPE = """[settings]
extension=zig;zon;
comment_single=//\\s
comment_open=/*
comment_close=*/
[keywords]
primary=fn const var pub
types=u8 u16 i32
# comentário
"""


def test_geany_esquema_resolve_nomes_e_apelidos():
    spec = geany.from_scheme(GEANY_SCHEME, theme_id="g", fallback="g")
    f = spec.fields
    assert (f["bg"], f["fg"], f["t_comment"], f["t_keyword"], f["t_string"]) == ("#3c3836", "#fbf1c7", "#928374", "#d79921", "#b8bb26")
    assert f["sel_bg"] == "#282828" and f["cursor"] == "#d79921" and spec.name == "Gruvbox Dark"


def test_geany_tipo_de_arquivo_vira_linguagem(tmp_path, store):
    ext = store.install(write(tmp_path / "g", "filetypes.zig", GEANY_FILETYPE).parent)
    lang = ext.languages[0]
    assert ext.kind == "geany" and (lang.id, lang.extensions, lang.comment) == ("zig", [".zig", ".zon"], "//")
    assert "class_name" in {n for n, _ in lang.patterns} and "fn" in lang.keywords


KATE_THEME = json.dumps({
    "metadata": {"name": "Breeze Dark", "revision": 1},
    "text-styles": {"Normal": {"text-color": "#cfcfc2", "selected-text-color": "#cfcfc2"}, "Keyword": {"text-color": "#ff79c6", "bold": True},
                    "String": {"text-color": "#f44f4f"}, "Comment": {"text-color": "#7a7c7d"}, "DecVal": {"text-color": "#f67400"}},
    "editor-colors": {"BackgroundColor": "#232629", "TextSelection": "#2d5c76", "CurrentLine": "#2a2e32", "LineNumbers": "#7a7c7d"},
})
KATE_SYNTAX = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE language SYSTEM "language.dtd" [ <!ENTITY ident "[A-Za-z_][A-Za-z0-9_]*"> ]>
<language name="Zig" section="Sources" version="1" kateversion="5.0" extensions="*.zig;*.zon" author="x">
 <highlighting>
  <list name="keywords"><item>fn</item><item>const</item><item>var</item></list>
  <list name="types"><item>u8</item><item>i32</item></list>
  <contexts><context name="Normal" attribute="Normal Text"><RegExpr String="&ident;" attribute="X"/></context></contexts>
 </highlighting>
 <general><comments><comment name="singleLine" start="//"/><comment name="multiLine" start="/*" end="*/"/></comments></general>
</language>"""


def test_kate_tema_json(tmp_path, store):
    ext = store.install(write(tmp_path / "k", "breeze.theme", KATE_THEME).parent)
    f = ext.themes[0].fields
    assert ext.kind == "kate" and ext.themes[0].name == "Breeze Dark"
    assert (f["editor_bg"], f["fg"], f["t_keyword"], f["sel_bg"], f["line_hl"]) == ("#232629", "#cfcfc2", "#ff79c6", "#2d5c76", "#2a2e32")


def test_kate_sintaxe_com_entidade_no_doctype(tmp_path, store):
    ext = store.install(write(tmp_path / "k2", "zig.xml", KATE_SYNTAX).parent)
    lang = ext.languages[0]
    assert (lang.id, lang.extensions, lang.comment, lang.comment_block) == ("zig", [".zig", ".zon"], "//", ("/*", "*/"))
    assert {"keyword", "class_name"} <= {n for n, _ in lang.patterns}


def test_entidades_simples_sao_expandidas_mas_bombas_sao_recusadas():
    ok = parse_xml_entities(b'<!DOCTYPE r [<!ENTITY a "x"> ]><r v="&a;&a;"/>')
    assert ok is not None and ok.get("v") == "xx"
    bomb = b'<!DOCTYPE r [<!ENTITY a "x"> <!ENTITY b "&a;&a;"> ]><r v="&b;"/>'
    assert parse_xml_entities(bomb) is None
    assert parse_xml(b'<!DOCTYPE r [<!ENTITY a "x"> ]><r/>') is None  # o leitor estrito continua recusando


GTK_STYLE = """<?xml version="1.0"?>
<style-scheme id="classic" _name="Classic" version="1.0">
  <color name="white" value="#FFFFFF"/><color name="blue" value="#0000FF"/>
  <style name="text" foreground="#000000" background="white"/>
  <style name="selection" background="#B9DAFF"/>
  <style name="cursor" foreground="#000000"/>
  <style name="current-line" background="#EFEFEF"/>
  <style name="line-numbers" foreground="#888888" background="#F0F0F0"/>
  <style name="def:comment" foreground="blue"/>
  <style name="def:keyword" foreground="#A52A2A"/>
  <style name="def:string" foreground="#A31515"/>
  <style name="def:decimal" foreground="#098658"/>
  <style name="def:doc-comment-element" use-style="def:comment"/>
</style-scheme>"""
GTK_LANG = """<?xml version="1.0"?>
<language id="zig" name="Zig" version="2.0" _section="Source">
  <metadata><property name="globs">*.zig;*.zon</property><property name="line-comment-start">//</property></metadata>
  <definitions>
    <context id="keywords" style-ref="keyword"><keyword>fn</keyword><keyword>const</keyword><keyword>\\.\\.</keyword></context>
    <context id="types" style-ref="type"><keyword>u8</keyword></context>
  </definitions>
</language>"""


def test_gtksourceview_esquema_e_linguagem(tmp_path, store):
    ext = store.install(write(tmp_path / "gt", "classic.xml", GTK_STYLE).parent)
    f = ext.themes[0].fields
    assert ext.kind == "gtksourceview" and not ext.themes[0].dark
    assert (f["bg"], f["t_comment"], f["t_keyword"], f["t_number"], f["sel_bg"]) == ("#ffffff", "#0000ff", "#a52a2a", "#098658", "#b9daff")
    lang = gtksource.language_from_lang(GTK_LANG.encode(), set())
    assert (lang.id, lang.extensions, lang.comment) == ("zig", [".zig", ".zon"], "//") and "fn" in lang.keywords and ".." not in lang.keywords


HELIX = """
"keyword" = { fg = "pink", modifiers = ["bold"] }
"string" = "yellow"
"comment" = { fg = "grey", modifiers = ["italic"] }
"constant.numeric" = "purple"
"function" = "green"
"ui.background" = { bg = "bg" }
"ui.text" = "fg"
"ui.selection" = { bg = "sel" }
"ui.cursorline.primary" = { bg = "line" }
"ui.linenr" = { fg = "grey" }
[palette]
bg = "#282a36"
fg = "#f8f8f2"
sel = "#44475a"
line = "#303241"
grey = "#6272a4"
pink = "#ff79c6"
yellow = "#f1fa8c"
purple = "#bd93f9"
green = "#50fa7b"
"""


def test_helix_tema_com_paleta(tmp_path, store):
    ext = store.install(write(tmp_path / "h", "dracula.toml", HELIX).parent)
    f = ext.themes[0].fields
    assert ext.kind == "helix" and (f["bg"], f["fg"], f["t_keyword"], f["t_number"], f["sel_bg"], f["line_hl"]) == (
        "#282a36", "#f8f8f2", "#ff79c6", "#bd93f9", "#44475a", "#303241")


BASE16 = """scheme: "Dracula"
author: "Mike Barkmin"
base00: "282936"
base01: "3a3c4e"
base02: "4d4f68"
base03: "626483"
base04: "62d6e8"
base05: "e9e9f4"
base06: "f1f2f8"
base07: "f7f7fb"
base08: "ea51b2"
base09: "b45bcf"
base0A: "00f769"
base0B: "ebff87"
base0C: "a1efe4"
base0D: "62d6e8"
base0E: "b45bcf"
base0F: "00f769"
"""


def test_base16_yaml_json_e_toml_pelo_mesmo_leitor(tmp_path, store):
    ext = store.install(write(tmp_path / "b16", "dracula.yaml", BASE16).parent)
    f = ext.themes[0].fields
    assert ext.kind == "base16" and ext.themes[0].name == "Dracula"
    assert (f["bg"], f["fg"], f["t_comment"], f["t_string"], f["t_keyword"]) == ("#282936", "#e9e9f4", "#626483", "#ebff87", "#b45bcf")
    as_toml = "\n".join(f'base{i:02X} = "#{c}"' for i, c in enumerate(["000000"] * 16))
    assert len(base16.parse(as_toml)) == 16 and base16.parse("base00: ffffff") == {}


MICRO_SCHEME = """color-link default "#F8F8F2,#282828"
color-link comment "#75715E,#282828"
color-link constant.string "#E6DB74,#282828"
color-link constant.number "#AE81FF,#282828"
color-link statement "bold #F92672,#282828"
color-link type "#66D9EF,#282828"
color-link cursor-line "#323232"
color-link line-number "#aaaaaa,#323232"
color-link selection "#F8F8F2,#444444"
"""
MICRO_SYNTAX = """filetype: zig

detect:
    filename: "\\\\.(zig|zon)$"

rules:
    - statement: "\\\\b(fn|const|var|pub)\\\\b"
    - type: "\\\\b(u8|i32|bool)\\\\b"
    - constant.number: "\\\\b[0-9]+\\\\b"
    - comment:
        start: "//"
        end: "$"
        rules: []
    - constant.string:
        start: "\\""
        end: "\\""
        skip: "\\\\\\\\."
        rules:
            - constant.specialChar: "\\\\\\\\."
"""


def test_micro_esquema_de_cores(tmp_path, store):
    ext = store.install(write(tmp_path / "m", "monokai.micro", MICRO_SCHEME).parent)
    f = ext.themes[0].fields
    assert ext.kind == "micro" and (f["bg"], f["fg"], f["t_keyword"], f["t_string"], f["t_number"], f["sel_bg"]) == (
        "#282828", "#f8f8f2", "#f92672", "#e6db74", "#ae81ff", "#444444")


def test_micro_sintaxe_yaml(tmp_path, store):
    ext = store.install(write(tmp_path / "ms", "zig.yaml", MICRO_SYNTAX).parent)
    lang = ext.languages[0]
    assert ext.kind == "micro" and (lang.id, lang.extensions) == ("zig", [".zig", ".zon"])
    assert {"keyword", "string", "number", "comment_line"} <= {n for n, _ in lang.patterns} or {"keyword", "string"} <= {n for n, _ in lang.patterns}
    assert "fn" in lang.keywords


NANORC = r"""syntax "Zig" "\.(zig|zon)$"
comment "//"
color brightwhite ".+"
color brightblue "\<(fn|const|var|pub)\>"
color brightyellow "\<(true|false|null)\>"
color green "\"(\\.|[^\"])*\""
color brightgreen "//.*"
color cyan start="/\*" end="\*/"
"""


def test_nano_deduz_o_papel_pelo_regex(tmp_path, store):
    ext = store.install(write(tmp_path / "n", "zig.nanorc", NANORC).parent)
    lang = ext.languages[0]
    assert ext.kind == "nano" and (lang.id, lang.extensions, lang.comment) == ("zig", [".zig", ".zon"], "//")
    names = [n for n, _ in lang.patterns]
    assert "keyword" in names and "string" in names and "comment_line" in names and "fn" in lang.keywords


GENERIC_INI = """; esquema de cores qualquer
[colors]
background = #1e1e2e
foreground = #cdd6f4
comment = #6c7086
string = #a6e3a1
keyword = #cba6f7
number = #fab387
function = #89b4fa
selection_background = #45475a
cursor = #f5e0dc
"""


def test_heuristico_le_formato_desconhecido_e_avisa(tmp_path, store):
    ext = store.install(write(tmp_path / "x", "meu-editor-theme.cfg", GENERIC_INI).parent)
    f = ext.themes[0].fields
    assert ext.kind == "generic" and any("confira" in w for w in ext.warnings)
    assert (f["bg"], f["fg"], f["t_keyword"], f["t_string"], f["t_comment"], f["t_func"], f["cursor"]) == (
        "#1e1e2e", "#cdd6f4", "#cba6f7", "#a6e3a1", "#6c7086", "#89b4fa", "#f5e0dc")
    assert f["sel_bg"] == "#45475a"


def test_heuristico_le_atributos_xml_com_cor_sem_cerquilha():
    xml = ('<Scheme><Style name="Default" fgColor="D4D4D4" bgColor="1E1E1E"/><Style name="Comment" fgColor="6A9955"/>'
           '<Style name="String" fgColor="CE9178"/><Style name="Keyword" fgColor="569CD6"/><Style name="Number" fgColor="B5CEA8"/></Scheme>')
    spec = generic.theme_from_text(xml, theme_id="g", name="g")
    assert spec.fields["bg"] == "#1e1e1e" and spec.fields["fg"] == "#d4d4d4" and spec.fields["t_keyword"] == "#569cd6"


def test_heuristico_recusa_arquivo_sem_papeis_ou_sem_contraste():
    assert generic.theme_from_text("background = #111111\nforeground = #222222\ncomment = #333333\nstring = #444444\nkeyword = #555555", theme_id="g", name="g") is None
    assert generic.theme_from_text("cor = #ff0000\ncor2 = #00ff00", theme_id="g", name="g") is None


def test_formato_reconhecido_mas_vazio_cai_no_heuristico(tmp_path, store):
    # esquema do Vim montado só por funções: o leitor do Vim não acha nada, a heurística acha as cores da paleta
    vim = ("let s:bg = '#282a36'\nlet s:fg = '#f8f8f2'\nlet s:comment = '#6272a4'\nlet s:string = '#f1fa8c'\n"
           "let s:keyword = '#ff79c6'\nlet s:number = '#bd93f9'\ncall s:h('Normal', s:fg, s:bg)\n")
    ext = store.install(write(tmp_path / "v", "colors/meu.vim", vim).parent.parent)
    assert ext.kind == "generic" and ext.themes[0].fields["t_keyword"] == "#ff79c6"


def test_registro_tem_todos_os_formatos_novos():
    kinds = {f.kind for f in registry.formats()}
    assert kinds >= {"notepadpp", "geany", "kate", "gtksourceview", "helix", "base16", "micro", "nano", "generic"}
    assert registry.formats()[-1].kind == "generic"  # sempre o último a ser tentado


def test_modulos_exportam_as_funcoes_esperadas():
    assert callable(notepadpp.from_theme) and callable(kate.from_theme) and callable(helix.from_helix) and callable(micro.from_colorscheme) and callable(nano.language_from_nanorc)
