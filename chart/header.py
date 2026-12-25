"""Draws the header that a project's own README shows: title, drawing, and how far the work has got."""

import draw
from lettering import Lettering, width, wrap


def header(repo, colours, theme, narrow):
    c, text, body = draw.THEMES[theme], Lettering(), []
    W = draw.NARROW if narrow else draw.WIDE
    fill = colours.get(repo["name"], "#59616E")
    ink = draw.on(fill)
    accent = "#F6B21B" if ink == "#FFFFFF" else "#D8254B"
    pad = 18 if narrow else 26
    scale = 1.5 if narrow else 2.3
    art = draw.DRAWINGS.get(repo.get("drawing"))
    room = W - 2 * pad if narrow or not art else W - 3 * pad - 112 * scale

    size = 27 if narrow else 34
    size = max(size * 0.7, min(size, size * room / width(repo["title"], "wide", size)))
    y = pad + size * 0.85
    words = [text.put(wrap(repo["title"], "wide", size, room, 1)[0], pad - 1, y, "wide", size, ink)]
    small = 14.5 if narrow else 15.5
    y += 8
    for t in wrap(repo["summary"], "text", small, room, 5 if narrow else 3):
        y += small * 1.38
        words.append(text.put(t, pad, y, "text", small, ink))
    art_y = y + 18
    h = (art_y + 38 * scale + 38) if narrow and art else max(y + 48, 38 * scale + 2 * pad)
    commits = f"{repo['commits']} commit" + ("" if repo["commits"] == 1 else "s")
    if repo["role"] == "team":
        commits = f"{repo['commits']} of {repo['total']} commits"
    base = h - pad + 3
    words.append(text.put(commits, pad, base, "bold", 13.5, ink))
    x = pad + width(commits, "bold", 13.5) + 16
    for tool in repo.get("tools", []):
        if x + width(tool, "text", 13.5) <= pad + room:
            words.append(text.put(tool, x, base, "text", 13.5, ink))
            x += width(tool, "text", 13.5) + 14
    body.append(f'<rect width="{W}" height="{h:.0f}" fill="{fill}"/>')
    body += words
    if art:
        left, top = (pad, art_y) if narrow else (W - pad - 112 * scale, (h - 38 * scale) / 2)
        body.append(f'<g transform="translate({left:.1f} {top:.1f})scale({scale})">{"".join(art(ink, accent))}</g>')

    # the progress track: filled is done, the dot is where the work is now, outlined is still to come
    steps, done = repo.get("steps", []), repo.get("done", 0)
    y = h
    if steps:
        gap = 6
        w = (W - gap * (len(steps) - 1)) / len(steps)
        letter, deepest = (11 if narrow else 13.5), 0
        for i, step in enumerate(steps):
            x = i * (w + gap)
            if i < done:
                body.append(f'<rect x="{x:.1f}" y="{h + 14:.0f}" width="{w:.1f}" height="9" fill="{fill}"/>')
            else:
                body.append(f'<rect x="{x + .75:.2f}" y="{h + 14.75:.2f}" width="{w - 1.5:.1f}" height="7.5" fill="none" stroke="{c["ink"] if i == done else c["line"]}" stroke-width="1.5"/>')
            tone = c["ink"] if i <= done else c["soft"]
            shift = 0
            if i == done:
                body.append(draw.dot(x + 4, h + 37.5, c["ink"]))
                shift = 13
            for n, t in enumerate(wrap(step, "bold" if i <= done else "text", letter, w - 4 - shift, 3 if narrow else 2)):
                body.append(text.put(t, x + shift, h + 42 + n * letter * 1.2, "bold" if i <= done else "text", letter, tone))
                deepest = max(deepest, n)
            if not narrow:
                word = "Done" if i < done else "Current step" if i == done else "To come"
                body.append(text.put(word, x + shift, h + 59, "text", 12, c["soft"]))
        y = h + 42 + deepest * letter * 1.2 + (22 if not narrow else 4)
    return draw.svg(W, round(y + 4), repo["title"], body, text)
