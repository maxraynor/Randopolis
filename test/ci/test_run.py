import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import run


class TestReports(unittest.TestCase):
    def test_skip_and_failure_policy(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(run, "os", environ={}):
            xml = Path(tmp) / "results.xml"

            def check(suite, data):
                xml.write_text(f"<testsuites><testsuite>{data}</testsuite></testsuites>", encoding="utf-8")
                return run.report(suite, xml)

            passed = "<testcase/>"
            skipped = "<testcase><skipped/></testcase>"
            self.assertTrue(check("gui", passed))
            self.assertTrue(check("compatibility", passed + skipped))
            self.assertFalse(check("gui", passed + skipped))
            self.assertFalse(check("compatibility", skipped))
            self.assertFalse(check("compatibility", ""))
            for status in ("error", "failure"):
                self.assertFalse(check("web", passed + f"<testcase><{status}/></testcase>"))
