import os
import unittest
from tempfile import NamedTemporaryFile

from mistune import HTMLRenderer, Markdown

from WebHostLib.markdown import ImgUrlRewriteInlineParser, render_markdown


class ImgUrlRewriteTest(unittest.TestCase):
    markdown: Markdown
    base_url = "/static/generated/docs/some_game"

    def setUp(self) -> None:
        self.markdown = Markdown(
            renderer=HTMLRenderer(escape=False),
            inline=ImgUrlRewriteInlineParser(self.base_url),
        )

    def test_relative_img_rewrite(self) -> None:
        html = self.markdown("![Image](image.png)")
        self.assertIn(f'src="{self.base_url}/image.png"', html)

    def test_absolute_img_no_rewrite(self) -> None:
        html = self.markdown("![Image](/image.png)")
        self.assertIn(f'src="/image.png"', html)
        self.assertNotIn(self.base_url, html)

    def test_remote_img_no_rewrite(self) -> None:
        html = self.markdown("![Image](https://example.com/image.png)")
        self.assertIn(f'src="https://example.com/image.png"', html)
        self.assertNotIn(self.base_url, html)

    def test_relative_link_no_rewrite(self) -> None:
        # A regular link to an image must keep its original target.
        html = self.markdown("[Link](image.png)")
        self.assertIn(f'href="image.png"', html)
        self.assertNotIn(self.base_url, html)

    def test_absolute_link_no_rewrite(self) -> None:
        html = self.markdown("[Link](/image.png)")
        self.assertIn(f'href="/image.png"', html)
        self.assertNotIn(self.base_url, html)

    def test_auto_link_no_rewrite(self) -> None:
        html = self.markdown("<https://example.com/image.png>")
        self.assertIn(f'href="https://example.com/image.png"', html)
        self.assertNotIn(self.base_url, html)

    def test_hosted_game_actions_use_current_site(self) -> None:
        html = self.markdown(
            "[Generate](https://archipelago.gg/generate) "
            "[Options](https://archipelago.gg/games/Kingdom%20Hearts/player-options) "
            "[Downloads](https://github.com/ArchipelagoMW/Archipelago/releases)"
        )
        self.assertIn('href="/generate"', html)
        self.assertIn('href="/games/Kingdom%20Hearts/player-options"', html)
        self.assertIn('href="https://github.com/ArchipelagoMW/Archipelago/releases"', html)

    def test_relative_img_to_other_game(self) -> None:
        html = self.markdown("![Image](../../generic/docs/image.png)")
        self.assertIn(f'src="{self.base_url}/../Archipelago/image.png"', html)


class RenderMarkdownTest(unittest.TestCase):
    """Tests that render_markdown does the right thing."""
    base_url = "/static/generated/docs/some_game"

    def render_guide(self, text: str) -> str:
        with NamedTemporaryFile(mode="w", encoding="utf-8", delete=False) as guide:
            self.addCleanup(os.unlink, guide.name)
            guide.write(text)
        return render_markdown(guide.name, self.base_url)

    def test_links_to_nested_headings(self) -> None:
        html = self.render_guide(
            "[Start](#Missions) [Next](#missions-1) [Options](#R%C3%A9glages!)\n\n"
            "##### Missions\n\n### Missions\n\n#### Réglages!\n"
        )
        self.assertIn('<h5 id="missions">Missions</h5>', html)
        self.assertIn('<h3 id="missions-1">', html)
        self.assertIn('<h4 id="réglages">Réglages!</h4>', html)
        self.assertIn('href="#missions">Start</a>', html)
        self.assertIn('href="#missions-1">Next</a>', html)
        self.assertIn('href="#réglages">Options</a>', html)

    def test_legacy_guide_targets_only(self) -> None:
        html = self.render_guide(
            "[Generate](../../Archipelago/setup/en#generating-a-game)\n"
            "[Commands](/tutorial/Archipelago/commands/en#remote-commands)\n"
            "[Term](/glossary/en/#burger-king-/-bk-mode)\n"
            "[Other](https://example.org/tutorial/Archipelago/commands/en#remote-commands)\n"
            '[Manual](#ManualAnchor) <a id="ManualAnchor"></a>\n\n'
            "`[Code](/tutorial/Archipelago/commands/en#remote-commands)`\n"
        )
        self.assertIn('href="/tutorial/Archipelago/setup_en#generating-a-game"', html)
        self.assertIn('href="/tutorial/Archipelago/commands_en#server-commands"', html)
        self.assertIn('href="/glossary/en/#burger-king--bk-mode"', html)
        self.assertIn('href="https://example.org/tutorial/Archipelago/commands/en#remote-commands"', html)
        self.assertIn('href="#ManualAnchor"', html)
        self.assertIn('<code>[Code](/tutorial/Archipelago/commands/en#remote-commands)</code>', html)

    def test_relative_img_rewrite(self) -> None:
        f = NamedTemporaryFile(delete=False)
        try:
            f.write("![Image](image.png)".encode("utf-8"))
            f.close()
            html = render_markdown(f.name, self.base_url)
            self.assertIn(f'src="{self.base_url}/image.png"', html)
        finally:
            os.unlink(f.name)

    def test_no_img_rewrite(self) -> None:
        f = NamedTemporaryFile(delete=False)
        try:
            f.write("![Image](image.png)".encode("utf-8"))
            f.close()
            html = render_markdown(f.name)
            self.assertIn(f'src="image.png"', html)
            self.assertNotIn(self.base_url, html)
        finally:
            os.unlink(f.name)
