"""Utilitários da tela inicial: codificação, geradores e hexdump."""

import base64
import json
import string
import time
import uuid

import pytest

from src import toolbox as tb


def test_base64_round_trip_and_tolerant_decoding():
    assert tb.b64_encode("olá") == "b2zDoQ=="
    assert tb.b64_decode("b2zD\noQ") == "olá"  # sem padding e com quebra de linha


def test_base64_url_safe_uses_dash_and_underscore():
    assert tb.b64_encode("???>>>", urlsafe=True) == "Pz8_Pj4-"
    assert tb.b64_decode("Pz8_Pj4-", urlsafe=True) == "???>>>"


def test_invalid_base64_raises_conversion_error():
    with pytest.raises(tb.ConversionError):
        tb.b64_decode("@@@@")


def test_url_and_html_round_trip():
    assert tb.url_encode("a b&c/é") == "a%20b%26c%2F%C3%A9"
    assert tb.url_decode("a%20b%26c%2F%C3%A9") == "a b&c/é"
    assert tb.html_escape("<a href='x'>&</a>") == "&lt;a href=&#x27;x&#x27;&gt;&amp;&lt;/a&gt;"
    assert tb.html_unescape("&lt;p&gt; &amp; &#39;") == "<p> & '"


def test_hex_round_trip_and_errors():
    assert tb.hex_encode("Aé") == "41 c3 a9"
    assert tb.hex_decode("0x41 c3:a9") == "Aé"
    with pytest.raises(tb.ConversionError):
        tb.hex_decode("abc")
    with pytest.raises(tb.ConversionError):
        tb.hex_decode("zz")


def test_hashes_match_known_vectors():
    result = tb.hash_all(b"abc")
    assert result["md5"] == "900150983cd24fb0d6963f7d28e17f72"
    assert result["sha1"] == "a9993e364706816aba3e25717850c26c9cd0d89d"
    assert result["sha256"].startswith("ba7816bf8f01cfea")


def _jwt(payload: dict) -> str:
    def part(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()

    return f"{part({'alg': 'HS256'})}.{part(payload)}.assinatura"


def test_jwt_decode_shows_claims_and_expiry():
    text = tb.jwt_decode(_jwt({"sub": "ana", "exp": int(time.time()) - 60}))
    assert '"sub": "ana"' in text and "expirado" in text and "não foi verificada" in text
    assert "dentro da validade" in tb.jwt_decode(_jwt({"exp": int(time.time()) + 3600}))


def test_jwt_rejects_garbage():
    for bad in ("abc", "a.b", "a.b.c"):
        with pytest.raises(tb.ConversionError):
            tb.jwt_decode(bad)


def test_convert_dispatches_by_name_and_rejects_unknown():
    assert tb.convert("Base64 - codificar", "a") == "YQ=="
    assert set(tb.OPERATIONS) >= {"JWT - decodificar", "Hashes (MD5, SHA, BLAKE2)"}
    with pytest.raises(tb.ConversionError):
        tb.convert("nada", "a")


def test_uuid4_and_uuid7_are_valid_and_v7_is_time_ordered():
    assert uuid.UUID(tb.uuid4()).version == 4
    a, b = uuid.UUID(tb.uuid7(1_000)), uuid.UUID(tb.uuid7(2_000))
    assert a.version == b.version == 7 and a.variant == uuid.RFC_4122
    assert a.int < b.int
    assert a.int >> 80 == 1_000


def test_password_has_requested_length_and_every_group():
    for _ in range(50):
        pwd = tb.generate_password(12)
        assert len(pwd) == 12
        assert any(c in string.ascii_lowercase for c in pwd)
        assert any(c in string.ascii_uppercase for c in pwd)
        assert any(c in string.digits for c in pwd)
        assert any(c not in string.ascii_letters + string.digits for c in pwd)
        assert not set(pwd) & set("Il1O0o")


def test_password_respects_group_selection_and_validates():
    assert tb.generate_password(30, upper=False, symbols=False, digits=False).islower()
    with pytest.raises(ValueError):
        tb.generate_password(10, lower=False, upper=False, digits=False, symbols=False)
    with pytest.raises(ValueError):
        tb.generate_password(2)


def test_lorem_is_deterministic_and_has_the_requested_shape():
    text = tb.lorem_ipsum(3, 2)
    assert text == tb.lorem_ipsum(3, 2)
    paragraphs = text.split("\n\n")
    assert len(paragraphs) == 3 and all(p.count(".") == 2 for p in paragraphs)


def test_timestamp_conversion_handles_seconds_and_milliseconds():
    assert tb.timestamp_to_iso(0) == "1970-01-01 00:00:00 UTC"
    assert tb.timestamp_to_iso(1_700_000_000_000) == tb.timestamp_to_iso(1_700_000_000)
    assert tb.parse_timestamp("2026-11-23 00:00:00") == tb.parse_timestamp("2026-11-23T00:00:00Z")
    assert "1700000000" in tb.describe_timestamp("1700000000")
    with pytest.raises(tb.ConversionError):
        tb.parse_timestamp("ontem")


def test_hexdump_format():
    lines = tb.hexdump_lines(b"Hello, Codis!!\x00\xff", base=0x10)
    assert lines == ["00000010  48 65 6c 6c 6f 2c 20 43 6f 64 69 73 21 21 00 ff  |Hello, Codis!!..|"]
    assert tb.hexdump_lines(b"AB")[0].endswith("|AB|")
    assert tb.hexdump_lines(b"") == []


def test_find_bytes_crosses_chunk_boundaries(tmp_path):
    f = tmp_path / "x.bin"
    f.write_bytes(b"a" * 10 + b"NEEDLE" + b"b" * 10)
    assert tb.find_bytes(str(f), b"NEEDLE", chunk=7) == 10
    assert tb.find_bytes(str(f), b"NEEDLE", start=11, chunk=7) == -1
    assert tb.find_bytes(str(f), b"absent") == -1


def test_search_bytes_parsing():
    assert tb.parse_search_bytes("de ad", as_hex=True) == b"\xde\xad"
    assert tb.parse_search_bytes("é", as_hex=False) == "é".encode()
    with pytest.raises(tb.ConversionError):
        tb.parse_search_bytes("xyz", as_hex=True)
