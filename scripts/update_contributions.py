"""Refresh the public upstream pull requests in the profile's Contributions section."""

import html
import re
from datetime import datetime
from urllib.parse import urlencode

from scripts.update_stats import OWNER, ROOT, count, get_json, replace_block


BASE_QUERY = f"is:pr author:{OWNER} -user:{OWNER} is:public"
OPEN_QUERY = BASE_QUERY + " is:open"
MERGED_QUERY = BASE_QUERY + " is:merged"
PR_URL = re.compile(r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)")


def search(query, page_size, page=1, sort="updated", order="desc"):
    params = urlencode({"q": query, "sort": sort, "order": order, "per_page": page_size, "page": page})
    result = get_json(f"https://api.github.com/search/issues?{params}")
    total = count(result["total_count"])
    items = result["items"]
    expected = min(max(total - (page - 1) * page_size, 0), page_size)
    if result["incomplete_results"] is not False or not isinstance(items, list) or len(items) != expected:
        raise ValueError("Incomplete GitHub pull request search")
    return total, items


def search_url(query):
    return "https://github.com/search?" + urlencode({"type": "pullrequests", "q": query})


def count_link(query, total, label):
    return f"[**{total:,} {label}**]({search_url(query)})"


def validate_pr(item, state):
    link = PR_URL.fullmatch(item["html_url"])
    if (not link or item["user"]["login"].casefold() != OWNER or item["state"] != state
            or not item.get("pull_request") or not isinstance(item["pull_request"], dict)
            or link[1].split("/")[0].casefold() == OWNER):
        raise ValueError("Unexpected result in upstream pull request search")
    return link


def merged_projects():
    # Creation order is stable when an older PR receives a new comment.
    page_size = 100
    total, items = search(MERGED_QUERY, page_size, sort="created", order="asc")
    if total > 1000:
        raise ValueError("Merged pull requests exceed GitHub's 1,000-result search limit")
    projects, seen = {}, set()
    page = 1
    while items:
        for item in items:
            link = validate_pr(item, "closed")
            merged_at = item["pull_request"].get("merged_at")
            if not isinstance(merged_at, str):
                raise ValueError("GitHub returned a pull request without a merge date")
            merged_at = datetime.strptime(merged_at, "%Y-%m-%dT%H:%M:%SZ")
            repo, number = link.groups()
            identity = (repo.casefold(), number)
            if identity in seen:
                raise ValueError("GitHub repeated a merged pull request across search pages")
            seen.add(identity)
            project = projects.setdefault(repo.casefold(), {"repo": repo, "count": 0, "latest": None})
            project["count"] += 1
            latest = (merged_at, int(number), link[0])
            if project["latest"] is None or latest > project["latest"]:
                project["latest"] = latest
        if len(seen) == total:
            break
        page += 1
        next_total, items = search(MERGED_QUERY, page_size, page, sort="created", order="asc")
        if next_total != total:
            raise ValueError("GitHub's merged pull request total changed during pagination")
    if len(seen) != total:
        raise ValueError("Incomplete merged pull request listing")
    return total, [projects[key] for key in sorted(projects)]


def render_projects(projects):
    rows = ["### Projects I’ve contributed to", "",
            "Public projects where my pull requests have been merged.", "",
            "| Project | Merged PRs | Latest merged PR |", "| --- | ---: | --- |"]
    for project in projects:
        repo = project["repo"]
        _, number, url = project["latest"]
        query = f"{MERGED_QUERY} repo:{repo}"
        rows.append(f'| [{repo}](https://github.com/{repo}) | '
                    f'[{project["count"]}]({search_url(query)}) | [#{number}]({url}) |')
    return "\n".join(rows)


def render_contributions():
    merged, projects = merged_projects()
    page_size = 25
    open_total, items = search(OPEN_QUERY, page_size)
    remaining = open_total
    rows = {}
    while items:
        previous_size = len(rows)
        for item in items:
            link = validate_pr(item, "open")
            if item["pull_request"].get("merged_at") is not None:
                raise ValueError("GitHub returned a merged pull request in the open search")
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
    sections = [counts]
    if projects:
        sections.append(render_projects(projects))
    if rows:
        sections.append("\n".join(["<details>", "<summary>Open pull requests</summary>", "",
                                  "<ul>", *rows.values(), "</ul>", "", "</details>"]))
    return "\n\n".join(sections)


def main():
    path = ROOT / "README.md"
    original = path.read_bytes().decode("utf-8")
    updated = replace_block(original, "CONTRIBUTIONS", render_contributions())
    path.write_bytes(updated.encode("utf-8"))


if __name__ == "__main__":
    main()
