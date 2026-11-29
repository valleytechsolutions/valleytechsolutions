import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET


spec = importlib.util.spec_from_file_location("stats", Path(__file__).parents[1] / "scripts/update_stats.py")
stats = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stats)


def repo(i, **changes):
    return {
        "id": i, "name": f"Repo-{i:03}", "owner": {"login": stats.OWNER}, "private": False,
        "fork": False, "stargazers_count": 1, "forks_count": 2, **changes,
    }


class StatsTests(unittest.TestCase):
    def test_pagination_filtering_ties_and_totals(self):
        account = {"login": stats.OWNER, "followers": 216, "public_repos": 100}
        first = [repo(i, fork=True) for i in range(100)]
        first[0] = repo(0, name="a-source", stargazers_count=6)
        first[1] = repo(1, private=True, name="secret")
        first[2] = repo(2, owner={"login": "other"})
        first[3] = repo(3, name="most-starred-fork", fork=True, stargazers_count=50)
        second = [repo(100, name="Z-source", stargazers_count=6), repo(101, stargazers_count=9)]
        with patch.object(stats, "get_json", side_effect=[account, first, second]) as get_json:
            projects, followers = stats.fetch_stats()
        self.assertIn("page=2", get_json.call_args.args[0])
        self.assertEqual(len(projects), 100)
        self.assertEqual([repo.name for repo in projects[:4]],
                         ["most-starred-fork", "Repo-101", "a-source", "Z-source"])
        svg, mobile, embed = stats.render_counters(projects, followers)
        title = ET.fromstring(svg).findtext("{http://www.w3.org/2000/svg}title")
        self.assertEqual(title, "21 stars and 6 forks received across 3 original public repositories. 216 GitHub followers.")
        self.assertIn(f'alt="{title}"', embed)
        mobile_svg = ET.fromstring(mobile)
        self.assertEqual(mobile_svg.get("viewBox"), "0 0 400 224")
        self.assertEqual(mobile_svg.findtext("{http://www.w3.org/2000/svg}title"), title)
        self.assertEqual(len(mobile_svg.findall(".//{http://www.w3.org/2000/svg}text")), 8)
        self.assertIn('media="(max-width: 600px)"', embed)
        self.assertIn(f'srcset="{stats.ASSETS}/github-stats-mobile.svg"', embed)
        self.assertIn(f'src="{stats.ASSETS}/github-stats.svg"', embed)
        ranking = stats.render_ranking(projects)
        self.assertEqual(ranking.count('<a href="'), account["public_repos"])
        self.assertIn('most-starred-fork</a> <sub>fork</sub> | 50 |', ranking)
        self.assertIn('Repo-101</a> | 9 |', ranking)
        self.assertNotIn("Repo-002", ranking)
        self.assertNotIn("secret", ranking)

    def test_ranking_links_every_project_in_order_including_zero_stars(self):
        projects = [stats.Repository(f"Project-{i}", 10 - i, 0, False) for i in range(11)]
        rows = stats.render_ranking(projects).splitlines()[2:]
        self.assertEqual(rows, [f'| <a href="{stats.PROFILE}/Project-{i}">Project-{i}</a> | {10 - i} |'
                                for i in range(11)])

    def test_update_preserves_other_sections_and_line_endings(self):
        original = "KEEP\r\n<!-- STATS:START -->old<!-- STATS:END -->\r\nKEEP\r\n<!-- STARS:START -->old<!-- STARS:END -->\r\nKEEP"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "assets").mkdir()
            readme = root / "README.md"
            readme.write_bytes(original.encode())
            projects = [stats.Repository("One", 1, 0, False)]
            with patch.object(stats, "ROOT", root), patch.object(stats, "fetch_stats", return_value=(projects, 1)):
                stats.main()
                first = readme.read_bytes()
                stats.main()
            self.assertEqual(first, readme.read_bytes())
            self.assertEqual(first.count(b"KEEP"), 3)
            self.assertNotIn(b"\n", first.replace(b"\r\n", b""))
            self.assertTrue((root / "assets/github-stats.svg").is_file())
            self.assertTrue((root / "assets/github-stats-mobile.svg").is_file())

    def test_incomplete_api_result_preserves_published_data(self):
        account = {"login": stats.OWNER, "followers": 200, "public_repos": 10}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "assets").mkdir()
            readme, svg = root / "README.md", root / "assets/github-stats.svg"
            readme.write_bytes(b"existing profile")
            svg.write_bytes(b"existing graphic")
            with patch.object(stats, "ROOT", root), patch.object(stats, "get_json", side_effect=[account, []]):
                with self.assertRaisesRegex(ValueError, "Incomplete"):
                    stats.main()
            self.assertEqual(readme.read_bytes(), b"existing profile")
            self.assertEqual(svg.read_bytes(), b"existing graphic")
