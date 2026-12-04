"""Registro de processos: encerramento da árvore, escalonamento e timeout."""

from __future__ import annotations

import subprocess
import sys
import time

import pytest

from src import proc_registry
from src.plugins.startup import _has_statements

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="usa sh")


def _wait_dead(proc: subprocess.Popen, seconds: float = 3.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return True
        time.sleep(0.05)
    return False


def test_stop_kind_kills_the_whole_tree():
    proc = proc_registry.track(
        subprocess.Popen(["sh", "-c", "sleep 30 & sleep 30; wait"]), "teste"
    )
    time.sleep(0.2)
    assert [e.pid for e in proc_registry.snapshot("teste")] == [proc.pid]
    stopped, failed = proc_registry.stop_kind("teste", grace=1.0)
    assert (stopped, failed) == (1, 0)
    assert _wait_dead(proc)
    assert proc_registry.snapshot("teste") == []


def test_process_that_ignores_sigterm_is_killed():
    proc = proc_registry.track(
        subprocess.Popen(["sh", "-c", "trap '' TERM; sleep 30"]), "teimoso"
    )
    time.sleep(0.2)
    assert proc_registry.stop_kind("teimoso", grace=0.5) == (1, 0)
    assert _wait_dead(proc)


def test_run_kills_the_process_on_timeout():
    with pytest.raises(subprocess.TimeoutExpired):
        proc_registry.run(["sh", "-c", "sleep 30"], kind="teste", timeout=0.3)
    assert proc_registry.snapshot("teste") == []


def test_run_behaves_like_subprocess_run():
    result = proc_registry.run(["echo", "oi"], kind="teste", capture_output=True, text=True)
    assert (result.returncode, result.stdout.strip()) == (0, "oi")
    result = proc_registry.run("echo $0 | wc -c", kind="teste", shell=True, capture_output=True)
    assert result.returncode == 0


def test_task_cancel_callback_runs_on_stop():
    called = []
    proc_registry.track_task("tarefa", "x", lambda: called.append(1))
    assert proc_registry.stop_kind("tarefa") == (1, 0)
    assert called == [1]


def test_startup_script_without_code_is_skipped():
    assert not _has_statements('"""Modelo."""\n# api.on("x", print)\n')
    assert _has_statements('"""Modelo."""\napi.on("x", print)\n')
