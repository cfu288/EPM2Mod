# /// script
# dependencies = ["pymupdf"]
# ///
"""Cut the camera drawings of the flash steps out of the E-PM2 instruction manual, as vector SVG.

    uv run web/scripts/manual_figures.py /path/to/manual_epm2_ENU.pdf

Writes web/packages/ui/src/assets/manual/{back,front,bottom}.svg: the paths of one figure each, in the manual's PDF
points (the viewBox is the cut). Pages 8 ("Names of parts": the front view and the view from below) and 9 (the back
view). Leader lines to the part numbers are dropped: paths that run out of the cut, and in the view from below long
straight strokes. The manual itself
is not in the repository (a local copy under .local/references/).
"""

import sys
from pathlib import Path

import pymupdf

OUT = Path(__file__).resolve().parents[1] / "packages/ui/src/assets/manual"
#: figure: (page index, cut in PDF points, whether its leader lines start inside the cut)
FIGURES = {
    "back": (8, pymupdf.Rect(95, 52, 238, 162), False),
    "front": (7, pymupdf.Rect(100, 100, 265, 222), False),
    "bottom": (7, pymupdf.Rect(68, 218, 240, 338), True),
}


def color(rgb: tuple[float, float, float] | None) -> str:
    """Return an SVG color for a PDF one."""
    return "none" if rgb is None else "#%02x%02x%02x" % tuple(round(v * 255) for v in rgb)


def path(items: list[tuple]) -> str:
    """Return the SVG path data of a PDF drawing's items."""
    out: list[str] = []
    at = None
    for item in items:
        kind = item[0]
        if kind == "l":
            a, b = item[1], item[2]
            if at != a:
                out.append(f"M{a.x:.2f} {a.y:.2f}")
            out.append(f"L{b.x:.2f} {b.y:.2f}")
            at = b
        elif kind == "c":
            a, c1, c2, b = item[1:5]
            if at != a:
                out.append(f"M{a.x:.2f} {a.y:.2f}")
            out.append(f"C{c1.x:.2f} {c1.y:.2f} {c2.x:.2f} {c2.y:.2f} {b.x:.2f} {b.y:.2f}")
            at = b
        elif kind == "re":
            r = item[1]
            out.append(f"M{r.x0:.2f} {r.y0:.2f}H{r.x1:.2f}V{r.y1:.2f}H{r.x0:.2f}Z")
            at = None
        elif kind == "qu":
            q = item[1]
            out.append(
                f"M{q.ul.x:.2f} {q.ul.y:.2f}L{q.ur.x:.2f} {q.ur.y:.2f}L{q.lr.x:.2f} {q.lr.y:.2f}"
                f"L{q.ll.x:.2f} {q.ll.y:.2f}Z"
            )
            at = None
    return "".join(out)


def leader(drawing: dict) -> bool:
    """Return whether a drawing is a leader line to a part number: one long straight stroke."""
    items = drawing["items"]
    if drawing["type"] != "s" or not all(item[0] == "l" for item in items) or len(items) > 2:
        return False
    return sum(abs(item[2] - item[1]) for item in items) > 20


def figure(page: pymupdf.Page, cut: pymupdf.Rect, straight: bool) -> str:
    """Return the SVG of the drawings of `page` inside `cut`, without long straight strokes if `straight`."""
    parts = []
    for drawing in page.get_drawings():
        if not cut.contains(drawing["rect"]) or (straight and leader(drawing)):
            continue
        data = path(drawing["items"]) + ("Z" if drawing.get("closePath") else "")
        kind = drawing["type"]
        fill = color(drawing.get("fill")) if kind in ("f", "fs") else "none"
        attrs = f'd="{data}" fill="{fill}"'
        if fill != "none" and drawing.get("even_odd"):
            attrs += ' fill-rule="evenodd"'
        if kind in ("s", "fs"):
            attrs += f' stroke="{color(drawing.get("color"))}" stroke-width="{drawing.get("width") or 1:.2f}"'
        parts.append(f"<path {attrs}/>")
    box = f"{cut.x0:g} {cut.y0:g} {cut.width:g} {cut.height:g}"
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">' + "".join(parts) + "</svg>\n"


def main() -> None:
    """Write the figures from the manual named on the command line."""
    manual = pymupdf.open(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (page, cut, straight) in FIGURES.items():
        (OUT / f"{name}.svg").write_text(figure(manual[page], cut, straight))


if __name__ == "__main__":
    main()
