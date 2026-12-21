"""Choose Randopolis checks from the event and the entire Git diff. No third-party dependencies."""

import argparse
import json
import os
import re
import subprocess
from collections.abc import Iterable
from pathlib import Path

# "core" runs the complete test collection on Linux. "full" adds the other three environments.
FULL = frozenset({"full", "core", "desktop", "web", "hosting", "quality", "native",
                  "windows", "linux", "pterodactyl"})
PROFILES = {
    "full": FULL,
    "desktop": {"desktop", "quality"},
    "web": {"web", "hosting", "quality"},
    "distribution": {"windows", "linux", "pterodactyl"},
    "native": {"native"},
}


def changed_paths(base: str) -> list[str] | None:
    """Compare the checked-out tree to the previous tip, or the PR base to its merge commit."""
    if not re.fullmatch(r"[a-f0-9]{40}", base) or base == "0" * 40:
        return None
    if subprocess.run(["git", "cat-file", "-e", f"{base}^{{commit}}"], stderr=subprocess.DEVNULL).returncode:
        return None  # force push or a shallow local checkout
    # Keep both the old and new names for moves across components, including deletions.
    raw = subprocess.check_output(["git", "diff", "--no-renames", "--name-only", "-z", base, "HEAD", "--"])
    return [os.fsdecode(name) for name in raw.split(b"\0") if name]


def infrastructure_checks(path: str) -> set[str]:
    """The central workflow or a shared fixture may affect every check."""
    if path.startswith(".github/actions/randopolis-windows/"):
        return {"windows", "desktop"}
    if path == ".github/workflows/distribution.yml":
        return {"windows", "linux", "pterodactyl"}
    if path == ".github/workflows/native.yml":
        return {"native"}
    if path == ".github/workflows/quality.yml" or path.startswith(
        (".github/pyright", ".github/type_check", "typings/")
    ):
        return {"quality"}
    if path.startswith((".github/workflows/", ".github/actions/", "test/ci/")):
        return set(FULL)
    return set()


def checks_for(path: str) -> set[str]:
    if path.startswith((".github/", "test/ci/", "typings/")):
        return infrastructure_checks(path)
    if path in {"pytest.ini", "ci-requirements.txt", "conftest.py", "test/__init__.py",
                "setup.py", "setup_constraints.txt", "requirements.txt", "ModuleUpdate.py"}:
        return set(FULL)
    if path.startswith("docs/") or "/docs/" in path or path in {"README.md", "LICENSE"}:
        return {"web"}
    if path.startswith(("deploy/windows/", "test/distribution/windows/")) or path.endswith(".iss"):
        return {"windows", "desktop"}
    if path.startswith(("deploy/pterodactyl/", "test/distribution/pterodactyl/")) or path in {
        "Dockerfile", ".dockerignore"
    }:
        return {"pterodactyl", "hosting", "web"}
    if path.startswith(("test/webhost/", "test/browser/", "WebHostLib/static/", "WebHostLib/templates/")):
        return {"web"}
    if path.startswith(("WebHostLib/", "WebHost.py", "deploy/")):
        return {"web", "hosting", "pterodactyl"}
    if path.startswith("test/hosting/"):
        return {"hosting"}
    if path.startswith("test/cpp/"):
        return {"native"}
    if path.endswith((".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".pyx", "CMakeLists.txt")):
        return {"native", "core"}
    if path.startswith(("Launcher", "Randopolis", "OptionsCreator", "ClientUI", "kvui", "data/randopolis",
                        "data/launcher", "test/programs/", "test/test_launcher", "worlds/LauncherComponents")) or (
        "/" not in path and path.endswith(("Client.py", "Adjuster.py"))
    ) or path.endswith(".kv"):
        selected = {"desktop"}
        if path in {"Launcher.py", "LauncherGeneration.py", "CommonClient.py", "worlds/LauncherComponents.py"}:
            selected.add("hosting")
        return selected
    if path.startswith("test/"):
        return {"core"}
    # A new module may be shared by the engine, GUI and server. Err on the side of testing it.
    return {"core", "desktop", "web", "hosting"}


def select(paths: Iterable[str] | None, *, profile: str = "auto") -> list[str]:
    if profile != "auto":
        return sorted(PROFILES[profile])
    if paths is None:
        return sorted(FULL)
    selected: set[str] = set()
    for path in paths:
        selected.update(checks_for(path))
        if path.endswith((".py", ".pyi")):
            selected.add("quality")
    return sorted(selected)


def python_matrix(checks: list[str]) -> list[dict[str, str]]:
    """Each full platform already includes the non-graphical launcher and WebHost tests."""
    matrix: list[dict[str, str]] = []

    def add(suite: str, os_name: str, version: str = "3.13") -> None:
        matrix.append({"suite": suite, "os": os_name, "python": version})

    if "core" in checks:
        add("compatibility", "ubuntu-latest")
    elif "web" in checks:
        add("web", "ubuntu-latest")
    if "full" in checks:
        add("compatibility", "ubuntu-latest", "3.12")
        add("compatibility", "windows-latest")
        add("compatibility", "macos-latest")
    elif "desktop" in checks:
        add("desktop", "windows-latest")
    if "desktop" in checks:
        add("gui", "windows-latest")
    return matrix


def should_publish_image(paths: list[str] | None) -> bool:
    """Preserve the Docker push exclusions on main. No credentials in the plan job."""
    if paths is None:
        return True
    return any(
        p == ".github/workflows/docker.yml"
        or not (p.startswith(("docs/", "deploy/", "test/", ".github/")) or
                p in {"setup.py", ".gitignore", "pytest.ini", "ci-requirements.txt"})
        for p in paths
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="")
    parser.add_argument("--profile", choices=["auto", *PROFILES], default="auto")
    parser.add_argument("--github", action="store_true", help="Read event information from GitHub Actions")
    args = parser.parse_args()
    base, profile = args.base, args.profile
    if args.github:
        if os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch":
            profile = os.environ.get("PROFILE") or "full"
        elif os.environ["GITHUB_REF_TYPE"] == "tag" or os.environ["GITHUB_REF"] == "refs/heads/main" or (
            os.environ.get("GITHUB_BASE_REF") == "main"
        ):
            profile = "full"
        base = os.environ.get("BASE_SHA", "")
    changes = changed_paths(base) if profile == "auto" or os.environ.get("GITHUB_REF") == "refs/heads/main" else None
    checks = select(changes, profile=profile)
    print(json.dumps(checks))
    if args.github:
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            print("checks=" + json.dumps(checks), file=output)
            print("matrix=" + json.dumps(python_matrix(checks)), file=output)
            print("image=" + json.dumps(should_publish_image(changes)), file=output)
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
            print("### Randopolis\n\n" + (", ".join(checks) or "Configuration du dépôt uniquement."), file=summary)


if __name__ == "__main__":
    main()
