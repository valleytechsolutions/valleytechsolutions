"""Refresh the profile counters and the complete public repository list."""

import html
import json
import os
from pathlib import Path
import re
from typing import NamedTuple
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
OWNER = "valleytechsolutions"
PROFILE = f"https://github.com/{OWNER}"
API = f"https://api.github.com/users/{OWNER}"
RANKING = PROFILE + "?tab=repositories&sort=stargazers"
ASSETS = f"https://raw.githubusercontent.com/{OWNER}/{OWNER}/main/assets"


class Repository(NamedTuple):
    name: str
    stars: int
    forks: int
    is_fork: bool


def get_json(url):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Valleytech-profile"}
    if token := os.environ.get("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15) as response:
        return json.load(response)


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("GitHub returned an invalid count")
    return value


def fetch_stats():
    account = get_json(API)
    if account["login"].casefold() != OWNER:
        raise ValueError("GitHub returned another account")
    public = {}
    page = 1
    while True:
        batch = get_json(f"{API}/repos?type=owner&sort=full_name&direction=asc&per_page=100&page={page}")
        if not isinstance(batch, list):
            raise ValueError("GitHub returned an invalid repository page")
        for repo in batch:
            if repo["private"] is False and repo["owner"]["login"].casefold() == OWNER:
                public[repo["id"]] = repo
        if len(batch) < 100:
            break
        page += 1
    if len(public) != count(account["public_repos"]):
        raise ValueError("Incomplete GitHub repository listing")

    projects = []
    for repo in public.values():
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", repo["name"]) or type(repo["fork"]) is not bool:
            raise ValueError("GitHub returned an invalid repository")
        projects.append(Repository(repo["name"], count(repo["stargazers_count"]),
                                   count(repo["forks_count"]), repo["fork"]))
    projects.sort(key=lambda repo: (-repo.stars, repo.name.casefold()))
    return projects, count(account["followers"])


def render_counters(projects, followers):
    originals = [repo for repo in projects if not repo.is_fork]
    stars = sum(repo.stars for repo in originals)
    forks = sum(repo.forks for repo in originals)
    alt = (f"{stars:,} stars and {forks:,} forks received across {len(originals):,} original public "
           f"repositories. {followers:,} GitHub followers.")
    metrics = [
        ("Stars received", stars, "#a9ff70", "m12 2 3 6.1 6.8 1-4.9 4.8 1.2 6.8-6.1-3.2-6.1 3.2 1.2-6.8-4.9-4.8 6.8-1Z"),
        ("Original repos", len(originals), "#74ebe1", "M5 3h14v18H6a2 2 0 0 1 0-4h13M5 3v16M9 7h6"),
        ("Forks received", forks, "#ffc26e", "M7 7v2a5 5 0 0 0 5 5 5 5 0 0 0 5-5V7m-5 7v4M9 5a2 2 0 1 1-4 0 2 2 0 0 1 4 0Zm10 0a2 2 0 1 1-4 0 2 2 0 0 1 4 0Zm-5 15a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z"),
        ("Followers", followers, "#a9ff70", "M15.5 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0ZM4 21v-2a8 6 0 0 1 16 0v2"),
    ]
    embed = f'''<p align="center">
  <a href="{html.escape(RANKING)}">
    <picture>
      <source media="(max-width: 600px)" srcset="{ASSETS}/github-stats-mobile.svg"/>
      <img src="{ASSETS}/github-stats.svg" width="800" alt="{alt}"/>
    </picture>
  </a>
</p>'''
    return draw_strip(metrics, alt, columns=4), draw_strip(metrics, alt, columns=2), embed


def draw_strip(metrics, alt, columns):
    width = 200 * columns
    height = 112 * (4 // columns)
    dividers = ("M200 23v66m200-66v66m200-66v66" if columns == 4
                else "M200 23v66m0 46v66M20 112h360")
    cells = []
    for i, (label, value, color, icon) in enumerate(metrics):
        row, col = divmod(i, columns)
        cells.append(f'''  <g transform="translate({col * 200} {row * 112})">
    <text x="21" y="59" fill="{color}" font-size="38" font-weight="700">{value:,}</text>
    <path transform="translate(161 29)" d="{icon}" fill="none" stroke="{color}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
    <text x="22" y="89" fill="#d2ddd5" font-size="17">{label}</text>
  </g>''')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="stats-title">
  <title id="stats-title">{alt}</title>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="#080e0c" stroke="#385145"/>
  <path d="{dividers}" stroke="#34493d"/>
  <g font-family="ui-monospace, SFMono-Regular, Consolas, Liberation Mono, monospace">
{chr(10).join(cells)}
  </g>
</svg>
'''


def render_ranking(projects):
    rows = ["| Public repository | Stars |", "| --- | ---: |"]
    for repo in projects:
        label = " <sub>fork</sub>" if repo.is_fork else ""
        rows.append(f'| <a href="{PROFILE}/{repo.name}">{repo.name}</a>{label} | {repo.stars:,} |')
    return "\n".join(rows)


def replace_block(readme, name, content):
    start, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    if readme.count(start) != 1 or readme.count(end) != 1 or readme.index(start) > readme.index(end):
        raise ValueError(f"README must have exactly one ordered {name} marker pair")
    newline = "\r\n" if "\r\n" in readme else "\n"
    body = ("\n\n" + content + "\n\n").replace("\n", newline)
    return readme[:readme.index(start) + len(start)] + body + readme[readme.index(end):]


def main():
    path = ROOT / "README.md"
    original = path.read_bytes().decode("utf-8")
    projects, followers = fetch_stats()
    desktop, mobile, embed = render_counters(projects, followers)
    updated = replace_block(original, "STATS", embed)
    updated = replace_block(updated, "STARS", render_ranking(projects))
    (ROOT / "assets/github-stats.svg").write_bytes(desktop.encode("utf-8"))
    (ROOT / "assets/github-stats-mobile.svg").write_bytes(mobile.encode("utf-8"))
    path.write_bytes(updated.encode("utf-8"))


if __name__ == "__main__":
    main()
