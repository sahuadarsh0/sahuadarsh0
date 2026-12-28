#!/usr/bin/env python3
"""Update the Recent Merged OSS Work section in README.md from GitHub GraphQL."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GH_USERNAME", "sahuadarsh0")
EXCLUDED_OWNERS = {USERNAME.lower(), "technitedminds"}
MAX_ITEMS = 5
README_PATH = Path(__file__).resolve().parents[1] / "README.md"
START_MARKER = "<!-- OSS_RECENT:START -->"
END_MARKER = "<!-- OSS_RECENT:END -->"

GRAPHQL_QUERY = """
query($q: String!) {
  search(query: $q, type: ISSUE, first: 25) {
    nodes {
      ... on PullRequest {
        number
        title
        url
        mergedAt
        repository {
          nameWithOwner
          isPrivate
        }
      }
    }
  }
}
"""


def fetch_recent_merged_prs(token: str) -> list[dict]:
    search_q = f"is:pr is:merged author:{USERNAME} -user:{USERNAME} -org:TechnitedMinds sort:updated-desc"
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"q": search_q}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-profile-updater",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if data.get("errors"):
        raise RuntimeError(f"GitHub GraphQL error: {data['errors']}")

    nodes = (data.get("data") or {}).get("search", {}).get("nodes") or []
    prs: list[dict] = []
    seen: set[str] = set()
    for node in nodes:
        if not node or not node.get("mergedAt"):
            continue
        repo_info = node.get("repository") or {}
        if repo_info.get("isPrivate"):
            continue
        repo = repo_info.get("nameWithOwner") or ""
        if not repo or repo.split("/")[0].lower() in EXCLUDED_OWNERS:
            continue
        url = node.get("url") or ""
        if url in seen:
            continue
        seen.add(url)
        prs.append({
            "repo": repo,
            "number": node["number"],
            "title": " ".join((node.get("title") or "").split()),
            "url": url,
            "mergedAt": node["mergedAt"],
        })

    prs.sort(key=lambda item: item["mergedAt"], reverse=True)
    return prs[:MAX_ITEMS]


def format_markdown(prs: list[dict]) -> str:
    lines: list[str] = []
    for pr in prs:
        date = pr["mergedAt"][:10]
        title = pr["title"].replace("[", "\\[").replace("]", "\\]")
        lines.append(
            f"- **`{date}`** · [**{pr['repo']}#{pr['number']}**]({pr['url']}) — {title}"
        )
    return "\n".join(lines)


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("Missing GITHUB_TOKEN environment variable", file=sys.stderr)
        return 1

    prs = fetch_recent_merged_prs(token)
    if not prs:
        print("No merged external PRs returned; leaving README untouched.")
        return 0

    readme = README_PATH.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"({re.escape(START_MARKER)})(.*?)({re.escape(END_MARKER)})",
        re.DOTALL,
    )
    if not pattern.search(readme):
        print(f"Markers {START_MARKER} / {END_MARKER} not found in README.md", file=sys.stderr)
        return 1

    rendered = format_markdown(prs)
    updated = pattern.sub(rf"\1\n{rendered}\n\3", readme, count=1)
    if updated == readme:
        print("README.md is already up to date.")
        return 0

    README_PATH.write_text(updated, encoding="utf-8")
    print(f"Updated README.md with {len(prs)} latest merged OSS PRs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
