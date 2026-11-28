from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from scripts import update_contributions as contributions


def pr(repo, number, title="Package update"):
    return {
        "html_url": f"https://github.com/{repo}/pull/{number}", "title": title,
        "user": {"login": contributions.OWNER}, "state": "open", "pull_request": {"merged_at": None},
    }


def page(items, total=None):
    return {"incomplete_results": False, "items": items, "total_count": len(items) if total is None else total}


class ContributionTests(unittest.TestCase):
    def test_distinct_upstream_projects_counts_and_escaped_titles(self):
        first = [pr("external/A", i) for i in range(1, 26)]
        other = [pr("external/B", 2, '<tag> & "one"'), pr("external/C", 3), pr("external/D", 4),
                 pr("external/E", 5)]
        with patch.object(contributions, "get_json", side_effect=[page([{}], 20), page(first, 29), page(other)]) as get:
            result = contributions.render_contributions()
        queries = [parse_qs(urlsplit(call.args[0]).query) for call in get.call_args_list]
        self.assertIn("is:public", queries[0]["q"][0])
        self.assertIn("-user:valleytechsolutions", queries[0]["q"][0])
        self.assertIn("-repo:external/a", queries[-1]["q"][0])
        self.assertEqual(queries[1]["sort"], ["updated"])
        self.assertIn("20 merged upstream", result)
        self.assertIn("29 open upstream", result)
        self.assertEqual(result.count("<li>"), 4)
        self.assertIn("external/A#1</a>", result)
        self.assertNotIn("external/E", result)
        self.assertIn("&lt;tag&gt; &amp; &quot;one&quot;", result)

    def test_no_open_contributions_has_only_counters(self):
        with patch.object(contributions, "get_json", side_effect=[page([]), page([])]):
            result = contributions.render_contributions()
        self.assertIn("0 open upstream", result)
        self.assertNotIn("<details>", result)

    def test_failed_search_keeps_last_good_readme(self):
        partial = {"incomplete_results": True, "total_count": 0, "items": []}
        invalid = pr(contributions.OWNER + "/owned", 1)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "README.md"
            original = b"keep\r\n<!-- CONTRIBUTIONS:START -->old<!-- CONTRIBUTIONS:END -->\r\nkeep"
            path.write_bytes(original)
            for data in (partial, page([], 5), page([invalid])):
                with self.subTest(data=data), patch.object(contributions, "ROOT", root), patch.object(
                    contributions, "get_json", side_effect=[page([]), data]
                ):
                    with self.assertRaises(ValueError):
                        contributions.main()
                    self.assertEqual(path.read_bytes(), original)
            with patch.object(contributions, "ROOT", root), patch.object(contributions, "get_json", side_effect=[page([]), page([])]):
                contributions.main()
            self.assertTrue(path.read_bytes().startswith(b"keep\r\n<!-- CONTRIBUTIONS:START -->\r\n"))
            self.assertTrue(path.read_bytes().endswith(b"<!-- CONTRIBUTIONS:END -->\r\nkeep"))
