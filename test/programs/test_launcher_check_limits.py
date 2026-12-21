"""Deterministic release-check scheduling and cooldown regressions."""

import sys
import threading
from collections import defaultdict, deque
from types import ModuleType, SimpleNamespace

import pytest

import LauncherReleases
from RandopolisRelease import RateLimitError


class FakeClock:
    def __init__(self, now):
        self.now, self.events = now, []

    def schedule(self, callback, timeout, interval=0):
        event = [self.now() + max(0, timeout), callback, interval, True]
        self.events.append(event)
        return SimpleNamespace(cancel=lambda: event.__setitem__(3, False))

    def schedule_once(self, callback, timeout=0):
        return self.schedule(callback, timeout or 0)

    def schedule_interval(self, callback, interval):
        return self.schedule(callback, interval, interval)

    def run_ready(self):
        while ready := [e for e in self.events if e[3] and e[0] <= self.now()]:
            event = min(ready, key=lambda e: e[0])
            self.events.remove(event)
            if event[1](0) is not False and event[2] and event[3]:
                event[0] += event[2]
                self.events.append(event)
        self.events = [e for e in self.events if e[3]]


@pytest.fixture
def rig(monkeypatch):
    import Utils

    now, jobs = 100.0, []
    fake_time = SimpleNamespace(monotonic=lambda: now, time=lambda: 1_800_000_000 + now)
    clock = FakeClock(fake_time.monotonic)
    monkeypatch.setattr(LauncherReleases, "time", fake_time)
    monkeypatch.setattr(LauncherReleases, "threading", SimpleNamespace(
        Event=threading.Event,
        Thread=lambda *, target, **_: SimpleNamespace(start=lambda: jobs.append(target)),
    ))
    kivy = ModuleType("kivy")
    kivy.__path__ = []
    clock_module = ModuleType("kivy.clock")
    clock_module.Clock = clock
    factory_module = ModuleType("kivy.factory")
    factory_module.Factory = SimpleNamespace(ReleaseControls=object)
    for name, module in (("kivy", kivy), ("kivy.clock", clock_module), ("kivy.factory", factory_module)):
        monkeypatch.setitem(sys.modules, name, module)

    saved, calls, responses = {}, [], defaultdict(deque)

    def store(group, key, value):
        saved.setdefault(group, {})[key] = value

    monkeypatch.setattr(Utils, "persistent_load", lambda: saved)
    monkeypatch.setattr(Utils, "persistent_store", store)
    feed, updater = ModuleType("RandopolisFeed"), ModuleType("RandopolisUpdater")

    def check(channel):
        calls.append(channel)
        outcome = responses[channel].popleft() if responses[channel] else None
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    feed.check, updater.installed = check, lambda: True
    monkeypatch.setitem(sys.modules, "RandopolisFeed", feed)
    monkeypatch.setitem(sys.modules, "RandopolisUpdater", updater)
    app = SimpleNamespace(release_channel="stable", _stopped=False, _dialogs=None,
                          update_state="idle", update_message="", update_installable=False,
                          update_wait=0, version="test")

    def make_dialog(*_):
        dialog = SimpleNamespace(ids=SimpleNamespace(actions=SimpleNamespace(add_widget=lambda _: None)))
        dialog.bind = lambda **kw: setattr(dialog, "on_dismiss", kw["on_dismiss"])
        dialog.close = lambda: (dialog.on_dismiss(dialog), setattr(app, "_dialogs", None))
        app._dialogs = dialog
        return dialog

    def finish():
        jobs.pop(0)()
        clock.run_ready()

    def advance(seconds):
        nonlocal now
        now += seconds
        clock.run_ready()

    app.dialog = make_dialog
    return SimpleNamespace(app=app, controller=LauncherReleases.ReleaseController(app), jobs=jobs,
                           calls=calls, responses=responses, updater=updater, saved=saved,
                           clock=clock, epoch=fake_time.time, finish=finish, advance=advance)


def test_checks_are_single_flight_and_channel_changes_coalesce_to_latest(rig):
    c = rig.controller
    for _ in range(100):
        c.check()
    c.change_channel("beta")
    c.change_channel("stable")
    c.change_channel("beta")
    c.check()
    assert len(rig.jobs) == 1
    rig.finish()
    assert rig.calls == ["stable"] and len(rig.jobs) == 1
    rig.finish()
    assert rig.calls == ["stable", "beta"] and rig.app.release_channel == "beta"


def test_each_channel_caches_no_update_and_candidate_for_180_seconds(rig):
    candidate = SimpleNamespace(release=SimpleNamespace(tag="V2.0.0", size=1024))
    rig.responses["beta"].append(candidate)
    c = rig.controller
    c.check()
    rig.finish()
    c.check()
    assert rig.calls == ["stable"] and not rig.jobs
    assert rig.app.update_state == "current" and rig.app.update_wait == 180
    c.change_channel("beta")
    rig.finish()
    c.check()
    assert rig.calls == ["stable", "beta"] and not rig.jobs
    assert rig.app.update_state == "available" and c.candidate is candidate
    assert rig.app.update_installable and rig.app.update_wait == 0
    rig.advance(181)
    c.check()
    assert len(rig.jobs) == 1
    rig.finish()
    assert rig.calls == ["stable", "beta", "beta"]


def test_network_error_waits_15_seconds_without_automatic_retry(rig):
    rig.responses["stable"].extend([OSError("offline"), None])
    c = rig.controller
    c.check()
    rig.finish()
    assert rig.app.update_state == "error" and rig.app.update_wait == 15
    c.check()
    assert rig.calls == ["stable"] and not rig.jobs
    rig.advance(14)
    c.check()
    assert rig.calls == ["stable"] and not rig.jobs
    rig.advance(1)
    assert rig.calls == ["stable"] and not rig.jobs
    c.check()
    rig.finish()
    assert rig.calls == ["stable", "stable"]


def test_rate_limit_survives_reopen_and_restart_and_pauses_both_channels(rig):
    rig.responses["stable"].append(RateLimitError(30))
    rig.controller.check()
    rig.controller.change_channel("beta")
    rig.finish()
    assert rig.saved["launcher"]["release_retry_at"] == rig.epoch() + 30
    assert rig.app.release_channel == "beta" and not rig.jobs
    rig.controller.open()
    rig.controller.dialog.close()
    rig.controller.open()
    assert rig.calls == ["stable"] and not rig.jobs
    rig.advance(4)
    assert rig.app.update_wait == 26
    rig.controller.dialog.close()
    rig.controller.stop()

    restarted = LauncherReleases.ReleaseController(rig.app)
    restarted.start()
    restarted.open()
    restarted.change_channel("stable")
    restarted.change_channel("beta")
    assert rig.calls == ["stable"] and not rig.jobs
    assert rig.app.update_wait == 26
    rig.advance(26)
    assert rig.app.update_wait == 0
    assert rig.app.update_state == "ready"
    assert rig.calls == ["stable"] and not rig.jobs
    restarted.check()
    rig.finish()
    assert rig.calls == ["stable", "beta"]


@pytest.mark.parametrize("retry_at", [None, "bad value", float("inf"), 1, 10**20])
def test_invalid_or_expired_saved_deadline_does_not_lock_out_the_player(rig, retry_at):
    rig.saved["launcher"] = {"release_retry_at": retry_at}
    rig.controller.start()
    rig.finish()
    assert rig.calls == ["stable"]
    assert rig.app.update_state == "current"


def test_limit_on_the_installer_clears_the_offer_and_blocks_both_channels(rig):
    c = rig.controller
    rig.responses["stable"].append(SimpleNamespace(release=SimpleNamespace(tag="V2.0.0", size=1024)))
    c.start()
    rig.finish()
    c.open()
    rig.app.tools = {}
    rig.app.ready = True
    rig.app._installing_worlds = False

    def reject(*_):
        raise RateLimitError(90)

    rig.updater.install = reject
    c.install(consented=True)
    rig.finish()
    assert rig.app.update_wait == 90 and not c.dialog.busy
    assert c.candidate is None and not rig.app.update_installable
    c.change_channel("beta")
    c.change_channel("stable")
    assert rig.calls == ["stable"] and not rig.jobs


def test_portable_startup_probe_does_not_consume_first_manual_check(rig):
    rig.updater.installed = lambda: False
    rig.controller.start()
    rig.finish()
    assert rig.calls == []
    rig.controller.check()
    rig.finish()
    assert rig.calls == ["stable"]


@pytest.mark.parametrize("stop_mode", ["controller", "app"])
def test_stopped_controller_or_app_ignores_late_release_result(rig, stop_mode):
    c = rig.controller
    c.check()
    if stop_mode == "controller":
        c.stop()
    else:
        rig.app._stopped = True
    rig.finish()
    assert rig.app.update_state == "checking"
    assert c.candidate is None and not rig.app.update_installable
