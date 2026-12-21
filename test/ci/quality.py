"""Block broken Python and CI tooling. Keep style and legacy strict typing findings visible separately."""

import os
import subprocess
import sys
from pathlib import Path

from test.ci.plan import changed_paths

MYPY = ["--strict", "--explicit-package-bases"]


def main() -> None:
    paths = changed_paths(os.environ.get("BASE_SHA", ""))
    # Use tracked files even after the dependency installer has written caches and templates.
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "*.py", "*.pyi"]).split(b"\0")
    files = [os.fsdecode(name) for name in tracked if name]
    python = sys.executable
    subprocess.run([python, "-m", "flake8", "--select=E9,F63,F7,F82", "--ignore=F824", "--", *files], check=True)
    # Resolve modules from the project root, including deploy/ and test/browser/ namespace packages.
    subprocess.run([python, "-m", "mypy", *MYPY, "--follow-imports=skip",
                    "test/ci", "deploy/pterodactyl/sync_application.py"], check=True)

    # Existing AP modules have no global strict-typing/style baseline. Report only touched files.
    edited = sorted(set(files).intersection(paths or ()))
    if not edited:
        return
    reports = Path(os.environ["RUNNER_TEMP"]) / "analysis"
    reports.mkdir(exist_ok=True)
    for tool, flags in (
        ("flake8", ["--max-complexity=14", "--max-doc-length=120", "--max-line-length=120"]),
        ("mypy", [*MYPY, "--follow-imports=silent"]),
    ):
        with (reports / f"{tool}.txt").open("w", encoding="utf-8") as log:
            result = subprocess.run([python, "-m", tool, *flags, "--", *edited], stdout=log)
        if result.returncode == 1:
            print(f"::warning::{tool} signale des écarts dans les fichiers modifiés ou leurs dépendances. "
                  "Voir le rapport non bloquant analyse-python.")
        elif result.returncode:
            # Show tool failures directly in the job log as well as in the artifact.
            print((reports / f"{tool}.txt").read_text(encoding="utf-8")[-4000:])
            result.check_returncode()


if __name__ == "__main__":
    main()
