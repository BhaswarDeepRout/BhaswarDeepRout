"""Sets text as outlines, so the lettering looks the same on every device without loading a font."""

from pathlib import Path

import uharfbuzz as hb

FONTS = {}
for _name in ("land", "water", "text", "bold"):
    _face = hb.Face(hb.Blob.from_file_path(str(Path(__file__).parent / "fonts" / f"{_name}.ttf")))
    FONTS[_name] = (hb.Font(_face), _face.upem)


class _Path:
    def __init__(self):
        self.d = []

    def _add(self, op, *points):
        self.d.append(op + " ".join(f"{round(x)} {round(y)}" for x, y in points))

    def moveTo(self, p): self._add("M", p)
    def lineTo(self, p): self._add("L", p)
    def curveTo(self, *p): self._add("C", *p)
    def qCurveTo(self, *p): self._add("Q", *p)
    def closePath(self): self.d.append("Z")
    def endPath(self): pass


def shape(text, font):
    hb_font, _ = FONTS[font]
    text = "".join(c for c in text if hb_font.get_nominal_glyph(ord(c)))  # emoji and the like are dropped
    if not text:
        return []
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(hb_font, buf, {"kern": True, "liga": True, "lnum": True})
    return list(zip(buf.glyph_infos, buf.glyph_positions))


def width(text, font, size):
    return sum(p.x_advance for _, p in shape(text, font)) * size / FONTS[font][1]


def wrap(text, font, size, limit, lines):
    """Break text into at most `lines` lines no wider than `limit`; an overflow ends in an ellipsis."""
    out, words = [""], text.split()
    for i, word in enumerate(words):
        trial = f"{out[-1]} {word}".strip()
        if width(trial, font, size) <= limit or not out[-1]:
            out[-1] = trial
        elif len(out) < lines:
            out.append(word)
        else:
            out[-1] += "…"
            break
    for i, line in enumerate(out):
        while width(line, font, size) > limit and len(line) > 2:
            line = line.rstrip("…")
            line = (line.rsplit(" ", 1)[0] if " " in line else line[:-1]).rstrip(",;:") + "…"
        out[i] = line
    return out


class Lettering:
    """Collects the outlines one picture uses, so each letter is stored once."""

    def __init__(self):
        self.glyphs = {}

    def put(self, text, x, y, font, size, fill, anchor="start", halo=None):
        hb_font, upem = FONTS[font]
        run, s = shape(text, font), size / upem
        total = sum(p.x_advance for _, p in run) * s
        x -= {"start": 0, "middle": total / 2, "end": total}[anchor]
        uses, pen = [], 0
        for info, pos in run:
            key = f"{font[0]}{info.codepoint}"
            if key not in self.glyphs:
                path = _Path()
                hb_font.draw_glyph_with_pen(info.codepoint, path)
                self.glyphs[key] = "".join(path.d)
            if self.glyphs[key]:
                uses.append(f'<use href="#{key}" x="{pen + pos.x_offset}"/>')
            pen += pos.x_advance
        edge = f' stroke="{halo}" stroke-width="{round(4 / s)}" stroke-linejoin="round" style="paint-order:stroke"' if halo else ""
        return f'<g transform="translate({x:.1f} {y:.1f})scale({s:.5f} {-s:.5f})" fill="{fill}"{edge}>{"".join(uses)}</g>'

    def defs(self):
        return "<defs>" + "".join(f'<path id="{k}" d="{d}"/>' for k, d in self.glyphs.items() if d) + "</defs>"
