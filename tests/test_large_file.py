"""VirtualFileBuffer: índice esparso, leitura em bloco, edições e salvamento por cópia do mmap."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from src.editor import large_file
from src.editor.large_file import VirtualFileBuffer


def reference_lines(raw: bytes) -> list[str]:
    """O que o editor deve ver: linhas sem terminador; só o que termina em quebra perde o ``\\r``."""
    if not raw:
        return [""]
    parts = raw.decode("utf-8").split("\n")
    tail = parts.pop()
    lines = [p[:-1] if p.endswith("\r") else p for p in parts]
    return lines + ([tail] if tail else [])


def open_buffer(path: Path, encoding: str = "utf-8") -> VirtualFileBuffer:
    ready = threading.Event()
    vfb = VirtualFileBuffer(path, encoding, "\n", lambda _n: ready.set())
    assert ready.wait(30)
    assert vfb.error is None
    return vfb


@pytest.fixture(params=["numpy", "python"])
def engine(request, monkeypatch):
    if request.param == "numpy":
        pytest.importorskip("numpy")
    monkeypatch.setattr(large_file, "_USE_NUMPY", request.param == "numpy")
    # marcas e blocos pequenos para que os limites apareçam em arquivos de poucas linhas
    monkeypatch.setattr(large_file, "STRIDE", 4)
    monkeypatch.setattr(large_file, "_SCAN_BLOCK", 23)
    return request.param


SAMPLES = {
    "lf_final": b"".join(b"linha %d\n" % i for i in range(37)),
    "lf_sem_final": b"".join(b"linha %d\n" % i for i in range(37)).rstrip(b"\n"),
    "crlf": b"".join(b"linha %d\r\n" % i for i in range(37)),
    "misto": b"a\r\nb\nc\r\n" * 9,
    "vazias": b"\n\n\n\n\n\n\n\n\n",
    "uma_linha": b"sem quebra nenhuma",
    "linha_gigante": b"x" * 500 + b"\n" + b"curta\n" * 6,
    "acentos": "ação\nçãõ\nüber\n".encode() * 8,
    "so_quebra": b"\n",
    "vazio": b"",
}


@pytest.mark.parametrize("name", SAMPLES)
def test_linhas_e_contagem_batem_com_a_referencia(engine, tmp_path, name):
    raw = SAMPLES[name]
    path = tmp_path / "a.txt"
    path.write_bytes(raw)
    vfb = open_buffer(path)
    expected = reference_lines(raw)
    assert vfb.total_lines == len(expected)
    assert vfb.get_lines(0, vfb.total_lines) == expected
    for start in range(len(expected)):
        for end in (start + 1, start + 5, len(expected)):
            assert vfb.get_lines(start, end) == expected[start:end]
    vfb.close()


@pytest.mark.parametrize(("name", "eol"), [("lf_final", "\n"), ("crlf", "\r\n"), ("misto", ""), ("uma_linha", "")])
def test_tipo_de_quebra_de_linha_detectado(engine, tmp_path, name, eol):
    path = tmp_path / "a.txt"
    path.write_bytes(SAMPLES[name])
    vfb = open_buffer(path)
    assert vfb.detected_eol == eol
    vfb.close()


def test_edicoes_aparecem_em_get_lines_e_um_segundo_flush_nao_as_perde(engine, tmp_path):
    path = tmp_path / "a.txt"
    path.write_bytes(SAMPLES["lf_final"])
    vfb = open_buffer(path)
    window = vfb.get_lines(10, 20)
    window[2] = "EDITADA"
    vfb.flush_widget_edits(window, 10, old_count=10)
    assert vfb.has_edits() and vfb.edit_count() == 1 and vfb.get_lines(12, 13) == ["EDITADA"]
    vfb.flush_widget_edits(window, 10, old_count=10)
    assert vfb.get_lines(10, 20) == window and vfb.edit_count() == 1
    vfb.close()


def test_inserir_e_apagar_linhas_desloca_as_seguintes(engine, tmp_path):
    raw = SAMPLES["lf_final"]
    path = tmp_path / "a.txt"
    path.write_bytes(raw)
    vfb = open_buffer(path)
    expected = reference_lines(raw)
    window = vfb.get_lines(5, 15)
    window[3:3] = ["nova 1", "nova 2"]  # insere duas linhas
    del window[8]  # e apaga uma
    vfb.flush_widget_edits(window, 5, old_count=10)
    expected[5:15] = window
    assert vfb.total_lines == len(expected) == 37 + 2 - 1
    assert vfb.get_lines(0, vfb.total_lines) == expected
    path2 = tmp_path / "b.txt"
    save(vfb, path2)
    assert path2.read_bytes() == ("\n".join(expected) + "\n").encode()
    vfb.close()


def test_linha_so_sanitizada_para_exibir_nao_vira_edicao(engine, tmp_path):
    path = tmp_path / "a.txt"
    path.write_bytes(b"curta\n" + b"x" * 50 + b"\nfim\n")

    def display(line):
        return line[:10] + "..." if len(line) > 10 else line

    vfb = open_buffer(path)
    shown = [display(ln) for ln in vfb.get_lines(0, 3)]
    shown[0] = "curta!"  # edita só a primeira; a longa continua truncada na tela
    vfb.flush_widget_edits(shown, 0, old_count=3, display=display)
    assert vfb.get_lines(0, 3) == ["curta!", "x" * 50, "fim"]
    vfb.close()


@pytest.mark.parametrize("seed", range(6))
def test_edicoes_aleatorias_batem_com_um_modelo_simples(engine, tmp_path, seed):
    import random

    rng = random.Random(seed)
    raw = b"".join(b"l%d\n" % i for i in range(60)) + (b"ultima" if seed % 2 else b"")
    path = tmp_path / "a.txt"
    path.write_bytes(raw)
    vfb = open_buffer(path)
    model = reference_lines(raw)
    for _ in range(25):
        total = len(model)
        start = rng.randrange(total)
        count = rng.randint(1, min(12, total - start))
        window = list(model[start : start + count])
        for _ in range(rng.randint(1, 3)):
            kind = rng.choice(["edit", "insert", "delete"])
            if kind == "edit" and window:
                window[rng.randrange(len(window))] = f"e{rng.randrange(999)}"
            elif kind == "insert":
                window.insert(rng.randint(0, len(window)), f"n{rng.randrange(999)}")
            elif len(window) > 1:
                del window[rng.randrange(len(window))]
        vfb.flush_widget_edits(window, start, old_count=count)
        model[start : start + count] = window
        assert vfb.total_lines == len(model)
        assert vfb.get_lines(0, len(model)) == model
    out = tmp_path / "out.txt"
    save(vfb, out)
    assert out.read_bytes() == ("\n".join(model) + "\n").encode()
    assert vfb.get_lines(0, vfb.total_lines) == model
    vfb.close()


def save(vfb, path, **kw):
    kw.setdefault("eol", "\n")
    kw.setdefault("encoding", "utf-8")
    vfb.save_to_path(path, **kw)


def test_salvar_sem_edicoes_preserva_os_bytes(engine, tmp_path):
    for name in ("lf_final", "crlf", "acentos"):
        raw = SAMPLES[name]
        path = tmp_path / f"{name}.txt"
        path.write_bytes(raw)
        vfb = open_buffer(path)
        save(vfb, path, eol=vfb.detected_eol, insert_final_newline=raw.endswith(b"\n"))
        assert path.read_bytes() == raw
        vfb.close()


def test_salvar_com_edicoes_no_meio_e_na_ultima_linha(engine, tmp_path):
    raw = SAMPLES["lf_final"]
    path = tmp_path / "a.txt"
    path.write_bytes(raw)
    vfb = open_buffer(path)
    lines = reference_lines(raw)
    window = vfb.get_lines(0, vfb.total_lines)
    window[0], window[17], window[-1] = "primeira", "meio\tcom tab", "última"
    vfb.flush_widget_edits(window, 0, old_count=len(window))
    save(vfb, path)
    lines[0], lines[17], lines[-1] = "primeira", "meio\tcom tab", "última"
    assert path.read_bytes() == ("\n".join(lines) + "\n").encode()
    # depois de salvar: sem edições pendentes e o buffer enxerga o arquivo novo
    assert not vfb.has_edits() and vfb.is_ready
    assert vfb.get_lines(0, vfb.total_lines) == lines
    vfb.close()


def test_salvar_converte_quebra_de_linha_e_aplica_trim(engine, tmp_path):
    path = tmp_path / "a.txt"
    path.write_bytes(b"a  \r\nb\t\r\nc\r\n")
    vfb = open_buffer(path)
    save(vfb, path, eol="\n", trim_trailing=True)
    assert path.read_bytes() == b"a\nb\nc\n"
    vfb.close()


def test_salvar_mistura_de_quebras_normaliza_para_a_escolhida(engine, tmp_path):
    path = tmp_path / "a.txt"
    path.write_bytes(SAMPLES["misto"])
    vfb = open_buffer(path)
    save(vfb, path, eol="\r\n")
    assert path.read_bytes() == b"a\r\nb\r\nc\r\n" * 9
    vfb.close()


def test_salvar_sem_quebra_final_remove_a_ultima(engine, tmp_path):
    path = tmp_path / "a.txt"
    path.write_bytes(b"a\nb\n")
    vfb = open_buffer(path)
    save(vfb, path, insert_final_newline=False)
    assert path.read_bytes() == b"a\nb"
    vfb.close()


def test_salvar_em_outro_caminho_reabre_o_novo_arquivo(engine, tmp_path):
    src, dst = tmp_path / "a.txt", tmp_path / "b.txt"
    src.write_bytes(SAMPLES["lf_final"])
    vfb = open_buffer(src)
    window = vfb.get_lines(0, 3)
    window[1] = "mudou"
    vfb.flush_widget_edits(window, 0, old_count=3)
    save(vfb, dst)
    assert src.read_bytes() == SAMPLES["lf_final"]
    assert vfb.get_lines(1, 2) == ["mudou"]
    vfb.close()


def test_salvar_em_outra_codificacao(engine, tmp_path):
    path = tmp_path / "a.txt"
    path.write_bytes("ação\nsegunda\n".encode())
    vfb = open_buffer(path)
    save(vfb, path, encoding="latin-1")
    assert path.read_bytes() == "ação\nsegunda\n".encode("latin-1")
    vfb.close()


def test_falha_ao_gravar_mantem_o_buffer_utilizavel(engine, tmp_path, monkeypatch):
    path = tmp_path / "a.txt"
    path.write_bytes(SAMPLES["lf_final"])
    vfb = open_buffer(path)

    def boom(*_a, **_k):
        raise PermissionError("negado")

    monkeypatch.setattr(large_file, "commit_temp", boom)
    with pytest.raises(PermissionError):
        save(vfb, path)
    window = vfb.get_lines(0, 2)
    window[0] = "editada"
    vfb.flush_widget_edits(window, 0, old_count=2)
    with pytest.raises(PermissionError):
        save(vfb, path)
    assert vfb.is_ready and vfb.get_lines(0, 2) == ["editada", "linha 1"]  # a edição sobrevive à falha
    assert [p.name for p in tmp_path.iterdir()] == ["a.txt"]  # o temporário não fica para trás
    vfb.close()


def test_arquivo_inexistente_reporta_erro(tmp_path):
    ready = threading.Event()
    vfb = VirtualFileBuffer(tmp_path / "nao_existe", "utf-8", "\n", lambda _n: ready.set())
    assert ready.wait(10)
    assert vfb.error and not vfb.is_ready
    vfb.close()


def test_fechar_durante_a_indexacao_nao_levanta(tmp_path, monkeypatch):
    path = tmp_path / "grande.txt"
    path.write_bytes(b"linha\n" * 200_000)
    monkeypatch.setattr(large_file, "_SCAN_BLOCK", 4096)
    monkeypatch.setattr(large_file, "_USE_NUMPY", False)
    vfb = VirtualFileBuffer(path, "utf-8", "\n", lambda _n: None)
    vfb.close()
    assert vfb._mm is None


def test_memoria_do_indice_cresce_pouco(tmp_path):
    path = tmp_path / "a.txt"
    path.write_bytes(b"x\n" * 100_000)
    vfb = open_buffer(path)
    assert len(vfb._marks) <= 100_000 // large_file.STRIDE + 2
    vfb.close()


@pytest.mark.parametrize("use_numpy", [True, False])
def test_configuracao_padrao_com_milhares_de_linhas(tmp_path, monkeypatch, use_numpy):
    if use_numpy:
        pytest.importorskip("numpy")
    monkeypatch.setattr(large_file, "_USE_NUMPY", use_numpy)
    raw = b"".join(b"%d:%s\n" % (i, b"z" * (i % 97)) for i in range(5000))
    path = tmp_path / "a.txt"
    path.write_bytes(raw)
    vfb = open_buffer(path)
    expected = reference_lines(raw)
    assert vfb.total_lines == len(expected)
    for start in (0, 1, 63, 64, 65, 2047, 2048, 4936, 4999):
        assert vfb.get_lines(start, start + 130) == expected[start : start + 130]
    vfb.close()
