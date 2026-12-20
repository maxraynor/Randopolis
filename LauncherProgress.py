"""Follow the stock generator's output without importing it into the launcher."""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Callable, Sequence

STEPS = (
    "Préparation des YAML",
    "Chargement des APWorlds",
    "Lecture des options",
    "Création du multiworld",
    "Placement des objets",
    "Équilibrage de la progression",
    "Vérification et création des fichiers",
    "Création de l'archive",
)
_LOG_LIMIT = 8192
_FILL_ERRORS = ("Fill.FillError: ", "FillError: ")
# Match the start of the actual messages in Generate, Main and Fill. Avoid
# displaying arbitrary log text (including paths and player YAML descriptions).
_MARKERS = (
    (3, ("Weights: ", "Meta: ", "P1 Weights: ", "Generating for ", "Archipelago Version ")),
    (4, ("Creating MultiWorld.", "Creating Items.", "Calculating Access Rules.")),
    (5, ("Running Item Plando.", "Running Pre Main Fill.", "Filling the multiworld with ", "Current fill step (")),
    (6, ("Balancing multiworld progression ", "Progression balancing skipped.", "Running pre-output steps.")),
    (7, ("Beginning output...", "Generating output files (", "Calculating playthrough.")),
    (8, ("Creating final archive at ",)),
)
_OUTPUT_COUNT = re.compile(r"Generating output files \((\d+/\d+)\)")
_FILL_COUNT = re.compile(r"Current fill step \([^)]+\) at (\d+/\d+) items placed\.")


def _step(line: str) -> tuple[int, str]:
    for number, markers in _MARKERS:
        if line.startswith(markers):
            if match := _FILL_COUNT.match(line) or _OUTPUT_COUNT.match(line):
                return number, match[1]
            return number, ""
    return 0, ""


def is_unbeatable(log: str) -> bool:
    """Distinguish an actual failed victory check from e.g. a YAML description."""
    return any(line.startswith(_FILL_ERRORS) and "Game appears as unbeatable" in line for line in log.splitlines())


def run_generator(command: Sequence[str], on_step: Callable[[int, str], None]) -> tuple[bool, str]:
    """Drain output on the worker thread and retain the same bounded diagnostic tail as before."""
    tail = bytearray()
    fill_error = ""
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
    ) as process:
        assert process.stdin is not None and process.stdout is not None
        try:
            # Generate registers a "Press enter to close" prompt for failures.
            with process.stdin:
                process.stdin.write(b"\n")
        except BrokenPipeError:
            pass
        current = (2, "")
        on_step(*current)
        while chunk := process.stdout.readline(_LOG_LIMIT):
            tail.extend(chunk)
            del tail[:-_LOG_LIMIT]
            line = chunk.decode("utf-8", errors="replace")
            # FillError appends every placement to its message. In a large run
            # the entire traceback, including the cause, falls out of the tail.
            if line.startswith(_FILL_ERRORS):
                fill_error = line.strip()[:1024]
            step, detail = _step(line)
            if step > current[0] or (step == current[0] and detail and detail != current[1]):
                current = (step, detail)
                on_step(*current)
        code = process.wait()
    log = tail.decode("utf-8", errors="replace").strip()
    if code:
        if fill_error and fill_error not in log:
            log = fill_error + "\n…\n" + log[-(_LOG_LIMIT - len(fill_error) - 3):]
        return False, log or f"Le générateur a renvoyé le code {code}."
    return True, log
