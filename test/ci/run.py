"""Run one named pytest suite, retaining failures and rejecting empty or skipped GUI runs."""

import argparse
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

SUITES = {
    "compatibility": ("-n", "auto", "-m", "not gui"),
    "desktop": ("-m", "not gui", "test/programs", "test/test_launcher_catalog.py", "test/options"),
    "web": ("test/webhost",),
    "gui": ("-m", "gui", "test/programs"),
}


def report(suite: str, xml: Path) -> bool:
    cases = ET.parse(xml).findall(".//testcase")
    skipped = sum(case.find("skipped") is not None for case in cases)
    failed = sum(case.find("failure") is not None or case.find("error") is not None for case in cases)
    passed = len(cases) - skipped - failed
    result = f"**{suite}** · réussites {passed} · échecs {failed} · tests ignorés {skipped}"
    print(result)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as handle:
            print(result, file=handle)
    return passed > 0 and failed == 0 and (suite != "gui" or skipped == 0)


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
