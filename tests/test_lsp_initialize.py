"""Regressões do handshake LSP: initialize com erro, reinício e mensagens malformadas."""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

from src.lsp import client as lsp_client
from src.lsp.client import LSPClient


class _InlineTk:
    """Tk falso que executa ``after`` na hora, como se já estivesse na thread da UI."""

    def after(self, _ms, func=None, *args):
        if func is not None:
            func(*args)


def _client() -> LSPClient:
    return LSPClient("python", None, _InlineTk())


def test_initialize_com_erro_nao_levanta_excecao():
    c = _client()
    c._pre_init_queue.append({"method": "x", "params": {}})
    done = threading.Event()
    c.stop = lambda grace=1.0: done.set()  # type: ignore[method-assign]
    c._on_initialized(None)
    assert done.wait(2)
    assert not c._initialized
    assert c._pre_init_queue == []
    assert c._init_failures == 1


def test_initialize_sem_capabilities_valida():
    c = _client()
    c._on_initialized({"capabilities": None})
    assert c._initialized
    assert c._capabilities == {}
    assert not c.has_capability("hoverProvider")


def test_resposta_de_erro_chega_ao_callback_como_none():
    c = _client()
    recebido: list = []
    c._pending[7] = recebido.append
    c._dispatch({"id": 7, "error": {"code": -32603, "message": "falha"}})
    assert recebido == [None]


def test_callback_que_falha_nao_propaga():
    c = _client()

    def _ruim(_r):
        raise ValueError("boom")

    c._pending[1] = _ruim
    c._safe_dispatch({"id": 1, "result": {}})


def test_mensagem_malformada_nao_derruba_leitor():
    c = _client()
    c._safe_dispatch({"method": "textDocument/publishDiagnostics", "params": None})
    c._safe_dispatch({"method": "textDocument/publishDiagnostics",
                      "params": {"uri": "file:///a", "diagnostics": "lixo"}})
    c._safe_dispatch([1, 2, 3])


def test_request_desconhecido_do_servidor_recebe_erro():
    c = _client()
    enviados: list[dict] = []
    c._send = enviados.append  # type: ignore[method-assign]
    c._dispatch({"id": 9, "method": "workspace/codeLens/refresh"})
    assert enviados and enviados[0]["id"] == 9
    assert enviados[0]["error"]["code"] == -32601


def test_completion_com_items_invalido():
    assert LSPClient._parse_completion({"items": None}) == []
    assert LSPClient._parse_completion("x") == []


def test_did_change_durante_o_startup_atualiza_didopen_enfileirado():
    c = _client()
    p = Path("/tmp/a.py")
    c.did_open(p, "python", "antigo")
    c.did_change(p, "novo")
    assert c._pre_init_queue[0]["params"]["textDocument"]["text"] == "novo"


def test_did_close_durante_o_startup_remove_didopen_da_fila():
    c = _client()
    p = Path("/tmp/a.py")
    c.did_open(p, "python", "x")
    c.did_close(p)
    assert c._pre_init_queue == []
    assert not c._open_docs


def test_reinicio_limpa_estado_da_sessao_anterior(monkeypatch):
    c = _client()
    c._initialized = True
    c._capabilities = {"hoverProvider": True}
    c._open_docs["file:///a"] = 3
    monkeypatch.setattr(
        lsp_client, "_find_server",
        lambda _l: [sys.executable, "-c", "import time; time.sleep(30)"],
    )
    assert c.start()
    try:
        assert not c._initialized
        assert c._capabilities == {}
        assert not c._open_docs
    finally:
        c.stop(grace=0.2)


def test_desiste_apos_falhas_repetidas(monkeypatch):
    c = _client()
    c._init_failures = lsp_client._MAX_INIT_FAILURES
    monkeypatch.setattr(lsp_client, "_find_server", lambda _l: [sys.executable])
    assert c.start() is False
    time.sleep(0)
