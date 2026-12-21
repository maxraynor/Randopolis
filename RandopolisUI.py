"""Shared Randopolis artwork and in-window title bar. Import after kvui initializes Kivy."""

from __future__ import annotations

import logging
import math
from functools import cache

from kivy.clock import Clock
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.graphics.texture import Texture
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.utils import get_color_from_hex
from kivy.weakmethod import WeakMethod
from kivymd.icon_definitions import md_icons

import Utils


def _guard_window_metrics(window):
    """Keep Kivy's Windows scale usable for dp() and mouse hover events."""
    def valid(value):
        return value > 0 and math.isfinite(value)

    last_dpi = window._density * 96.0 if valid(window._density) else 96.0

    def check_dpi(window, dpi):
        nonlocal last_dpi
        if valid(dpi):
            last_dpi = dpi
        else:
            # GetDpiForWindow can return zero while SDL has no active window.
            window.dpi = last_dpi
            window._density = last_dpi / 96.0

    def check_density(window, density):
        if not valid(density):
            window._density = last_dpi / 96.0

    # Window already exists at import. Repair it now and synchronously on
    # display changes, before Kivy divides mouse coordinates by the density.
    window.bind(dpi=check_dpi, _density=check_density)
    check_dpi(window, window.dpi)
    check_density(window, window._density)


if Utils.is_windows:
    _guard_window_metrics(Window)


def artwork(name: str) -> str:
    return Utils.local_path("data", "randopolis", name)


def gradient(*colors: str, horizontal: bool = False) -> Texture:
    """Small interpolated strips for the artwork scrims and gold accents."""
    size = (len(colors), 1) if horizontal else (1, len(colors))
    pixels = bytes(round(channel * 255) for color in colors for channel in get_color_from_hex(color))
    texture = Texture.create(size=size)
    texture.blit_buffer(pixels, colorfmt="rgba")
    return texture


class KioskButton(ButtonBehavior, BoxLayout):
    """Common touch target, hover and keyboard focus for tiles and controls."""

    hovered = BooleanProperty(False)
    key_focus = BooleanProperty(False)
    hot = BooleanProperty(False)
    hint = StringProperty("")


class WindowButton(KioskButton):
    glyph = StringProperty("")


@cache
def register_brand():
    """Only load the kiosk styles for the launcher and clients that use its frame."""
    for name, font in (("Randopolis", "Cinzel-Bold"), ("Lexend", "LexendDeca-Regular"),
                       ("LexendMedium", "LexendDeca-Medium")):
        LabelBase.register(name=name, fn_regular=artwork(font + ".ttf"))
    Builder.load_file(Utils.local_path("data", "randopolis.kv"), encoding="utf-8")


# Kivy polls SDL input once per frame. Use a short higher cap only during native moves.
_MOVE_FPS = 144


class RandopolisWindow:
    """Common behavior for Kivy apps using the Randopolis title bar."""

    window_controls = BooleanProperty(False)
    maximized = BooleanProperty(False)
    icons = md_icons
    art = staticmethod(artwork)

    def prepare_window(self):
        register_brand()
        Window.clearcolor = get_color_from_hex("#100b20")
        Window.minimum_width, Window.minimum_height = int(dp(640)), int(dp(480))

    def _integrate_titlebar(self, navigation):
        if not Utils.is_windows:
            return
        # Kivy settings are shared with other apps. Keep this local to the current window.
        try:
            Window.custom_titlebar = True
            self.window_controls = bool(Window.set_custom_titlebar(navigation))
        except (AttributeError, NotImplementedError, RuntimeError):
            logging.warning("The window provider does not support a custom title bar", exc_info=True)
        if self.window_controls:
            try:
                from RandopolisCaption import NativeCaptionGuard
                hwnd = getattr(Window.get_window_info(), "window", None)
                if hwnd:
                    self._native_caption_guard = NativeCaptionGuard(hwnd, lambda: bool(Window.fullscreen))
            except Exception as error:
                # The integrated Kivy title bar remains usable without the
                # optional activation repaint guard.
                logging.warning("Could not protect the integrated Randopolis title bar: %s", error)
            # SDL has already moved the window. Kivy 2.3 also queues a frame rebuild
            # for top/left notifications. Keep the real resize and fullscreen bindings.
            trigger = Window.trigger_create_window
            observer = WeakMethod(trigger)
            self._position_bindings = {
                name: trigger for name in ("left", "top") if observer in Window.get_property_observers(name)
            }
            Window.unbind(**self._position_bindings)
            self._idle_fps = None
            self._move_end = Clock.create_trigger(self._restore_frame_rate, .12)
            Window.bind(on_move=self._window_moved, on_maximize=self._maximized, on_restore=self._restored)
            self.bind(on_stop=self._release_frame)
        else:
            Window.custom_titlebar = False
            Window.trigger_create_window()

    def _window_moved(self, *_):
        # Kivy 2.3 has no public runtime setter. Leave custom limits and config.ini alone.
        if self._idle_fps is None:
            fps = getattr(Clock, "_max_fps", None)
            if fps != 60:
                return
            self._idle_fps = fps
            Clock._max_fps = _MOVE_FPS
        self._move_end.cancel()
        self._move_end()

    def _restore_frame_rate(self, *_):
        if self._idle_fps is not None and Clock._max_fps == _MOVE_FPS:
            Clock._max_fps = self._idle_fps
        self._idle_fps = None

    def _maximized(self, *_):
        self.maximized = True

    def _restored(self, *_):
        self.maximized = False

    def toggle_maximize(self):
        if Window.fullscreen:
            self.fullscreen()
        elif self.maximized:
            Window.restore()
        else:
            Window.maximize()

    def request_close(self):
        if not Window.dispatch("on_request_close"):
            self.stop()

    @staticmethod
    def fullscreen():
        Window.fullscreen = False if Window.fullscreen else "auto"

    def _release_frame(self, *_):
        caption_guard = getattr(self, "_native_caption_guard", None)
        if caption_guard:
            caption_guard.release()
            self._native_caption_guard = None
        Window.unbind(on_move=self._window_moved, on_maximize=self._maximized, on_restore=self._restored)
        self._move_end.cancel()
        self._restore_frame_rate()
        Window.bind(**self._position_bindings)
        self._position_bindings.clear()
