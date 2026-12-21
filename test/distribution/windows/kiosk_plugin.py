"""Temporary client-only APWorld for the installed Windows kiosk. Never included in the installer."""

import json
import os
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock

from worlds.LauncherComponents import Component, Type, components

components.append(Component("CI Custom Client", component_type=Type.CLIENT, supports_uri=True,
                            game_name="CI Custom Game", func=lambda *args: None))

report = Path(os.environ["RANDOPOLIS_KIOSK_REPORT"])
dialogs: list[object] = []


def observe(dt: float) -> bool:
    app = App.get_running_app()
    if not app or not app.ready:
        return True
    if not (report / "ready").exists():
        (report / "ready").touch()
    dialog = app._room_link_dialog
    if not dialog or (dialogs and dialog is dialogs[-1]):
        return True
    dialogs.append(dialog)
    result = {
        "pid": os.getpid(),
        "uri": app._active_room_uri,
        "choices": sorted(button.caption for button in dialog.ids.actions.children),
    }
    path = report / f"dialog-{len(dialogs)}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(result), encoding="utf-8")
    tmp.replace(path)
    dialog.dismiss(animation=False)
    if len(dialogs) == 2:
        Clock.schedule_once(lambda _: app.stop(), 0)
        return False
    return True


Clock.schedule_interval(observe, 0.1)
