from __future__ import annotations

import ast
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar

import pytest

from Options import (
    Choice,
    FreeText,
    NamedRange,
    Option,
    OptionCounter,
    OptionList,
    OptionSet,
    Range,
    TextChoice,
    Toggle,
    Visibility,
)
from OptionsCreatorModel import (
    check_random,
    is_supported,
    make_payload,
    option_can_be_randomized,
    option_default,
    option_groups,
    valid_keys,
)


class ModelToggle(Toggle):
    default = 1


class ModelChoice(Choice):
    option_easy = 1
    option_hard = 2
    default = 2


class ModelRandomChoice(Choice):
    option_easy = 1
    option_hard = 2
    default = "random"


class ModelTextChoice(TextChoice):
    option_custom = 1
    option_other = 2
    default = 1


class ModelFreeText(FreeText):
    default = "free text"


class ModelRange(Range):
    range_start = -2
    range_end = 10
    default = 4


class ModelNamedRange(NamedRange):
    range_start = 0
    range_end = 10
    special_range_names: ClassVar = {"auto": -1}
    default = -1


class ModelOptionList(OptionList):
    default = ("zeta", "alpha")


class ModelOptionSet(OptionSet):
    default = frozenset(("zeta", "alpha"))


class ModelCounter(OptionCounter):
    default: ClassVar = Counter({"alpha": 2})


class ModelUnsupported(Option[int]):
    default = 9

    @classmethod
    def from_any(cls, value):
        return cls(value)


class ModelItemLocationList(OptionList):
    default = ()
    valid_keys: ClassVar = {"own-z", "own-a"}
    verify_item_name = True
    verify_location_name = True
    convert_name_groups = True


class ModelComplexChoice(ModelChoice):
    visibility = Visibility.complex_ui


def test_option_defaults_match_existing_widget_values_and_are_independent():
    assert option_default(ModelToggle) is True
    assert option_default(ModelChoice) == "hard"
    assert option_default(ModelRandomChoice) == "random"
    # create_text_choice initializes its free-text widget after the choice widget.
    assert option_default(ModelTextChoice) == 1
    assert option_default(ModelFreeText) == "free text"
    assert option_default(ModelRange) == 4
    assert option_default(ModelNamedRange) == "auto"

    list_default = option_default(ModelOptionList)
    set_default = option_default(ModelOptionSet)
    counter_default = option_default(ModelCounter)
    assert list_default == ["alpha", "zeta"]
    assert set_default == ["alpha", "zeta"]
    assert counter_default == Counter({"alpha": 2})

    list_default.append("extra")
    set_default.append("extra")
    counter_default["extra"] = 1
    assert ModelOptionList.default == ("zeta", "alpha")
    assert ModelOptionSet.default == frozenset(("zeta", "alpha"))
    assert ModelCounter.default == Counter({"alpha": 2})


def test_random_rules_and_supported_option_types_match_the_editor():
    assert option_can_be_randomized(ModelChoice)
    assert option_can_be_randomized(ModelRandomChoice)
    assert option_can_be_randomized(ModelTextChoice)
    assert not option_can_be_randomized(ModelFreeText)
    assert not option_can_be_randomized(ModelOptionList)
    assert check_random("random") == "random"
    assert check_random("random-low") == "random"
    assert check_random("random-range-low-1-3") == "random"
    assert check_random("randomized") == "randomized"
    assert check_random(12) == 12

    for option in (
        ModelToggle,
        ModelChoice,
        ModelTextChoice,
        ModelFreeText,
        ModelRange,
        ModelNamedRange,
        ModelOptionList,
        ModelOptionSet,
        ModelCounter,
    ):
        assert is_supported(option)
    assert not is_supported(ModelUnsupported)
    with pytest.raises(TypeError):
        option_default(ModelUnsupported)


def test_option_groups_follow_editor_order_and_simple_ui_visibility():
    options_dataclass = SimpleNamespace(
        type_hints={
            "choice": ModelChoice,
            "hidden": ModelComplexChoice,
            "list": ModelItemLocationList,
            "set": ModelOptionSet,
            "unsupported": ModelUnsupported,
        }
    )
    web = SimpleNamespace(
        option_groups=[
            SimpleNamespace(name="Collections", options=[ModelOptionSet]),
            SimpleNamespace(name="Hidden", options=[ModelComplexChoice]),
            SimpleNamespace(name="Unused", options=[ModelFreeText]),
        ]
    )
    world = SimpleNamespace(options_dataclass=options_dataclass, web=web)

    assert option_groups(world) == {
        "Game Options": [
            ("choice", ModelChoice),
            ("list", ModelItemLocationList),
            ("unsupported", ModelUnsupported),
        ],
        "Collections": [("set", ModelOptionSet)],
    }


def test_valid_keys_include_custom_names_item_location_names_and_groups():
    world = SimpleNamespace(
        item_name_to_id={"Sword": 1},
        item_name_groups={"Weapons": ["Sword"]},
        location_name_to_id={"Forest Chest": 1},
        location_name_groups={"Chests": ["Forest Chest"]},
    )

    assert valid_keys(ModelItemLocationList, world) == [
        "own-a",
        "own-z",
        "Sword",
        "Weapons",
        "Forest Chest",
        "Chests",
    ]


def test_payload_matches_standalone_yaml_template_and_copies_mutable_values():
    from Utils import __version__

    values = {"mode": "random-low", "items": ["Sword"]}
    payload = make_payload("Player", "Example Game", values)

    assert payload == {
        "name": "Player",
        "description": f"YAML generated by Archipelago {__version__}.",
        "game": "Example Game",
        "Example Game": {"mode": "random", "items": ["Sword"]},
    }
    payload["Example Game"]["items"].append("Shield")
    assert values["items"] == ["Sword"]


def test_defaults_for_all_installed_world_simple_ui_options():
    import worlds
    from Utils import dump
    from worlds.AutoWorld import AutoWorldRegister

    assert AutoWorldRegister.world_types
    checked = 0
    for world in AutoWorldRegister.world_types.values():
        for options in option_groups(world).values():
            for name, option in options:
                if is_supported(option):
                    value = option_default(option)
                    # Check that every supported default is independently serializable as YAML data.
                    dump({name: value}, sort_keys=False)
                    checked += 1

    assert checked > 0
    assert worlds.AutoWorldRegister is AutoWorldRegister


def test_model_import_does_not_load_kivy_or_worlds():
    module_dir = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(module_dir)
    code = (
        "import sys, OptionsCreatorModel; "
        "assert not any(name == 'worlds' or name.startswith('worlds.') for name in sys.modules); "
        "assert not any(name == 'kivy' or name.startswith('kivy.') for name in sys.modules)"
    )

    subprocess.run([sys.executable, "-c", code], cwd=module_dir, env=env, check=True)


def test_standalone_editor_reexports_legacy_helpers():
    module_file = Path(__file__).resolve().parents[2] / "OptionsCreator.py"
    tree = ast.parse(module_file.read_text(encoding="utf-8"))
    imported_names = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "OptionsCreatorModel"
        for alias in node.names
    }

    assert "check_random" in imported_names
    assert "option_can_be_randomized" in imported_names
