"""Builds the MyOnlineRetail logo SVGs in brand/ from geometry written by hand.

Nothing is traced from the concept PNG: the symbol is a few lines and circles joined with
shapely, and the wordmark is Space Grotesk (SIL OFL 1.1) turned into outlines, so the SVGs
need no font at all. Run it only to change the logo; the SVGs in brand/ are what the rest
of the project uses.

    pip install shapely fonttools uharfbuzz
    curl -L -o /tmp/sg.ttf "https://raw.githubusercontent.com/google/fonts/main/ofl/spacegrotesk/SpaceGrotesk%5Bwght%5D.ttf"
    python3 brand/tools/build_logo.py /tmp/sg.ttf
"""
import io
import sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

BRAND = Path(__file__).resolve().parents[1]

# Colours come from the demo screen's theme (dark and light tokens of the preview).
DARK = {"mark": "#2DD4BF", "dot": "#F5B544", "my": "#9AA4B2", "word": "#E6EAF0"}
LIGHT = {"mark": "#0F766E", "dot": "#B45309", "my": "#4A5563", "word": "#12161C"}
# The icon has no background, so it takes middle shades that hold up on dark and light tabs.
ICON = {"mark": "#0D9488", "dot": "#D97706"}

CAP = 100.0  # every symbol size is in units of the wordmark's cap height


def symbol(stem=34.0):
    """The M (two stems and a V), the location pin sitting in the V, and the dot above it.
    y grows downwards and 0 is the text baseline, as in SVG."""
    w, top = 186.0, -140.0
    half = stem / 2
    stems = unary_union([box(0, top, stem, 0), box(w - stem, top, w, 0)])
    v = LineString([(half, top + 8), (w / 2, -58), (w - half, top + 8)]).buffer(half * 1.06, cap_style="flat", join_style="mitre")
    m = unary_union([stems, v]).intersection(box(0, top, w, 0))
    head_c, head_r, tip = (w / 2, -38.0), 30.0, (w / 2, 44.0)
    pin = unary_union([Point(head_c).buffer(head_r, 64), _tangent_triangle(head_c, head_r, tip)])
    m = m.difference(pin.buffer(7, 32))
    dot = Point(w / 2, -122).buffer(18, 64)
    return m, pin, dot, w


def _tangent_triangle(c, r, tip):
    import math
    cx, cy = c
    tx, ty = tip
    d = math.hypot(tx - cx, ty - cy)
    a = math.acos(r / d)
    base = math.atan2(ty - cy, tx - cx)
    p1 = (cx + r * math.cos(base + a), cy + r * math.sin(base + a))
    p2 = (cx + r * math.cos(base - a), cy + r * math.sin(base - a))
    return Polygon([p1, tip, p2, (cx, cy)])


def d_of(geom, nd=2):
    """SVG path data for a polygon or multipolygon, holes included (fill-rule nonzero safe)."""
    polys = getattr(geom, "geoms", [geom])
    out = []
    for p in polys:
        for ring in [p.exterior, *p.interiors]:
            pts = list(ring.coords)[:-1]
            out.append("M" + " L".join(f"{x:.{nd}f} {y:.{nd}f}" for x, y in pts) + "Z")
    return "".join(out)


class Font:
    def __init__(self, path, wght):
        raw = TTFont(path)
        inst = instantiateVariableFont(raw, {"wght": wght})
        buf = io.BytesIO()
        inst.save(buf)
        self.data = buf.getvalue()
        self.tt = TTFont(io.BytesIO(self.data))
        self.upem = self.tt["head"].unitsPerEm
        self.cap = self.tt["OS/2"].sCapHeight
        self.glyphs = self.tt.getGlyphSet()
        face = hb.Face(self.data)
        self.hb = hb.Font(face)

    def path(self, text, x0, size_cap):
        """Outlines of text, scaled so the cap height is size_cap, starting at x0 on baseline 0."""
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.hb, buf, {"kern": True, "liga": True})
        s = size_cap / self.cap
        pen = SVGPathPen(self.glyphs, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
        x = 0
        names = self.tt.getGlyphOrder()
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            name = names[info.codepoint]
            # flip y: font units grow upwards, SVG grows downwards
            tp = TransformPen(pen, (s, 0, 0, -s, x0 + (x + pos.x_offset) * s, -pos.y_offset * s))
            self.glyphs[name].draw(tp)
            x += pos.x_advance
        return pen.getCommands(), x * s


def horizontal(c, regular, bold, mark):
    m, pin, dot, w = mark
    gap = 62.0
    my_d, my_w = regular.path("My", w + gap, CAP)
    word_d, word_w = bold.path("OnlineRetail", w + gap + my_w, CAP)
    right = w + gap + my_w + word_w
    pad = 4.0
    vb = (-pad, -140 - pad, right + 2 * pad, 140 + 44 + 2 * pad)
    return _svg(vb, [
        (c["mark"], d_of(m)), (c["mark"], d_of(pin)), (c["dot"], d_of(dot)),
        (c["my"], my_d), (c["word"], word_d),
    ], "MyOnlineRetail")


def icon(c):
    m, pin, dot, w = symbol(stem=38.0)  # a little heavier so it holds at 32 px
    minx, miny, maxx, maxy = unary_union([m, pin, dot]).bounds
    side = max(maxx - minx, maxy - miny) + 12
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    vb = (cx - side / 2, cy - side / 2, side, side)
    return _svg(vb, [(c["mark"], d_of(m)), (c["mark"], d_of(pin)), (c["dot"], d_of(dot))], "MyOnlineRetail")


def _svg(vb, parts, label):
    x, y, w, h = (round(v, 2) for v in vb)
    paths = "\n".join(f'  <path fill="{fill}" d="{d}"/>' for fill, d in parts)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}" role="img" aria-label="{label}">\n'
            f"  <title>{label}</title>\n{paths}\n</svg>\n")


def main(font_path):
    regular, bold = Font(font_path, 500), Font(font_path, 700)
    mark = symbol()
    (BRAND / "myonlineretail-on-dark.svg").write_text(horizontal(DARK, regular, bold, mark))
    (BRAND / "myonlineretail-on-light.svg").write_text(horizontal(LIGHT, regular, bold, mark))
    (BRAND / "myonlineretail-icon.svg").write_text(icon(ICON))


if __name__ == "__main__":
    main(sys.argv[1])
