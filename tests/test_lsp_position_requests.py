"""Pedidos LSP sobre posição: capability, servidor parado e parsing do resultado."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.lsp.client import LSPClient

CASES = [
    ("goto_definition", "textDocument/definition", None),
    ("goto_declaration", "textDocument/declaration", "declarationProvider"),
    ("goto_type_definition", "textDocument/typeDefinition", "typeDefinitionProvider"),
    ("goto_implementation", "textDocument/implementation", "implementationProvider"),
    ("document_highlight", "textDocument/documentHighlight", "documentHighlightProvider"),
    ("prepare_call_hierarchy", "textDocument/prepareCallHierarchy", "callHierarchyProvider"),
    ("prepare_type_hierarchy", "textDocument/prepareTypeHierarchy", "typeHierarchyProvider"),
]


def make_client(running: bool, caps: dict | None = None) -> LSPClient:
    client = LSPClient("python", None, MagicMock())
    client._capabilities = caps or {}
    client._request = MagicMock()
    type(client).running = property(lambda self: running)
    return client


@pytest.fixture(autouse=True)
def restore_running_property():
    original = LSPClient.__dict__["running"]
    yield
    LSPClient.running = original


@pytest.mark.parametrize(("name", "method", "capability"), CASES)
def test_stopped_server_answers_empty_without_sending(name, method, capability):
    client = make_client(running=False, caps={capability: True} if capability else {})
    got: list = []
    getattr(client, name)(Path("/tmp/a.py"), 3, 4, got.append)
    assert got == [[]]
    client._request.assert_not_called()


@pytest.mark.parametrize(("name", "method", "capability"), [c for c in CASES if c[2]])
def test_missing_capability_answers_empty_without_sending(name, method, capability):
    client = make_client(running=True, caps={})
    got: list = []
    getattr(client, name)(Path("/tmp/a.py"), 3, 4, got.append)
    assert got == [[]]
    client._request.assert_not_called()


@pytest.mark.parametrize(("name", "method", "capability"), CASES)
def test_request_carries_method_uri_and_position(name, method, capability):
    client = make_client(running=True, caps={capability: True} if capability else {})
    getattr(client, name)(Path("/tmp/a.py"), 3, 4, lambda _r: None)
    sent_method, params, _cb = client._request.call_args.args
    assert sent_method == method
    assert params["position"] == {"line": 3, "character": 4}
    assert params["textDocument"]["uri"].endswith("/tmp/a.py")


def test_empty_server_result_becomes_empty_list():
    client = make_client(running=True, caps={"callHierarchyProvider": True})
    got: list = []
    client.prepare_call_hierarchy(Path("/tmp/a.py"), 0, 0, got.append)
    client._request.call_args.args[2](None)
    assert got == [[]]


def test_locations_result_is_parsed():
    client = make_client(running=True)
    got: list = []
    client.goto_definition(Path("/tmp/a.py"), 0, 0, got.append)
    client._request.call_args.args[2](
        {
            "uri": "file:///tmp/b.py",
            "range": {"start": {"line": 1, "character": 2}, "end": {"line": 1, "character": 5}},
        }
    )
    assert len(got[0]) == 1
