import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

import cards


def page(number=1, more=False, names=("A&B", "CSS")):
    edges = [{"node": {"name": name, "color": "#987abc"}, "size": i + 1}
             for i, name in enumerate(names)]
    repo = {"id": number, "languages": {"totalCount": len(edges), "edges": edges}}
    return {"data": {"user": {
        "contributionsCollection": {
            "totalCommitContributions": 101,
            "totalPullRequestContributions": 102,
            "totalIssueContributions": 103,
            "totalRepositoriesWithContributedCommits": 7,
        },
        "repositories": {"nodes": [repo], "totalCount": number + int(more),
                         "pageInfo": {"hasNextPage": more}}
    }}}


class CardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        cards.update([page()], self.folder)

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.folder.iterdir()}

    def test_repeatable(self):
        before = self.snapshot()
        cards.update([page()], self.folder)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(set(before), {"stats.svg", "languages.svg"})
        svg = ElementTree.fromstring(before["stats.svg"])
        labels = [node.text for node in svg.findall("{*}text")]
        self.assertEqual(labels[2:], ["Commits", "101", "Pull requests", "102",
                                      "Issues", "103", "7", "repos"])

    def test_pages_and_escaping(self):
        cards.update([page(more=True), page(2, names=("A&B",))], self.folder)
        svg = self.snapshot()["languages.svg"]
        self.assertIn(b"A&amp;B", svg)
        self.assertEqual(svg.count(b"50.00%"), 2)

    def test_group_tail(self):
        cards.update([page(names="ABCDE")], self.folder)
        svg = self.snapshot()["languages.svg"]
        self.assertIn(b"Other", svg)
        self.assertEqual(svg.count(b"20.00%"), 2)

    def test_preserve_pair_on_error(self):
        before = self.snapshot()
        truncated = page()
        truncated["data"]["user"]["repositories"]["nodes"][0]["languages"]["totalCount"] = 3
        for pages in ([], [dict(page(), errors=[{}])], [page(more=True)],
                      [page(names=())], [truncated], [page(more=True), page()]):
            with self.assertRaises(ValueError):
                cards.update(pages, self.folder)
            self.assertEqual(self.snapshot(), before)
        with patch("cards.subprocess.run", side_effect=subprocess.TimeoutExpired("gh", 90)):
            with self.assertRaises(subprocess.TimeoutExpired):
                cards.update(cards.fetch(), self.folder)
        self.assertEqual(self.snapshot(), before)

    def test_local_assets(self):
        import re
        readme = (cards.ROOT / "README.md").read_text()
        paths = re.findall(r'<img src="([^"]+)"', readme)
        self.assertEqual(len(paths), 9)
        for path in paths:
            self.assertTrue(path.startswith("assets/"))
            ElementTree.parse(cards.ROOT / path)
        self.assertIn("#6d39c4", (cards.ROOT / "assets/instagram.svg").read_text())
