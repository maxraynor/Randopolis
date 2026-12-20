"""Collection options for the embedded Options Creator."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from kivy.clock import Clock
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.modalview import ModalView
from kivy.uix.recycleview.views import RecycleDataViewBehavior

import Utils
from LauncherCatalog import normalize
from LauncherUI import KioskAction, KioskInput
from Options import OptionCounter, OptionList
from OptionsCreatorModel import valid_keys


class CollectionSearchInput(KioskInput):
    dialog = ObjectProperty()

    def keyboard_on_key_down(self, window, keycode, text, modifiers):
        key = keycode[1]
        if key == "escape":
            self.dialog.dismiss()
            return True
        if key in ("up", "down"):
            self.dialog.move_cursor(1 if key == "down" else -1)
            return True
        return super().keyboard_on_key_down(window, keycode, text, modifiers)


class SuggestionRow(KioskAction):
    dialog = ObjectProperty()

    def on_release(self):
        self.dialog.add_item(self.caption)


class CollectionEntryRow(RecycleDataViewBehavior, BoxLayout):
    dialog = ObjectProperty()
    kind = StringProperty("")
    caption = StringProperty("")
    index = NumericProperty(-1)
    amount = StringProperty("")

    def refresh_view_attrs(self, rv, index, data):
        # A recycled input must never write the previous row's value into its new row.
        self.ids.number.focus = False
        return super().refresh_view_attrs(rv, index, data)

    def set_amount(self, text):
        if self.ids.number.focus and self.dialog and self.index >= 0:
            self.dialog.ids.entries.data[self.index]["amount"] = text
            self.amount = text
            self.dialog.error = ""


class CollectionDialog(ModalView):
    """Edit a detached list. Only Valider publishes a value to the draft."""

    heading = StringProperty("")
    kind = StringProperty("")
    error = StringProperty("")
    has_keys = BooleanProperty(False)

    def __init__(self, *, option: type, name: str, world: type, value: Any, on_apply: Callable, **kwargs):
        self.option = option
        self._apply = on_apply
        self._keys = {str(key): normalize(str(key)) for key in valid_keys(option, world)}
        self._cursor = 0
        self._filter = Clock.create_trigger(self.filter)
        kind = "counter" if issubclass(option, OptionCounter) else "list" if issubclass(option, OptionList) else "set"
        super().__init__(heading=getattr(option, "display_name", "") or name.replace("_", " ").title(),
                         kind=kind, has_keys=bool(self._keys), **kwargs)
        pairs = value.items() if kind == "counter" else ((key, "") for key in value)
        self.ids.entries.data = [self._entry(key, amount, i) for i, (key, amount) in enumerate(pairs)]
        self.filter()

    def on_open(self):
        self.ids.search_input.focus = True

    def _entry(self, key, amount, index):
        return {"caption": str(key), "amount": str(amount), "index": index, "kind": self.kind, "dialog": self}

    def filter(self, *_):
        self.error = ""
        query = normalize(self.ids.search_input.text.strip())
        matches = [key for key, folded in self._keys.items() if query in folded]
        if query:
            matches.sort(key=lambda key: not self._keys[key].startswith(query))
        self._cursor = 0
        self.ids.suggestions.data = [
            {"caption": key, "dialog": self, "active": i == 0} for i, key in enumerate(matches)
        ]
        self.ids.suggestions.scroll_y = 1

    def move_cursor(self, step):
        view = self.ids.suggestions
        if not view.data:
            return
        view.data[self._cursor]["active"] = False
        self._cursor = (self._cursor + step) % len(view.data)
        view.data[self._cursor]["active"] = True
        view.refresh_from_data()
        height = view.layout_manager.height - view.height
        if height > 0:
            top = self._cursor * dp(50)
            offset = min(top, max(top + dp(46) - view.height, (1 - view.scroll_y) * height))
            view.scroll_y = max(0, 1 - offset / height)

    def submit(self):
        if self._filter.is_triggered:
            self._filter.cancel()
            self.filter()
        key = self.ids.search_input.text.strip()
        if self.has_keys and key not in self._keys:
            if not self.ids.suggestions.data:
                self.error = "Aucun résultat pour cette recherche."
                return
            key = self.ids.suggestions.data[self._cursor]["caption"]
        self.add_item(key)

    def add_item(self, key):
        if not key:
            self.error = "Saisissez une valeur à ajouter."
            return
        entries = self.ids.entries
        if self.kind != "list" and any(item["caption"] == key for item in entries.data):
            self.error = "Cette valeur est déjà dans la sélection."
            return
        amount = self._bound(1) if self.kind == "counter" else ""
        entries.data.append(self._entry(key, amount, len(entries.data)))
        entries.scroll_y = 0
        self.ids.search_input.text = ""
        self.ids.search_input.focus = True
        self.error = ""

    def change(self, index, step=0):
        data = self.ids.entries.data
        target = index + step
        if not 0 <= target < len(data):
            return
        if not step:
            data.pop(index)
        else:
            data[index], data[target] = data[target], data[index]
        for i, entry in enumerate(data):
            entry["index"] = i
        self.ids.entries.refresh_from_data()
        self.error = ""

    def _bound(self, count):
        if self.option.min is not None:
            count = max(count, self.option.min)
        if self.option.max is not None:
            count = min(count, self.option.max)
        return count

    def adjust(self, index, delta):
        row = self.ids.entries.data[index]
        try:
            count = int(row["amount"])
        except ValueError:
            count = 0
        row["amount"] = str(self._bound(count + delta))
        self.ids.entries.refresh_from_data()
        self.error = ""

    def confirm(self):
        rows = self.ids.entries.data
        if self.kind == "counter":
            result = {}
            for row in rows:
                key = row["caption"]
                try:
                    count = int(row["amount"])
                except ValueError:
                    self.error = f"Indiquez un nombre entier pour « {key} »."
                    return
                if count == 0 and self.option.cull_zeroes:
                    continue
                if self._bound(count) != count:
                    self.error = f"Nombre hors limites pour « {key} ». Essayez {self._bound(count)}."
                    return
                result[key] = count
        else:
            result = [row["caption"] for row in rows]
        self._apply(result)
        self.dismiss(animation=False)


Builder.load_file(Utils.local_path("data", "launcher_options.kv"), encoding="utf-8")
