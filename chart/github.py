"""Reads public repositories and commits from the GitHub API. Standard library only."""

import base64
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

API = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
TOKEN = os.environ.get("GITHUB_TOKEN", "")


def get(path, **params):
    """One GET. Returns (json, link header); (None, "") when GitHub says the thing is empty or absent."""
    url = f"{API}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-chart"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                return json.load(r), r.headers.get("Link", "")
        except urllib.error.HTTPError as e:
            if e.code in (404, 409, 451):  # absent, empty repository, taken down
                return None, ""
            if e.code < 500 or attempt == 3:
                raise
        except urllib.error.URLError:
            if attempt == 3:
                raise
        time.sleep(2**attempt)


def pages(path, **params):
    out, page = [], 1
    while True:
        batch, _ = get(path, per_page=100, page=page, **params)
        out += batch or []
        if not batch or len(batch) < 100:
            return out
        page += 1


def count(path, **params):
    """How many items a list holds, read from its last page number."""
    batch, link = get(path, per_page=1, **params)
    last = re.search(r'[?&]page=(\d+)[^>]*>; rel="last"', link or "")
    return int(last.group(1)) if last else len(batch or [])


def first_paragraph(markdown):
    """The first plain sentence or two of a README, without headings, badges, tables or code."""
    text = re.sub(r"```.*?```|<!--.*?-->", "\n\n", markdown, flags=re.S)
    for block in re.split(r"\n\s*\n", text):
        line = " ".join(block.split())
        if not line or re.match(r"[#>|\-*+=`<!]|\[!\[|\d+\.|\*\*\w+:\*\*", line):
            continue
        line = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)
        line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)
        line = re.sub(r"<[^>]+>|[*`]", "", line).strip()
        if len(line) > 20 and not line.lower().startswith("a new flutter project"):
            return line
    return ""


def readme(full_name):
    data, _ = get(f"/repos/{full_name}/readme")
    if not data or not data.get("content"):
        return ""
    return base64.b64decode(data["content"]).decode("utf-8", "replace")


def own_commits(base, login, names):
    """Commits by `login`, plus those signed with one of `names` that GitHub could not tie to any account.

    That happens when git was set up with a mistyped or unregistered email. Only the latest 500 commits are searched.
    """
    mine = {c["sha"]: c for c in pages(f"{base}/commits", author=login)}
    for page in range(1, 6 if names else 1):
        batch, _ = get(f"{base}/commits", per_page=100, page=page)
        for c in batch or []:
            if not c["author"] and c["commit"]["author"]["name"] in names:
                mine[c["sha"]] = c
        if len(batch or []) < 100:
            break
    return sorted(mine.values(), key=lambda c: c["commit"]["author"]["date"], reverse=True)


def load(login, names=()):
    """What GitHub says about every public repository of `login`, with that person's own commits in each."""
    repos = []
    for r in pages(f"/users/{login}/repos", type="owner", sort="pushed"):
        if r["name"].lower() == login.lower() or r["private"]:
            continue
        base = f"/repos/{r['full_name']}"
        mine = own_commits(base, login, names)
        languages = get(f"{base}/languages")[0] or {}
        subjects = [c["commit"]["message"].strip().split("\n")[0] for c in mine]
        repos.append({
            "name": r["name"],
            "url": r["html_url"],
            "fork": r["fork"],
            "description": r["description"] or "",
            "readme": first_paragraph(readme(r["full_name"])),
            "language": r["language"] or next(iter(languages), ""),
            "languages": languages,
            "created": r["created_at"],
            "pushed": r["pushed_at"] or r["created_at"],
            "commits": len(mine),
            "total": count(f"{base}/commits") if r["fork"] else len(mine),
            "dates": [c["commit"]["author"]["date"] for c in mine],
            "latest": next((s for s in subjects if not s.startswith("Merge ")), ""),
        })
    if not repos:
        raise SystemExit(f"GitHub returned no public repositories for {login}; leaving the page as it is.")
    return repos


def describe(repos, config):
    """Adds title, summary and role, taking each from profile.json where it has one. Newest push first."""
    out = []
    for r in repos:
        extra = config["repos"].get(r["name"], {})
        if extra.get("hide"):
            continue
        role = extra.get("role") or ("own" if not r["fork"] else "team" if r["commits"] else "fork")
        words = re.sub(r"[-_]+", " ", r["name"]).strip()
        out.append({
            **r,
            "role": role,
            "language": extra.get("language") or r["language"],
            "title": extra.get("title") or words[:1].upper() + words[1:],
            "summary": extra.get("summary") or r["description"] or (r["readme"] if role != "fork" else ""),
        })
    return sorted(out, key=lambda r: r["pushed"], reverse=True)
