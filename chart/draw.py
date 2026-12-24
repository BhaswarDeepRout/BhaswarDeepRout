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

    stripes = sorted((when(d), r["name"]) for r in repos for d in r["dates"])[-(60 if narrow else 141):]
    if stripes:
        step = W / len(stripes)
        thin = min(1.5, step * 0.2)
        for i, (_, name) in enumerate(stripes):
            wide = step - (thin if i < len(stripes) - 1 else 0)
            body.append(f'<rect x="{i * step:.2f}" y="{top}" width="{wide:.2f}" height="{tall}" fill="{colours[name]}"/>')
        y = top + tall + 19
        body.append(text.put(day(stripes[0][0], zone), 0, y, "text", 12, c["soft"]))
        body.append(text.put(day(stripes[-1][0], zone), W, y, "text", 12, c["soft"], "end"))
        note = "One stripe per public commit" if narrow else "One stripe for each of my public commits, in the colour of its project"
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


def tile(repo, colours, theme, narrow, column, columns, featured):
    """One project. Filled when I have commits in it, outlined when I don't."""
    c, text, body = THEMES[theme], Lettering(), []
    slot = (NARROW if narrow else WIDE) / columns
    gap = 6 if narrow else GAP
    w = slot - gap * (columns - 1) / columns
    x = column * gap / columns  # shifts each tile inside its slot so that the row's outer edges line up
    h = (92 if narrow else 126) if featured else (64 if narrow else 54)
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
        size, y = (13.5, 20) if featured else (11.5, 17)
        for t in wrap(repo["title"], "bold", size, room, 3 if featured else 2):
            body.append(text.put(t, x, y, "bold", size, ink))
            y += size * 1.16
        body.append(text.put(wrap(first, "text", 11, room, 1)[0], x, h - 9, "text", 11, soft))
    elif featured:
        size = min(16, 16 * room / width(repo["title"], "wide", 16)) if width(repo["title"], "wide", 16) < room * 1.25 else 14
        body.append(text.put(wrap(repo["title"], "wide", size, room, 1)[0], x, 27, "wide", size, ink))
        y = 47
        for t in wrap(repo["summary"], "text", 13, room, 3):
            body.append(text.put(t, x, y, "text", 13, ink))
            y += 17
        body.append(text.put(first, x, h - 13, "bold", 12.5, ink))
        body.append(text.put(second, x + width(first, "bold", 12.5) + 12, h - 13, "text", 12.5, ink))
    else:
        body.append(text.put(wrap(repo["title"], "bold", 14, room, 1)[0], x, 23, "bold", 14, ink))
        body.append(text.put(first, x, 41, "text", 12.5, soft))
        after = x + width(first, "text", 12.5) + 10
        if second and after + width(second, "text", 12.5) <= x + room:
            body.append(text.put(second, after, 41, "text", 12.5, soft))
    return svg(round(slot, 3), h + (1 if narrow else 2), repo["title"], body, text)
