"""Draws the banner and the project tiles as SVG."""

from datetime import datetime
from html import escape

from lettering import Lettering, width, wrap

THEMES = {
    "light": dict(ink="#14171F", soft="#59616E", line="#B9C0CA"),
    "dark": dict(ink="#F0F3F8", soft="#9AA4B2", line="#454E5B"),
}
# One colour for each project with commits, handed out in this order. Saved in chart/colours.json so they never swap.
COLOURS = ["#2747D9", "#F6B21B", "#D8254B", "#12A08B", "#7FC4F2", "#7B3FA0", "#F58FB0", "#5A9E2F", "#F26B21", "#9C8B6E"]
WIDE, NARROW = 846, 400
GAP = 8


def when(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def day(moment, zone):
    d = moment.astimezone(zone)
    return f"{d.day} {d:%b} {d.year}"


def on(fill):
    """Black or white, whichever reads better on `fill`."""
    parts = [int(fill[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    light = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#FFFFFF" if 1.05 / (light + 0.05) > (light + 0.05) / 0.058 else "#14171F"


def assign(repos, saved):
    """Each project with commits keeps its colour for good; a new one gets the least used."""
    names = {r["name"] for r in repos}
    colours = {n: c for n, c in saved.items() if n in names}
    for r in repos:
        if r["commits"] and r["name"] not in colours:
            used = list(colours.values())
            colours[r["name"]] = min(COLOURS, key=lambda c: (used.count(c), COLOURS.index(c)))
    return colours


def svg(w, h, title, body, text):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}" width="{w:g}" height="{h:g}" role="img">'
            f"<title>{escape(title)}</title>{text.defs()}{''.join(body)}</svg>\n")


def banner(repos, colours, config, theme, narrow, zone):
    """Name, one sentence, and a stripe for every commit from oldest to newest."""
    c, text, body = THEMES[theme], Lettering(), []
    W = NARROW if narrow else WIDE
    if narrow:
        size = min(36, 36 * W / width(config["name"], "wide", 36))
        body.append(text.put(config["name"], -1, 34, "wide", size, c["ink"]))
        y = 44
        for t in wrap(config["headline"], "text", 15, W, 4):
            y += 20
            body.append(text.put(t, 0, y, "text", 15, c["ink"]))
        top, tall = y + 18, 60
    else:
        size = min(46, 46 * 520 / width(config["name"], "wide", 46))
        body.append(text.put(config["name"], -2, 46, "wide", size, c["ink"]))
        left = width(config["name"], "wide", size) + 34
        lines = wrap(config["headline"], "text", 14, W - left, 4)
        y = 33 - 9 * (len(lines) - 1) + 4
        for t in lines:
            body.append(text.put(t, left, y, "text", 14, c["ink"]))
            y += 18
        top, tall = 78, 64

    stripes = sorted((when(d), r["name"]) for r in repos for d in r["dates"])
    most = 80 if narrow else 280
    older, stripes = len(stripes) > most, stripes[-most:]
    if stripes:
        step = W / len(stripes)
        thin = min(1.5, step * 0.2)
        for i, (_, name) in enumerate(stripes):
            wide = step - (thin if i < len(stripes) - 1 else 0)
            body.append(f'<rect x="{i * step:.2f}" y="{top}" width="{wide:.2f}" height="{tall}" fill="{colours[name]}"/>')
        y = top + tall + 19
        body.append(text.put(day(stripes[0][0], zone), 0, y, "text", 12, c["soft"]))
        body.append(text.put(day(stripes[-1][0], zone), W, y, "text", 12, c["soft"], "end"))
        note = "One stripe per public commit" if narrow else (
            f"One stripe for each of my {f'last {most} ' if older else ''}public commits, in the colour of its project")
        body.append(text.put(note, W / 2, y, "text", 12, c["soft"], "middle"))
    else:
        y = top
    return svg(W, y + 6, f"{config['name']}. {config['headline']}", body, text)


def facts(repo):
    if repo["role"] == "private":
        counts = [f"{n} {word}{'' if n == 1 else 's'}" for n, word in ((repo["commits"], "commit"), (repo["pulls"], "PR")) if n]
        return (", ".join(counts), repo["note"]) if counts else (repo["note"], "")
    first = {"own": f"{repo['commits']} commit" + ("" if repo["commits"] == 1 else "s"), "fork": "Fork"}.get(repo["role"])
    if repo["role"] == "team":
        first = f"{repo['commits']} of {repo['total']} commits" if repo["commits"] else "Team project"
    return first, repo["language"]


HEIGHTS = {"large": (138, 96), "medium": (94, 74), "small": (54, 62)}  # wide page, phone


def tile(repo, colours, theme, narrow, column, columns, size):
    """One project. Filled when I have public commits in it, outlined when I don't."""
    c, text, body = THEMES[theme], Lettering(), []
    slot = (NARROW if narrow else WIDE) / columns
    gap = 6 if narrow else GAP
    w = slot - gap * (columns - 1) / columns
    x = column * gap / columns  # shifts each tile inside its slot so that the row's outer edges line up
    h = HEIGHTS[size][narrow]
    fill = colours.get(repo["name"])
    ink, soft = (on(fill), on(fill)) if fill else (c["ink"], c["soft"])
    if fill:
        body.append(f'<rect x="{x:.2f}" width="{w:.2f}" height="{h}" fill="{fill}"/>')
    else:
        dash = ' stroke-dasharray="3 3"' if repo["role"] == "fork" else ""
        body.append(f'<rect x="{x + .75:.2f}" y=".75" width="{w - 1.5:.2f}" height="{h - 1.5}" fill="none" stroke="{c["line"]}" stroke-width="1.5"{dash}/>')
    pad = 9 if narrow else 13
    x, room = x + pad, w - 2 * pad
    first, second = facts(repo)

    if narrow:
        letter = {"large": 14.5, "medium": 12.5, "small": 11.5}[size]
        y = letter + 6
        for t in wrap(repo["title"], "bold", letter, room, 3 if size == "large" else 2):
            body.append(text.put(t, x, y, "bold", letter, ink))
            y += letter * 1.16
        body.append(text.put(wrap(first, "text", 11, room, 1)[0], x, h - 9, "text", 11, soft))
        return svg(round(slot, 3), h + 1, repo["title"], body, text)

    font, letter, y = {"large": ("wide", 18, 30), "medium": ("bold", 15.5, 24), "small": ("bold", 14, 23)}[size]
    letter = max(letter * 0.8, min(letter, letter * room / width(repo["title"], font, letter)))
    body.append(text.put(wrap(repo["title"], font, letter, room, 1)[0], x, y, font, letter, ink))
    if size != "small":
        most, small = (3, 13) if size == "large" else (2, 12.5)
        summary = repo["summary"]
        if len(" ".join(wrap(summary, "text", small, room, most))) < len(summary):  # too long: the first sentence alone
            summary = summary.split(". ")[0].rstrip(".") + "."
        y += 4
        for t in wrap(summary, "text", small, room, most):
            y += small * 1.32
            body.append(text.put(t, x, y, "text", small, ink))
    strong = "bold" if size == "large" else "text"
    base = h - 13
    body.append(text.put(first, x, base, strong, 12.5, soft))
    after = x + width(first, strong, 12.5) + 11
    if second and after + width(second, "text", 12.5) <= x + room:
        body.append(text.put(second, after, base, "text", 12.5, soft))
    return svg(round(slot, 3), h + 2, repo["title"], body, text)
