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


def history(sources, login, names):
    """Commits on every branch of a repository and, for a fork, of the original: (the person's own, all of them).

    Each commit counts once, however many branches hold it. One counts as the person's own when GitHub links it to
    `login`, or when GitHub links it to nobody and it is signed with one of `names`. The second case happens when git was
    set up with a mistyped email.
    """
    seen, mine, budget = set(), {}, 60  # at most 60 pages, so that a fork of a huge project stays cheap
    for full_name in sources:
        info, _ = get(f"/repos/{full_name}")
        if not info:
            continue
        branches = [b["name"] for b in get(f"/repos/{full_name}/branches", per_page=100)[0] or []]
        branches.sort(key=lambda b: (b != info["default_branch"], b))
        for branch in branches:
            page = 1
            while budget:
                budget -= 1
                batch = get(f"/repos/{full_name}/commits", sha=branch, per_page=100, page=page)[0] or []
                fresh = [c for c in batch if c["sha"] not in seen]
                for c in fresh:
                    seen.add(c["sha"])
                    if (c["author"] or {}).get("login", "").lower() == login.lower() or (
                            not c["author"] and c["commit"]["author"]["name"] in names):
                        mine[c["sha"]] = c
                if len(batch) < 100 or not fresh:
                    break
                page += 1
    return list(mine.values()), len(seen)


def load(login, names=(), also=()):
    """What GitHub says about every public repository of `login`, and about the `also` ones that belong to others."""
    found = pages(f"/users/{login}/repos", type="owner", sort="pushed")
    if not found:
        raise SystemExit(f"GitHub returned no public repositories for {login}; leaving the page as it is.")
    found += [r for r in (get(f"/repos/{full_name}")[0] for full_name in also) if r]
    repos = []
    for r in found:
        if r["name"].lower() == login.lower() or r["private"]:
            continue
        base = f"/repos/{r['full_name']}"
        parent = ((get(base)[0] or {}).get("parent") or {}).get("full_name") if r["fork"] else None
        mine, total = history([n for n in (r["full_name"], parent) if n], login, names)
        languages = get(f"{base}/languages")[0] or {}
        repos.append({
            "name": r["name"],
            "url": r["html_url"],
            "shared": r["fork"] or r["owner"]["login"].lower() != login.lower(),
            "description": r["description"] or "",
            "readme": first_paragraph(readme(r["full_name"])),
            "language": r["language"] or next(iter(languages), ""),
            "created": r["created_at"],
            "pushed": r["pushed_at"] or r["created_at"],
            "commits": len(mine),
            "total": total,
            "dates": sorted(c["commit"]["author"]["date"] for c in mine),
        })
    return repos


def describe(repos, config):
    """Adds title, summary and role, taking each from profile.json where it has one. Newest push first."""
    out = []
    for r in repos:
        extra = config["repos"].get(r["name"], {})
        if extra.get("hide"):
            continue
        role = extra.get("role") or ("own" if not r["shared"] else "team" if r["commits"] else "fork")
        words = re.sub(r"[-_]+", " ", r["name"]).strip()
        out.append({
            **r,
            "role": role,
            "drawing": extra.get("drawing", ""),
            **extra.get("header", {}),
            "url": extra.get("link") or r["url"],
            "language": extra.get("language") or r["language"],
            "title": extra.get("title") or words[:1].upper() + words[1:],
            "summary": extra.get("summary") or r["description"] or (r["readme"] if role != "fork" else ""),
        })
    return sorted(out, key=lambda r: r["pushed"], reverse=True)
