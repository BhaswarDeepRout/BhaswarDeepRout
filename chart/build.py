"""Redraws the profile: reads GitHub, writes assets/*.svg and the generated part of README.md.

With --offline it redraws from chart/repos.json, the data saved by the last run, using the current profile.json.
"""

import json
import os
import re
import sys
from datetime import datetime
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import draw
import github

ROOT = Path(__file__).resolve().parent.parent
ASSETS, README, STATE = ROOT / "assets", ROOT / "README.md", ROOT / "chart" / "positions.json"
SAVED = ROOT / "chart" / "repos.json"
START, END = "<!-- chart:start (generated, edits here are overwritten) -->", "<!-- chart:end -->"


def plain(text):
    """Text from GitHub, made inert for Markdown and HTML."""
    return re.sub(r"([\\`*_\[\]~|])", r"\\\1", escape(text))


def pick(repos, config):
    """Pinned projects first, then the most recently pushed own and team projects."""
    by_name = {r["name"]: r for r in repos}
    chosen = [by_name[n] for n in config["pinned"] if n in by_name]
    chosen += [r for r in repos if r["role"] != "fork" and r not in chosen]
    chosen = chosen[: config["cards"]]
    return chosen, [r for r in repos if r not in chosen]


def picture(stem, alt, sizes):
    """One image with light and dark versions, and a narrow one for phones where `sizes` asks for it."""
    rows = ["<picture>"]
    if "narrow" in sizes:
        rows += [f'<source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="assets/{stem}-narrow-dark.svg">',
                 f'<source media="(max-width: 600px)" srcset="assets/{stem}-narrow-light.svg">']
    rows += [f'<source media="(prefers-color-scheme: dark)" srcset="assets/{stem}-dark.svg">',
             f'<img src="assets/{stem}-light.svg" width="{sizes["width"]}" alt="{escape(alt, quote=True)}">', "</picture>"]
    return "".join(rows)


def page(repos, cards, rest, config):
    listing = "; ".join(r["title"] for r in repos)
    out = [picture("chart", f"{config['name']}. {config['headline']} Chart of repositories: {listing}.",
                   {"width": 846, "narrow": True}), "", "<p>"]
    for r in cards:
        alt = f"{r['title']}: {r['summary']}" if r["summary"] else r["title"]
        out.append(f'<a href="{escape(r["url"], quote=True)}">' + picture(f"card-{draw.slug(r['name'])}", alt, {"width": draw.CARD[0]}) + "</a>")
    out += ["</p>", ""]
    link = lambda r: f'<a href="{escape(r["url"], quote=True)}">{plain(r["title"])}</a>'
    others, forks = ([r for r in rest if (r["role"] == "fork") == f] for f in (False, True))
    if others:
        out.append("<b>Also on the chart</b>\n")
        out += [f"- {link(r)}" + (f": {plain(r['summary'])}" if r["summary"] else "") for r in others]
        out.append("")
    if forks:
        out += ["<b>Forks</b>: " + ", ".join(map(link, forks)), ""]
    if config["links"]:
        out += ["<p>" + " &nbsp; ".join(f'<a href="{escape(l["url"], quote=True)}">{escape(l["text"])}</a>' for l in config["links"]) + "</p>", ""]
    out.append("<sub>This chart redraws itself when my repositories change.</sub>")
    return "\n".join(out)


def main():
    config = {"pinned": [], "cards": 6, "on_chart": 16, "links": [], "commit_names": [], "repos": {}, "timezone": "UTC", "headline": ""}
    config |= json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    login = os.environ.get("GITHUB_REPOSITORY_OWNER") or config["login"]
    config.setdefault("name", login)
    zone = ZoneInfo(config["timezone"])
    today = datetime.fromisoformat(os.environ["CHART_NOW"]) if os.environ.get("CHART_NOW") else datetime.now(zone)

    if "--offline" in sys.argv:
        repos = json.loads(SAVED.read_text(encoding="utf-8"))
    else:
        repos = github.load(login, config["commit_names"])
        SAVED.write_text(json.dumps(repos, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    repos = github.describe(repos, config)
    if not repos:
        raise SystemExit("Every repository is hidden in profile.json; leaving the page as it is.")
    cards, rest = pick(repos, config)
    for name in (*config["pinned"], *config["repos"]):
        if name not in {r["name"] for r in repos} and not config["repos"].get(name, {}).get("hide"):
            print(f"note: profile.json mentions {name}, which is not among the public repositories", file=sys.stderr)

    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    files = {}
    for narrow in (False, True):
        key = "narrow" if narrow else "wide"
        for theme in draw.THEMES:
            image, spots = draw.chart(repos, config, theme, narrow, state.get(key, {}), zone, today)
            state[key] = spots
            files[f"chart{'-narrow' if narrow else ''}-{theme}.svg"] = image
    largest = max(r["commits"] for r in repos)
    for r in cards:
        for theme in draw.THEMES:
            files[f"card-{draw.slug(r['name'])}-{theme}.svg"] = draw.card(r, theme, largest, zone)

    ASSETS.mkdir(exist_ok=True)
    for old in ASSETS.glob("*.svg"):
        if old.name not in files:
            old.unlink()
    for name, image in files.items():
        (ASSETS / name).write_text(image, encoding="utf-8", newline="\n")
    STATE.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", newline="\n")

    block = f"{START}\n{page(repos, cards, rest, config)}\n{END}"
    text = README.read_text(encoding="utf-8") if README.exists() else ""
    if START in text and END in text:
        text = re.sub(re.escape(START) + ".*?" + re.escape(END), lambda _: block, text, flags=re.S)
    else:
        text = block + "\n\n" + text if text.strip() else block + "\n"
    README.write_text(text, encoding="utf-8", newline="\n")
    print(f"Drew {len(repos)} repositories, {len(cards)} as cards.")


if __name__ == "__main__":
    main()
