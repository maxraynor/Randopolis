from collections import Counter
from datetime import timedelta
from html import unescape
from importlib import import_module
import re
from unittest.mock import patch
from uuid import uuid4

from bokeh.models import GlyphRenderer
from flask import url_for
from pony.orm import db_session

from Utils import utcnow
from . import TestBase


class TestActivityPages(TestBase):
    def setUp(self) -> None:
        from WebHostLib import cache

        super().setUp()
        self.owner = uuid4()
        self.cache = cache
        self.cache.clear()
        self.addCleanup(self.cache.clear)

    @staticmethod
    def _counter_values(html: str) -> list[int]:
        return [int(value) for value in re.findall(
            r'<span class="randopolis-stat-value">\s*(\d+)\s*</span>', html
        )]

    def test_activity_pages_refresh_after_seed_and_room_activity(self) -> None:
        from WebHostLib.models import Room, Seed, Slot
        from worlds import network_data_package

        known_game = sorted(network_data_package["games"])[0]
        unknown_game = "Regression Test Unknown Game"

        empty_home = self.client.get("/")
        self.assertEqual(empty_home.status_code, 200)
        self.assertEqual(self._counter_values(empty_home.get_data(as_text=True)), [0, 0])

        empty_stats = self.client.get("/stats")
        self.assertEqual(empty_stats.status_code, 200)
        empty_stats_html = empty_stats.get_data(as_text=True)
        self.assertIn('id="stats-empty-state"', empty_stats_html)

        now = utcnow()
        recent_seed_time = now - timedelta(days=2)
        room_times = [now - timedelta(days=days_ago) for days_ago in (1, 3)]
        with db_session:
            recent_seed = Seed(multidata=b"", owner=self.owner, creation_time=recent_seed_time)
            Slot(seed=recent_seed, player_id=1, player_name="Activity Test 1", game=known_game)
            Slot(seed=recent_seed, player_id=2, player_name="Activity Test 2", game=known_game)
            Slot(seed=recent_seed, player_id=3, player_name="Activity Test 3", game=unknown_game)

            # One seed can back several rooms. The oldest room must be excluded from 30-day stats.
            for created_at in room_times:
                Room(seed=recent_seed, owner=self.owner, tracker=uuid4(), creation_time=created_at)
            Room(seed=recent_seed, owner=self.owner, tracker=uuid4(),
                 creation_time=now - timedelta(days=45))

            Seed(multidata=b"", owner=self.owner, creation_time=now - timedelta(days=10))

        # Deliberately do not clear cache here: these requests must observe the newly inserted rows.
        populated_home = self.client.get("/")
        self.assertEqual(populated_home.status_code, 200)
        self.assertEqual(self._counter_values(populated_home.get_data(as_text=True)), [1, 2])

        stats_module = import_module("WebHostLib.stats")
        original_components = stats_module.components
        captured_models = []

        def capture_components(models):
            models = tuple(models)
            captured_models.extend(models)
            return original_components(models)

        with patch.object(stats_module, "components", side_effect=capture_components):
            populated_stats = self.client.get("/stats")

        self.assertEqual(populated_stats.status_code, 200)
        populated_html = populated_stats.get_data(as_text=True)
        summary_match = re.search(r'<p id="stats-summary"[^>]*>(.*?)</p>', populated_html, re.S)
        self.assertIsNotNone(summary_match, "Overall statistics summary is missing")
        summary_text = re.sub(r"<[^>]+>", " ", summary_match.group(1))
        self.assertRegex(summary_text, r"\b2 parties? hébergées?\b")
        self.assertRegex(summary_text, r"\b6 emplacements? de joueur\b")

        table_match = re.search(r'<table id="stats-accessible-summary"[^>]*>(.*?)</table>', populated_html, re.S)
        self.assertIsNotNone(table_match, "Accessible game summary table is missing")
        game_counts = {
            unescape(game): int(slot_count)
            for game, slot_count in re.findall(
                r'<tr>\s*<th scope="row">(.*?)</th>\s*<td>(\d+)</td>\s*</tr>',
                table_match.group(1), re.S,
            )
        }
        self.assertEqual(game_counts, {known_game: 4, "Autres": 2})
        self.assertIn(known_game, populated_html)
        self.assertIn("Autres", populated_html)

        self.assertGreaterEqual(len(captured_models), 2, "Stats response was cached without refreshing chart data")
        overview, pie = captured_models[:2]
        line_sources = [
            renderer.data_source.data
            for renderer in overview.renderers
            if isinstance(renderer, GlyphRenderer)
            and "x" in renderer.data_source.data
            and "y" in renderer.data_source.data
        ]
        self.assertTrue(line_sources, "No date series was generated for the activity data")
        actual_dates = [
            value.date() if hasattr(value, "date") else value.astype("datetime64[D]").item()
            for value in line_sources[0]["x"]
        ]
        self.assertEqual(actual_dates, sorted(moment.date() for moment in room_times))

        pie_source = next(
            renderer.data_source.data
            for renderer in pie.renderers
            if isinstance(renderer, GlyphRenderer) and "games" in renderer.data_source.data
        )
        self.assertEqual(Counter(dict(zip(pie_source["games"], pie_source["count"]))),
                         Counter({known_game: 4, "Autres": 2}))

    def test_discord_redirect(self) -> None:
        with self.app.app_context(), self.app.test_request_context():
            response = self.client.get(url_for("discord"), follow_redirects=False)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "https://discord.com/invite/SM95hX9v5z")
