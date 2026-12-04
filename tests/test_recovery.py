"""Recuperação de edições não salvas: gravação, limpeza, sessões órfãs e conflitos com o disco."""

from __future__ import annotations

import json
import os
import time

import pytest

from src import recovery as rc


def _store(tmp_path, pid=1001, clock=None, alive=lambda _p: False):
    store = rc.RecoveryStore(tmp_path / "recovery", pid=pid, clock=clock or time.time, alive=alive)
    store.begin("1.1.0")
    return store


def _snap(key="a.py", text="x = 1\n", **kw):
    return rc.Snapshot(key=key, title=kw.pop("title", key), text=text, **kw)


def test_sync_writes_only_what_changed(tmp_path):
    store = _store(tmp_path)
    assert store.sync([_snap("a.py", "1"), _snap("b.py", "2")]) == 2
    assert store.sync([_snap("a.py", "1"), _snap("b.py", "2")]) == 0
    assert store.sync([_snap("a.py", "1"), _snap("b.py", "22")]) == 1


def test_entries_that_are_no_longer_pending_are_removed(tmp_path):
    store = _store(tmp_path)
    store.sync([_snap("a.py"), _snap("b.py")])
    store.sync([_snap("a.py")])
    entries = [p for p in store.session_dir.glob("*.json") if p.name != rc.SESSION_FILE]
    assert len(entries) == 1


def test_a_clean_exit_leaves_nothing_behind(tmp_path):
    store = _store(tmp_path)
    store.sync([_snap()])
    store.end()
    assert not store.session_dir.exists()
    assert store.sync([_snap()]) == 0  # depois de encerrar não grava mais


def test_a_dead_session_is_offered_for_recovery(tmp_path):
    crashed = _store(tmp_path, pid=2002)
    crashed.sync([_snap("a.py", "novo texto", title="a.py", path="/p/a.py"), _snap("untitled:1", "rascunho", title="Sem título")])
    fresh = rc.RecoveryStore(tmp_path / "recovery", pid=3003, alive=lambda _p: False)
    (orphan,) = fresh.orphans()
    assert {s.key: s.text for s in orphan.snapshots} == {"a.py": "novo texto", "untitled:1": "rascunho"}
    assert orphan.session_id.startswith("2002-")


def test_a_running_instance_is_left_alone(tmp_path):
    other = _store(tmp_path, pid=2002)
    other.sync([_snap()])
    fresh = rc.RecoveryStore(tmp_path / "recovery", pid=3003, alive=lambda pid: pid == 2002)
    assert fresh.orphans() == []
    assert other.session_dir.exists()


def test_own_session_is_never_an_orphan(tmp_path):
    store = _store(tmp_path, pid=2002)
    store.sync([_snap()])
    assert store.orphans() == []


def test_empty_and_corrupt_sessions_are_cleaned_up(tmp_path):
    root = tmp_path / "recovery"
    empty = _store(tmp_path, pid=1)
    broken = root / "9-9"
    broken.mkdir(parents=True)
    (broken / rc.SESSION_FILE).write_text("{ não é json")
    fresh = rc.RecoveryStore(root, pid=3003, alive=lambda _p: False)
    assert fresh.orphans() == []
    assert not empty.session_dir.exists() and not broken.exists()


def test_corrupt_entry_is_skipped_but_good_ones_survive(tmp_path):
    crashed = _store(tmp_path, pid=2002)
    crashed.sync([_snap("a.py", "ok"), _snap("b.py", "ok2")])
    victim = sorted(p for p in crashed.session_dir.glob("*.json") if p.name != rc.SESSION_FILE)[0]
    victim.write_text("{truncado")
    fresh = rc.RecoveryStore(tmp_path / "recovery", pid=3003, alive=lambda _p: False)
    (orphan,) = fresh.orphans()
    assert len(orphan.snapshots) == 1


def test_old_sessions_are_dropped(tmp_path):
    now = [1_000_000_000.0]
    crashed = _store(tmp_path, pid=2002, clock=lambda: now[0])
    crashed.sync([_snap()])
    now[0] += (rc.ORPHAN_MAX_AGE_DAYS + 1) * 86400
    fresh = rc.RecoveryStore(tmp_path / "recovery", pid=3003, clock=lambda: now[0], alive=lambda _p: False)
    assert fresh.orphans() == []


def test_discard_only_removes_the_named_orphan(tmp_path):
    a = _store(tmp_path, pid=2002)
    a.sync([_snap()])
    own = rc.RecoveryStore(tmp_path / "recovery", pid=3003, alive=lambda _p: False)
    own.begin()
    own.discard(a.session_dir.name)
    own.discard("../..")
    own.discard(own.session_dir.name)
    assert not a.session_dir.exists() and own.session_dir.exists()


def test_oversized_buffers_are_skipped(tmp_path):
    store = _store(tmp_path)
    huge = _snap("big.txt", "x" * (rc.MAX_ENTRY_CHARS + 1))
    assert store.sync([huge, _snap("small.txt", "ok")]) == 1


def test_total_budget_is_respected(tmp_path, monkeypatch):
    monkeypatch.setattr(rc, "MAX_TOTAL_CHARS", 10)
    store = _store(tmp_path)
    assert store.sync([_snap("a", "123456"), _snap("b", "123456")]) == 1


def test_unicode_and_odd_keys_roundtrip(tmp_path):
    crashed = _store(tmp_path, pid=2002)
    crashed.sync([_snap("C:\\Users\\José\\ação.py", "print('olá \U0001f600')\n", title="ação.py")])
    fresh = rc.RecoveryStore(tmp_path / "recovery", pid=3003, alive=lambda _p: False)
    (orphan,) = fresh.orphans()
    assert orphan.snapshots[0].text == "print('olá \U0001f600')\n"


def test_disk_changed_detects_external_edits(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("v1")
    snap = _snap("a.py", path=str(f), disk_mtime=f.stat().st_mtime)
    assert not rc.disk_changed(snap)
    os.utime(f, (time.time() + 60, time.time() + 60))
    assert rc.disk_changed(snap)
    assert not rc.disk_changed(_snap("untitled:1"))


def test_file_missing(tmp_path):
    assert rc.file_missing(_snap(path=str(tmp_path / "nao_existe.py")))
    assert not rc.file_missing(_snap(path=None))


def test_pid_alive_for_this_process_and_a_bogus_pid():
    assert rc.pid_alive(os.getpid())
    assert not rc.pid_alive(0) and not rc.pid_alive(-5)


def test_unwritable_root_disables_recovery_quietly(tmp_path):
    blocker = tmp_path / "recovery"
    blocker.write_text("é um arquivo, não uma pasta")
    store = rc.RecoveryStore(blocker, pid=1, alive=lambda _p: False)
    store.begin()
    assert store.sync([_snap()]) == 0


@pytest.mark.skipif(os.name == "nt", reason="POSIX")
def test_session_marker_contains_the_pid(tmp_path):
    store = _store(tmp_path, pid=4242)
    meta = json.loads((store.session_dir / rc.SESSION_FILE).read_text())
    assert meta["pid"] == 4242 and meta["version"] == "1.1.0"


def test_two_sessions_of_the_same_pid_in_the_same_second_do_not_collide(tmp_path):
    root = tmp_path / "recovery"
    first = rc.RecoveryStore(root, pid=5, clock=lambda: 1000.0, alive=lambda _p: False)
    first.begin()
    first.sync([_snap("a.py", "texto")])
    second = rc.RecoveryStore(root, pid=5, clock=lambda: 1000.0, alive=lambda _p: False)
    second.begin()
    assert first.session_dir != second.session_dir
    assert [o.session_id for o in second.orphans()] == [first.session_dir.name]
