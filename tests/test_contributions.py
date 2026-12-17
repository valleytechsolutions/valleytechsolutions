from pathlib import Path
from copy import deepcopy
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from scripts import update_contributions as contributions


def pr(repo, number, title="Package update", merged_at=None):
    return {
        "html_url": f"https://github.com/{repo}/pull/{number}", "title": title,
        "user": {"login": contributions.OWNER}, "state": "closed" if merged_at else "open",
        "pull_request": {"merged_at": merged_at},
    }


def page(items, total=None):
    return {"incomplete_results": False, "items": items, "total_count": len(items) if total is None else total}


class ContributionTests(unittest.TestCase):
    def test_distinct_upstream_projects_counts_and_escaped_titles(self):
        first = [pr("external/A", i) for i in range(1, 26)]
        other = [pr("external/B", 2, '<tag> & "one"'), pr("external/C", 3), pr("external/D", 4),
                 pr("external/E", 5)]
        merged = [pr("upstream/Merged", i, merged_at="2026-12-01T12:00:00Z") for i in range(1, 21)]
        with patch.object(contributions, "get_json", side_effect=[page(merged), page(first, 29), page(other)]) as get:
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

    def test_no_contributions_has_only_counters(self):
        with patch.object(contributions, "get_json", side_effect=[page([]), page([])]):
            result = contributions.render_contributions()
        self.assertIn("0 open upstream", result)
        self.assertNotIn("<details>", result)
        self.assertNotIn("| Project |", result)

    def test_merged_projects_group_pages_and_link_latest_merge(self):
        first = [pr("upstream/Zebra", i, merged_at="2026-12-01T12:00:00Z") for i in range(1, 101)]
        # A lower PR number can merge later; case variants must not create a second row.
        first[1]["pull_request"]["merged_at"] = "2026-12-17T12:00:00Z"
        second = [pr("UPSTREAM/zebra", 101, merged_at="2026-12-02T12:00:00Z"),
                  pr("another/Alpha", 5, merged_at="2026-12-16T12:00:00Z")]
        with patch.object(contributions, "get_json", side_effect=[page(first, 102), page(second, 102), page([])]) as get:
            result = contributions.render_contributions()
        queries = [parse_qs(urlsplit(call.args[0]).query) for call in get.call_args_list]
        self.assertEqual(queries[0]["q"], [contributions.MERGED_QUERY])
        self.assertEqual(queries[0]["sort"], ["created"])
        self.assertEqual(queries[0]["order"], ["asc"])
        self.assertEqual(queries[1]["page"], ["2"])
        self.assertIn("102 merged upstream", result)
        self.assertIn("### Projects I’ve contributed to", result)
        self.assertIn("Public projects where my pull requests have been merged.", result)
        self.assertEqual(result.count("| [upstream/Zebra]"), 1)
        self.assertLess(result.index("| [another/Alpha]"), result.index("| [upstream/Zebra]"))
        self.assertIn("[upstream/Zebra](https://github.com/upstream/Zebra)", result)
        self.assertIn("[101](https://github.com/search?", result)
        self.assertIn("repo%3Aupstream%2FZebra", result)
        self.assertIn("[#2](https://github.com/upstream/Zebra/pull/2)", result)
        self.assertNotIn("<details>", result)

    def test_invalid_merged_results_keep_last_good_readme(self):
        valid = pr("upstream/project", 1, merged_at="2026-12-01T12:00:00Z")
        invalid_items = []
        for field, value in [("html_url", "https://example.com/upstream/project/pull/1"),
                             ("html_url", f"https://github.com/{contributions.OWNER}/own/pull/1"),
                             ("user", {"login": "another-user"}), ("state", "open"),
                             ("pull_request", {}), ("pull_request", {"merged_at": None}),
                             ("pull_request", {"merged_at": "not-a-date"})]:
            item = deepcopy(valid)
            item[field] = value
            invalid_items.append(item)
        first = [pr("upstream/project", i, merged_at="2026-12-01T12:00:00Z") for i in range(1, 101)]
        failures = [[page([item])] for item in invalid_items]
        failures += [
            [page([valid, valid])],
            [page(first, 101), page([first[0]], 101)],
            [page(first, 101), page([valid, valid], 102)],
            [page(first, 101), page([], 101)],
            [page(first, 1001)],
            [{"incomplete_results": True, "total_count": 1, "items": [valid]}],
            [OSError("GitHub is unavailable")],
        ]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "README.md"
            original = b"before\r\n<!-- CONTRIBUTIONS:START -->last good<!-- CONTRIBUTIONS:END -->\r\nafter"
            path.write_bytes(original)
            for responses in failures:
                with self.subTest(responses=responses), patch.object(contributions, "ROOT", root), patch.object(
                    contributions, "get_json", side_effect=responses
                ):
                    with self.assertRaises((ValueError, OSError)):
                        contributions.main()
                    self.assertEqual(path.read_bytes(), original)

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
