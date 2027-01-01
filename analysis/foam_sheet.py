"""How full one 1,200 × 600 mm foam sheet is. Standard library only.

python foam_sheet.py

The cut list is docs/DESIGN_BLUEPRINTS.md section 6.3. The percent counts the
four walls, the base, the lid, the six inner-box panels, the camera plate and
the two strips. Feet and posts are cut from the same sheet but are not in the
percent. A rectangle may be turned. The sheet is 20 mm thick, so a strip's
20 mm width is the thickness and is not a side of the cut.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
BLUEPRINT = ROOT / "docs" / "DESIGN_BLUEPRINTS.md"
SHEET = (1200, 600)


def load(path=None):
    """The blueprint text. A truncated UTF-8 tail used to die and hide later good rows."""
    doc = pathlib.Path(path) if path is not None else BLUEPRINT
    try:
        return doc.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{doc.name}: not UTF-8") from error
    except OSError as error:
        raise ValueError(f"{doc.name}: {error.strerror}") from error


def cut_rows(text):
    """Panel, size cell, quantity cell, from the section 6.3 table."""
    rows = []
    started = False
    for line in text.splitlines():
        if line.startswith("| Panel |"):
            started = True
            continue
        if not started:
            continue
        if not line.startswith("|"):
            break
        if line.startswith("|---"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 4:
            continue
        rows.append(cells[:4])
    return rows


def _mm(cell):
    pair = re.fullmatch(r"(\d+) × (\d+)", cell)
    if pair is None:
        return None
    width, height = int(pair.group(1)), int(pair.group(2))
    if width <= 0 or height <= 0:
        return None
    return width, height


def _count(cell):
    try:
        n = int(cell)
    except ValueError:
        return None
    if n <= 0:
        return None
    return n


def _in_percent(name):
    low = name.lower()
    if "wall" in low:
        return True
    return low.startswith(("base", "lid", "inner box", "plate", "strips"))


def counted(text):
    """Rectangles (name, width mm, height mm) that the percent counts, one each."""
    out = []
    for name, size, qty, _notes in cut_rows(text):
        if not _in_percent(name):
            continue
        named = re.findall(r"(two|one) (\d+) × (\d+)", name)
        if named:
            word = {"two": 2, "one": 1}
            for q, a, b in named:
                w, h = int(a), int(b)
                if w <= 0 or h <= 0:
                    continue
                for _ in range(word[q]):
                    out.append((name, w, h))
            continue
        pair, n = _mm(size), _count(qty)
        if pair is None or n is None:
            continue
        for _ in range(n):
            out.append((name, pair[0], pair[1]))
    return out


def posts(text):
    """The two camera and tracker posts, one rectangle each."""
    out = []
    for name, size, qty, _notes in cut_rows(text):
        if not name.lower().startswith("post"):
            continue
        pair, n = _mm(size), _count(qty)
        if pair is None or n is None:
            continue
        for _ in range(n):
            out.append((name, pair[0], pair[1]))
    return out


def fill_mm2(text):
    return sum(w * h for _name, w, h in counted(text))


def fill_percent(text):
    """Nearest percent of one sheet. 86.8 prints as 87."""
    return round(100 * fill_mm2(text) / (SHEET[0] * SHEET[1]))


def _contained(a, b):
    return a[0] >= b[0] and a[1] >= b[1] and a[0] + a[2] <= b[0] + b[2] and a[1] + a[3] <= b[1] + b[3]


def _prune(free):
    out = []
    for i, a in enumerate(free):
        if a[2] <= 0 or a[3] <= 0:
            continue
        if any(i != j and _contained(a, b) for j, b in enumerate(free)):
            continue
        if a not in out:
            out.append(a)
    return out


def _split(free, px, py, pw, ph):
    new = []
    for x, y, w, h in free:
        if px >= x + w or px + pw <= x or py >= y + h or py + ph <= y:
            new.append((x, y, w, h))
            continue
        if px > x:
            new.append((x, y, px - x, h))
        if px + pw < x + w:
            new.append((px + pw, y, x + w - (px + pw), h))
        if py > y:
            new.append((x, y, w, py - y))
        if py + ph < y + h:
            new.append((x, py + ph, w, y + h - (py + ph)))
    return _prune(new)


def pack(rects):
    """Place rectangles on one sheet. Each may be turned. None if one does not fit.

    Best short side fit into the free rectangles left by earlier pieces.
    """
    free = [(0, 0, SHEET[0], SHEET[1])]
    placed = []
    ordered = sorted(rects, key=lambda item: item[1] * item[2], reverse=True)
    for name, w, h in ordered:
        cands = []
        for rw, rh in ((w, h), (h, w)):
            for x, y, fw, fh in free:
                if rw <= fw and rh <= fh:
                    short = min(fw - rw, fh - rh)
                    long = max(fw - rw, fh - rh)
                    cands.append((short, long, y, x, x, y, rw, rh))
        if not cands:
            return None
        cands.sort()
        _s, _l, _y, _x, x, y, rw, rh = cands[0]
        placed.append((name, x, y, rw, rh))
        free = _split(free, x, y, rw, rh)
    return placed


def overlaps(placed):
    """True when two placed rectangles share interior points or leave the sheet."""
    for i, (_n, x, y, w, h) in enumerate(placed):
        if x < 0 or y < 0 or x + w > SHEET[0] or y + h > SHEET[1]:
            return True
        for _m, x2, y2, w2, h2 in placed[i + 1:]:
            if x + w > x2 and x2 + w2 > x and y + h > y2 and y2 + h2 > y:
                return True
    return False


def main():
    text = load()
    area = fill_mm2(text)
    sheet = SHEET[0] * SHEET[1]
    placed = pack(counted(text) + posts(text))
    print(f"{area} mm² of {sheet} mm² is {100 * area / sheet:.4f}%, which prints {fill_percent(text)}%")
    print("posts fit" if placed is not None and not overlaps(placed) else "posts do not fit")


if __name__ == "__main__":
    main()
