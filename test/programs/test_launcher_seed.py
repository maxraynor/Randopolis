"""Run a real impossible seed and retry from the launcher with a valid YAML."""

import sys
import zipfile
from pathlib import Path

import pytest

from LauncherGeneration import scan_players, staged_selection
from LauncherProgress import is_unbeatable, run_generator
from .test_launcher_apworlds import make_apworld
from .test_launcher_generation import make_generator, option_file


def test_unbeatable_seed_and_retry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Every check is reachable, but victory needs two keys and the world has only one.
    make_apworld(tmp_path / "worlds" / "two_keys.apworld", "two_keys", "Two Keys", """\
from BaseClasses import Item, ItemClassification, Region
from worlds.AutoWorld import World


class TwoKeys(World):
    game = "Two Keys"
    item_name_to_id = {"Key": 1}
    location_name_to_id = {"Chest": 1}

    def create_regions(self):
        menu = Region("Menu", self.player, self.multiworld)
        self.multiworld.regions.append(menu)
        menu.add_locations(self.location_name_to_id)

    def create_items(self):
        self.multiworld.itempool.append(Item("Key", ItemClassification.progression, 1, self.player))

    def set_rules(self):
        self.set_completion_rule(lambda state: state.has("Key", self.player, 2))
""")
    players = tmp_path / "Players"
    nested = players / "Session"
    nested.mkdir(parents=True)
    for game in ("Two Keys", "APQuest"):
        (nested / f"{game}.yaml").write_text(option_file("Player", game), encoding="utf-8")
    config = make_generator(players)
    available = {item.path.stem: item for item in scan_players(config)}
    output = tmp_path / "output"

    # Isolate world discovery, settings, output and logs without changing the generation code.
    monkeypatch.setenv("SKIP_REQUIREMENTS_UPDATE", "true")
    source = str(Path(__file__).resolve().parents[2])
    monkeypatch.chdir(tmp_path)
    entry = """\
import os, runpy, sys
sys.path.insert(0, sys.argv.pop(1))
import Utils
Utils.user_path.cached_path = os.getcwd()
runpy.run_module("Generate", run_name="__main__")
"""

    def generate(game: str) -> tuple[bool, str, list[int]]:
        stages: list[int] = []
        with staged_selection(config, [available[game]]) as args:
            success, log = run_generator(
                [sys.executable, "-c", entry, source, *args, "--seed", "42", "--outputpath", str(output)],
                lambda number, _: stages.append(number),
            )
        return success, log, stages

    success, log, stages = generate("Two Keys")
    assert not success and is_unbeatable(log), log
    assert stages[-1] == 7 and 8 not in stages
    assert not list(output.glob("*.zip"))

    success, log, stages = generate("APQuest")
    assert success and not is_unbeatable(log), log
    assert sorted(set(stages)) == list(range(2, 9))
    archive, = output.glob("*.zip")
    with zipfile.ZipFile(archive) as seed:
        assert seed.testzip() is None
        assert any(name.endswith(".archipelago") for name in seed.namelist())
