"""Run with python -m unittest discover -s test/ci -t test, before installing dependencies."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import plan


class TestPlan(unittest.TestCase):
    def test_scoped_changes(self) -> None:
        for path, expected in {
            "LauncherUI.py": {"desktop", "quality"},
            "OptionsCreator.py": {"desktop", "quality"},
            "data/launcher.kv": {"desktop"},
            "WebHostLib/static/assets/sphereTracker.js": {"web"},
            "WebHostLib/host.py": {"web", "quality", "hosting", "pterodactyl"},
            "test/hosting/client.py": {"hosting", "quality"},
            "CommonClient.py": {"desktop", "hosting", "quality"},
            "worlds/apquest/docs/setup_en.md": {"web"},
            "deploy/windows/protocol.iss": {"desktop", "windows"},
            "Dockerfile": {"web", "pterodactyl", "hosting"},
            "intset.h": {"native", "core"},
            ".github/actions/randopolis-windows/action.yml": {"windows", "desktop"},
            ".github/workflows/distribution.yml": {"windows", "linux", "pterodactyl"},
            ".github/workflows/native.yml": {"native"},
            ".github/workflows/quality.yml": {"quality"},
        }.items():
            with self.subTest(path=path):
                self.assertEqual(set(plan.select([path])), expected)

    def test_general_changes_and_unavailable_base(self) -> None:
        for paths in (["setup.py"], [".github/workflows/build.yml"], ["test/ci/plan.py"], None):
            self.assertEqual(set(plan.select(paths)), plan.FULL)
        for path in ("BaseClasses.py", "worlds/new/logic.py", "new_engine.py"):
            self.assertTrue({"core", "desktop", "hosting", "web", "quality"} <= set(plan.select([path])))
        self.assertIsNone(plan.changed_paths("0" * 40))
        self.assertIsNone(plan.changed_paths("--invalid"))

    def test_diff_includes_both_sides_of_moves_without_shell_parsing(self) -> None:
        names = b"Launcher old name.py\0WebHostLib/templates/renamed\nfile.html\0"
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)), \
                patch("subprocess.check_output", return_value=names) as diff:
            changed = plan.changed_paths("a" * 40)
        self.assertIn("--no-renames", diff.call_args.args[0])
        self.assertIn("-z", diff.call_args.args[0])
        self.assertEqual(changed, ["Launcher old name.py", "WebHostLib/templates/renamed\nfile.html"])
        self.assertEqual(set(plan.select(changed)), {"desktop", "web", "quality"})

    def test_full_before_merge_and_on_tags_and_manual_runs(self) -> None:
        for event, ref, target, manual in (
            ("pull_request", "refs/pull/42/merge", "main", ""),
            ("push", "refs/tags/V1.2.3", "", ""),
            ("push", "refs/heads/main", "", ""),
            ("workflow_dispatch", "refs/heads/DEV", "", "full"),
            ("workflow_dispatch", "refs/heads/DEV", "", "desktop"),
            ("push", "refs/heads/DEV", "", ""),
            ("pull_request", "refs/pull/42/merge", "DEV", ""),
        ):
            with self.subTest(ref=ref, event=event, manual=manual), tempfile.TemporaryDirectory() as tmp:
                env = dict(GITHUB_EVENT_NAME=event, GITHUB_REF=ref, GITHUB_BASE_REF=target,
                           GITHUB_REF_TYPE="tag" if ref.startswith("refs/tags/") else "branch",
                           PROFILE=manual, GITHUB_OUTPUT=str(Path(tmp) / "out"),
                           GITHUB_STEP_SUMMARY=str(Path(tmp) / "summary"))
                with patch.object(plan, "os", environ=env), patch("sys.argv", ["plan.py", "--github"]), \
                        patch.object(plan, "changed_paths", return_value=["data/launcher.kv"]):
                    plan.main()
                actual = Path(env["GITHUB_OUTPUT"]).read_text(encoding="utf-8").strip()
                expected = plan.PROFILES[manual] if manual else (
                    {"desktop"} if ref.endswith("/DEV") or target == "DEV" else plan.FULL
                )
                values = dict(line.split("=", 1) for line in actual.splitlines())
                self.assertEqual(json.loads(values["checks"]), sorted(expected))
                self.assertEqual(json.loads(values["matrix"]), plan.python_matrix(sorted(expected)))

    def test_gui_has_a_real_windows_job_and_fast_checks_do_not_duplicate_full_suites(self) -> None:
        full = plan.python_matrix(sorted(plan.FULL))
        self.assertEqual(len(full), 5)
        self.assertEqual([j["os"] for j in full if j["suite"] == "gui"], ["windows-latest"])
        self.assertEqual({(j["os"], j["python"]) for j in full if j["suite"] == "compatibility"}, {
            ("ubuntu-latest", "3.12"), ("ubuntu-latest", "3.13"),
            ("windows-latest", "3.13"), ("macos-latest", "3.13"),
        })
        self.assertEqual([j["suite"] for j in plan.python_matrix(["web", "desktop"])], ["web", "desktop", "gui"])
        self.assertEqual(plan.python_matrix(["native"]), [])

    def test_docs_and_ci_only_changes_do_not_republish_the_server(self) -> None:
        self.assertFalse(plan.should_publish_image(["docs/guide.md", "test/programs/test_foo.py"]))
        self.assertTrue(plan.should_publish_image(["WebHostLib/templates/hostRoom.html"]))
        self.assertTrue(plan.should_publish_image(["Dockerfile"]))
