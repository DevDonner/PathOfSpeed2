"""Pure geometry for the overlay panels: edge snapping, joined groups, push-down on resize.

A rect is (x, y, w, h). Two panels are "joined" when one edge sits `gap` px from the
other's facing edge (within `tol`) and they overlap along that edge.
"""

from __future__ import annotations

Rect = tuple[int, int, int, int]
TOL = 3


def _overlap(a0: int, a1: int, b0: int, b1: int, slack: int = 0) -> bool:
    return a0 < b1 + slack and b0 < a1 + slack


def grid_lines(v: int, length: int, size: int, mode: str, origin: int = 0) -> list[int]:
    """Top-left positions that put a box of this length on the grid near v.
    edges: either edge on a line. center: the box's centre on a line."""
    if size <= 0 or mode == "off":
        return []
    def near(p: float) -> int:
        return round((p - origin) / size) * size + origin
    if mode == "center":
        return [int(near(v + length / 2) - length / 2)]
    return [near(v), near(v + length) - length]


def snap(r: Rect, others: list[Rect], dist: int, gap: int, screen: Rect | None = None,
         grid: tuple[int, str, int, int] | None = None) -> tuple[int, int]:
    """Return the snapped top-left for r.
    Box and screen edges attract within dist. Grid lines (grid = size, mode, origin x, y)
    always attract, so with a grid every drop lands on it unless a box edge is closer."""
    x, y, w, h = r
    xs, ys = [], []
    for ox, oy, ow, oh in others:
        if _overlap(y, y + h, oy, oy + oh):        # side by side: butt edges, align tops/bottoms
            xs += [ox + ow + gap, ox - gap - w]
            ys += [oy, oy + oh - h]
        if _overlap(x, x + w, ox, ox + ow):        # stacked: butt edges, align lefts/rights
            ys += [oy + oh + gap, oy - gap - h]
            xs += [ox, ox + ow - w]
    if screen:
        sx, sy, sw, sh = screen
        xs += [sx, sx + sw - w]
        ys += [sy, sy + sh - h]

    def best(v: int, cands: list[int], always: list[int]) -> int:
        near = [c for c in cands if abs(c - v) <= dist] + always
        return min(near, key=lambda c: abs(c - v)) if near else v

    gx = gy = []
    if grid:
        size, mode, ox0, oy0 = grid
        gx, gy = grid_lines(x, w, size, mode, ox0), grid_lines(y, h, size, mode, oy0)
    return best(x, xs, gx), best(y, ys, gy)


def joined(a: Rect, b: Rect, gap: int) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    if _overlap(ay, ay + ah, by, by + bh) and (abs(ax + aw + gap - bx) <= TOL or abs(bx + bw + gap - ax) <= TOL):
        return True
    if _overlap(ax, ax + aw, bx, bx + bw) and (abs(ay + ah + gap - by) <= TOL or abs(by + bh + gap - ay) <= TOL):
        return True
    return False


def group(start: str, rects: dict[str, Rect], gap: int) -> set[str]:
    """All panels connected to start through joined edges."""
    out, todo = {start}, [start]
    while todo:
        cur = todo.pop()
        for name, r in rects.items():
            if name not in out and joined(rects[cur], r, gap):
                out.add(name)
                todo.append(name)
    return out


def followers(old: Rect, rects: dict[str, Rect], gap: int, below: bool) -> list[str]:
    """Panels sitting directly under (below=True) or over the old rect, joined to it."""
    x, y, w, h = old
    out = []
    for name, (rx, ry, rw, rh) in rects.items():
        if not _overlap(x, x + w, rx, rx + rw):
            continue
        if below and abs(y + h + gap - ry) <= TOL:
            out.append(name)
        if not below and abs(ry + rh + gap - y) <= TOL:
            out.append(name)
    return out


def push(name: str, old: Rect, new: Rect, rects: dict[str, Rect], gap: int) -> dict[str, tuple[int, int]]:
    """A panel changed from old to new. Move the chain joined under it (or over it, if it
    grows upward) so the gap is kept. Returns new top-lefts for the panels that move."""
    moves: dict[str, tuple[int, int]] = {}
    rects = dict(rects)
    rects.pop(name, None)
    below = old[1] == new[1]                       # top edge stayed: grew/shrank downward
    dy = (new[1] + new[3]) - (old[1] + old[3]) if below else new[1] - old[1]
    if dy == 0:
        return moves
    todo = [old]
    while todo:
        o = todo.pop()
        for f in followers(o, rects, gap, below):
            fx, fy, fw, fh = rects.pop(f)
            moves[f] = (fx, fy + dy)
            todo.append((fx, fy, fw, fh))
    return moves
