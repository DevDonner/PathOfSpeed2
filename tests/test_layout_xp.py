from overlay import layout
from overlay.settings import Settings
from overlay.xp import CLEAR, EDGE, SKIP_OVER, SKIP_UNDER, TOWN, UNKNOWN, advise, safe_band


# --- clear or skip --------------------------------------------------------------

def test_safe_band():
    assert [safe_band(l) for l in (1, 15, 16, 31, 32, 48)] == [3, 3, 4, 4, 5, 6]
    assert safe_band(20, extra=2) == 6


def test_advise():
    assert advise(None, 10, False).verdict == UNKNOWN
    assert advise(20, 20, True).verdict == TOWN
    assert advise(20, 22, False).verdict == CLEAR          # band 4
    assert advise(20, 24, False).verdict == CLEAR          # exactly -4: still full XP
    assert advise(20, 25, False).verdict == SKIP_UNDER
    assert advise(20, 16, False).verdict == EDGE           # +4: top of the range
    assert advise(20, 15, False).verdict == SKIP_OVER
    assert advise(20, 15, False, extra=1).verdict == EDGE


# --- snapping and joined panels -------------------------------------------------

def test_snap_to_right_edge_with_gap():
    other = (100, 100, 200, 50)                  # right edge at 300
    assert layout.snap((310, 103, 100, 40), [other], dist=16, gap=6) == (306, 100)   # snaps beside, tops aligned
    assert layout.snap((310, 140, 100, 40), [other], dist=16, gap=6) == (306, 140)   # beside, not pulled under
    assert layout.snap((400, 400, 100, 40), [other], dist=16, gap=6) == (400, 400)   # too far: unchanged


def test_snap_under():
    other = (100, 100, 200, 50)                  # bottom at 150
    assert layout.snap((104, 160, 200, 40), [other], dist=16, gap=6) == (100, 156)


def test_group_and_push():
    gap = 6
    rects = {"header": (0, 0, 400, 60), "tips": (0, 66, 400, 100), "history": (406, 0, 270, 200),
             "level": (406, 206, 270, 80), "far": (1000, 1000, 50, 50)}
    assert layout.group("header", rects, gap) == {"header", "tips", "history", "level"}
    # tips grows by 40: nothing under it -> nothing moves
    assert layout.push("tips", rects["tips"], (0, 66, 400, 140), rects, gap) == {}
    # history grows by 30: level (joined under it) follows
    assert layout.push("history", rects["history"], (406, 0, 270, 230), rects, gap) == {"level": (406, 236)}
    # header shrinks by 20: tips follows up
    assert layout.push("header", rects["header"], (0, 0, 400, 40), rects, gap) == {"tips": (0, 46)}


def test_push_grow_up():
    rects = {"popup": (0, 100, 400, 50), "above": (0, 44, 400, 50)}   # above.bottom 94 + 6 = 100
    # popup grows upward by 30 (top moves 100 -> 70): the panel joined above it moves up too
    assert layout.push("popup", (0, 100, 400, 50), (0, 70, 400, 80), rects, 6) == {"above": (0, 14)}


def test_settings_migrates_old_position(tmp_path):
    f = tmp_path / "settings.json"
    f.write_text('{"x": 1502, "y": 12}', encoding="utf-8")
    s = Settings(f)
    assert s["anchor"] == [1502, 12] and s.box("tips")["width"] == 400 and s.box("level")["show"]


def test_settings_migrates_shared_box_settings(tmp_path):
    f = tmp_path / "settings.json"
    f.write_text('{"widths": {"tips": 500}, "show": {"level": false}, "bg_alpha": 120,'
                 ' "tips_collapse_seconds": 0, "positions": {"tips": [1, 2]}}', encoding="utf-8")
    s = Settings(f)
    assert s.box("tips")["width"] == 500 and s.box("history")["width"] == 270
    assert s.box("level")["show"] is False and s.box("tips")["show"] is True
    assert s.box("tips")["bg_alpha"] == 120 and s.box("popup")["bg_alpha"] == 200
    assert s["tips_auto_collapse"] is False          # 0 used to mean "never collapse"
    assert s["positions"] == {"tips": [1, 2]}


def test_grid_lines():
    # edges: left edge or right edge on a line, whichever is nearer
    assert layout.grid_lines(1013, 300, 40, "edges") == [1000, 1020]
    assert layout.grid_lines(1013, 300, 40, "center") == [1010]          # centre 1160 -> line 1160
    assert layout.grid_lines(5, 100, 40, "off") == []


def test_snap_grid_beats_far_box_edges():
    x, y = layout.snap((1013, 507, 300, 100), [], dist=16, gap=6, grid=(40, "edges", 0, 0))
    assert (x, y) == (1020, 500)


def test_push_on_width_change_moves_the_box_beside():
    from overlay.layout import push
    gap = 6
    a_old = (0, 0, 400, 100)
    rects = {"right": (406, 0, 270, 80), "right2": (682, 0, 100, 50), "below": (0, 106, 400, 50),
             "far": (2000, 0, 50, 50)}
    moves = push("a", a_old, (0, 0, 450, 100), rects, gap)
    assert moves == {"right": (456, 0), "right2": (732, 0)}                      # chain to the right, gap kept
    moves = push("a", a_old, (0, 0, 350, 100), rects, gap)
    assert moves["right"] == (356, 0)                                            # narrower: pulled in
    moves = push("a", a_old, (0, 0, 450, 130), rects, gap)
    assert moves["right"] == (456, 0) and moves["below"] == (0, 136)            # both at once
