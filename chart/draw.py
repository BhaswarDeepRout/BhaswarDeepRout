"""Draws the chart and the project cards as SVG."""

import math
import random
import re
from datetime import datetime, timedelta, timezone
from html import escape

from lettering import Lettering, width, wrap

DAY = dict(sea="#F4F9FB", shoal="#D5E9F2", shallow="#AED3E5", land="#F0D28A", tidal="#B4CC98", coast="#34495A",
           ink="#182B3A", soft="#4A6172", grid="#D9E6EC", light="#B3126F", cell="#34495A")
NIGHT = dict(sea="#0A1722", shoal="#10293A", shallow="#1A4259", land="#8A7439", tidal="#4F6E48", coast="#93A9B5",
             ink="#DCE7EC", soft="#9DB2BD", grid="#142735", light="#F272BC", cell="#93A9B5")
THEMES = {"light": DAY, "dark": NIGHT}
ROLES = {"own": ("land", "land"), "team": ("tidal", "land"), "fork": ("sea", "water")}


def day(iso, zone):
    d = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(zone)
    return f"{d.day} {d:%b} {d.year}"


def radius(repo, largest):
    """Land area follows commits; the biggest repository sets the scale."""
    if repo["role"] == "fork":
        return 10
    return max(13, min(9, 50 / math.sqrt(max(largest, 1))) * math.sqrt(repo["commits"]))


def coastline(name, cx, cy, r, out=0.0):
    """A closed, repeatable shoreline for a repository. `out` pushes it seaward for the depth lines."""
    rng = random.Random(name)
    waves = [(k, rng.uniform(0.35, 1) * 0.17 / k**0.55, rng.uniform(0, math.tau)) for k in range(2, 9)]
    pts, n = [], 40
    for i in range(n):
        t = math.tau * i / n
        wobble = sum(a * math.cos(k * t + p) for k, a, p in waves) * r / (1 + out / 40)
        pts.append((cx + 1.12 * (r + out + wobble) * math.cos(t), cy + 0.92 * (r + out + wobble) * math.sin(t)))
    d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
    for i in range(n):
        a, b, c, e = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        d += "C" + " ".join(f"{v:.1f}" for v in (b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6,
                                                 c[0] - (e[0] - b[0]) / 6, c[1] - (e[1] - b[1]) / 6, *c))
    return d + "Z"


def islands(repos, spots, c, text, largest, cap=99):
    """Depth lines first, all repositories level by level, so neighbouring shoals join up."""
    out = []
    for push, tone in ((17, "shoal"), (8, "shallow")):
        shapes = [coastline(r["name"], *spots[r["name"]], min(cap, radius(r, largest)), push) for r in repos if r["role"] != "fork"]
        out += [f'<path d="{d}" fill="{c[tone]}" stroke="{c["shallow"]}" stroke-width="1"/>' for d in shapes]
        out += [f'<path d="{d}" fill="{c[tone]}"/>' for d in shapes]
    for r in repos:
        (x, y), rad, (tone, _) = spots[r["name"]], min(cap, radius(r, largest)), ROLES[r["role"]]
        if r["role"] == "fork":
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rad}" fill="{c["shoal"]}" stroke="{c["coast"]}" '
                       f'stroke-width="1.6" stroke-dasharray="0.1 4.1" stroke-linecap="round"/>')
            continue
        out.append(f'<path d="{coastline(r["name"], x, y, rad)}" fill="{c[tone]}" stroke="{c["coast"]}" stroke-width="1.2"/>')
        if r["commits"]:
            size = 11 if rad < 20 else 13 if rad < 34 else 17
            out.append(text.put(str(r["commits"]), x, y + size * 0.36, "bold", size, c["ink"], "middle"))
    return out


def beacon(x, y, c):
    """The charted symbol for a light, on the repository pushed to last."""
    return (f'<circle class="flash" cx="{x:.1f}" cy="{y:.1f}" r="9" fill="none" stroke="{c["light"]}" stroke-width="1.6"/>'
            f'<path d="M0 0C5 -9 13 -15 21 -14C22 -6 11 -1 0 0Z" transform="translate({x:.1f} {y:.1f})" fill="{c["light"]}"/>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="{c["ink"]}"/>')


FLASH = ("<style>.flash{transform-box:fill-box;transform-origin:center;animation:f 5s ease-out infinite}"
         "@keyframes f{0%{transform:scale(.3);opacity:0}8%{opacity:1}45%,100%{transform:scale(2.6);opacity:0}}"
         "@media (prefers-reduced-motion:reduce){.flash{animation:none}}</style>")


# --- where things go -------------------------------------------------------------------------------------------------

def label(repo, narrow):
    font = ROLES[repo["role"]][1]
    size = (12.5 if repo["role"] == "fork" else 14) - (1 if narrow else 0)
    limit = 118 if narrow else 150
    lines, words = wrap(repo["title"], font, size, limit, 2), repo["title"].split()
    if len(lines) == 2 and "…" not in lines[1]:
        splits = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
        lines = min(splits, key=lambda s: max(width(t, font, size) for t in s))
    return list(lines), font, size


def footprint(repo, largest, narrow):
    """Box around an island and its name, relative to the island's centre: left, top, right, bottom."""
    lines, font, size = label(repo, narrow)
    r = radius(repo, largest)
    lit = repo["role"] != "fork"  # any project may be the latest push, so all keep room for that line
    reach = r * 1.2 + (14 if lit else 4)
    half = max(reach, max(width(t, font, size) for t in lines) / 2, 53 if lit else 0)
    return -half, -reach, half, r + 17 + size * 1.15 * len(lines) + (14 if lit else 0)


def gap(a, b):
    return max(b[0] - a[2], a[0] - b[2], b[1] - a[3], a[1] - b[3])


def place(boxes, area, blocked, saved):
    """Keep islands where they were. New ones take open water, and the sea grows southward when there is none."""
    x0, y0, x1, y1 = area

    def at(name, x, y):
        l, t, r, b = boxes[name]
        return x + l, y + t, x + r, y + b

    def room(box, others):
        edge = min(box[0] - x0, box[1] - y0, x1 - box[2], y1 - box[3])
        if edge < 0:
            return edge
        return min([edge + 6] + [gap(box, o) for o in others])

    def settle(rng, spots, names, tries):
        taken, worst = [*blocked, *(at(n, *p) for n, p in spots.items())], 99
        for name in names:
            l, t, r, b = boxes[name]
            if x1 - r <= x0 - l or y1 - b <= y0 - t:
                return -99, spots
            options = [(rng.uniform(x0 - l, x1 - r), rng.uniform(y0 - t, y1 - b)) for _ in range(tries)]
            best = max(options, key=lambda p: min(room(at(name, *p), taken), 26) + rng.uniform(0, 6))
            worst = min(worst, room(at(name, *best), taken))
            spots[name] = [round(best[0], 1), round(best[1], 1)]
            taken.append(at(name, *best))
        return worst, spots

    kept = {}
    for n in sorted((n for n in saved if n in boxes), key=lambda n: boxes[n][1]):
        if room(at(n, *saved[n]), [*blocked, *(at(m, *q) for m, q in kept.items())]) >= 1:
            kept[n] = saved[n]
    fresh = sorted((n for n in boxes if n not in kept), key=lambda n: boxes[n][1])
    if kept:
        for _ in range(30):
            worst, spots = settle(random.Random("add"), dict(kept), fresh, 1500)
            if worst >= 1:
                return spots, y1
            y1 += 30
        y1 = area[3]
    order = sorted(boxes, key=lambda n: (boxes[n][1] - boxes[n][3]) * (boxes[n][2] - boxes[n][0]))
    return max((settle(random.Random(s), {}, order, 45) for s in range(160)), key=lambda t: t[0])[1], y1


# --- pictures --------------------------------------------------------------------------------------------------------

def weeks(repos, zone, today):
    """My commits in each of the last 52 weeks, oldest first, with the Monday each week starts on."""
    monday = (today - timedelta(days=today.weekday())).date()
    starts = [monday - timedelta(weeks=51 - i) for i in range(52)]
    tally = [0] * 52
    for r in repos:
        for iso in r["dates"]:
            d = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(zone).date()
            i = (d - starts[0]).days // 7
            if 0 <= i < 52:
                tally[i] += 1
    return starts, tally


def language_shares(repos):
    total = {}
    for r in repos:
        if r["role"] != "own":
            continue
        for lang, size in r["languages"].items():
            total[lang] = total.get(lang, 0) + size
    whole = sum(total.values()) or 1
    ranked = sorted(((v / whole, k) for k, v in total.items()), reverse=True)
    top = [(k, v) for v, k in ranked[:4] if v >= 0.05]
    rest = 1 - sum(v for _, v in top)
    return top + ([("Other", rest)] if top and rest > 0.005 else [])


def svg(w, h, title, body, text, style=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img">'
            f"<title>{escape(title)}</title>{style}{text.defs()}{''.join(body)}</svg>\n")


def chart(repos, config, theme, narrow, saved, zone, today):
    c, text, body = THEMES[theme], Lettering(), []
    W = 400 if narrow else 846
    shown = repos[: config["on_chart"]]
    if saved:
        sea = saved["height"]
    else:
        extra = max(0, len(shown) - 11)
        sea = (690 + 58 * extra) if narrow else (440 + 26 * extra)
    largest = max(r["commits"] for r in shown)
    latest = max((r for r in shown if r["role"] != "fork"), key=lambda r: r["pushed"], default=None)

    # title block
    tx, name_size, line_size = (20, 31, 14) if narrow else (28, 40, 16)
    heading = wrap(config["name"], "land", name_size, W - 2 * tx, 1)
    lines = wrap(config["headline"], "text", line_size, W - 2 * tx if narrow else 352, 5)
    top = 22 + name_size
    block_h = top + 12 + len(lines) * line_size * 1.42
    block_w = max([width(heading[0], "land", name_size)] + [width(t, "text", line_size) for t in lines])
    blocked = [(0, 0, tx + block_w + 6, block_h)]

    boxes = {r["name"]: footprint(r, largest, narrow) for r in shown}
    spots, sea = place(boxes, (12, 12, W - 12, sea - 8), blocked, saved.get("islands", {}))
    sea += 8

    body.append(f'<rect width="{W}" height="{sea}" fill="{c["sea"]}"/>')
    step = 100 if narrow else 141
    body += [f'<path d="M{x} 0V{sea}" stroke="{c["grid"]}"/>' for x in range(step, W, step)]
    body += [f'<path d="M0 {y}H{W}" stroke="{c["grid"]}"/>' for y in range(step, sea, step)]
    body.append(f'<rect width="{blocked[0][2] + 8:.0f}" height="{block_h + 6:.0f}" fill="{c["sea"]}"/>')
    body += islands(shown, spots, c, text, largest)
    for r in shown:
        (x, y), (names, font, size) = spots[r["name"]], label(r, narrow)
        y += radius(r, largest) + 15 + size * 0.8
        for t in names:
            body.append(text.put(t, x, y, font, size, c["soft"] if r["role"] == "fork" else c["ink"], "middle", c["sea"]))
            y += size * 1.15
        if r is latest:
            body.append(text.put(f"pushed {day(r['pushed'], zone)}", x, y, "bold", 11.5, c["light"], "middle", c["sea"]))
            rad = radius(r, largest)
            body.append(beacon(x + rad * 0.85 + 5, spots[r["name"]][1] - rad * 0.65 - 4, c))
    y = top
    body.append(text.put(heading[0], tx - 2, y, "land", name_size, c["ink"], halo=c["sea"]))
    y += 12
    for t in lines:
        y += line_size * 1.42
        body.append(text.put(t, tx, y - 6, "text", line_size, c["ink"], halo=c["sea"]))

    # the chart's graduated border doubles as the year of commits
    band = 14
    starts, tally = weeks(repos, zone, today)
    peak, cell, month_x = max(max(tally), 1), (W - 2) / 52, -99
    body.append(f'<rect y="{sea}" width="{W}" height="{band}" fill="{c["sea"]}"/>')
    for i, n in enumerate(tally):
        x = 1 + i * cell
        if n:
            body.append(f'<rect x="{x:.2f}" y="{sea}" width="{cell:.2f}" height="{band}" fill="{c["cell"]}" '
                        f'opacity="{0.35 + 0.65 * math.sqrt(n / peak):.2f}"/>')
        body.append(f'<path d="M{x:.2f} {sea}v{band}" stroke="{c["coast"]}" stroke-width=".6"/>')
        if starts[i].day <= 7 and x - month_x > (58 if narrow else 40) and x < W - 24:
            body.append(text.put(f"{starts[i]:%b}", x, sea + band + 14, "text", 11, c["soft"]))
            month_x = x
    body.append(f'<path d="M0 {sea}H{W}" stroke="{c["coast"]}" stroke-width="1.2"/>')
    body.append(f'<rect x=".75" y=".75" width="{W - 1.5}" height="{sea + band - 1.5}" fill="none" stroke="{c["coast"]}" stroke-width="1.5"/>')

    # legend
    y = sea + band + 44
    body.append(text.put("Island size and number: my commits. Border: my commits by week.", 0, y, "text", 12, c["soft"]))
    y += 24
    x = 0
    for role, word in (("own", "My project"), ("team", "Team project"), ("fork", "Fork")):
        if not any(r["role"] == role for r in shown):
            continue
        dash = ' stroke-dasharray="0.1 3.4" stroke-linecap="round"' if role == "fork" else ""
        body.append(f'<circle cx="{x + 6}" cy="{y - 4}" r="5.5" fill="{c[ROLES[role][0]]}" stroke="{c["coast"]}" stroke-width="1.3"{dash}/>')
        body.append(text.put(word, x + 18, y, "text", 12, c["ink"]))
        x += 18 + width(word, "text", 12) + 20

    # languages, drawn as the chart's scale bar
    shares = language_shares(repos)
    if shares:
        bar, bx, by = (W, 0, y + 24) if narrow else (330, W - 330, sea + band + 36)
        x, floor = bx, bx
        for i, (lang, share) in enumerate(shares):
            w = bar * share
            body.append(f'<rect x="{x:.1f}" y="{by}" width="{w:.1f}" height="7" fill="{c["coast"] if i % 2 == 0 else c["sea"]}" '
                        f'stroke="{c["coast"]}" stroke-width="1"/>')
            word = f"{lang} {max(1, round(share * 100))}%"
            size = width(word, "text", 12)
            at = max(floor, min(x, bx + bar - size))
            if at + size <= bx + bar + 1:
                body.append(text.put(word, at, by + 24, "text", 12, c["ink"]))
                floor = at + size + 12
            x += w
        y = max(y, by + 26)
    h = round(y + 22)
    title = f"{config['name']}: a sea chart of {len(shown)} repositories. " + "; ".join(
        f"{r['title']}, {r['commits']} commits" if r["commits"] else r["title"] for r in shown)
    return svg(W, h, title, body, text, FLASH), {"height": sea, "islands": spots}


CARD = (420, 194)


def card(repo, theme, largest, zone):
    c, text, body = THEMES[theme], Lettering(), []
    W, H = CARD[0], CARD[1] - 6  # the last 6 px stay empty: the gap between stacked cards
    panel = 118
    body.append(f'<clipPath id="p"><rect width="{panel}" height="{H}"/></clipPath><rect width="{W}" height="{H}" fill="{c["sea"]}"/>')
    body.append(f'<g clip-path="url(#p)"><rect width="{panel}" height="{H}" fill="{c["shoal"]}" opacity=".45"/>')
    body += islands([repo], {repo["name"]: (panel / 2, H / 2)}, c, text, largest, cap=36)
    body.append(f'</g><path d="M{panel} 0V{H}" stroke="{c["coast"]}" stroke-width="1"/>')
    x, right, y = panel + 16, W - 16, 32
    names = wrap(repo["title"], "land", 18, right - x, 2)
    for t in names:
        body.append(text.put(t, x, y, "land", 18, c["ink"]))
        y += 21
    y += 3
    for t in wrap(repo["summary"], "text", 13, right - x, 4 if len(names) == 1 else 3):
        body.append(text.put(t, x, y, "text", 13, c["ink"]))
        y += 18

    latest = wrap(repo["latest"], "water", 12, right - x, 2) if repo["latest"] else []
    y = H - 31 - 16 * len(latest) - (2 if latest else 0)
    body.append(f'<path d="M{x} {y}H{right}" stroke="{c["coast"]}" stroke-width=".7" opacity=".6"/>')
    y += 18
    if repo["role"] == "team":
        work = f"{repo['commits']} of {repo['total']} commits" if repo["commits"] else "Team project"
    else:
        work = f"{repo['commits']} commit" + ("" if repo["commits"] == 1 else "s")
    body.append(text.put(work, x, y, "bold", 12, c["ink"]))
    when = day(repo["pushed"], zone)
    body.append(text.put(when, right, y, "text", 12, c["soft"], "end"))
    mid = x + width(work, "bold", 12) + 14
    if repo["language"] and mid + width(repo["language"], "text", 12) < right - width(when, "text", 12) - 10:
        body.append(text.put(repo["language"], mid, y, "text", 12, c["ink"]))
    y += 2
    for t in latest:
        y += 16
        body.append(text.put(t, x, y, "water", 12, c["soft"]))
    body.append(f'<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" fill="none" stroke="{c["coast"]}" stroke-width="1.5"/>')
    return svg(*CARD, repo["title"], body, text)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "repo"
