"""Regression tests for launcher YAML discovery and isolated selection staging."""

from __future__ import annotations

import hashlib
import unittest
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from LauncherGeneration import (
    COMMENT_FILE_NAME,
    PlayerFile,
    generation_order,
    load_comments,
    player_output_path,
    save_comments,
    scan_players,
    staged_selection,
)


def make_generator(
    folder: Path,
    *,
    players: int = 0,
    allow_quantity: bool = False,
    weights_file_path: str = "weights.yaml",
    meta_file_path: str = "meta.yaml",
):
    return SimpleNamespace(
        player_files_path=folder,
        players=players,
        allow_quantity=allow_quantity,
        weights_file_path=weights_file_path,
        meta_file_path=meta_file_path,
    )


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def import_generate_without_dependency_updates():
    import importlib

    import ModuleUpdate

    with patch.object(ModuleUpdate, "update", return_value=None):
        return importlib.import_module("Generate")


def option_file(name: str = "QA Player", game: str = "APQuest", extra: str = "") -> str:
    return f"name: {name}\ngame:\n  {game}: 1\n{game}: {{}}\n{extra}"


class TestScanPlayers(unittest.TestCase):
    def test_bom_multiple_documents_weighted_choices_and_quantity_without_roll(self):
        with TemporaryDirectory(prefix="launcher yaml sélection ") as temp:
            folder = Path(temp)
            player = folder / "élève avec espaces.YmL"
            player.write_text(
                "\ufeffname:\n  'Zoë: grande': 2\n  'Ignoré': 0\n"
                "game:\n  APQuest: 2\n  'Jeu Étrange': 1\nquantity: 2\n"
                "---\nname: '名字 avec espace'\ngame: [APQuest, 'Jeu Étrange']\nquantity: 1\n---\n",
                encoding="utf-8",
            )

            players = scan_players(make_generator(folder, allow_quantity=True))

            self.assertEqual(len(players), 1)
            self.assertEqual(players[0].path, player.resolve())
            self.assertEqual(players[0].names, ("Zoë: grande", "名字 avec espace"))
            self.assertEqual(players[0].games, ("APQuest", "Jeu Étrange"))
            self.assertEqual(players[0].players, 3)
            self.assertEqual(players[0].error, "")

    def test_invalid_yaml_empty_documents_and_quantities_are_visible(self):
        with TemporaryDirectory(prefix="launcher-invalid-yaml-") as temp:
            folder = Path(temp)
            (folder / "bad.yaml").write_text("game: [unterminated\n", encoding="utf-8")
            (folder / "duplicate.yml").write_text("game: APQuest\ngame: APQuest\n", encoding="utf-8")
            (folder / "scalar.yaml").write_text("just text\n", encoding="utf-8")
            (folder / "empty.YML").write_text("---\n # comment only\n---\n", encoding="utf-8")
            (folder / "zero.yaml").write_text(option_file(extra="quantity: 0\n"), encoding="utf-8")
            (folder / "float.yaml").write_text(option_file(extra="quantity: 1.5\n"), encoding="utf-8")
            (folder / "too_many.yaml").write_text(option_file(extra="quantity: 2\n"), encoding="utf-8")
            (folder / "negative_weight.yaml").write_text(
                "name: QA\ngame:\n  APQuest: -1\nAPQuest: {}\n", encoding="utf-8"
            )

            by_name = {item.path.name: item for item in scan_players(make_generator(folder))}

            self.assertEqual(set(by_name), {
                "bad.yaml", "duplicate.yml", "empty.YML", "float.yaml", "negative_weight.yaml",
                "scalar.yaml", "too_many.yaml", "zero.yaml"
            })
            for item in by_name.values():
                with self.subTest(file=item.path.name):
                    self.assertTrue(item.error)
                    self.assertEqual(item.players, 0)
            self.assertEqual(by_name["zero.yaml"].names, ("QA Player",))
            self.assertEqual(by_name["zero.yaml"].games, ("APQuest",))

    def test_quantity_above_one_requires_configured_permission(self):
        with TemporaryDirectory(prefix="launcher-quantity-") as temp:
            folder = Path(temp)
            (folder / "quantity.yaml").write_text(option_file(extra="quantity: 2\n"), encoding="utf-8")
            record = scan_players(make_generator(folder, allow_quantity=False))[0]
            self.assertIn("désactivé", record.error)
            allowed = scan_players(make_generator(folder, allow_quantity=True))[0]
            self.assertEqual(allowed.players, 2)
            self.assertEqual(allowed.error, "")

    def test_quantity_boolean_matches_generate_yaml_integer_semantics(self):
        with TemporaryDirectory(prefix="launcher-quantity-bool-") as temp:
            folder = Path(temp)
            (folder / "true.yaml").write_text(option_file(extra="quantity: true\n"), encoding="utf-8")
            (folder / "false.yaml").write_text(option_file(extra="quantity: false\n"), encoding="utf-8")
            by_name = {item.path.name: item for item in scan_players(make_generator(folder))}
            self.assertEqual((by_name["true.yaml"].players, by_name["true.yaml"].error), (1, ""))
            self.assertEqual(by_name["false.yaml"].players, 0)
            self.assertTrue(by_name["false.yaml"].error)

    def test_player_file_equality_includes_content_digest(self):
        with TemporaryDirectory(prefix="launcher-player-equality-") as temp:
            folder = Path(temp)
            player = folder / "same-summary.yaml"
            player.write_text(option_file("Stable", "APQuest"), encoding="utf-8")
            before = scan_players(make_generator(folder))[0]
            player.write_text(player.read_text(encoding="utf-8") + "# comment changed\n", encoding="utf-8")
            after = scan_players(make_generator(folder))[0]

            self.assertEqual((before.names, before.games, before.players),
                             (after.names, after.games, after.players))
            self.assertNotEqual(before._sha256, after._sha256)
            self.assertNotEqual(before, after)

    def test_reserved_files_hidden_files_and_directories_are_excluded(self):
        with TemporaryDirectory(prefix="launcher-discovery-") as temp:
            folder = Path(temp)
            (folder / "weights.yaml").write_text("game: APQuest\n", encoding="utf-8")
            (folder / "META.YML").write_text("meta_description: reserved\n", encoding="utf-8")
            (folder / ".hidden.yml").write_text(option_file(), encoding="utf-8")
            (folder / "ignored.txt").write_text(option_file(), encoding="utf-8")
            (folder / "z last.yaml").write_text(option_file("Zed"), encoding="utf-8")
            (folder / "A first.YML").write_text(option_file("Alpha"), encoding="utf-8")
            (folder / "Templates").mkdir()
            (folder / "Templates" / "template.yaml").write_text(option_file(), encoding="utf-8")
            (folder / "nested").mkdir()
            (folder / "nested" / "not-flat.yaml").write_text(option_file(), encoding="utf-8")

            records = scan_players(make_generator(folder, weights_file_path="weights.yaml", meta_file_path="META.YML"))

            self.assertEqual([item.relative_path for item in records], [
                "A first.YML", "nested/not-flat.yaml", "z last.yaml"
            ])
            # A user can deliberately point host.yaml at another directory with that name.
            self.assertEqual(len(scan_players(make_generator(folder / "Templates"))), 1)

    def test_nested_files_are_sorted_and_hidden_templates_and_reserved_paths_are_skipped(self):
        with TemporaryDirectory(prefix="launcher-nested-discovery-") as temp:
            folder = Path(temp)
            (folder / "z folder").mkdir()
            (folder / "A folder" / "nested").mkdir(parents=True)
            (folder / ".hidden").mkdir()
            (folder / "Templates").mkdir()
            (folder / "A folder" / "Templates").mkdir()
            (folder / "z folder" / "same.yaml").write_text(option_file("Zed"), encoding="utf-8")
            (folder / "A folder" / "nested" / "same.yaml").write_text(option_file("Alpha"), encoding="utf-8")
            (folder / "A folder" / "weights.yaml").write_text("description: reserved\n", encoding="utf-8")
            (folder / ".hidden" / "hidden.yaml").write_text(option_file(), encoding="utf-8")
            (folder / "Templates" / "template.yaml").write_text(option_file(), encoding="utf-8")
            (folder / "A folder" / "Templates" / "also-template.yaml").write_text(option_file(), encoding="utf-8")

            records = scan_players(make_generator(folder, weights_file_path="A folder/weights.yaml"))

            self.assertEqual([item.relative_path for item in records], [
                "A folder/nested/same.yaml", "z folder/same.yaml"
            ])
            self.assertEqual([item.names for item in records], [("Alpha",), ("Zed",)])

    def test_outside_directory_symlink_is_skipped(self):
        with TemporaryDirectory(prefix="launcher-link-escape-") as temp:
            root = Path(temp)
            folder = root / "players"
            outside = root / "outside"
            folder.mkdir()
            outside.mkdir()
            (outside / "escape.yaml").write_text(option_file("Outside"), encoding="utf-8")
            link = folder / "outside-link"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable")

            self.assertEqual(scan_players(make_generator(folder)), [])

    def test_comments_are_persistent_plain_text_and_keyed_by_relative_path(self):
        with TemporaryDirectory(prefix="launcher-comments-") as temp:
            folder = Path(temp)
            (folder / "one").mkdir()
            (folder / "two").mkdir()
            first = folder / "one" / "same.yaml"
            second = folder / "two" / "same.yaml"
            first.write_text(option_file("Alice"), encoding="utf-8")
            second.write_text(option_file("Bob"), encoding="utf-8")
            generator = make_generator(folder)
            original_hashes = {first: digest(first), second: digest(second)}

            save_comments(generator, {
                "one/same.yaml": "garder pour le tournoi",
                "two/same.yaml": "[color=red]texte brut[/color]",
            })

            self.assertEqual(load_comments(generator), {
                "one/same.yaml": "garder pour le tournoi",
                "two/same.yaml": "[color=red]texte brut[/color]",
            })
            self.assertTrue((folder / COMMENT_FILE_NAME).is_file())
            self.assertEqual({path: digest(path) for path in original_hashes}, original_hashes)
            self.assertEqual(
                [item.relative_path for item in scan_players(generator)],
                ["one/same.yaml", "two/same.yaml"],
            )

            save_comments(generator, {"two/same.yaml": ""})
            self.assertEqual(load_comments(generator), {})
            self.assertFalse((folder / COMMENT_FILE_NAME).exists())

    def test_invalid_comment_metadata_is_not_overwritten_and_unsafe_keys_fail(self):
        with TemporaryDirectory(prefix="launcher-comment-corrupt-") as temp:
            folder = Path(temp)
            generator = make_generator(folder)
            sidecar = folder / COMMENT_FILE_NAME
            sidecar.write_text("{broken", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "illisible"):
                load_comments(generator)
            with self.assertRaisesRegex(ValueError, "chemin"):
                save_comments(generator, {"../outside.yaml": "unsafe"})
            self.assertEqual(sidecar.read_text(encoding="utf-8"), "{broken")

    def test_default_export_uses_configured_folder_and_preserves_reserved_files(self):
        with TemporaryDirectory(prefix="launcher export ") as temp:
            folder = Path(temp).resolve() / "Mes YAML"
            generator = make_generator(folder, weights_file_path="poids.yaml")
            self.assertEqual(player_output_path(generator, "Zoë"), folder / "Zoë.yaml")
            self.assertEqual(player_output_path(generator, "poids"), folder / "poids-joueur.yaml")
            self.assertEqual(player_output_path(generator, "meta"), folder / "meta-joueur.yaml")
            self.assertEqual(player_output_path(generator, "CON").name, "Joueur-CON.yaml")
            self.assertEqual(player_output_path(generator, "../..").parent, folder)
            self.assertFalse(folder.exists())

    def test_remote_config_requires_classic_mode(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            generator = make_generator(folder, weights_file_path="https://example.invalid/weights.yaml")
            (folder / "test.yaml").write_text(option_file(), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "classique"), staged_selection(generator, scan_players(generator)):
                self.fail("A remote file must not be fetched in the launcher.")


class TestStagedSelection(unittest.TestCase):
    def test_stages_only_selection_and_config_snapshots_and_cleans_up(self):
        with TemporaryDirectory(prefix="launcher selected joueurs ") as temp:
            folder = Path(temp)
            first = folder / "Joueur un.yaml"
            second = folder / "玩家 two.YML"
            unused = folder / "not selected.yaml"
            weights = folder / "poids.yaml"
            meta = folder / "META.YML"
            first.write_text(option_file("Élise", "APQuest"), encoding="utf-8")
            second.write_text(option_file("Mina", "Autre Jeu"), encoding="utf-8")
            unused.write_text(option_file("Nope", "APQuest"), encoding="utf-8")
            weights.write_text("description: test weights\n", encoding="utf-8")
            meta.write_text("meta_description: test metadata\n", encoding="utf-8")
            original_hashes = {path: digest(path) for path in (first, second, unused, weights, meta)}
            generator = make_generator(
                folder, players=8, weights_file_path="poids.yaml", meta_file_path="META.YML"
            )
            scanned = {item.path: item for item in scan_players(generator)}
            selected = [scanned[first.resolve()], scanned[second.resolve()]]

            with staged_selection(generator, selected) as arguments:
                self.assertEqual(arguments[arguments.index("--multi") + 1], "2")
                self.assertNotIn("--allow_quantity", arguments)
                player_dir = Path(arguments[arguments.index("--player_files_path") + 1])
                self.assertEqual({path.name for path in player_dir.iterdir()}, {first.name, second.name})
                staged_weights = Path(arguments[arguments.index("--weights_file_path") + 1])
                staged_meta = Path(arguments[arguments.index("--meta_file_path") + 1])
                self.assertEqual(staged_weights.read_text(encoding="utf-8"), weights.read_text(encoding="utf-8"))
                self.assertEqual(staged_meta.read_text(encoding="utf-8"), meta.read_text(encoding="utf-8"))
                stage_root = player_dir.parent
                self.assertFalse(unused.name in {p.name for p in player_dir.iterdir()})
            self.assertFalse(stage_root.exists())
            self.assertEqual({path: digest(path) for path in original_hashes}, original_hashes)

    def test_external_weights_and_meta_are_copied_and_passed_as_absolute_paths(self):
        with TemporaryDirectory(prefix="launcher-external-config-") as temp:
            root = Path(temp)
            folder = root / "Player options with spaces"
            config = root / "Settings outside player folder"
            folder.mkdir()
            config.mkdir()
            player = folder / "選択された.yaml"
            player.write_text(option_file("Joueur Unicode", "APQuest"), encoding="utf-8")
            weights = config / "weights space.yaml"
            meta = config / "meta space.yaml"
            weights.write_text("description: external weights\n", encoding="utf-8")
            meta.write_text("meta_description: external meta\n", encoding="utf-8")
            original_hashes = {path: digest(path) for path in (player, weights, meta)}
            generator = make_generator(
                folder, weights_file_path=str(weights.resolve()), meta_file_path=str(meta.resolve())
            )
            selected = scan_players(generator)

            with staged_selection(generator, selected) as arguments:
                generate = import_generate_without_dependency_updates()

                defaults = SimpleNamespace(
                    player_files_path=str(folder), players=0, allow_quantity=False,
                    weights_file_path="weights.yaml", meta_file_path="meta.yaml",
                    spoiler=3, race=False, loglevel="info", logtime=False,
                    plando_options="bosses, connections, texts",
                )
                settings_stub = SimpleNamespace(
                    generator=defaults, general_options=SimpleNamespace(output_path="output")
                )
                with patch("settings.get_settings", return_value=settings_stub):
                    parsed = generate.mystery_argparse([*arguments, "--seed", "10", "--skip_output"])
                staged_weights = Path(parsed.weights_file_path)
                staged_meta = Path(parsed.meta_file_path)
                self.assertNotEqual(staged_weights, weights.resolve())
                self.assertNotEqual(staged_meta, meta.resolve())
                self.assertEqual(staged_weights.read_text(encoding="utf-8"), weights.read_text(encoding="utf-8"))
                self.assertEqual(staged_meta.read_text(encoding="utf-8"), meta.read_text(encoding="utf-8"))
                self.assertTrue(staged_weights.is_absolute())
                self.assertTrue(staged_meta.is_absolute())

            self.assertEqual({path: digest(path) for path in original_hashes}, original_hashes)

    def test_staging_does_not_parse_unselected_invalid_files(self):
        with TemporaryDirectory(prefix="launcher-select-only-") as temp:
            folder = Path(temp)
            valid = folder / "selected.yaml"
            invalid = folder / "not selected.yaml"
            valid.write_text(option_file("Selected"), encoding="utf-8")
            invalid.write_text("game: [broken\n", encoding="utf-8")
            generator = make_generator(folder)
            selected = [next(item for item in scan_players(generator) if item.path == valid.resolve())]
            with staged_selection(generator, selected) as arguments:
                player_dir = Path(arguments[arguments.index("--player_files_path") + 1])
                self.assertEqual([path.name for path in player_dir.iterdir()], [valid.name])

    def test_temporary_copy_is_removed_when_caller_raises(self):
        with TemporaryDirectory(prefix="launcher-stage-error-") as temp:
            folder = Path(temp)
            player = folder / "selected.yaml"
            player.write_text(option_file("Selected"), encoding="utf-8")
            generator = make_generator(folder)
            selected = scan_players(generator)
            stage_root = None
            with self.assertRaisesRegex(RuntimeError, "caller failure"):
                with staged_selection(generator, selected) as arguments:
                    stage_root = Path(arguments[arguments.index("--player_files_path") + 1]).parent
                    raise RuntimeError("caller failure")
            self.assertIsNotNone(stage_root)
            self.assertFalse(stage_root.exists())

    def test_duplicate_nested_basenames_stage_without_overwrite_and_keep_default_names(self):
        with TemporaryDirectory(prefix="launcher-collision-stage-") as temp:
            folder = Path(temp)
            (folder / "groupe A").mkdir()
            (folder / "groupe B").mkdir()
            (folder / "groupe C").mkdir()
            first = folder / "groupe A" / "same.yaml"
            second = folder / "groupe B" / "same.yaml"
            defaulted = folder / "groupe C" / "same.yaml"
            first.write_text(option_file("Alice"), encoding="utf-8")
            second.write_text(option_file("Bob"), encoding="utf-8")
            defaulted.write_text("game: APQuest\nAPQuest: {}\n", encoding="utf-8")
            original_hashes = {path: digest(path) for path in (first, second, defaulted)}
            generator = make_generator(folder)
            selected = scan_players(generator)
            snapshots = []
            order = generation_order(selected[::-1])
            # TemporaryDirectory can return an 8.3 alias on Windows or /var on macOS.
            expected = [path.resolve(strict=True) for path in (first, second, defaulted)]
            self.assertEqual([item.path for item, name in order], expected)

            for _ in range(2):
                with staged_selection(generator, selected) as arguments:
                    player_dir = Path(arguments[arguments.index("--player_files_path") + 1])
                    staged = sorted(path.name for path in player_dir.iterdir())
                    snapshots.append(staged)
                    self.assertEqual(len(staged), 3)
                    self.assertEqual(len({name.casefold() for name in staged}), 3)
                    self.assertEqual(staged, [name for item, name in order])
                    self.assertEqual((player_dir / staged[0]).read_bytes(), first.read_bytes())
                    self.assertEqual((player_dir / staged[1]).read_bytes(), second.read_bytes())
                    staged_records = scan_players(make_generator(player_dir))
                    self.assertEqual({name for item in staged_records for name in item.names}, {
                        "Alice", "Bob", "same"
                    })
                    self.assertTrue(all(not item.error for item in staged_records))

            self.assertEqual(snapshots[0], snapshots[1])
            self.assertEqual({path: digest(path) for path in original_hashes}, original_hashes)

    def test_allow_quantity_flag_and_actual_generate_control_run(self):
        with TemporaryDirectory(prefix="launcher generate contrôle-") as temp:
            root = Path(temp)
            folder = root / "Players perso"
            folder.mkdir()
            config = root / "Config externe"
            config.mkdir()
            player = folder / "APQuest choisi.yaml"
            external_weights = config / "weights.yml"
            external_meta = config / "meta.yml"
            player.write_text(option_file("QA-%number%", "APQuest", extra="quantity: 2\n"), encoding="utf-8")
            external_weights.write_text("description: test external weights\n", encoding="utf-8")
            external_meta.write_text("meta_description: test external meta\n", encoding="utf-8")
            original_hash = digest(player)
            original_config_hashes = {external_weights: digest(external_weights), external_meta: digest(external_meta)}
            generator = make_generator(
                folder, allow_quantity=True,
                weights_file_path=str(external_weights.resolve()),
                meta_file_path=str(external_meta.resolve()),
            )
            selected = scan_players(generator)
            self.assertEqual(len(selected), 1)

            # Run Generate.py + Main.py in a temporary local/user path. --skip_output
            # still exercises option parsing and world generation without writing a seed.
            generate = import_generate_without_dependency_updates()
            import Main
            import settings
            import Utils

            run_root = root / "runtime"
            run_root.mkdir()
            with (
                chdir(run_root),
                patch.object(Utils.user_path, "cached_path", str(run_root), create=True),
                patch.object(settings.get_settings, "_cache", settings.Settings(None), create=True),
                staged_selection(generator, selected) as staged_args,
            ):
                options = generate.mystery_argparse([*staged_args, "--seed", "12345", "--skip_output",
                                                     "--outputpath", str(run_root / "output")])
                args, seed = generate.main(options)
                multiworld = Main.main(args, seed)
                self.assertEqual(seed, 12345)
                self.assertEqual(multiworld.players, 2)
                self.assertEqual(multiworld.worlds[1].game, "APQuest")
                self.assertEqual(multiworld.worlds[2].game, "APQuest")
                self.assertIn("--allow_quantity", staged_args)

            self.assertEqual(digest(player), original_hash)
            self.assertEqual(
                {path: digest(path) for path in original_config_hashes}, original_config_hashes
            )

    def test_empty_invalid_deleted_outside_duplicate_and_stale_selections_fail(self):
        with TemporaryDirectory(prefix="launcher stale-") as temp:
            folder = Path(temp) / "players"
            folder.mkdir()
            first = folder / "first.yaml"
            second = folder / "second.yaml"
            first.write_text(option_file("First"), encoding="utf-8")
            second.write_text(option_file("Second"), encoding="utf-8")
            generator = make_generator(folder)
            scanned = scan_players(generator)

            with self.assertRaises(ValueError):
                with staged_selection(generator, []):
                    pass
            with self.assertRaises(ValueError):
                with staged_selection(generator, None):  # type: ignore[arg-type]
                    pass
            with self.assertRaises(ValueError):
                with staged_selection(generator, [scanned[0], scanned[0]]):
                    pass

            first.write_text(option_file("Changed"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "changé"):
                with staged_selection(generator, [scanned[0]]):
                    pass

            refreshed = scan_players(generator)
            first.unlink()
            with self.assertRaisesRegex(ValueError, "supprimé"):
                with staged_selection(generator, [refreshed[0]]):
                    pass

            outside = Path(temp) / "outside.yaml"
            outside.write_text(option_file("Outside"), encoding="utf-8")
            forged = PlayerFile(outside, ("Outside",), ("APQuest",), 1, "", digest(outside))
            with self.assertRaisesRegex(ValueError, "hors du dossier"):
                with staged_selection(generator, [forged]):
                    pass


if __name__ == "__main__":
    unittest.main()
