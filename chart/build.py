"""Redraws the profile: reads GitHub, writes assets/*.svg and the generated part of README.md.

With --offline it redraws from chart/repos.json, the data saved by the last run, using the current profile.json.
"""

import json
import os
import re
import sys
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import draw
import github

ROOT = Path(__file__).resolve().parent.parent
ASSETS, README, STATE = ROOT / "assets", ROOT / "README.md", ROOT / "chart" / "colours.json"
SAVED = ROOT / "chart" / "repos.json"
START, END = "<!-- chart:start (generated, edits here are overwritten) -->", "<!-- chart:end -->"


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "repo"


def pick(repos, config):
    """Up to three featured projects (pinned first, then the latest), then the rest with forks last."""
    by_name = {r["name"]: r for r in repos}
    chosen = [by_name[n] for n in config["pinned"] if n in by_name]
    chosen += [r for r in repos if r["role"] != "fork" and r not in chosen]
    rest = [r for r in repos if r not in chosen[:3]]
    # Work in private repositories: typed in by hand, never read from GitHub, and shown without a link.
    private = [{"name": f"private-{p['title']}", "title": p["title"], "summary": "", "url": "", "role": "private",
                "note": p.get("note", "Private"), "language": "", "commits": p.get("commits", 0),
                "pulls": p.get("pull_requests", 0)} for p in config["private"]]
    return chosen[:3], [*private, *sorted(rest, key=lambda r: r["role"] == "fork")][: config["more"]]


def picture(stem, alt, share):
    """One image as four files: light and dark, wide and phone. `share` is its part of the page's width."""
    return "".join([
        "<picture>",
        f'<source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="assets/{stem}-narrow-dark.svg">',
        f'<source media="(max-width: 600px)" srcset="assets/{stem}-narrow-light.svg">',
        f'<source media="(prefers-color-scheme: dark)" srcset="assets/{stem}-dark.svg">',
        f'<img src="assets/{stem}-light.svg" width="{share}" alt="{escape(alt, quote=True)}">',
        "</picture>"])


def page(repos, tiles, config, login):
    out = [picture("banner", f"{config['name']}. {config['headline']}", "100%"), ""]
    # No spaces between the tiles: they have to sit edge to edge to share a row.
    row = []
    for r, share in tiles:
        image = picture(f"tile-{slug(r['name'])}", ": ".join(filter(None, (r["title"], r["summary"] or r.get("note")))), share)
        row.append(f'<a href="{escape(r["url"], quote=True)}">{image}</a>' if r["url"] else image)
    out.append("<p>" + "".join(row) + "</p>")
    links = list(config["links"])
    if sum(1 for r, _ in tiles if r["url"]) < len(repos):
        links.append({"text": f"All {len(repos)} repositories", "url": f"https://github.com/{login}?tab=repositories"})
    if links:
        out += ["", "<p>" + " &nbsp; ".join(f'<a href="{escape(l["url"], quote=True)}">{escape(l["text"])}</a>' for l in links) + "</p>"]
    return "\n".join(out)


def main():
    config = {"pinned": [], "more": 12, "links": [], "commit_names": [], "private": [], "repos": {}, "timezone": "UTC", "headline": ""}
    config |= json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    login = os.environ.get("GITHUB_REPOSITORY_OWNER") or config["login"]
    config.setdefault("name", login)
    zone = ZoneInfo(config["timezone"])

    if "--offline" in sys.argv:
        repos = json.loads(SAVED.read_text(encoding="utf-8"))
    else:
        repos = github.load(login, config["commit_names"])
        SAVED.write_text(json.dumps(repos, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    repos = github.describe(repos, config)
    if not repos:
        raise SystemExit("Every repository is hidden in profile.json; leaving the page as it is.")
    featured, rest = pick(repos, config)
    for name in (*config["pinned"], *config["repos"]):
        if name not in {r["name"] for r in repos} and not config["repos"].get(name, {}).get("hide"):
            print(f"note: profile.json mentions {name}, which is not among the public repositories", file=sys.stderr)

    colours = draw.assign([*featured, *repos], json.loads(STATE.read_text()) if STATE.exists() else {})
    files = {}
    across = 3 if len(rest) % 4 and len(rest) % 3 == 0 else 4  # whichever leaves no gap in the last row
    for narrow in (False, True):
        for theme in draw.THEMES:
            end = f"{'-narrow' if narrow else ''}-{theme}.svg"
            files["banner" + end] = draw.banner(repos, colours, config, theme, narrow, zone)
            for group, columns in ((featured, 3), (rest, across)):
                for i, r in enumerate(group):
                    files[f"tile-{slug(r['name'])}{end}"] = draw.tile(r, colours, theme, narrow, i % columns, columns, group is featured)
    tiles = [(r, "33.33%") for r in featured] + [(r, "25%" if across == 4 else "33.33%") for r in rest]

    ASSETS.mkdir(exist_ok=True)
    for old in ASSETS.glob("*.svg"):
        if old.name not in files:
            old.unlink()
    for name, image in files.items():
        (ASSETS / name).write_text(image, encoding="utf-8", newline="\n")
    STATE.write_text(json.dumps(colours, indent=1, sort_keys=True) + "\n", newline="\n")

    block = f"{START}\n{page(repos, tiles, config, login)}\n{END}"
    text = README.read_text(encoding="utf-8") if README.exists() else ""
    if START in text and END in text:
        text = re.sub(re.escape(START) + ".*?" + re.escape(END), lambda _: block, text, flags=re.S)
    else:
        text = block + "\n\n" + text if text.strip() else block + "\n"
    README.write_text(text, encoding="utf-8", newline="\n")
    print(f"Drew {len(repos)} repositories, {len(featured)} featured.")


if __name__ == "__main__":
    main()
