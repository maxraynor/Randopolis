"""Run a pytest suite and verify that its critical Randopolis tests actually ran."""

import argparse
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

SUITES = {
    # Report repeated deprecations once per source line and test. Some legacy worlds
    # otherwise emit the same warning hundreds of thousands of times in a single test.
    "compatibility": ("-n", "auto", "-m", "not gui", "-W", "default::DeprecationWarning"),
    "desktop": ("-m", "not gui", "test/programs", "test/test_launcher_catalog.py", "test/options"),
    "web": ("test/webhost",),
    "gui": ("-m", "gui", "test/programs"),
}


# A green GUI job means each of these tests really ran, even if a marker is removed by mistake.
GUI_MODULES = {
    "test_client_hints", "test_client_tiles", "test_launcher_actions", "test_launcher_players_ui",
    "test_launcher_room_dialog", "test_launcher_value_dialog", "test_window_density",
}


def required_modules(suite: str) -> set[str]:
    """Prevent accidental deselection from turning a critical feature green."""
    if suite == "gui":
        return {f"test.programs.{name}" for name in GUI_MODULES}
    required: set[str] = set()
    if suite in {"desktop", "compatibility"}:
        required.update({
            "test.programs.test_launcher_apworlds", "test.programs.test_launcher_generation",
            "test.programs.test_launcher_seed", "test.programs.test_options_creator_model",
            "test.programs.test_common_client_urls",
        })
        if sys.platform == "win32":
            required.add("test.programs.test_launcher_activation")
    if suite in {"web", "compatibility"}:
        required.update({
            "test.webhost.test_activity", "test.webhost.test_host_room", "test.webhost.test_cheese_tracker",
            "test.webhost.test_tracker", "test.webhost.test_sphere_tracker",
        })
    return required


def category(classname: str) -> str:
    if classname.startswith("test.webhost."):
        return "WebHost"
    if classname.startswith("test.ci."):
        return "CI"
    if classname.startswith("test.programs."):
        module = classname.split(".")[2]
        if module == "test_launcher_apworlds":
            return "APWorlds"
        if module in {"test_generate", "test_launcher_generation",
                      "test_launcher_players_ui", "test_launcher_progress", "test_launcher_seed"}:
            return "Génération"
        if module in {"test_multi_server", "test_common_client", "test_common_client_urls"}:
            return "Réseau"
        return "Lanceur et clients"
    if classname.startswith("test.test_launcher"):
        return "Lanceur et clients"
    return "Moteur, options et jeux"


def report(suite: str, xml: Path) -> bool:
    counts: dict[str, Counter[str]] = {}
    missing = required_modules(suite)
    for case in ET.parse(xml).iter("testcase"):
        classname = case.get("classname", "")
        group = counts.setdefault(category(classname), Counter())
        if case.find("failure") is not None or case.find("error") is not None:
            group["failed"] += 1
        elif case.find("skipped") is not None:
            group["skipped"] += 1
        else:
            group["passed"] += 1
            missing.discard(".".join(classname.split(".", 3)[:3]))

    total = sum(counts.values(), Counter[str]())
    lines = [f"### {suite}", "", "| Domaine | Réussites | Échecs | Ignorés |", "| --- | ---: | ---: | ---: |"]
    for name, result in [*sorted(counts.items()), ("Total", total)]:
        lines.append(f"| {name} | {result['passed']} | {result['failed']} | {result['skipped']} |")
    if missing:
        lines.extend(["", "Modules obligatoires sans test réussi — " + ", ".join(sorted(missing))])
    message = "\n".join(lines)
    print(message)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as handle:
            print(message, file=handle)
    return total["passed"] > 0 and not total["failed"] and not missing and (suite != "gui" or not total["skipped"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=SUITES)
    suite = parser.parse_args().suite
    env = os.environ.copy()
    if suite == "gui":
        env["AP_TEST_GUI"] = "1"
        if sys.platform == "win32":
            env.setdefault("KIVY_GL_BACKEND", "angle_sdl2")
            env.setdefault("SDL_AUDIODRIVER", "dummy")
    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp) / "results.xml"
        status = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-rs", "--tb=short", f"--junitxml={xml}", *SUITES[suite]],
            env=env,
        ).returncode
        valid = xml.exists() and report(suite, xml)
        return status or int(not valid)


if __name__ == "__main__":
    sys.exit(main())
