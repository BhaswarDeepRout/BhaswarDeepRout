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


MOTION = """<style>
.fill{animation:fill 1.6s cubic-bezier(.3,.6,.2,1) backwards}
.ring{transform-box:fill-box;transform-origin:center;animation:ring 3s ease-out infinite}
@keyframes fill{from{clip-path:inset(0 100% 0 0)}to{clip-path:inset(0 0 0 0)}}
@keyframes ring{0%{transform:scale(1);opacity:.8}60%,100%{transform:scale(2.6);opacity:0}}
@media (prefers-reduced-motion:reduce){.fill,.ring{animation:none}}
</style>"""


def dot(x, y, colour):
    """Marks the latest commit, in the banner and on its project's tile."""
    return (f'<circle class="ring" cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="none" stroke="{colour}" stroke-width="1.2"/>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{colour}"/>')


def newest(repos):
    """The project with my latest commit."""
    dated = [(max(map(when, r["dates"])), r["name"]) for r in repos if r["dates"]]
    return max(dated)[1] if dated else None


def svg(w, h, title, body, text):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}" width="{w:g}" height="{h:g}" role="img">'
            f"<title>{escape(title)}</title>{MOTION if any("class=" in b for b in body) else ""}{text.defs()}{''.join(body)}</svg>\n")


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
        body.append('<g class="fill">')
        for i, (_, name) in enumerate(stripes):
            wide = step - (thin if i < len(stripes) - 1 else 0)
            body.append(f'<rect x="{i * step:.2f}" y="{top}" width="{wide:.2f}" height="{tall}" fill="{colours[name]}"/>')
        body.append("</g>")
        y = top + tall + 19
        body.append(text.put(day(stripes[0][0], zone), 0, y, "text", 12, c["soft"]))
        last = day(stripes[-1][0], zone) if narrow else f"Latest {day(stripes[-1][0], zone)}"
        body.append(text.put(last, W, y, "text", 12, c["soft"], "end"))
        body.append(dot(W - width(last, "text", 12) - 9, y - 4.2, c["ink"]))
        note = "One stripe per public commit" if narrow else (
            f"One stripe for each of my {f'last {most} ' if older else ''}public commits, in the colour of its project")
        body.append(text.put(note, W / 2, y, "text", 12, c["soft"], "middle"))
    else:
        y = top

    # the tools line: edge to edge on a wide page, in centred rows on a phone
    lines, size = [[]], 12.5 if narrow else 13.5
    for tool in config["skills"]:
        used = sum(width(t, "bold", size) + 18 for t in lines[-1])
        if used + width(tool, "bold", size) > W:
            lines.append([])
        lines[-1].append(tool)
    y += 6 if lines[0] else 0
    for line in filter(None, lines):
        y += 21 if narrow else 23
        total = sum(width(t, "bold", size) for t in line)
        space = (W - total) / (len(line) - 1) if len(line) > 1 else 0
        space = space if space < 60 and not narrow else 18
        x = (W - total - space * (len(line) - 1)) / 2
        for t in line:
            body.append(text.put(t, x, y, "bold", size, c["ink"]))
            x += width(t, "bold", size) + space
    return svg(W, y + 6, f"{config['name']}. {config['headline']}", body, text)


def facts(repo):
    if repo["role"] == "private":
        counts = [f"{n} {word}{'' if n == 1 else 's'}" for n, word in ((repo["commits"], "commit"), (repo["pulls"], "PR")) if n]
        return (", ".join(counts), repo["note"]) if counts else (repo["note"], "")
    first = {"own": f"{repo['commits']} commit" + ("" if repo["commits"] == 1 else "s"), "fork": "Fork"}.get(repo["role"])
    if repo["role"] == "team":
        first = f"{repo['commits']} of {repo['total']} commits" if repo["commits"] else "Team project"
    return first, repo["language"]


# --- small drawings for the large tiles, each 112 by 38 -------------------------------------------------------------------

def network(ink, accent):
    """Accounts and payments, with one loop standing out."""
    n = [(4, 10), (20, 32), (32, 6), (50, 20), (70, 4), (88, 17), (72, 34), (106, 5), (108, 33), (8, 34)]
    plain = [(0, 1), (0, 2), (1, 2), (2, 3), (1, 3), (5, 7), (5, 8), (9, 1), (4, 7), (6, 8)]
    out = [f'<path d="M{n[a][0]} {n[a][1]}L{n[b][0]} {n[b][1]}" stroke="{ink}" stroke-width="1" opacity=".5"/>' for a, b in plain]
    loop = [3, 4, 5, 6]
    out.append(f'<path d="M{"L".join(f"{n[i][0]} {n[i][1]}" for i in loop)}Z" fill="none" stroke="{accent}" stroke-width="2.4" stroke-linejoin="round"/>')
    out += [f'<circle cx="{x}" cy="{y}" r="{4 if i in loop else 2.6}" fill="{accent if i in loop else ink}"/>' for i, (x, y) in enumerate(n)]
    return out


def hidden(ink, accent):
    """Lines of text, with an instruction hidden in one of them."""
    out = []
    for row, words in enumerate(((18, 30, 12, 26, 14), (26, 12, 34, 24), (14, 63, 20), (30, 16, 24))):
        x = 0
        for i, w in enumerate(words):
            if (row, i) == (2, 1):
                out.append(f'<rect x="{x}" y="21" width="{w}" height="6" fill="{accent}"/>')
            else:
                out.append(f'<rect x="{x}" y="{row * 10 + 2}" width="{w}" height="4" fill="{ink}" opacity=".5"/>')
            x += w + 3
    return out


def ranking(ink, accent):
    """A ranked list, with one entry going from fourth place to first."""
    out = [f'<rect x="0" y="0" width="86" height="6" fill="{accent}"/>']
    out += [f'<rect x="0" y="{8 * i + 8}" width="{w}" height="6" fill="{ink}" opacity=".5"/>' for i, w in enumerate((70, 58))]
    out.append(f'<rect x=".6" y="24.6" width="45" height="4.8" fill="none" stroke="{accent}" stroke-width="1.2" stroke-dasharray="3 2"/>')
    out.append(f'<rect x="0" y="32" width="34" height="6" fill="{ink}" opacity=".5"/>')
    out.append(f'<path d="M52 27H104V3H95M99 -1.5L94 3L99 7.5" fill="none" stroke="{accent}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
    return out


def zone(ink, accent):
    """People around a conveyor belt, with the watched zone marked out."""
    out = [f'<rect x="0" y="31" width="112" height="3" fill="{ink}" opacity=".5"/>']
    out += [f'<circle cx="{x}" cy="36.5" r="1.5" fill="{ink}" opacity=".5"/>' for x in range(6, 112, 20)]
    for x in (5, 38, 49, 60, 71, 101):
        inside = 30 < x < 80
        out.append(f'<g fill="{accent if inside else ink}"{"" if inside else " opacity=\".5\""}><circle cx="{x}" cy="10" r="3.4"/>'
                   f'<path d="M{x - 4} 27V19a4 4 0 0 1 8 0V27Z"/></g>')
    out.append(f'<rect x="28" y="1" width="53" height="28.5" fill="none" stroke="{accent}" stroke-width="1.8" stroke-dasharray="5 3"/>')
    return out


def circuit(ink, accent):
    """A race track, with one corner under investigation and two cars in it."""
    out = [f'<path d="M80 3H62C57 3 55 5 53 9L50 15C48 20 42 20 40 15L37 8C35 3 31 2 26 5L9 15C2 19 2 27 7 31C10 34 13 35 18 35H64C70 35 73 34 77 31L88 23" '
           f'fill="none" stroke="{ink}" stroke-width="3" opacity=".5" stroke-linecap="round" stroke-linejoin="round"/>']
    out.append(f'<path d="M80 3H97C107 3 111 11 106 16C102 20 95 18 88 23" fill="none" stroke="{accent}" stroke-width="4" stroke-linecap="round"/>')
    out += [f'<circle cx="{x}" cy="{y}" r="3.8" fill="{ink}"/>' for x, y in ((91, 3), (104, 5.4))]
    return out


def leak(ink, accent):
    """A table, with one column dripping."""
    out = [f'<rect x="{16 * col}" y="{8 * row}" width="13" height="5" fill="{ink}" opacity="{1 if row == 0 else .5}"/>'
           for col in range(7) for row in range(4) if col != 4]
    out.append(f'<rect x="64" y="0" width="13" height="29" fill="{accent}"/>')
    out.append(f'<path d="M70.5 30.5C72.5 33.5 73.5 34.4 73.5 35.6A3 3 0 0 1 67.5 35.6C67.5 34.4 68.5 33.5 70.5 30.5Z" fill="{accent}"/>')
    return out


DRAWINGS = {"network": network, "hidden": hidden, "ranking": ranking, "zone": zone, "circuit": circuit, "leak": leak}
HEIGHTS = {"large": (148, 112), "medium": (94, 74), "small": (54, 62)}  # wide page, phone


def tile(repo, colours, theme, narrow, column, columns, size, latest=False):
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
    right = x + room
    drawing = DRAWINGS.get(repo.get("drawing")) if size == "large" else None
    accent = "#F6B21B" if ink == "#FFFFFF" else "#D8254B"
    if latest:
        body.append(dot(right - 4, 14 if narrow else 17, ink))

    if narrow:
        letter = {"large": 14.5, "medium": 12.5, "small": 11.5}[size]
        y = letter + 6
        names = wrap(repo["title"], "bold", letter, room, 3 if size == "large" else 2)
        for t in names:
            body.append(text.put(t, x, y, "bold", letter, ink))
            y += letter * 1.16
        if drawing and len(names) < 3:
            body.append(f'<g transform="translate({x:.1f} 52)scale(.8)">{"".join(drawing(ink, accent))}</g>')
        body.append(text.put(wrap(first, "text", 11, room, 1)[0], x, h - 9, "text", 11, soft))
        return svg(round(slot, 3), h + 1, repo["title"], body, text)

    font, letter, y = {"large": ("wide", 18, 30), "medium": ("bold", 15.5, 24), "small": ("bold", 14, 23)}[size]
    space = room - (18 if latest else 0)
    letter = max(letter * 0.8, min(letter, letter * space / width(repo["title"], font, letter)))
    body.append(text.put(wrap(repo["title"], font, letter, space, 1)[0], x, y, font, letter, ink))
    if size != "small":
        most, small = (3, 13) if size == "large" else (2, 12.5)
        summary = repo["summary"]
        if len(" ".join(wrap(summary, "text", small, room, most))) < len(summary):  # too long: the first sentence alone
            summary = summary.split(". ")[0].rstrip(".") + "."
        y += 4
        for t in wrap(summary, "text", small, room, most):
            y += small * 1.32
            body.append(text.put(t, x, y, "text", small, ink))
    if drawing:
        body.append(f'<g transform="translate({right - 112:.1f} {h - 50})">{"".join(drawing(ink, accent))}</g>')
    strong = "bold" if size == "large" else "text"
    base = h - 13
    body.append(text.put(first, x, base, strong, 12.5, soft))
    after = x + width(first, strong, 12.5) + 11
    if second and after + width(second, "text", 12.5) <= x + room:
        body.append(text.put(second, after, base, "text", 12.5, soft))
    return svg(round(slot, 3), h + 2, repo["title"], body, text)
