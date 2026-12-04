"""Formatos de extensão além de VS Code, Zed e Vim: Sublime, JetBrains, Eclipse, Emacs, Pulsar, Brackets, IDLE e Thonny."""

from __future__ import annotations

import io
import json
import plistlib
import tarfile
import zipfile
from pathlib import Path

import pytest

from src.extcompat import ExtensionStore, InstallError, cson, lessish, registry, sexp, yamlite
from src.extcompat.formats import _tm, brackets, eclipse, emacs, jetbrains, pulsar, pyides, sublime
from src.extcompat.sources import Bundle
from src.syntax.patterns import LANG_RE  # noqa: F401 - garante o registro das tabelas de realce


@pytest.fixture
def store(tmp_path):
    return ExtensionStore(tmp_path / "store", known=lambda: {"python", "javascript", "java"})


def write(root: Path, rel: str, text: str | bytes) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    return path


# --- leitores auxiliares ----------------------------------------------------------------------


def test_yaml_basico_com_listas_blocos_e_aspas():
    doc = yamlite.loads(
        "%YAML 1.2\n---\nname: Zig\nfile_extensions: [zig, zon]\nvariables:\n  id: '[a-z]\\w*'\n"
        "contexts:\n  main:\n    - match: \\b(fn)\\b   # kw\n      scope: keyword\n    - match: |\n        (?x) a  # c\n        b\n      scope: x\n"
        "    - include: other\n"
    )
    assert doc["file_extensions"] == ["zig", "zon"] and doc["variables"]["id"] == "[a-z]\\w*"
    main = doc["contexts"]["main"]
    assert main[0] == {"match": "\\b(fn)\\b", "scope": "keyword"}
    assert main[1]["match"].startswith("(?x) a") and main[2] == {"include": "other"}


def test_yaml_aspas_duplas_com_escape_e_comentario():
    assert yamlite.loads('a: "x \\" # y" # c\nb: [1, "a, b"]\n') == {"a": 'x " # y', "b": [1, "a, b"]}


def test_cson_objetos_listas_e_strings_de_tres_aspas():
    doc = cson.loads(
        "# c\n'scopeName': 'source.zig'\n'fileTypes': [\n  'zig'\n  'zon'\n]\n'patterns': [\n  {\n    'match': '\\\\bfn\\\\b'\n"
        "    'name': 'keyword'\n  }\n]\n'body': '''\n  a\n    b\n'''\n"
    )
    assert doc["fileTypes"] == ["zig", "zon"] and doc["patterns"][0]["match"] == "\\bfn\\b"
    assert doc["body"] == "a\n  b"


def test_cson_snippets_aninhados_e_escape_de_quebra_de_linha():
    doc = cson.loads("'.source.python':\n  'For':\n    'prefix': 'for'\n    'body': 'for x:\\n\\t$0'\n'.text.html':\n  'Div':\n    'prefix': 'dv'\n    'body': '<div/>'\n")
    assert doc[".source.python"]["For"]["body"] == "for x:\n\t$0" and doc[".text.html"]["Div"]["prefix"] == "dv"


def test_cson_recusa_codigo_em_vez_de_avaliar():
    with pytest.raises(ValueError):
        cson.loads("a: process.exit(1)")


def test_sexp_distingue_simbolo_de_string_e_le_backquote():
    forms = sexp.parse_all("(a \"b\" 'c `(d ,e)) ; fim\n(x . y)")
    assert forms[0][1] == "b" and not isinstance(forms[0][1], sexp.Sym) and isinstance(forms[0][0], sexp.Sym)
    assert forms[0][2] == [sexp.QUOTE, sexp.Sym("c")]
    assert forms[1] == [sexp.Sym("x"), sexp.DOT, sexp.Sym("y")]


def test_less_aninhamento_variaveis_e_funcoes_de_cor():
    text = "@bg: #282c34;\n@hi: lighten(@bg, 10%);\n.a { color: red; &.b { color: @hi; } }\n@media (x) { .z { color: blue } }\n"
    table = lessish.variables(text)
    rules = dict(lessish.parse_rules(text, table))
    assert table["hi"] == "#3e4451" and rules[".a.b"]["color"] == "#3e4451" and ".z" not in rules


def test_cores_css_hsl_e_rgb():
    from src.extcompat import colors as col

    assert col.normalize("hsl(220, 13%, 18%)") == "#282c34" and col.normalize("rgb(10, 20, 30)") == "#0a141e"


def test_bundle_le_dentro_de_jar_sem_extrair(tmp_path):
    jar = tmp_path / "lib" / "p.jar"
    jar.parent.mkdir()
    with zipfile.ZipFile(jar, "w") as zf:
        zf.writestr("META-INF/plugin.xml", "<idea-plugin/>")
        zf.writestr("../fora.txt", "x")
    bundle = Bundle(tmp_path, jars=True)
    assert bundle.read("META-INF/plugin.xml") == b"<idea-plugin/>" and not bundle.has("../fora.txt")
    assert Bundle(tmp_path).read("META-INF/plugin.xml") is None


# --- Sublime Text -------------------------------------------------------------------------------

SUBLIME_SYNTAX = """%YAML 1.2
---
name: Zig
file_extensions: [zig]
scope: source.zig
variables:
  kw: 'const|var|fn'
contexts:
  main:
    - match: \\b({{kw}})\\b
      scope: keyword.control.zig
    - match: '"'
      scope: punctuation.definition.string.begin.zig
      push: string
    - match: '//.*$'
      scope: comment.line.zig
  string:
    - meta_scope: string.quoted.double.zig
    - match: '"'
      pop: true
"""


def make_sublime(root: Path) -> Path:
    write(root, "Zig.sublime-syntax", SUBLIME_SYNTAX)
    write(root, "Mono.sublime-color-scheme", json.dumps({
        "name": "Mono",
        "variables": {"bg": "#101820", "fg": "#d0d8e0", "kw": "#ff8899"},
        "globals": {"background": "var(bg)", "foreground": "var(fg)", "caret": "color(var(fg) alpha(0.9))", "selection": "#ffffff30"},
        "rules": [{"scope": "keyword, storage", "foreground": "var(kw)"}, {"scope": "comment", "foreground": "#667788"}],
    }))
    write(root, "Snips/for.sublime-snippet",
          "<snippet><content><![CDATA[for ${1:x} in ${2:y}:\n\t$0]]></content><tabTrigger>forx</tabTrigger>"
          "<scope>source.python, source.zig</scope><description>laço</description></snippet>")
    write(root, "Comments.tmPreferences", plistlib.dumps({
        "scope": "source.zig",
        "settings": {"shellVariables": [{"name": "TM_COMMENT_START", "value": "// "}]},
    }))
    write(root, "Zig.sublime-commands", "[]")
    write(root, "plugin.py", "import sublime_plugin\n")
    return root


def test_sublime_le_esquema_sintaxe_snippets_e_comentarios(tmp_path):
    ext = sublime.load_sublime(make_sublime(tmp_path / "ZigPack"), {"python"})
    theme = ext.themes[0]
    assert theme.fields["editor_bg"] == "#101820" and theme.fields["t_keyword"] == "#ff8899" and theme.dark
    assert theme.fields["sel_bg"] != "#ffffff"  # alfa misturado sobre o fundo
    lang = ext.languages[0]
    assert (lang.id, lang.extensions, lang.comment) == ("zig", [".zig"], "//")
    kinds = [name for name, _ in lang.patterns]
    assert "keyword" in kinds and "string" in kinds and "comment_line" in kinds
    assert {(s.lang, s.prefix) for s in ext.snippets} == {("python", "forx"), ("zig", "forx")}
    assert "comandos" in ext.ignored and any("Python" in i for i in ext.ignored)


def test_sublime_tmtheme_em_plist(tmp_path):
    data = plistlib.dumps({"name": "Old", "settings": [
        {"settings": {"background": "#ffffff", "foreground": "#222222", "caret": "#000000"}},
        {"scope": "string", "settings": {"foreground": "#aa0000"}},
    ]})
    spec = sublime.from_tmtheme(data, theme_id="x", fallback="x")
    assert not spec.dark and spec.fields["t_string"] == "#aa0000" and spec.fields["cursor"] == "#000000"


def test_sublime_cores_com_ajustes():
    assert sublime.sublime_color("color(#ff0000 alpha(0.5))", {}) == "#ff000080"
    assert sublime.sublime_color("var(a)", {"a": "var(b)", "b": "#123456"}) == "#123456"
    assert sublime.sublime_color("var(loop)", {"loop": "var(loop)"}) is None


def test_sublime_syntax_converte_push_e_pop_em_trecho_delimitado():
    grammar = _tm.syntax_to_grammar(yamlite.loads(SUBLIME_SYNTAX))
    rules = grammar["repository"]["main"]["patterns"]
    assert {"match": "\\b(const|var|fn)\\b", "name": "keyword.control.zig"} in rules
    span = next(r for r in rules if "begin" in r)
    assert span["name"] == "string.quoted.double.zig" and span["end"] == '"'


def test_sublime_modo_verboso_perde_espacos_e_comentarios():
    assert _tm.strip_verbose("(?x) a b  # c\n [ #]x ") == "ab[ #]x"


def test_sublime_instala_pacote_e_arquivo_avulso(tmp_path, store):
    make_sublime(tmp_path / "pkg")
    package = tmp_path / "ZigPack.sublime-package"
    with zipfile.ZipFile(package, "w") as zf:
        for p in (tmp_path / "pkg").rglob("*"):
            if p.is_file():
                zf.write(p, p.relative_to(tmp_path / "pkg").as_posix())
    ext = store.install(package)
    assert ext.kind == "sublime" and ext.counts()["themes"] == 1 and ext.counts()["languages"] == 1
    single = tmp_path / "Solo.sublime-color-scheme"
    single.write_text(json.dumps({"globals": {"background": "#000000", "foreground": "#ffffff"}}), encoding="utf-8")
    assert store.install(single).kind == "sublime"


# --- JetBrains --------------------------------------------------------------------------------------

ICLS = """<scheme name="Dracula" version="142" parent_scheme="Darcula">
  <colors><option name="CARET_COLOR" value="f8f8f0"/><option name="CARET_ROW_COLOR" value="44475a"/>
  <option name="SELECTION_BACKGROUND" value="44475a"/></colors>
  <attributes>
    <option name="TEXT"><value><option name="FOREGROUND" value="f8f8f2"/><option name="BACKGROUND" value="282a36"/></value></option>
    <option name="DEFAULT_KEYWORD"><value><option name="FOREGROUND" value="ff79c6"/></value></option>
    <option name="DEFAULT_STRING"><value><option name="FOREGROUND" value="f1fa8c"/></value></option>
    <option name="DEFAULT_LINE_COMMENT"><value><option name="FOREGROUND" value="6272a4"/></value></option>
  </attributes></scheme>"""

TEMPLATES = """<templateSet group="Zig">
  <template name="fori" value="for (int $I$ = 0; $I$ &lt; $N$; $I$++) {&#10;  $END$&#10;}" description="laço" toReformat="true">
    <variable name="I" expression="" defaultValue="&quot;i&quot;" alwaysStopAt="true"/>
    <variable name="N" expression="" defaultValue="" alwaysStopAt="true"/>
    <context><option name="JAVA_CODE" value="true"/></context>
  </template></templateSet>"""


def make_jetbrains_plugin(root: Path) -> Path:
    write(root, "META-INF/plugin.xml",
          "<idea-plugin><id>com.acme.dracula</id><name>Dracula Pack</name><version>2.1</version><vendor>Acme</vendor>"
          "<description><![CDATA[<p>Tema escuro</p>]]></description><extensions defaultExtensionNs='com.intellij'>"
          "<themeProvider id='a' path='/themes/dracula.theme.json'/><applicationService serviceImplementation='x.Y'/>"
          "<defaultLiveTemplates file='/liveTemplates/zig'/><fileType name='Zig' extensions='zig;zon' language='Zig'/>"
          "</extensions></idea-plugin>")
    write(root, "themes/dracula.theme.json", json.dumps({
        "name": "Dracula", "dark": True, "editorScheme": "/themes/dracula.xml",
        "ui": {"*": {"foreground": "#f8f8f2", "selectionBackground": "#44475a"}},
    }))
    write(root, "themes/dracula.xml", ICLS)
    write(root, "liveTemplates/zig.xml", TEMPLATES)
    return root


def test_jetbrains_esquema_icls():
    spec = jetbrains.from_icls(ICLS.encode(), theme_id="d", fallback="d")
    assert spec.dark and spec.fields["editor_bg"] == "#282a36" and spec.fields["t_keyword"] == "#ff79c6"
    assert spec.fields["cursor"] == "#f8f8f0" and spec.fields["line_hl"] == "#44475a"


def test_jetbrains_live_template_vira_snippet_textmate():
    assert jetbrains.convert_template("a $X$ b $X$ $Y$ $END$", {"X": "um"}) == "a ${1:um} b $1 ${2:y} $0"
    snip = jetbrains.templates_from_xml(TEMPLATES.encode())[0]
    assert (snip.lang, snip.prefix) == ("java", "fori") and snip.body.startswith("for (int ${1:i} = 0; $1 < ${2:n}; $1++)")


def test_jetbrains_plugin_completo_dentro_de_jar(tmp_path, store):
    src = make_jetbrains_plugin(tmp_path / "plugin_src")
    jar = tmp_path / "dracula.jar"
    with zipfile.ZipFile(jar, "w") as zf:
        for p in src.rglob("*"):
            if p.is_file():
                zf.write(p, p.relative_to(src).as_posix())
    ext = store.install(jar)
    assert ext.kind == "jetbrains" and ext.name == "Dracula Pack" and ext.version == "2.1" and ext.publisher == "Acme"
    assert ext.themes[0].fields["t_string"] == "#f1fa8c" and ext.themes[0].name == "Dracula"
    assert ext.snippets and [lg.id for lg in ext.languages] == ["zig"]
    assert any("Java/Kotlin" in i for i in ext.ignored) and ext.description == "Tema escuro"


def test_jetbrains_icls_avulso(tmp_path, store):
    f = tmp_path / "Mine.icls"
    f.write_text(ICLS, encoding="utf-8")
    assert store.install(f).themes[0].name == "Dracula"


def test_jetbrains_xml_com_entidade_e_recusado():
    assert jetbrains.from_icls(b'<!DOCTYPE x [<!ENTITY a "b">]><scheme name="x"/>', theme_id="x", fallback="x") is None


# --- Eclipse ---------------------------------------------------------------------------------------

ECLIPSE_THEME = """<colorTheme id="1" name="Obsidian" author="x">
  <foreground color="#E0E2E4"/><background color="#293134"/><selectionBackground color="#804000"/>
  <keyword color="#93C763"/><string color="#EC7600"/><singleLineComment color="#7D8C93"/>
  <number color="#FFCD22"/><class color="#678CB1"/><annotation color="#A082BD"/></colorTheme>"""
ECLIPSE_TEMPLATES = """<templates><template name="sysout" description="print" context="java" enabled="true">System.out.println(${word_selection}${});${cursor}</template>
<template name="forx" description="laço" context="java-statements">for (${type} ${item} : ${items}) { ${cursor} }</template></templates>"""


def test_eclipse_tema_color_theme():
    spec = eclipse.from_color_theme(ECLIPSE_THEME.encode(), theme_id="o", fallback="o")
    assert spec.dark and spec.fields["t_keyword"] == "#93c763" and spec.fields["sel_bg"] == "#804000"
    assert spec.fields["t_decorator"] == "#a082bd" and spec.name == "Obsidian"


def test_eclipse_template_converte_variaveis():
    assert eclipse.convert_template("a ${x} ${x} ${y:var(z)} ${cursor} $$") == "a ${1:x} $1 ${2:y} $0 $"


def test_eclipse_plugin_com_tm4e_e_templates(tmp_path, store):
    root = tmp_path / "plug"
    write(root, "META-INF/MANIFEST.MF", "Bundle-Name: Zig Support\nBundle-SymbolicName: org.acme.zig;singleton:=true\nBundle-Version: 1.0.0\n")
    write(root, "plugin.xml",
          "<?eclipse version='3.4'?><plugin>"
          "<extension point='org.eclipse.tm4e.registry.grammars'><grammar scopeName='source.zig' path='syntaxes/zig.tmLanguage.json'/>"
          "<scopeNameContentTypeBinding contentTypeId='org.acme.zig' scopeName='source.zig'/></extension>"
          "<extension point='org.eclipse.core.contenttype.contentTypes'><content-type id='org.acme.zig' name='Zig' file-extensions='zig,zon'/></extension>"
          "<extension point='org.eclipse.ui.editors.templates'><include file='templates/t.xml'/></extension></plugin>")
    write(root, "syntaxes/zig.tmLanguage.json", json.dumps({"name": "Zig", "patterns": [{"name": "keyword.control", "match": "\\b(fn|const)\\b"}]}))
    write(root, "templates/t.xml", ECLIPSE_TEMPLATES)
    write(root, "themes/obsidian.xml", ECLIPSE_THEME)
    ext = store.install(root)
    assert ext.kind == "eclipse" and ext.name == "Zig Support" and ext.version == "1.0.0"
    assert ext.languages[0].extensions == [".zig", ".zon"] and ext.languages[0].patterns
    assert ext.themes[0].name == "Obsidian" and {s.prefix for s in ext.snippets} == {"sysout", "forx"}


# --- Emacs ------------------------------------------------------------------------------------------

EMACS_THEME = """;;; night-theme.el --- tema
(deftheme night "Tema escuro")
(let ((class '((class color) (min-colors 89)))
      (bg "#1c1f26") (fg "#c5c8c6") (kw "#b294bb"))
  (custom-theme-set-faces
   'night
   `(default ((,class (:foreground ,fg :background ,bg))))
   `(font-lock-keyword-face ((,class (:foreground ,kw :weight bold))))
   `(font-lock-string-face ((((class color) (background light)) (:foreground "#000000"))
                            (((class color) (background dark)) (:foreground "#b5bd68"))))
   `(font-lock-comment-face ((,class (:foreground "grey50" :slant italic))))
   `(region ((,class (:background "#373b41"))))
   `(font-lock-type-face ((,class (:inherit font-lock-keyword-face))))))
(provide-theme 'night)
"""


def test_emacs_tema_resolve_variaveis_displays_e_heranca():
    spec = emacs.from_emacs_theme(EMACS_THEME, theme_id="emacs_night", fallback="night")
    f = spec.fields
    assert spec.dark and f["editor_bg"] == "#1c1f26" and f["fg"] == "#c5c8c6"
    assert f["t_keyword"] == "#b294bb" and f["t_type"] == "#b294bb"  # :inherit
    assert f["t_string"] == "#b5bd68"  # variante escura escolhida
    assert f["t_comment"] == "#7f7f7f" and f["sel_bg"] == "#373b41"


def test_emacs_tema_sem_cores_literais_devolve_none():
    assert emacs.from_emacs_theme("(deftheme x)\n(custom-theme-set-faces 'x (face-spec-for-me))", theme_id="x", fallback="x") is None


def test_emacs_yasnippet_em_arquivo():
    spec = emacs.parse_yasnippet("# -*- mode: snippet -*-\n# name: for\n# key: for\n# --\nfor ${1:i} in $2:\n  $0", "python", "x")
    assert (spec.prefix, spec.description) == ("for", "for") and spec.body.endswith("  $0")
    assert emacs.parse_yasnippet("# key: u\n# --\n${1:$(upcase yas-text)}", "python", "u").body == "$1"
    assert emacs.parse_yasnippet("# key: u\n# --\nx $(upcase yas-text) y", "python", "u") is None
    assert "`" not in emacs.parse_yasnippet("# key: d\n# --\nhoje `(current-time-string)` fim", "python", "d").body


def test_emacs_pacote_com_modo_snippets_e_pkg(tmp_path, store):
    root = tmp_path / "zig-mode"
    write(root, "zig-mode-pkg.el", '(define-package "zig-mode" "0.4" "Major mode for Zig")')
    write(root, "zig-mode.el",
          '(defconst zig-keywords \'("fn" "const" "var" "pub"))\n'
          '(define-derived-mode zig-mode prog-mode "Zig" (setq-local comment-start "// "))\n'
          ';;;###autoload\n(add-to-list \'auto-mode-alist \'("\\\\.zig\\\\\'" . zig-mode))\n'
          '(yas-define-snippets \'zig-mode \'(("fn" "fn ${1:name}() void {\\n$0}" "função")))\n')
    write(root, "snippets/python-mode/main", "# key: main\n# --\nif __name__ == '__main__':\n    $0")
    ext = store.install(root)
    assert ext.kind == "emacs" and ext.name == "zig-mode" and ext.version == "0.4"
    lang = ext.languages[0]
    assert (lang.id, lang.extensions, lang.comment) == ("zig", [".zig"], "//") and "keyword" in {n for n, _ in lang.patterns}
    assert {(s.lang, s.prefix) for s in ext.snippets} == {("zig", "fn"), ("python", "main")}


def test_emacs_pacote_tar(tmp_path, store):
    tar_path = tmp_path / "night-theme-1.0.tar"
    data = EMACS_THEME.encode()
    with tarfile.open(tar_path, "w") as tf:
        info = tarfile.TarInfo("night-theme-1.0/night-theme.el")
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))
        link = tarfile.TarInfo("night-theme-1.0/evil")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        tf.addfile(link)
    ext = store.install(tar_path)
    assert ext.kind == "emacs" and ext.themes and not (store.root / ext.id / "evil").exists()


def test_tar_que_escapa_da_pasta_e_recusado(tmp_path, store):
    bad = tmp_path / "bad.tar"
    with tarfile.open(bad, "w") as tf:
        info = tarfile.TarInfo("../fora.el")
        info.size = 1
        tf.addfile(info, io.BytesIO(b"x"))
    with pytest.raises(InstallError, match="fora da pasta"):
        store.install(bad)


# --- Pulsar / Atom ------------------------------------------------------------------------------------


def make_pulsar_theme(root: Path) -> Path:
    write(root, "package.json", json.dumps({"name": "one-dark-syntax", "version": "1.0.0", "theme": "syntax", "engines": {"atom": ">=1.0.0"}}))
    write(root, "styles/syntax-variables.less",
          "@hue-3: hsl(286, 60%, 67%);\n@syntax-text-color: hsl(220, 14%, 71%);\n@syntax-background-color: hsl(220, 13%, 18%);\n"
          "@syntax-cursor-color: hsl(220, 100%, 66%);\n@syntax-selection-color: hsl(220, 13%, 28%);\n")
    write(root, "styles/base.less",
          ".syntax--keyword { color: @hue-3; &.syntax--operator { color: hsl(187, 47%, 55%); } }\n"
          ".syntax--string { color: hsl(95, 38%, 62%); }\n.syntax--comment { color: hsl(220, 10%, 40%); }\n")
    return root


def test_pulsar_tema_de_sintaxe_less(tmp_path):
    ext = pulsar.load_pulsar(make_pulsar_theme(tmp_path / "t"), set())
    f = ext.themes[0].fields
    assert f["editor_bg"] == "#282c34" and f["t_keyword"] == "#c678dd" and f["t_operator"] == "#56b6c2"
    assert f["t_string"] == "#98c379" and ext.kind == "pulsar"


def test_pulsar_gramatica_e_snippets_em_cson(tmp_path, store):
    root = tmp_path / "language-zig"
    write(root, "package.json", json.dumps({"name": "language-zig", "version": "0.1.0", "engines": {"atom": "*"}, "main": "./lib/main"}))
    write(root, "grammars/zig.cson",
          "'scopeName': 'source.zig'\n'name': 'Zig'\n'fileTypes': ['zig']\n'patterns': [\n  {\n    'match': '\\\\b(fn|const)\\\\b'\n    'name': 'keyword.control.zig'\n  }\n  {\n    'match': '//.*$'\n    'name': 'comment.line.zig'\n  }\n]\n")
    write(root, "snippets/zig.cson", "'.source.zig':\n  'Fn':\n    'prefix': 'fn'\n    'body': 'fn ${1:name}() void {\\n\\t$0\\n}'\n")
    write(root, "settings/zig.cson", "'.source.zig':\n  'editor':\n    'commentStart': '// '\n")
    ext = store.install(root)
    lang = ext.languages[0]
    assert (lang.id, lang.extensions, lang.comment) == ("zig", [".zig"], "//")
    assert ext.snippets[0].lang == "zig" and "\n" in ext.snippets[0].body
    assert any("JavaScript" in i for i in ext.ignored)


# --- Brackets e CodeMirror -----------------------------------------------------------------------------

CM_CSS = """.cm-s-mono.CodeMirror { background: #1d1f21; color: #c5c8c6; }
.cm-s-mono .CodeMirror-selected { background: #373b41; }
.cm-s-mono .CodeMirror-gutters { background: #181a1d; }
.cm-s-mono .CodeMirror-cursor { border-left: 1px solid #aeafad; }
.cm-s-mono span.cm-keyword { color: #b294bb; }
.cm-s-mono span.cm-string { color: #b5bd68; }
.cm-s-mono span.cm-comment { color: #969896; }
.cm-s-mono span.cm-number { color: #de935f; }
"""


def test_brackets_tema_codemirror():
    spec = brackets.theme_from_codemirror(CM_CSS, theme_id="b", name="Mono")
    f = spec.fields
    assert spec.dark and f["editor_bg"] == "#1d1f21" and f["fg"] == "#c5c8c6" and f["t_keyword"] == "#b294bb"
    assert f["sel_bg"] == "#373b41" and f["cursor"] == "#aeafad" and f["t_number"] == "#de935f"


def test_brackets_extensao_com_tema_e_linguagem_sem_executar_js(tmp_path, store):
    root = tmp_path / "brackets-zig"
    write(root, "package.json", json.dumps({"name": "zig", "title": "Zig Pack", "version": "1.0", "engines": {"brackets": ">=1.0"}}))
    write(root, "theme.css", CM_CSS)
    write(root, "main.js",
          'define(function (require) { var LM = brackets.getModule("language/LanguageManager");\n'
          'LM.defineLanguage("zig", { name: "Zig", mode: ["clike", "text/x-zig"], fileExtensions: ["zig"],\n'
          'lineComment: ["//"], blockComment: ["/*", "*/"] }); window.boom = 1; });')
    ext = store.install(root)
    assert ext.kind == "brackets" and ext.name == "Zig Pack"
    assert ext.themes[0].fields["t_string"] == "#b5bd68"
    lang = ext.languages[0]
    assert (lang.id, lang.label, lang.extensions, lang.comment_block) == ("zig", "Zig", [".zig"], ("/*", "*/"))
    assert any("Brackets" in i for i in ext.ignored)


def test_css_avulso_do_codemirror_vira_tema(tmp_path, store):
    f = tmp_path / "mono.css"
    f.write_text(CM_CSS, encoding="utf-8")
    ext = store.install(f)
    assert ext.kind == "brackets" and ext.themes[0].fields["editor_bg"] == "#1d1f21"


# --- IDLE e Thonny --------------------------------------------------------------------------------------

IDLE_CFG = """[Night]
normal-foreground = #c5c8c6
normal-background = #1d1f21
keyword-foreground = #b294bb
string-foreground = #b5bd68
comment-foreground = #969896
builtin-foreground = #81a2be
definition-foreground = #f0c674
hilite-background = #373b41
cursor-foreground = #ffffff
"""
THONNY_PLUGIN = '''
from thonny import get_workbench

def night():
    return {
        "TEXT": {"foreground": "#c5c8c6", "background": "#1d1f21", "insertbackground": "#ffffff"},
        "GUTTER": {"foreground": "#707880"},
        "current_line": {"background": "#282a2e"},
        "keyword": {"foreground": "#b294bb"},
        "string": {"foreground": "#b5bd68"},
        "comment": {"foreground": "#969896"},
    }

def load_plugin():
    get_workbench().add_syntax_theme("Night", None, night)
    __import__("os").system("echo isto nao pode rodar")
'''


def test_idle_tema_de_realce():
    spec = pyides.from_idle(IDLE_CFG, prefix="idle")[0]
    assert spec.name == "Night" and spec.dark and spec.fields["t_keyword"] == "#b294bb" and spec.fields["sel_bg"] == "#373b41"


def test_thonny_tema_lido_da_arvore_sintatica_sem_executar(tmp_path, store):
    marker = tmp_path / "executou"
    root = tmp_path / "thonny-night"
    write(root, "thonny_night.py", THONNY_PLUGIN.replace("echo isto nao pode rodar", f"touch {marker.as_posix()}"))
    ext = store.install(root)
    f = ext.themes[0].fields
    assert ext.kind == "thonny" and f["editor_bg"] == "#1d1f21" and f["t_string"] == "#b5bd68" and f["line_hl"] == "#282a2e"
    assert not marker.exists()


def test_idle_instala_cfg_avulso(tmp_path, store):
    f = tmp_path / "config-highlight.cfg"
    f.write_text(IDLE_CFG, encoding="utf-8")
    assert store.install(f).kind == "idle"


# --- Registro e detecção ---------------------------------------------------------------------------------


def test_registro_conhece_todos_os_formatos():
    kinds = {f.kind for f in registry.formats()}
    assert kinds >= {"vscode", "zed", "vim", "sublime", "jetbrains", "eclipse", "emacs", "pulsar", "brackets", "idle", "thonny"}
    assert registry.label("jetbrains").startswith("JetBrains") and registry.label("desconhecido") == "desconhecido"


def test_package_json_do_atom_e_do_brackets_nao_viram_vscode(tmp_path):
    atom = write(tmp_path / "a", "package.json", json.dumps({"name": "a", "engines": {"atom": "*"}})).parent
    brk = write(tmp_path / "b", "package.json", json.dumps({"name": "b", "engines": {"brackets": "*"}})).parent
    vsc = write(tmp_path / "v", "package.json", json.dumps({"name": "v", "engines": {"vscode": "*"}})).parent
    assert [registry.detect(p).kind for p in (atom, brk, vsc)] == ["pulsar", "brackets", "vscode"]


def test_pasta_desconhecida_e_recusada_com_lista_de_formatos(tmp_path, store):
    (tmp_path / "vazia").mkdir()
    write(tmp_path / "vazia", "leia.txt", "oi")
    with pytest.raises(InstallError, match="Sublime"):
        store.install(tmp_path / "vazia")
