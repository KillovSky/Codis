"""Terminal Python interno: backend dentro do processo, comandos e aviso de risco."""

from __future__ import annotations

import sys
import time

import pytest

from src.terminal import internal
from src.terminal.internal import (
    WARNING_KEY,
    InternalPythonBackend,
    acknowledge,
    build_namespace,
    make_banner,
    needs_warning,
    run_on_ui,
)
from src.terminal.session import TerminalSession
from src.terminal.shells import (
    INTERNAL_PYTHON_ARGV0,
    cd_command,
    echo_command,
    run_file_command,
    shell_kind,
)


class _Cfg:
    def __init__(self, **data):
        self.data = dict(data)
        self.saved = 0

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value

    def save(self):
        self.saved += 1


def _drain(backend, wait=0.5):
    time.sleep(wait)
    out = b""
    while not backend._out.empty():
        out += backend._out.get_nowait()
    return out.decode()


def _wait_for(backend, text, timeout=5.0):
    end = time.monotonic() + timeout
    seen = ""
    while time.monotonic() < end:
        seen += _drain(backend, 0.05)
        if text in seen:
            return seen
    raise AssertionError(f"{text!r} não apareceu; saída: {seen!r}")


@pytest.fixture
def backend():
    b = InternalPythonBackend(build_namespace(app="APP", cwd="/tmp"), make_banner("T", "dica"))
    yield b
    b.terminate()


# --- comandos de shell -------------------------------------------------------------


def test_shell_kind_do_terminal_interno():
    assert shell_kind(INTERNAL_PYTHON_ARGV0) == "python"


def test_comandos_python_citam_com_repr():
    evil = "/tmp/a'b\"c\\d"
    assert cd_command("python", evil) == f"cd({evil!r})"
    assert run_file_command("python", "python", "/x/a.py") == "run_file('/x/a.py')"
    assert echo_command("python", "oi 'x'") == f"print({'oi ' + chr(39) + 'x' + chr(39)!r})"


def test_run_file_python_recusa_outras_linguagens():
    cmd = run_file_command("python", "node", "/x/a.js")
    assert cmd.startswith("print(") and "run_file" not in cmd


# --- aviso de risco ------------------------------------------------------------------


def test_aviso_ligado_por_padrao():
    assert needs_warning(_Cfg()) is True


def test_aceitar_sem_marcar_nao_desliga_o_aviso():
    cfg = _Cfg()
    acknowledge(cfg, dont_show_again=False)
    assert needs_warning(cfg) is True
    assert cfg.saved == 0


def test_marcar_nao_mostrar_desliga_e_salva():
    cfg = _Cfg()
    acknowledge(cfg, dont_show_again=True)
    assert cfg.data[WARNING_KEY] is False
    assert needs_warning(cfg) is False
    assert cfg.saved == 1


def test_config_padrao_tem_a_chave_do_aviso():
    from src.constants import DEFAULT_CONFIG

    assert DEFAULT_CONFIG[WARNING_KEY] is True


# --- backend ---------------------------------------------------------------------------


def test_banner_e_prompt_iniciais(backend):
    out = _drain(backend)
    assert out.startswith("T\r\nPython ")
    assert out.endswith(">>> ")


def test_expressao_e_acesso_aos_objetos_vivos(backend):
    _drain(backend)
    backend.write(b"app\n")
    assert "'APP'" in _wait_for(backend, ">>> ")


def test_bloco_multilinha_usa_prompt_de_continuacao(backend):
    _drain(backend)
    for line in (b"for i in range(2):\n", b"    print(i)\n", b"\n"):
        backend.write(line)
    out = _wait_for(backend, "1\r\n>>> ")
    assert "... " in out and "0\r\n" in out


def test_erro_vira_traceback_e_o_repl_continua(backend):
    _drain(backend)
    backend.write(b"1/0\n")
    assert "ZeroDivisionError" in _wait_for(backend, ">>> ")
    backend.write(b"2+2\n")
    assert "4" in _wait_for(backend, ">>> ")


def test_exit_nao_encerra_o_processo(backend):
    _drain(backend)
    backend.write(b"exit()\n")
    assert "SystemExit ignorado" in _wait_for(backend, ">>> ")
    assert backend.alive


def test_input_nao_trava(backend):
    _drain(backend)
    backend.write(b"input()\n")
    assert "EOFError" in _wait_for(backend, ">>> ")


def test_stdout_e_restaurado_apos_executar(backend):
    _drain(backend)
    original = (sys.stdout, sys.stderr, sys.stdin)
    backend.write(b"print('x')\n")
    _wait_for(backend, ">>> ")
    assert (sys.stdout, sys.stderr, sys.stdin) == original


def test_ctrl_c_interrompe_laco_infinito(backend):
    _drain(backend)
    backend.write(b"while True: pass\n\n")
    time.sleep(0.4)
    backend.interrupt()
    assert "KeyboardInterrupt" in _wait_for(backend, ">>> ")
    backend.write(b"'vivo'\n")
    assert "'vivo'" in _wait_for(backend, ">>> ")


def test_ctrl_c_sem_execucao_descarta_entrada_pendente(backend):
    _drain(backend)
    backend.write(b"x = (1,\n")
    _wait_for(backend, "... ")
    backend.interrupt()
    _wait_for(backend, ">>> ")
    backend.write(b"2+2\n")
    assert "4" in _wait_for(backend, ">>> ")


def test_terminate_encerra_laco_e_leitura(backend):
    _drain(backend)
    backend.write(b"while True: pass\n\n")
    time.sleep(0.3)
    backend.terminate()
    deadline = time.monotonic() + 5
    while backend.alive and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not backend.alive
    while backend.read():
        pass


def test_escrita_depois_de_fechar_e_ignorada(backend):
    backend.terminate()
    backend.write(b"1\n")


# --- atalhos do namespace --------------------------------------------------------------


def test_cd_altera_so_a_variavel_cwd(tmp_path):
    ns = build_namespace(cwd="/")
    import os

    before = os.getcwd()
    ns["cd"](tmp_path)
    assert ns["cwd"] == str(tmp_path.resolve())
    assert os.getcwd() == before


def test_cd_diretorio_inexistente_nao_muda(tmp_path, capsys):
    ns = build_namespace(cwd="/")
    ns["cd"](tmp_path / "nao-existe")
    assert ns["cwd"] == "/"
    assert "inexistente" in capsys.readouterr().out


def test_run_file_executa_como_main_e_restaura_argv(tmp_path):
    script = tmp_path / "s.py"
    script.write_text("import sys, pathlib\npathlib.Path(sys.argv[0]).with_suffix('.ok').write_text(__name__)\n")
    ns = build_namespace()
    argv = list(sys.argv)
    ns["run_file"](script)
    assert (tmp_path / "s.ok").read_text() == "__main__"
    assert sys.argv == argv


def test_reload_e_modules():
    ns = build_namespace()
    assert "src.terminal.internal" in ns["modules"]()
    ns["reload"]("src.terminal.shells")
    ns["reload"](sys.modules["src.terminal.shells"])


def test_run_on_ui_sem_raiz_chama_direto():
    assert run_on_ui(None, lambda a, b=1: a + b, 2, b=3) == 5


class _FakeRoot:
    """Raiz falsa: executa os jobs numa thread própria, como o laço do Tk faria."""

    def after(self, _ms, fn):
        import threading

        threading.Thread(target=fn, daemon=True).start()


def test_run_on_ui_de_outra_thread_devolve_resultado_e_excecao():
    import threading

    result: dict = {}

    def worker():
        result["ok"] = run_on_ui(_FakeRoot(), lambda: 42)
        try:
            run_on_ui(_FakeRoot(), lambda: 1 / 0)
        except ZeroDivisionError:
            result["err"] = True

    t = threading.Thread(target=worker)
    t.start()
    t.join(5)
    assert result == {"ok": 42, "err": True}


# --- integração com a sessão do terminal -------------------------------------------------


def test_sessao_com_backend_interno_ecoa_e_responde():
    ns = build_namespace(cwd="/tmp")
    session = TerminalSession(
        "Python interno", [INTERNAL_PYTHON_ARGV0], "/tmp", 24, 80,
        backend=InternalPythonBackend(ns, "banner\n"),
    )
    try:
        end = time.monotonic() + 5
        while time.monotonic() < end and ">>>" not in session.screen.text():
            session.pump()
            time.sleep(0.05)
        session.type_input(b"6*7\r")
        while time.monotonic() < end and "42" not in session.screen.text():
            session.pump()
            time.sleep(0.05)
        screen = session.screen.text()
        assert ">>> 6*7" in screen
        assert "\n42" in screen
    finally:
        session.terminate()


def test_modulo_nao_importa_tkinter():
    import ast
    from pathlib import Path

    tree = ast.parse(Path(internal.__file__).read_text(encoding="utf-8"))
    imported = {
        (n.module if isinstance(n, ast.ImportFrom) else a.name).split(".")[0]
        for n in ast.walk(tree)
        if isinstance(n, (ast.Import, ast.ImportFrom))
        for a in (n.names if isinstance(n, ast.Import) else [n])
        if not (isinstance(n, ast.ImportFrom) and n.level)
    }
    assert "tkinter" not in imported
