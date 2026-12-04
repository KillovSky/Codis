"""Enquadramento por Content-Length compartilhado pelo LSP e pelo DAP."""

from __future__ import annotations

import json

import pytest

from src.lsp.framing import FrameDecoder, MessageTooLarge, encode_frame


def frame(obj) -> bytes:
    return encode_frame(obj)


def test_encode_frame_header_matches_utf8_byte_length():
    raw = frame({"texto": "ação"})
    header, _, body = raw.partition(b"\r\n\r\n")
    assert header == f"Content-Length: {len(body)}".encode()
    assert json.loads(body.decode("utf-8")) == {"texto": "ação"}
    assert len(body) > len('{"texto": "ação"}')  # bytes, não caracteres


def test_decoder_returns_complete_messages():
    dec = FrameDecoder()
    assert dec.feed(frame({"a": 1}) + frame({"b": 2})) == [{"a": 1}, {"b": 2}]


def test_decoder_reassembles_messages_split_at_any_byte():
    data = frame({"id": 1, "r": "x" * 50}) + frame({"id": 2})
    for cut in range(1, len(data)):
        dec = FrameDecoder()
        got = dec.feed(data[:cut]) + dec.feed(data[cut:])
        assert got == [{"id": 1, "r": "x" * 50}, {"id": 2}], cut


def test_decoder_waits_for_the_rest_of_a_body():
    dec = FrameDecoder()
    raw = frame({"k": "v"})
    assert dec.feed(raw[:-2]) == []
    assert dec.feed(raw[-2:]) == [{"k": "v"}]


def test_header_without_content_length_is_skipped():
    dec = FrameDecoder()
    assert dec.feed(b"X-Outro: 1\r\n\r\n" + frame({"ok": True})) == [{"ok": True}]


def test_header_name_is_case_insensitive():
    body = b'{"n": 1}'
    assert FrameDecoder().feed(b"content-length: %d\r\n\r\n%s" % (len(body), body)) == [{"n": 1}]


def test_extra_headers_before_content_length_are_accepted():
    body = b"{}"
    raw = b"Content-Type: application/vscode-jsonrpc\r\nContent-Length: 2\r\n\r\n" + body
    assert FrameDecoder().feed(raw) == [{}]


def test_invalid_json_body_is_dropped_and_stream_continues():
    bad = b"Content-Length: 5\r\n\r\n{nao}"
    assert FrameDecoder().feed(bad + frame({"depois": 1})) == [{"depois": 1}]


def test_oversized_message_raises():
    with pytest.raises(MessageTooLarge) as err:
        FrameDecoder(max_bytes=10).feed(b"Content-Length: 11\r\n\r\n")
    assert err.value.length == 11


def test_message_exactly_at_the_limit_is_accepted():
    body = b'{"a":1}'
    assert FrameDecoder(max_bytes=len(body)).feed(b"Content-Length: %d\r\n\r\n%s" % (len(body), body)) == [{"a": 1}]
