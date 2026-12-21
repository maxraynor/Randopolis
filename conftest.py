from __future__ import annotations

import os
import re

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--ap-fill-seed", type=int, help="Replay one WorldTestBase.test_fill with its reported seed.")


def pytest_collection_finish(session: pytest.Session) -> None:
    seed = session.config.getoption("--ap-fill-seed")
    if seed is None:
        return

    from test.bases import WorldTestBase

    # Never silently reuse a seed for an entire suite, or for a custom setup that might ignore it.
    item = session.items[0] if len(session.items) == 1 else None
    case = getattr(item, "instance", None)
    if (item is None or not isinstance(case, WorldTestBase) or item.name != "test_fill"
            or type(case).test_fill is not WorldTestBase.test_fill or not case.run_default_tests
            or type(case).setUp is not WorldTestBase.setUp or not case.auto_construct
            or type(case).world_setup is not WorldTestBase.world_setup):
        raise pytest.UsageError("--ap-fill-seed requires exactly one standard WorldTestBase.test_fill node.")
    case._replay_fill_seed = seed


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter) -> None:
    """Keep the original failure visible and include a command for reproducing the draw."""
    if hasattr(terminalreporter.config, "workerinput"):
        return  # The xdist controller also receives failures from each worker.
    for report in terminalreporter.getreports("failed"):
        if not re.fullmatch(r"worlds/(?:[\w-]+/)+\w+\.py::\w+::test_fill", report.nodeid):
            continue
        # xdist may serialize the subtest seed as a quoted string.
        context = getattr(report, "context", None)
        seed = str(getattr(context, "kwargs", {}).get("seed", "")).strip("'\"")
        if seed.isdecimal():
            command = f"python -m pytest --ap-fill-seed {seed} {report.nodeid}"
            terminalreporter.write_line(f"Rejouer le placement · {command}")
            if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
                with open(summary, "a", encoding="utf-8") as handle:
                    print(f"Rejouer le placement avec `{command}`", file=handle)


def pytest_configure(config):
    # AP_TEST_WORLDS implies `-m world` unless an explicit -m was given; the scoping itself lives in
    # worlds/__init__
    if os.environ.get("AP_TEST_WORLDS") and not config.option.markexpr:
        config.option.markexpr = "world"


def pytest_ignore_collect(collection_path, config):
    # skip worlds/<world>/... for any world not named, so other worlds are never imported
    env = os.environ.get("AP_TEST_WORLDS")
    if not env:
        return None
    selected = {name.strip() for name in env.split(",") if name.strip()}
    parts = collection_path.parts
    if "worlds" in parts:
        i = parts.index("worlds")
        if i + 1 < len(parts) and parts[i + 1] not in selected:
            return True
    return None


def pytest_collection_modifyitems(items):
    # mark for `-m world`: classes with `world_relevant = True`, plus anything under worlds/ (nodeid is
    # always "/"-separated and relative to rootdir)
    for item in items:
        if getattr(getattr(item, "cls", None), "world_relevant", False) or \
                item.nodeid.split("/", 1)[0] == "worlds":
            item.add_marker("world")
