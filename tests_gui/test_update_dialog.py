"""GUI real do diálogo de atualização: botões sempre visíveis e tema ttk intacto."""

from __future__ import annotations

import tkinter.ttk as ttk
from unittest import mock

import pytest

from src.updater.dialog import UpdateDialog
from src.updater.manager import UpdateManager
from src.updater.result import ReleaseInfo, UpdateMode, UpdateResult, UpdateStatus

BUTTONS = ("_check_btn", "_update_btn", "_release_btn", "_cancel_btn")


def _visible(dialog: UpdateDialog, name: str) -> bool:
    button = getattr(dialog, name)
    bottom = button.winfo_rooty() - dialog.winfo_rooty() + button.winfo_height()
    return bool(button.winfo_ismapped() and button.winfo_height() > 1 and bottom <= dialog.winfo_height())


@pytest.fixture()
def make_dialog(tk_root):
    created: list[UpdateDialog] = []

    def factory(frozen: bool = False) -> UpdateDialog:
        with mock.patch("src.updater.manager.is_frozen", return_value=frozen):
            mgr = UpdateManager("1.0.1", channel=mock.Mock())
            dialog = UpdateDialog(tk_root, mgr, auto_check=False)
        dialog._set_changelog("\n".join(f"- novidade {i}" for i in range(300)))
        created.append(dialog)
        tk_root.update()
        return dialog

    yield factory
    for dialog in created:
        if dialog.winfo_exists():
            dialog.destroy()


@pytest.mark.parametrize("frozen", [False, True])
def test_all_buttons_are_visible_with_a_huge_changelog(make_dialog, frozen):
    """Regressão: com a janela fixa em 640x520 os botões ficavam fora da área visível."""
    dialog = make_dialog(frozen)
    assert [n for n in BUTTONS if not _visible(dialog, n)] == []


@pytest.mark.parametrize("frozen", [False, True])
def test_buttons_stay_visible_at_the_minimum_size(make_dialog, tk_root, frozen):
    dialog = make_dialog(frozen)
    dialog.geometry("560x460")
    tk_root.update()
    assert [n for n in BUTTONS if not _visible(dialog, n)] == []


def test_window_is_resizable_and_has_a_minimum_size(make_dialog):
    dialog = make_dialog()
    assert dialog.resizable() == (True, True)
    assert dialog.minsize() == (560, 460)


def test_opening_the_dialog_does_not_change_the_global_ttk_theme(make_dialog, tk_root):
    before = ttk.Style(tk_root).theme_use()
    make_dialog()
    assert ttk.Style(tk_root).theme_use() == before


def test_source_install_offers_source_modes_and_frozen_only_the_executable(make_dialog):
    assert make_dialog(frozen=False)._modes == UpdateManager.available_modes()
    assert make_dialog(frozen=True)._modes == [UpdateMode.BINARY]


def test_update_available_enables_install_and_success_offers_restart(make_dialog, tk_root):
    dialog = make_dialog()
    release = ReleaseInfo("v1.0.2", "1.0.2", "Codis 1.0.2", "notas", "https://x", "")
    dialog._on_check_done(
        UpdateResult(UpdateStatus.UPDATE_AVAILABLE, UpdateMode.CHECK_ONLY, "1.0.1", "1.0.2", release)
    )
    assert str(dialog._update_btn["state"]) == "normal"
    assert dialog._new_lbl["text"] == "v1.0.2"
    assert not dialog._restart_btn.winfo_ismapped()
    dialog._on_update_done(
        UpdateResult(UpdateStatus.PENDING_RESTART, UpdateMode.BINARY, message="ok", restart_required=True)
    )
    tk_root.update()
    assert dialog._restart_btn.winfo_ismapped() and _visible(dialog, "_restart_btn")


def test_restart_button_calls_the_app_callback(make_dialog):
    calls: list[int] = []
    dialog = make_dialog()
    dialog._on_restart = lambda: calls.append(1)
    dialog._restart()
    assert calls == [1]


def test_integrity_failure_is_reported_and_nothing_is_offered_as_installed(make_dialog):
    dialog = make_dialog()
    dialog._on_update_done(
        UpdateResult(UpdateStatus.ERROR, UpdateMode.ZIP, message="Falha de integridade: hash difere")
    )
    assert "integridade" in dialog._status_lbl["text"]
    assert not dialog._restart_btn.winfo_ismapped()
