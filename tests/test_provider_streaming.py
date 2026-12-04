"""Tratadores de linhas de streaming dos providers de IA (SSE e JSON por linha)."""

from __future__ import annotations

import json
import threading

from src.ia import providers as prov
from src.ia.providers import (
    _anthropic_line_handler,
    _ollama_line_handler,
    _openai_line_handler,
    _sse_text,
)


def sse(obj: dict) -> bytes:
    return b"data: " + json.dumps(obj).encode()


def test_sse_text_strips_prefix_and_ignores_done_and_blank():
    assert _sse_text(b'data: {"a": 1}\n') == '{"a": 1}'
    assert _sse_text(b'{"a": 1}') == '{"a": 1}'
    assert _sse_text(b"data: [DONE]") == ""
    assert _sse_text(b"   ") == ""


def test_sse_text_survives_invalid_utf8():
    assert "\ufffd" in _sse_text(b"data: \xff\xfe")


class TestOpenAI:
    def make(self):
        got, finish, calls = [], [""], {}
        acc: list[str] = []
        return acc, got, finish, calls, _openai_line_handler(acc, got.append, finish, calls)

    def test_text_chunks_and_finish_reason(self):
        acc, got, finish, _calls, on_line = self.make()
        on_line(sse({"choices": [{"delta": {"content": "Olá"}}]}))
        on_line(sse({"choices": [{"delta": {"content": " mundo"}, "finish_reason": "stop"}]}))
        on_line(b"data: [DONE]")
        assert got == ["Olá", " mundo"] and acc == got and finish == ["stop"]

    def test_tool_call_arguments_are_joined_by_index(self):
        _acc, _got, _finish, calls, on_line = self.make()
        on_line(sse({"choices": [{"delta": {"tool_calls": [
            {"index": 0, "id": "c1", "function": {"name": "ler", "arguments": '{"a"'}}]}}]}))
        on_line(sse({"choices": [{"delta": {"tool_calls": [
            {"index": 0, "function": {"arguments": ": 1}"}},
            {"index": 1, "id": "c2", "function": {"name": "gravar", "arguments": "{}"}}]}}]}))
        assert calls == {
            0: {"id": "c1", "name": "ler", "args": '{"a": 1}'},
            1: {"id": "c2", "name": "gravar", "args": "{}"},
        }

    def test_garbage_lines_are_ignored(self):
        acc, _got, _finish, _calls, on_line = self.make()
        for bad in (b"", b"data: {quebrado", b'data: {"choices": []}'):
            on_line(bad)
        assert acc == []


class TestAnthropic:
    def make(self):
        acc, got, events, blocks = [], [], [], {}
        return acc, got, events, blocks, _anthropic_line_handler(acc, got.append, events, blocks)

    def test_text_deltas_and_event_buffer(self):
        acc, got, events, _blocks, on_line = self.make()
        on_line(sse({"type": "content_block_start", "index": 0, "content_block": {"type": "text"}}))
        on_line(sse({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Oi"}}))
        on_line(sse({"type": "message_delta", "delta": {"stop_reason": "end_turn"}}))
        assert got == ["Oi"] and acc == ["Oi"]
        assert [e["type"] for e in events] == ["content_block_start", "content_block_delta", "message_delta"]

    def test_tool_use_json_is_accumulated_on_the_block(self):
        _acc, _got, _events, blocks, on_line = self.make()
        on_line(sse({"type": "content_block_start", "index": 1,
                     "content_block": {"type": "tool_use", "name": "ler"}}))
        for part in ('{"path"', ': "a.py"}'):
            on_line(sse({"type": "content_block_delta", "index": 1,
                         "delta": {"type": "input_json_delta", "partial_json": part}}))
        assert blocks[1]["_json_acc"] == '{"path": "a.py"}' and blocks[1]["name"] == "ler"

    def test_delta_without_a_start_event_still_creates_the_block(self):
        _acc, _got, _events, blocks, on_line = self.make()
        on_line(sse({"type": "content_block_delta", "index": 3,
                     "delta": {"type": "input_json_delta", "partial_json": "{}"}}))
        assert blocks[3]["_json_acc"] == "{}"


class TestOllama:
    def test_chunks_done_reason_and_tool_calls(self):
        acc, got, done, tools = [], [], [""], []
        on_line = _ollama_line_handler(acc, got.append, done, tools)
        on_line(json.dumps({"message": {"content": "Oi"}}).encode())
        on_line(json.dumps({"message": {"tool_calls": [{"function": {"name": "x"}}]}}).encode())
        on_line(json.dumps({"message": {"content": ""}, "done": True, "done_reason": "stop"}).encode())
        on_line(b"")
        on_line(b"nao-e-json")
        assert got == ["Oi"] and done == ["stop"] and tools == [{"function": {"name": "x"}}]


# Laço de chamadas de ferramenta

def _stream_script(rounds):
    """_post_stream falso: cada rodada entrega as linhas SSE da lista correspondente."""
    sent = []

    def fake(url, payload, headers, on_line, cancelled):
        sent.append({"url": url, "payload": payload, "headers": headers})
        for line in rounds[len(sent) - 1]:
            on_line(line)

    return fake, sent


def _text(chunk, reason=None):
    choice = {"delta": {"content": chunk}}
    if reason:
        choice["finish_reason"] = reason
    return sse({"choices": [choice]})


def _tool_round(name, args):
    return [
        sse({"choices": [{"delta": {"tool_calls": [
            {"index": 0, "id": "c1", "function": {"name": name, "arguments": args}}]}}]}),
        sse({"choices": [{"delta": {}, "finish_reason": "tool_calls"}]}),
    ]


def test_with_tool_results_builds_assistant_and_tool_messages():
    calls = {1: {"id": "b", "name": "g", "args": "{}"}, 0: {"id": "a", "name": "f", "args": '{"x": 1}'}}
    seen = []
    out = prov._with_tool_results([{"role": "user", "content": "oi"}], calls,
                                  lambda name, args: seen.append((name, args)) or "ok")
    assert seen == [("f", {"x": 1}), ("g", {})]  # ordem por índice
    assert [m["role"] for m in out] == ["user", "assistant", "tool", "tool"]
    assert out[1]["tool_calls"][0]["function"] == {"name": "f", "arguments": '{"x": 1}'}
    assert out[2] == {"role": "tool", "tool_call_id": "a", "content": "ok"}


def test_with_tool_results_tolerates_malformed_arguments():
    seen = []
    prov._with_tool_results([], {0: {"id": "a", "name": "f", "args": "{quebrado"}},
                            lambda n, a: seen.append(a) or "")
    assert seen == [{}]


def test_loop_returns_text_without_tools(monkeypatch):
    fake, sent = _stream_script([[_text("Olá "), _text("mundo", "stop")]])
    monkeypatch.setattr(prov, "_post_stream", fake)
    chunks, errors = [], []
    text = prov._openai_chat_loop("https://x/v1", {"A": "b"}, {"model": "m", "max_tokens": 5},
                                  [{"role": "user", "content": "oi"}], chunks.append, errors.append,
                                  threading.Event())
    assert text == "Olá mundo" and chunks == ["Olá ", "mundo"] and errors == []
    payload = sent[0]["payload"]
    assert payload["stream"] is True and payload["model"] == "m" and "tools" not in payload


def test_loop_runs_tools_and_continues_until_the_model_stops(monkeypatch):
    fake, sent = _stream_script([_tool_round("ler", '{"p": "a"}'), [_text("pronto", "stop")]])
    monkeypatch.setattr(prov, "_post_stream", fake)
    ran = []
    text = prov._openai_chat_loop("https://x", {}, {}, [{"role": "user", "content": "oi"}], lambda c: None,
                                  lambda e: None, threading.Event(),
                                  on_tool_call=lambda n, a: ran.append((n, a)) or "conteúdo",
                                  tools_schema=[{"type": "function"}])
    assert text == "pronto" and ran == [("ler", {"p": "a"})] and len(sent) == 2
    assert sent[0]["payload"]["tools"] == [{"type": "function"}] and sent[0]["payload"]["tool_choice"] == "auto"
    roles = [m["role"] for m in sent[1]["payload"]["messages"]]
    assert roles == ["user", "assistant", "tool"]


def test_loop_without_tool_handler_ignores_tool_requests(monkeypatch):
    fake, sent = _stream_script([_tool_round("ler", "{}")])
    monkeypatch.setattr(prov, "_post_stream", fake)
    text = prov._openai_chat_loop("https://x", {}, {}, [], lambda c: None, lambda e: None, threading.Event())
    assert text == "" and len(sent) == 1


def test_loop_gives_up_after_the_round_limit(monkeypatch):
    rounds = [_tool_round("ler", "{}")] * (prov._MAX_TOOL_ROUNDS + 5)
    fake, sent = _stream_script(rounds)
    monkeypatch.setattr(prov, "_post_stream", fake)
    prov._openai_chat_loop("https://x", {}, {}, [], lambda c: None, lambda e: None, threading.Event(),
                           on_tool_call=lambda n, a: "ok", tools_schema=[{}])
    assert len(sent) == prov._MAX_TOOL_ROUNDS


def test_loop_reports_connection_errors_and_returns_none(monkeypatch):
    def boom(*_a, **_k):
        raise OSError("recusada")

    monkeypatch.setattr(prov, "_post_stream", boom)
    errors = []
    out = prov._openai_chat_loop("https://x", {}, {}, [], lambda c: None, errors.append, threading.Event(),
                                 describe_error=lambda e: f"sem servidor: {e}")
    assert out is None and errors == ["sem servidor: recusada"]


def test_loop_does_not_start_when_already_cancelled(monkeypatch):
    fake, sent = _stream_script([[_text("x")]])
    monkeypatch.setattr(prov, "_post_stream", fake)
    cancelled = threading.Event()
    cancelled.set()
    assert prov._openai_chat_loop("https://x", {}, {}, [], lambda c: None, lambda e: None, cancelled) == ""
    assert sent == []


class TestGemini:
    def test_text_parts_are_streamed_and_bad_lines_ignored(self):
        acc, got = [], []
        on_line = prov._gemini_line_handler(acc, got.append)
        on_line(sse({"candidates": [{"content": {"parts": [{"text": "Oi "}]}}]}))
        on_line(sse({"candidates": [{"content": {"parts": [{"text": "lá"}]}}]}))
        for bad in (b"", b"data: [DONE]", b"data: {quebrado", sse({"candidates": []}), sse({"candidates": [{}]})):
            on_line(bad)
        assert got == ["Oi ", "lá"] and acc == got
