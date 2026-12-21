import sys
from types import ModuleType

import pytest

import Launcher


class FakeWindow:
    def __init__(self):
        self.initialized = True
        self.close_calls = 0

    def close(self):
        self.close_calls += 1
        self.initialized = False


class FakeApp:
    def __init__(self, window, events, run_error=None, close_during_run=False):
        self.window = window
        self.events = events
        self.run_error = run_error
        self.close_during_run = close_during_run
        self.refresh_components = lambda: None

    def run(self):
        self.events.append("app.run")
        if self.close_during_run:
            self.window.initialized = False
        if self.run_error:
            raise self.run_error


def install_gui_stubs(monkeypatch, app, window):
    launcher_ui = ModuleType("LauncherUI")
    launcher_ui.RandopolisLauncher = lambda _components, _args: app
    monkeypatch.setitem(sys.modules, "LauncherUI", launcher_ui)

    kivy = ModuleType("kivy")
    kivy.__path__ = []
    core = ModuleType("kivy.core")
    core.__path__ = []
    window_module = ModuleType("kivy.core.window")
    window_module.Window = window
    monkeypatch.setitem(sys.modules, "kivy", kivy)
    monkeypatch.setitem(sys.modules, "kivy.core", core)
    monkeypatch.setitem(sys.modules, "kivy.core.window", window_module)


def test_run_gui_destroys_sdl_window_before_return(monkeypatch):
    events = []
    window = FakeWindow()
    original_close = window.close

    def close():
        events.append("window.close")
        original_close()

    window.close = close
    app = FakeApp(window, events)
    install_gui_stubs(monkeypatch, app, window)
    class Receiver:
        def close(self):
            events.append("activation.close")

    app.bind = lambda **kwargs: None
    monkeypatch.setattr(Launcher, "_activation", Receiver())

    Launcher.run_gui(None, ())
    Launcher._release_activation()

    assert events == ["app.run", "activation.close", "window.close"]
    assert not window.initialized
    assert Launcher.refresh_components is None


def test_run_gui_closes_window_even_when_app_run_fails(monkeypatch):
    events = []
    window = FakeWindow()
    original_close = window.close

    def close():
        events.append("window.close")
        original_close()

    window.close = close
    app = FakeApp(window, events, run_error=RuntimeError("startup failed"))
    install_gui_stubs(monkeypatch, app, window)
    monkeypatch.setattr(Launcher, "_activation", None)

    with pytest.raises(RuntimeError, match="startup failed"):
        Launcher.run_gui(None, ())

    assert events == ["app.run", "window.close"]
    assert not window.initialized
    assert Launcher.refresh_components is None


def test_run_gui_does_not_close_an_already_closed_window(monkeypatch):
    events = []
    window = FakeWindow()
    app = FakeApp(window, events, close_during_run=True)
    install_gui_stubs(monkeypatch, app, window)
    monkeypatch.setattr(Launcher, "_activation", None)

    Launcher.run_gui(None, ())

    assert events == ["app.run"]
    assert window.close_calls == 0
    assert Launcher.refresh_components is None
