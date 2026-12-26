"""Exercise the full LeetCode card refresh without touching the published cards."""

import base64
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from scripts import refresh


class ContestBadgeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.assets = Path(folder.name)
        shutil.copytree(refresh.ASSETS / "badges", self.assets / "badges")
        assets = patch.object(refresh, "ASSETS", self.assets)
        assets.start()
        self.addCleanup(assets.stop)

    def render(self, badge):
        # Use the same rating for every case. Only LeetCode can assign a badge.
        response = {"data": {
            "userContestRanking": {"rating": 1900, "topPercentage": 5, "badge": badge},
            "matchedUser": {
                "submitStatsGlobal": {"acSubmissionNum": [{"difficulty": "All", "count": 100}]},
                "current": {"submissionCalendar": '{"1704067200":1}'},
                "previous": {"submissionCalendar": "{}"},
                "earliest": {"submissionCalendar": "{}"},
            },
        }}
        with patch.object(refresh, "request", return_value=json.dumps(response)) as request:
            with redirect_stdout(io.StringIO()):
                refresh.render_leetcode()
            self.assertIn("badge { name }", request.call_args.args[1]["query"])

    def check_cards(self, rank, active):
        for suffix in ("", "-mobile"):
            with self.subTest(rank=rank, active=active, suffix=suffix):
                root = ElementTree.parse(self.assets / f"leetcode{suffix}.svg").getroot()
                self.assertEqual(root.get("data-contest-badge"), rank)
                title = rank if active else f"Former {rank}"
                self.assertIn(f"| {title} |", root.find("{*}title").text)
                texts = [el.text for el in root.findall(".//{*}text")]
                if suffix:
                    self.assertIn(rank if active else f"Past {rank}", texts)
                else:
                    self.assertIn(f"{title} · 365 Days badge", texts)
                icons = [base64.b64decode(el.get("href").split(",")[1])
                         for el in root.findall(".//{*}image")]
                self.assertEqual(icons, [(self.assets / "badges" / name).read_bytes()
                                         for name in (rank.lower() + ".png", "365-days.png")])

    def test_rank_changes_and_history(self):
        self.render(None)
        self.check_cards("Knight", False)
        for rank in ("Knight", "Guardian", "Knight"):
            self.render({"name": rank})
            self.check_cards(rank, True)
            self.render(None)
            self.check_cards(rank, False)
            self.render(None)
            self.check_cards(rank, False)

    def test_unknown_badge_preserves_cards(self):
        self.render({"name": "Guardian"})
        with self.assertRaises(ValueError):
            self.render({"name": "Unknown"})
        self.check_cards("Guardian", True)
