"""Interpretação de edições LSP: ordenação, colunas UTF-16 e formatos de WorkspaceEdit."""

from __future__ import annotations

from src.lsp import edits as le
from src.lsp.protocol import Position, Range, TextEdit, WorkspaceEdit


def _d(sl, sc, el, ec, text):
    return {"range": {"start": {"line": sl, "character": sc}, "end": {"line": el, "character": ec}}, "newText": text}


def test_fields_from_dict_and_object():
    assert le.edit_fields(_d(1, 2, 3, 4, "x")) == (1, 2, 3, 4, "x")
    obj = TextEdit(Range(Position(1, 2), Position(3, 4)), "x")
    assert le.edit_fields(obj) == (1, 2, 3, 4, "x")


def test_missing_range_defaults_to_zero():
    assert le.edit_fields({"newText": "t"}) == (0, 0, 0, 0, "t")


def test_edits_on_the_same_line_are_applied_right_to_left():
    ordered = le.sort_for_apply([_d(0, 1, 0, 2, "a"), _d(0, 10, 0, 11, "c"), _d(0, 5, 0, 6, "b")])
    assert [e[1] for e in ordered] == [10, 5, 1]


def test_later_lines_come_first():
    ordered = le.sort_for_apply([_d(0, 0, 0, 1, "a"), _d(7, 0, 7, 1, "z"), _d(3, 4, 3, 5, "m")])
    assert [e[0] for e in ordered] == [7, 3, 0]


def test_applying_in_sorted_order_gives_the_expected_text():
    text = "foo(foo)"
    for _sl, sc, _el, ec, new in le.sort_for_apply([_d(0, 0, 0, 3, "bar"), _d(0, 4, 0, 7, "bar")]):
        text = text[:sc] + new + text[ec:]
    assert text == "bar(bar)"


def test_utf16_columns_account_for_astral_characters():
    line = "a\U0001f600b"  # emoji vale 2 unidades UTF-16
    assert le.utf16_to_index(line, 0) == 0
    assert le.utf16_to_index(line, 1) == 1
    assert le.utf16_to_index(line, 3) == 2
    assert le.utf16_to_index(line, 4) == 3
    assert le.utf16_to_index(line, 99) == len(line)
    assert le.utf16_to_index("sem emoji", 4) == 4
    assert le.utf16_to_index("x", -3) == 0


def test_normalize_changes_dict():
    got = le.normalize_workspace_edit({"changes": {"file:///a.py": [_d(0, 0, 0, 1, "x")]}})
    assert list(got) == ["file:///a.py"] and len(got["file:///a.py"]) == 1


def test_normalize_document_changes_skips_file_operations():
    got = le.normalize_workspace_edit(
        {
            "documentChanges": [
                {"textDocument": {"uri": "file:///a.py", "version": 1}, "edits": [_d(0, 0, 0, 1, "x")]},
                {"kind": "rename", "oldUri": "file:///a.py", "newUri": "file:///b.py"},
                {"kind": "create", "uri": "file:///c.py"},
                {"textDocument": {"uri": "file:///d.py"}, "edits": [_d(1, 0, 1, 1, "y")]},
            ]
        }
    )
    assert sorted(got) == ["file:///a.py", "file:///d.py"]


def test_normalize_merges_both_forms_for_the_same_file():
    got = le.normalize_workspace_edit(
        {
            "changes": {"file:///a.py": [_d(0, 0, 0, 1, "x")]},
            "documentChanges": [{"textDocument": {"uri": "file:///a.py"}, "edits": [_d(1, 0, 1, 1, "y")]}],
        }
    )
    assert len(got["file:///a.py"]) == 2


def test_normalize_protocol_object():
    obj = WorkspaceEdit(
        changes={"file:///a.py": [TextEdit(Range(Position(0, 0), Position(0, 1)), "x")]},
        document_changes=[{"textDocument": {"uri": "file:///b.py"}, "edits": [_d(0, 0, 0, 1, "y")]}],
    )
    assert sorted(le.normalize_workspace_edit(obj)) == ["file:///a.py", "file:///b.py"]


def test_normalize_empty_and_garbage():
    assert le.normalize_workspace_edit(None) == {}
    assert le.normalize_workspace_edit({}) == {}
    assert le.normalize_workspace_edit({"changes": "lixo", "documentChanges": "lixo"}) == {}
    assert le.normalize_workspace_edit({"changes": {"": [_d(0, 0, 0, 0, "x")], "file:///a.py": []}}) == {}
