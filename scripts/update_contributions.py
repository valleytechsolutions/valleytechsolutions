"""Refresh the public upstream pull requests in the profile's Contributions section."""

import html
import re
from urllib.parse import urlencode

from scripts.update_stats import OWNER, ROOT, count, get_json, replace_block


BASE_QUERY = f"is:pr author:{OWNER} -user:{OWNER} is:public"
OPEN_QUERY = BASE_QUERY + " is:open"
MERGED_QUERY = BASE_QUERY + " is:merged"
PR_URL = re.compile(r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)")


def search(query, page_size):
    params = urlencode({"q": query, "sort": "updated", "order": "desc", "per_page": page_size})
    result = get_json(f"https://api.github.com/search/issues?{params}")
    total = count(result["total_count"])
    items = result["items"]
    if result["incomplete_results"] is not False or not isinstance(items, list) or len(items) != min(total, page_size):
        raise ValueError("Incomplete GitHub pull request search")
    return total, items


def count_link(query, total, label):
    url = "https://github.com/search?" + urlencode({"type": "pullrequests", "q": query})
    return f"[**{total:,} {label}**]({url})"


def render_contributions():
    merged, _ = search(MERGED_QUERY, 1)
    page_size = 25
    open_total, items = search(OPEN_QUERY, page_size)
    remaining = open_total
    rows = {}
    while items:
        previous_size = len(rows)
        for item in items:
            link = PR_URL.fullmatch(item["html_url"])
            if (not link or item["user"]["login"].casefold() != OWNER or item["state"] != "open"
                    or not item.get("pull_request") or link[1].split("/")[0].casefold() == OWNER):
                raise ValueError("Unexpected result in upstream pull request search")
            repo, number = link.groups()
            title = html.escape(" ".join(item["title"].split()))
            rows.setdefault(repo.casefold(), f'<li><a href="{link[0]}">{repo}#{number}</a> · {title}</li>')
            if len(rows) == 4:
                break
        if len(rows) == 4 or remaining <= len(items):
            break
        if len(rows) == previous_size:
            raise ValueError("GitHub search repeated previously excluded repositories")
        # Exclude the repositories already shown to find the next distinct project
        # even when one project owns hundreds of the most recent results.
        excluded = " ".join(f"-repo:{repo}" for repo in rows)
        remaining, items = search(f"{OPEN_QUERY} {excluded}", page_size)

    counts = count_link(MERGED_QUERY, merged, "merged upstream") + " · " + count_link(OPEN_QUERY, open_total, "open upstream")
    if not rows:
        return counts
    return "\n".join([counts, "", "<details>", "<summary>Open pull requests</summary>", "",
                      "<ul>", *rows.values(), "</ul>", "", "</details>"])


def main():
    path = ROOT / "README.md"
    original = path.read_bytes().decode("utf-8")
    updated = replace_block(original, "CONTRIBUTIONS", render_contributions())
    path.write_bytes(updated.encode("utf-8"))


if __name__ == "__main__":
    main()
