"""Shared Randopolis artwork and in-window title bar. Import after kvui initializes Kivy."""

from __future__ import annotations

import logging
from functools import cache

from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.graphics.texture import Texture
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.utils import get_color_from_hex
from kivymd.icon_definitions import md_icons

import Utils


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


class RandopolisWindow:
    """Common behavior for Kivy apps using the Randopolis title bar."""

    window_controls = BooleanProperty(False)
    maximized = BooleanProperty(False)
    icons = md_icons
    art = staticmethod(artwork)

    def prepare_window(self):
        # Kivy 2.3 can get a zero DPI from GetActiveWindow before Windows
        # activates the window. Both dp() and mouse hit testing then fail.
        if Utils.is_windows and not Window.dpi:
            Window.dpi = 96
            Window._density = 1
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
            Window.bind(on_maximize=self._maximized, on_restore=self._restored)
            self.bind(on_stop=self._release_frame)
        else:
            Window.custom_titlebar = False
            Window.trigger_create_window()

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
        Window.unbind(on_maximize=self._maximized, on_restore=self._restored)
