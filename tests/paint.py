"""Paints Brian into a picture, without a Mac. Used by the tests only."""
from heckler import drawing


def _c(c):
    return "none" if c is None else "rgba(%d,%d,%d,%.3f)" % (*[round(v * 255) for v in c[:3]], c[3])


def svg(brian, background="#ffffff"):
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{drawing.WIDTH}" height="{drawing.HEIGHT}">',
           f'<rect width="100%" height="100%" fill="{background}"/>']
    for cmds, fill, stroke, width in drawing.draw(brian):
        d = " ".join(c[0] + " ".join(f"{v:.2f}" for v in c[1:]) for c in cmds)
        out.append(f'<path d="{d}" fill="{_c(fill)}" stroke="{_c(stroke)}" stroke-width="{width:.2f}" '
                   'stroke-linecap="round" stroke-linejoin="round"/>')
    return "".join(out) + "</svg>"
