"""Run one named pytest suite, retaining failures and rejecting empty or skipped GUI runs."""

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
                      "test_launcher_players_ui", "test_launcher_progress"}:
            return "Génération"
        if module in {"test_multi_server", "test_common_client", "test_common_client_urls"}:
            return "Réseau"
        return "Lanceur et clients"
    if classname.startswith("test.test_launcher"):
        return "Lanceur et clients"
    return "Moteur, options et jeux"


def report(suite: str, xml: Path) -> bool:
    counts: dict[str, Counter[str]] = {}
    modules = set()
    for case in ET.parse(xml).iter("testcase"):
        classname = case.get("classname", "")
        if classname.startswith("test.programs."):
            modules.add(classname.split(".")[2])
        group = counts.setdefault(category(classname), Counter())
        if case.find("failure") is not None or case.find("error") is not None:
            group["failed"] += 1
        elif case.find("skipped") is not None:
            group["skipped"] += 1
        else:
            group["passed"] += 1

    total = sum(counts.values(), Counter[str]())
    lines = [f"### {suite}", "", "| Domaine | Réussites | Échecs | Ignorés |", "| --- | ---: | ---: | ---: |"]
    for name, result in [*sorted(counts.items()), ("Total", total)]:
        lines.append(f"| {name} | {result['passed']} | {result['failed']} | {result['skipped']} |")
    missing = GUI_MODULES - modules if suite == "gui" else set()
    if missing:
        lines.extend(["", "Tests graphiques absents — " + ", ".join(sorted(missing))])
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
