"""The launcher follows a child process without changing the generator or its exit status."""

import sys

from LauncherProgress import STEPS, is_unbeatable, run_generator


def run_child(source):
    updates = []
    result = run_generator([sys.executable, "-c", source], lambda step, count: updates.append((step, count)))
    return result, updates


def test_progress_follows_real_messages_in_order():
    result, updates = run_child("""
import sys
assert input() == ''
print("P1 Weights: Lona.yaml >> sample")
print("Creating MultiWorld.")
print("Running Item Plando.")
print("Current fill step (Progression) at 500/2000 items placed.")
print("Current fill step (Progression) at 500/2000 items placed.")
print("Custom output: Creating final archive at some path")
print("Balancing multiworld progression for 3 Players.")
print("Beginning output...")
print("Generating output files (2/5).", file=sys.stderr)
print("Calculating playthrough.")
print("Creating final archive at example.zip")
print("Creating MultiWorld.")
print("Terminé.")
""")
    assert result[0] and result[1].endswith("Terminé.")
    assert updates == [(2, ""), (3, ""), (4, ""), (5, ""), (5, "500/2000"), (6, ""),
                       (7, ""), (7, "2/5"), (len(STEPS), "")]


def test_empty_error_and_non_utf8_diagnostic():
    assert run_child("raise SystemExit(7)") == ((False, "Le générateur a renvoyé le code 7."), [(2, "")])
    result, updates = run_child(r"""
import sys
print("Creating final archive at test.zip")
sys.stdout.buffer.write(b'x' * 100000 + b'\n\xff echec')
raise SystemExit(1)
""")
    assert not result[0] and result[1].endswith("\ufffd echec")
    assert len(result[1]) <= 8192
    assert updates == [(2, ""), (len(STEPS), "")]


def test_missing_steps_are_never_invented():
    result, updates = run_child("print('Done. Skipped output/spoiler generation.')")
    assert result[0]
    assert updates == [(2, "")]


def test_unbeatable_survives_a_large_placement_dump_and_next_run_succeeds():
    (success, log), updates = run_child("""
print("Beginning output...")
print("Fill.FillError: Game appears as unbeatable. Aborting.")
print("All Placements:")
print("(Chest, Junk), " * 10000)
raise SystemExit(1)
""")
    assert not success and is_unbeatable(log) and len(log) <= 8192
    assert updates[-1] == (7, "")
    (success, log), updates = run_child("""
print("P1 Weights: Lona.yaml >> Game appears as unbeatable. Aborting.")
print("Creating final archive at ok.zip")
""")
    assert success and not is_unbeatable(log) and updates[-1] == (8, "")
