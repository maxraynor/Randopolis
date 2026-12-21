import xml.etree.ElementTree as ElementTree
from unittest.mock import patch
from urllib.parse import urlsplit

import WebHost
from WebHostLib import cache
from . import TestBase


class TestSEO(TestBase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        WebHost.copy_tutorials_files_to_static()

    def setUp(self) -> None:
        super().setUp()
        configuration = patch.dict(self.app.config, {
            "HOST_ADDRESS": "xolan.zerandia.fr",
            "PUBLIC_WEB_URL": None,
        })
        configuration.start()
        self.addCleanup(configuration.stop)
        cache.clear()
        self.addCleanup(cache.clear)

    def test_public_metadata_uses_configured_origin(self) -> None:
        response = self.client.get("/?campaign=test", headers={"Host": "unexpected.example"})
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            b'<link rel="canonical" href="https://xolan.zerandia.fr/">', response.data)
        self.assertIn(b'<meta property="og:site_name" content="Randopolis">', response.data)
        self.assertEqual(response.data.count(b'<meta name="description"'), 1)
        self.assertNotIn(b"unexpected.example", response.data)
        self.assertNotIn("X-Robots-Tag", response.headers)
        self.assertNotIn(b'href="https://github.com/maxraynor/Randopolis"', response.data)
        self.assertIn(b'href="https://github.com/maxraynor/Randopolis/issues"', response.data)

    def test_personal_and_action_pages_are_noindex(self) -> None:
        for path in ("/session", "/user-content", "/generate", "/games/APQuest/player-options"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers.get("X-Robots-Tag"), "noindex")
                self.assertIn(b'<meta name="robots" content="noindex, follow">', response.data)
                self.assertNotIn(b'rel="canonical"', response.data)

    def test_robots_advertises_valid_public_sitemap(self) -> None:
        robots = self.client.get("/robots.txt")
        self.assertEqual(robots.status_code, 200)
        self.assertIn(b"Allow: /", robots.data)
        self.assertNotIn(b"Disallow: /", robots.data)
        self.assertIn(b"Sitemap: https://xolan.zerandia.fr/sitemap.xml", robots.data)
        response = self.client.get("/sitemap.xml")
        self.assertEqual(response.status_code, 200)
        root = ElementTree.fromstring(response.data)
        locations = [entry.text for entry in root.findall("{*}url/{*}loc")]
        self.assertGreater(len(locations), 7)
        for guide in ("setup_fr", "setup_en", "other_fr", "other_en"):
            self.assertIn(f"https://xolan.zerandia.fr/tutorial/Archipelago/{guide}", locations)
        self.assertNotIn("https://xolan.zerandia.fr/tutorial/Archipelago/commands_en", locations)
        self.assertEqual(len(locations), len(set(locations)))
        for location in locations:
            with self.subTest(location=location):
                self.assertTrue(location.startswith("https://xolan.zerandia.fr/"))
                page = self.client.get(urlsplit(location).path)
                self.assertEqual(page.status_code, 200)
                self.assertNotIn("X-Robots-Tag", page.headers)
                self.assertNotIn(b'content="noindex', page.data)

    def test_alias_and_error_indexing(self) -> None:
        for path in ("/sitemap", "/index"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertIn(
                    b'<link rel="canonical" href="https://xolan.zerandia.fr/sitemap">', response.data)
        response = self.client.get("/missing-page")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.headers.get("X-Robots-Tag"), "noindex")
        self.assertEqual(self.client.head("/").status_code, 200)
        self.assertNotIn("X-Robots-Tag", self.client.head("/").headers)

    def test_local_and_invalid_hosts_do_not_publish_canonicals(self) -> None:
        for address in ("localhost", "127.0.0.1", "192.168.1.10", "[bad", "invalid.example:99999"):
            with self.subTest(address=address), patch.dict(self.app.config, {"HOST_ADDRESS": address}):
                response = self.client.get("/")
                self.assertEqual(response.status_code, 200)
                self.assertNotIn(b'rel="canonical"', response.data)
                sitemap = self.client.get("/sitemap.xml")
                self.assertEqual(sitemap.status_code, 200)
                self.assertEqual(len(ElementTree.fromstring(sitemap.data)), 0)

    def test_web_origin_can_differ_from_game_host(self) -> None:
        with patch.dict(self.app.config, {
            "HOST_ADDRESS": "127.0.0.1",
            "PUBLIC_WEB_URL": "http://web.example:8080",
        }):
            response = self.client.get("/")
            self.assertIn(b'<link rel="canonical" href="http://web.example:8080/">', response.data)
