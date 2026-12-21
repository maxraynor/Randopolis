import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import run


class TestReports(unittest.TestCase):
    def test_skip_and_failure_policy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch.object(run, "os", environ={}):
            xml = Path(tmp) / "results.xml"

            def check(suite: str, data: str) -> bool:
                xml.write_text(f"<testsuites><testsuite>{data}</testsuite></testsuites>", encoding="utf-8")
                return run.report(suite, xml)

            passed = "<testcase/>"
            skipped = "<testcase><skipped/></testcase>"
            for suite in run.SUITES:
                with self.subTest(suite=suite):
                    modules = sorted(run.required_modules(suite))
                    self.assertTrue(modules)
                    first = f'<testcase classname="{modules[0]}.Case">'
                    others = "".join(f'<testcase classname="{name}"/>' for name in modules[1:])
                    complete = first + "</testcase>" + others
                    self.assertTrue(check(suite, complete))
                    self.assertEqual(check(suite, complete + skipped), suite != "gui")
                    self.assertFalse(check(suite, others + passed))
                    self.assertFalse(check(suite, first + "<skipped/></testcase>" + others))
                    self.assertFalse(check(suite, ""))
                    for status in ("error", "failure"):
                        self.assertFalse(check(suite, complete + f"<testcase><{status}/></testcase>"))

    def test_compatibility_covers_desktop_and_web_including_windows_specific_activation(self) -> None:
        for platform in ("linux", "win32", "darwin"):
            with self.subTest(platform=platform), patch("sys.platform", platform):
                full = run.required_modules("compatibility")
                self.assertEqual(full, run.required_modules("desktop") | run.required_modules("web"))
                self.assertIn("test.programs.test_launcher_seed", full)
                self.assertIn("test.webhost.test_cheese_tracker", full)
                self.assertEqual("test.programs.test_launcher_activation" in full, platform == "win32")

    def test_summary_separates_randopolis_and_compatibility(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            xml = Path(tmp) / "results.xml"
            summary = Path(tmp) / "summary.md"
            xml.write_text(
                '<testsuites><testsuite><testcase classname="test.programs.test_launcher_apworlds"/>'
                '<testcase classname="test.webhost.test_sphere_tracker.TestTracker"><skipped/></testcase>'
                '<testcase classname="worlds.apquest.test.TestQuest"/></testsuite></testsuites>'
            )
            with patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)):
                self.assertFalse(run.report("compatibility", xml))  # deliberately incomplete
            report = summary.read_text(encoding="utf-8")
            self.assertIn("test.programs.test_launcher_seed", report)
            self.assertIn("| APWorlds | 1 | 0 | 0 |", report)
            self.assertIn("| Moteur, options et jeux | 1 | 0 | 0 |", report)
            self.assertIn("| WebHost | 0 | 0 | 1 |", report)
            self.assertIn("| Total | 2 | 0 | 1 |", report)
