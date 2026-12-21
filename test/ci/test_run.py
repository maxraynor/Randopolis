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
            graphical = "".join(f'<testcase classname="test.programs.{name}"/>' for name in run.GUI_MODULES)
            self.assertTrue(check("gui", graphical))
            self.assertFalse(check("gui", passed))
            self.assertFalse(check("gui", graphical + skipped))
            self.assertTrue(check("compatibility", passed + skipped))
            self.assertFalse(check("compatibility", skipped))
            self.assertFalse(check("compatibility", ""))
            for status in ("error", "failure"):
                self.assertFalse(check("web", passed + f"<testcase><{status}/></testcase>"))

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
                self.assertTrue(run.report("compatibility", xml))
            report = summary.read_text(encoding="utf-8")
            self.assertIn("| APWorlds | 1 | 0 | 0 |", report)
            self.assertIn("| Moteur, options et jeux | 1 | 0 | 0 |", report)
            self.assertIn("| WebHost | 0 | 0 | 1 |", report)
            self.assertIn("| Total | 2 | 0 | 1 |", report)
