"""Pure updater preference and state guards used by the kiosk release flow."""

from unittest.mock import Mock

import pytest

from LauncherReleases import (
    installation_block_reason,
    installation_consent_reason,
    read_release_channel,
    release_check_is_current,
    save_release_channel,
)


@pytest.mark.parametrize("stored, expected", [
    ({}, "stable"),
    ({"release_channel": "stable"}, "stable"),
    ({"release_channel": "BETA"}, "beta"),
    ({"release_channel": "preview"}, "stable"),
    ({"release_channel": None}, "stable"),
])
def test_release_channel_loads_stable_by_default(stored, expected):
    assert read_release_channel(stored) == expected


def test_release_channel_persists_with_launcher_preferences(monkeypatch):
    import Utils

    store = Mock()
    monkeypatch.setattr(Utils, "persistent_store", store)

    save_release_channel("BETA")

    store.assert_called_once_with("launcher", "release_channel", "beta")


def test_release_channel_rejects_unknown_value():
    with pytest.raises(ValueError):
        save_release_channel("preview")


def test_old_async_check_response_is_ignored_after_channel_change():
    assert release_check_is_current(5, 5, "stable", "stable")
    assert not release_check_is_current(4, 5, "stable", "stable")
    assert not release_check_is_current(5, 5, "stable", "beta")


def test_install_requires_explicit_consent_for_current_installed_candidate():
    assert installation_consent_reason(
        consented=False, installed=True, candidate_is_current=True,
    )
    assert installation_consent_reason(
        consented=True, installed=False, candidate_is_current=True,
    )
    assert installation_consent_reason(
        consented=True, installed=True, candidate_is_current=False,
    )
    assert installation_consent_reason(
        consented=True, installed=True, candidate_is_current=True,
    ) is None


@pytest.mark.parametrize(("state", "message"), [
    ({"ready": False}, "chargement"),
    ({"installing_worlds": True}, "APWorlds"),
    ({"generation_running": True}, "génération"),
    ({"generation_loading": True}, "chargement"),
    ({"update_running": True}, "déjà en cours"),
])
def test_installer_handoff_is_blocked_while_work_is_active(state, message):
    values = {
        "ready": True,
        "installing_worlds": False,
        "generation_running": False,
        "generation_loading": False,
        "update_running": False,
    }
    values.update(state)

    reason = installation_block_reason(**values)

    assert reason is not None
    assert message.casefold() in reason.casefold()


def test_installer_handoff_allowed_when_launcher_is_idle():
    assert installation_block_reason(
        ready=True,
        installing_worlds=False,
        generation_running=False,
        generation_loading=False,
        update_running=False,
    ) is None
