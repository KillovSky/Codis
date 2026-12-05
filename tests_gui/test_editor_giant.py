"""Modo arquivo gigante no EditorPane real: navegação absoluta e edição que muda o número de linhas."""

from __future__ import annotations

import time

import pytest

from src.config import ConfigManager
from src.editor.pane import EditorPane
from src.editor.snippets import SnippetEngine
from src.lint.manager import LintManager
from src.theme.base import _define_themes
from src.theme.manager import ThemeManager

pytestmark = pytest.mark.usefixtures("tk_root")

TOTAL = 6000


def wait_for_window(pane, root):
    """Espera o índice ficar pronto e a primeira janela aparecer no widget."""
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and not (pane._vfb and pane._vfb.is_ready and pane.text.get("1.0", "1.end")):
        root.update()
        time.sleep(0.01)


@pytest.fixture
def giant_pane(tk_root, tmp_path, monkeypatch):
    _define_themes()
    monkeypatch.setattr("src.ui.file_timeline.BACKUP_DIR", tmp_path / "backups")
    monkeypatch.setattr("src.editor._pane_lsp.GIANT_FILE_BYTES", 1000)
    path = tmp_path / "grande.txt"
    path.write_bytes(b"".join(b"linha %d\n" % i for i in range(TOTAL)))
    cfg = ConfigManager()
    cfg.set("trim_trailing_whitespace", False)
    cfg.set("insert_final_newline", True)
    pane = EditorPane(
        tk_root, ThemeManager("fluent_dark"), cfg, LintManager(cfg), SnippetEngine(),
        on_change=lambda: None, on_cursor=lambda *_a: None, on_title=lambda *_a: None,
        on_copy=lambda *_a: None, idx=0,
    )
    pane.pack()
    assert pane.load(path)
    wait_for_window(pane, tk_root)
    assert pane._is_giant_mode and pane._vfb.total_lines == TOTAL
    yield pane, path
    pane.destroy()


def current_text(pane):
    return pane.text.get("insert linestart", "insert lineend")


def test_goto_line_abre_a_janela_certa_e_o_gutter_mostra_numeros_absolutos(giant_pane, tk_root):
    pane, _ = giant_pane
    pane.goto_line(5000)
    tk_root.update()
    assert current_text(pane) == "linha 4999"
    assert pane._viewport_start > 0
    assert pane.gutter.line_offset == pane._viewport_start


def test_barra_de_rolagem_navega_pelo_arquivo_inteiro(giant_pane, tk_root):
    pane, _ = giant_pane
    pane._yview_dispatch("moveto", "0.75")
    tk_root.update()
    top = pane.text.get("@0,0 linestart", "@0,0 lineend")
    assert top == f"linha {int(TOTAL * 0.75)}"


def test_inserir_e_apagar_linhas_na_janela_nao_corrompe_o_arquivo(giant_pane, tk_root):
    pane, path = giant_pane
    pane.goto_line(3000)
    tk_root.update()
    pane.text.insert("insert lineend", "\nlinha nova")  # +1 linha; o cursor continua em "linha 2999"
    pane.text.delete("insert +2 lines linestart", "insert +3 lines linestart")  # apaga "linha 3000"
    assert pane.save()
    expected = [f"linha {i}" for i in range(TOTAL)]
    expected.insert(3000, "linha nova")
    del expected[3001]
    assert path.read_bytes() == ("\n".join(expected) + "\n").encode()


def test_linha_enorme_exibida_truncada_nao_e_gravada_truncada(giant_pane, tk_root, tmp_path):
    pane, path = giant_pane
    long_line = "x" * 20_000
    data = path.read_bytes().split(b"\n")
    data[10] = long_line.encode()
    pane._close_vfb()  # o Windows não grava num arquivo mapeado em memória
    path.write_bytes(b"\n".join(data))
    assert pane.load(path)
    wait_for_window(pane, tk_root)
    pane.goto_line(1)
    pane.text.insert("1.0", "A")  # só edita a primeira linha
    assert pane.save()
    assert path.read_bytes().split(b"\n")[10] == long_line.encode()
