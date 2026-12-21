import os
import unittest
from urllib.parse import quote

from werkzeug.utils import secure_filename

import Utils
import WebHost
from WebHostLib.markdown import render_markdown
from worlds.AutoWorld import AutoWorldRegister
from . import TestBase


class TestDocs(unittest.TestCase):
    world_relevant = True

    @classmethod
    def setUpClass(cls) -> None:
        WebHost.copy_tutorials_files_to_static()

    def test_has_tutorial(self):
        for game_name, world_type in AutoWorldRegister.testable_worlds.items():
            if not world_type.hidden:
                with self.subTest(game_name):
                    tutorials = world_type.web.tutorials
                    self.assertGreater(len(tutorials), 0, msg=f"{game_name} has no setup tutorial.")

                    safe_name = secure_filename(game_name)
                    target_path = Utils.local_path("WebHostLib", "static", "generated", "docs", safe_name)
                    for tutorial in tutorials:
                        self.assertTrue(
                            os.path.isfile(Utils.local_path(target_path, secure_filename(tutorial.file_name))),
                            f'{game_name} missing tutorial file {tutorial.file_name}.'
                        )

    def test_has_game_info(self):
        for game_name, world_type in AutoWorldRegister.testable_worlds.items():
            if not world_type.hidden:
                safe_name = secure_filename(game_name)
                target_path = Utils.local_path("WebHostLib", "static", "generated", "docs", safe_name)
                for game_info_lang in world_type.web.game_info_languages:
                    with self.subTest(game_name):
                        self.assertTrue(
                            os.path.isfile(Utils.local_path(target_path, f'{game_info_lang}_{safe_name}.md')),
                            f'{game_name} missing game info file for "{game_info_lang}" language.'
                        )


class TestHostedGuides(TestBase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        WebHost.copy_tutorials_files_to_static()

    def test_setup_on_each_platform(self) -> None:
        for language, anchors in (
            ("fr", ("installer-archipelago", "playing-with-custom-worlds")),
            ("en", ("generating-a-game", "creating-a-yaml", "playing-with-custom-worlds")),
        ):
            with self.subTest(language=language):
                path = f"/tutorial/Archipelago/setup_{language}"
                redirect = self.client.get(f"/tutorial/Archipelago/setup/{language}")
                self.assertEqual(redirect.status_code, 301)
                self.assertEqual(redirect.location, path)
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                html = response.get_data(as_text=True)
                self.assertIn(f'<article lang="{language}">', html)
                self.assertIn('href="https://github.com/maxraynor/Randopolis/releases"', html)
                self.assertIn("Randopolis-Setup-win-x64.exe", html)
                self.assertIn("randopolis://", html)
                self.assertIn("Jouer avec Archipelago", html)
                self.assertIn('href="https://github.com/ArchipelagoMW/Archipelago/releases"', html)
                self.assertIn(f'href="/tutorial/Archipelago/mac_{language}"', html)
                self.assertIn("alwaysintreble", html)
                for anchor in anchors:
                    self.assertIn(f'id="{anchor}"', html)

    def test_other_guides_and_unknown_file(self) -> None:
        for language in ("fr", "en"):
            with self.subTest(language=language):
                response = self.client.get(f"/tutorial/Archipelago/other_{language}")
                self.assertEqual(response.status_code, 200)
                self.assertIn(b"Installer des APWorlds", response.data)
                self.assertIn(b"Berserker", response.data)
        self.assertEqual(self.client.get("/tutorial/Archipelago/setup_missing").status_code, 404)

    def test_game_guidance_preserves_original_article(self) -> None:
        for game, language in (
            ("APQuest", "en"), ("APQuest", "de"), ("Starcraft 2", "fr"), ("Hollow Knight", "es"),
            ("Hollow Knight", "pt-BR"), ("Muse Dash", "it"), ("Pokemon Emerald", "sv"), ("Stardew Valley", "fr"),
        ):
            if game not in AutoWorldRegister.world_types:
                continue
            with self.subTest(game=game, language=language):
                name = "setup_" + language.lower().replace("-", "_")
                response = self.client.get(f"/tutorial/{quote(game)}/{name}")
                self.assertEqual(response.status_code, 200)
                html = response.get_data(as_text=True)
                note, article = html.split(f'<article lang="{language}">', 1)
                self.assertIn(f'class="randopolis-language-note randopolis-guide" lang="{language}"', note)
                self.assertIn("Jouer avec Archipelago", note)
                self.assertIn("Randopolis V1", note)
                path = f"generated/docs/{secure_filename(game)}"
                original = render_markdown(os.path.join(self.app.static_folder, path, f"{name}.md"),
                                           f"/static/{path}")
                self.assertEqual(article.split("</article>", 1)[0].strip(), original.strip())
                if game == "Starcraft 2":
                    self.assertIn("Randopolis.exe", note)
                    self.assertIn("Client StarCraft II", note)
                    self.assertIn("ArchipelagoStarcraft2Client.exe", article)
                if game == "Stardew Valley":
                    self.assertIn("de votre salle Randopolis", note)
                    self.assertIn("archipelago.gg:12345", article)
