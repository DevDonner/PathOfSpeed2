from datetime import datetime
from pathlib import Path

import pytest

from overlay.guide import Guide, SeenStore, due_popups
from overlay.logparse import parse
from overlay.state import GameState

P = "[DEBUG Client 2844]"
I = "[INFO Client 2844]"


def line(t, tag, msg):
    return f"2026/11/30 {t} 14294812 2caa22f9 {tag} {msg}"


def enter(t, zid, seed, lvl=4):
    return [line(t, P, f'Generating level {lvl} area "{zid}" with seed {seed}'),
            line(t, I, "[SCENE] Set Source [(null)]")]


def scene(t, name):
    return [line(t, I, f"[SCENE] Set Source [{name}]")]


def feed(state, lines):
    changes = []
    for raw in lines:
        ev = parse(raw)
        if ev:
            c = state.feed(ev)
            if c:
                changes.append(c)
    return changes


# --- parser -----------------------------------------------------------------

def test_parse_real_lines():
    assert parse('2026/11/30 07:42:48 14509937 2caa22f9 [DEBUG Client 2844] Generating level 5 area "G1_5" with seed 4209054154') == {
        "time": "2026/11/30 07:42:48", "ms": 14509937, "type": "area_generated",
        "area_level": "5", "area_id": "G1_5", "seed": "4209054154"}
    assert parse("2026/11/30 07:42:28 14489500 3ef23348 [INFO Client 2844] : Tester (Warrior) is now level 4")["level"] == "4"
    assert parse("2026/11/30 07:32:03 13865109 3ef23348 [INFO Client 2844] : Tester has been slain.")["type"] == "death"
    assert parse("2026/11/30 07:22:46 ***** LOG FILE OPENING *****")["type"] == "session_start"
    assert parse("2026/11/30 07:32:05 1 2 [INFO Client 2844] Tile hash: 1739888299") is None
    assert parse("2026/11/30 07:27:36 1 2 [INFO Client 2844] The Bloated Miller: Saw you in half!")["type"] == "dialogue"
    assert parse("2026/11/30 07:37:58 1 2 [INFO Client 2844] #Someone: hello")["type"] == "chat"


# --- state ------------------------------------------------------------------

def test_zone_visits_names_and_reload():
    s = GameState()
    ch = feed(s, enter("07:39:13", "G1_4", "111") + scene("07:39:13", "The Grelwood"))
    assert ch[0].new_zone and s.current.name == "The Grelwood" and s.current.zone_id == "g1_4"

    # death, then reload into the same instance: same row, death counted
    ch = feed(s, [line("07:44:53", I, ": Tester has been slain.")]
              + enter("07:44:55", "G1_4", "111") + scene("07:44:55", "The Grelwood"))
    assert len(s.visits) == 1 and s.current.deaths == 1
    assert [c.kind for c in ch] == ["death", "zone"] and not ch[1].new_zone

    # world-map "Act 1" scene must not rename the zone
    feed(s, scene("07:45:00", "Act 1"))
    assert s.current.name == "The Grelwood"

    # town, then back to the same instance: new rows, totals add up
    feed(s, enter("07:50:00", "G1_town", "1", 15) + scene("07:50:00", "Clearfell Encampment"))
    feed(s, enter("07:51:00", "G1_4", "111") + scene("07:51:00", "The Grelwood"))
    assert [v.zone_id for v in s.visits] == ["g1_4", "g1_town", "g1_4"]
    assert s.visits[0].seconds(datetime(2026, 11, 30, 9)) == (datetime(2026, 11, 30, 7, 50) - datetime(2026, 11, 30, 7, 39, 13)).total_seconds()
    assert s.zone_total_seconds("g1_4", datetime(2026, 11, 30, 7, 52)) == 647 + 60


def test_game_restart_keeps_history():
    s = GameState()
    feed(s, enter("07:00:00", "G1_4", "1"))
    feed(s, [line("07:01:00", I, ": me (Warrior) is now level 9")])
    feed(s, [line("07:20:00", I, "[WINDOW] Lost focus")])                   # game's last line before closing
    feed(s, ["2026/11/30 08:00:00 ***** LOG FILE OPENING *****"])
    assert len(s.visits) == 1 and s.level == 9 and s.level_stale             # kept; level unconfirmed
    assert s.visits[0].end == datetime(2026, 11, 30, 7, 20)                  # ends at last activity, not at restart
    assert s.session_visits() == []
    feed(s, enter("08:01:00", "G1_5", "2"))
    assert [v.zone_id for v in s.session_visits()] == ["g1_5"] and len(s.visits) == 2
    assert s.zone_total_seconds("g1_4", datetime(2026, 11, 30, 9)) == 0        # totals are per session


def test_relog_marks_level_unconfirmed(tmp_path):
    g = Guide()
    s = GameState()
    feed(s, [line("07:00:00", I, ": me (Warrior) is now level 28")] + enter("07:00:05", "G2_8", "5", 26))
    feed(s, [line("07:10:00", I, "Async connecting to sjc.login.pathofexile2.com:21269")])
    assert s.level_stale and len(s.visits) == 1   # history kept: logout is a speedrun trick
    assert due_popups(g, s, SeenStore(tmp_path / "x.json"), None) == []
    feed(s, [line("07:11:00", I, ": me (Warrior) is now level 29")])
    assert not s.level_stale


# --- guide + popups ---------------------------------------------------------

@pytest.fixture
def guide():
    return Guide()


def test_guide_loads_all_acts(guide):
    assert {z.act for z in guide.zones.values()} == {1, 2, 3, 4}
    assert guide.zone("G1_2").name == "Clearfell"
    assert any("Beira" in t.text for t in guide.zone("g1_2").tips)


def test_popups(guide, tmp_path: Path):
    seen = SeenStore(tmp_path / "seen.json")
    s = GameState()
    feed(s, enter("07:00:00", "G2_8", "5", 26) + [line("07:00:01", I, ": me (Warrior) is now level 28")])
    assert "ascend_1" in [p.id for p in due_popups(guide, s, seen, None)]
    assert "ascend_1" not in [p.id for p in due_popups(guide, s, seen, None)]  # once only
    assert "ascend_1" not in [p.id for p in due_popups(guide, s, SeenStore(tmp_path / "seen.json"), None)]  # persisted

    # under-levelled warning only on zone entry, not in town
    feed(s, [line("07:01:00", I, ": me (Warrior) is now level 20")] + enter("07:02:00", "G2_9_2", "6", 27))
    assert "underleveled" in [p.id for p in due_popups(guide, s, seen, "g2_9_2")]
    feed(s, enter("07:03:00", "G2_town", "1", 30))
    assert "underleveled" not in [p.id for p in due_popups(guide, s, seen, "g2_town")]

    # Geonor check
    feed(s, [line("07:04:00", I, ": me (Warrior) is now level 12")] + enter("07:05:00", "G1_15", "7", 14))
    assert "geonor_level" in [p.id for p in due_popups(guide, s, seen, "g1_15")]


def test_history_reset_keeps_current_zone():
    s = GameState()
    feed(s, enter("07:39:13", "G1_4", "111") + enter("07:45:00", "G1_5", "222")
         + [line("07:46:00", I, ": Tester has been slain.")])
    s.trim_before(datetime(2026, 11, 30, 7, 50, 0))
    assert [v.zone_id for v in s.visits] == ["g1_5"]
    assert s.current.start == datetime(2026, 11, 30, 7, 50, 0) and s.current.deaths == 0


def test_log_detection_env_and_steam_library(tmp_path, monkeypatch):
    from overlay import logparse
    log = tmp_path / "Client.txt"
    log.write_text("x", encoding="utf-8")
    monkeypatch.setenv("POE2_LOG", str(log))
    assert logparse.log_candidates()[0] == log and logparse.find_log() == log
    # a Steam library on another drive, listed in libraryfolders.vdf
    steam = tmp_path / "Steam"
    (steam / "steamapps").mkdir(parents=True)
    lib = tmp_path / "Lib"
    (steam / "steamapps" / "libraryfolders.vdf").write_text(
        '"libraryfolders"\n{\n "1"\n {\n  "path"  "' + str(lib).replace("\\", "\\\\") + '"\n }\n}', encoding="utf-8")
    assert logparse._steam_libraries(steam) == [lib]


# --- only your own character ------------------------------------------------------

def test_other_players_are_ignored():
    s = GameState()
    feed(s, enter("07:00:00", "G1_4", "1"))
    feed(s, [line("07:00:30", I, ": PartyPal has joined the area.")])
    feed(s, [line("07:01:00", I, ": PartyPal (Monk) is now level 30")])        # known other player
    assert s.level is None and s.character is None
    feed(s, [line("07:02:00", I, ": me (Warrior) is now level 9")])
    assert s.character == "me" and s.level == 9
    feed(s, [line("07:03:00", I, ": Stranger (Ranger) is now level 40")])      # not you: you're "me" now
    assert s.level == 9
    feed(s, [line("07:04:00", I, ": Stranger has been slain."),
             line("07:04:01", I, ": PartyPal has been slain.")])
    assert s.current.deaths == 0
    feed(s, [line("07:05:00", I, ": me has been slain.")])
    assert s.current.deaths == 1
    feed(s, [line("07:06:00", I, "%ChatFriend: go go")])                      # party chat sender
    assert "ChatFriend" in s.others


def test_new_character_after_relog_is_followed():
    s = GameState()
    feed(s, [line("07:00:00", I, ": me (Warrior) is now level 9")])
    feed(s, [line("07:10:00", I, "Async connecting to sjc.login.pathofexile2.com:21269")])
    feed(s, [line("07:11:00", I, ": alt (Witch) is now level 3")])            # logged in on another character
    assert s.character == "alt" and s.level == 3 and not s.level_stale


def test_no_character_names_in_saved_history(tmp_path):
    from overlay.state import HistoryStore
    s = GameState()
    feed(s, enter("07:00:00", "G1_4", "1") + [line("07:00:30", I, ": PartyPal has joined the area."),
                                             line("07:01:00", I, ": Myself (Warrior) is now level 9")])
    HistoryStore(tmp_path / "h.json").save(s.visits)
    text = (tmp_path / "h.json").read_text(encoding="utf-8")
    assert "PartyPal" not in text and "Myself" not in text


# --- history kept between runs -------------------------------------------------------

def test_history_store_round_trip_and_merge(tmp_path):
    from overlay.state import HistoryStore
    store = HistoryStore(tmp_path / "history.json")
    old = GameState()
    feed(old, enter("06:00:00", "G1_2", "9") + scene("06:00:00", "Clearfell") + enter("06:10:00", "G1_3", "8"))
    feed(old, [line("06:12:00", I, ": me has been slain.")])
    store.save(old.visits)

    # next run: the log replay only covers a later session
    new = GameState()
    feed(new, ["2026/11/30 07:00:00 ***** LOG FILE OPENING *****"] + enter("07:00:05", "G1_4", "1"))
    new.merge_saved(store.load())
    assert [v.zone_id for v in new.visits] == ["g1_2", "g1_3", "g1_4"]
    assert new.visits[0].name == "Clearfell" and new.visits[1].deaths == 1
    assert new.visits[1].end == datetime(2026, 11, 30, 7, 0, 5)                # open visit closed at the next one
    assert [v.zone_id for v in new.session_visits()] == ["g1_4"]


def test_merge_prefers_the_log_where_both_cover_the_same_time(tmp_path):
    from overlay.state import HistoryStore
    store = HistoryStore(tmp_path / "history.json")
    s = GameState()
    feed(s, enter("06:00:00", "G1_2", "9") + enter("06:10:00", "G1_3", "8"))
    store.save(s.visits)
    again = GameState()                                   # the replay covers the same visits
    feed(again, enter("06:00:00", "G1_2", "9") + enter("06:10:00", "G1_3", "8"))
    again.merge_saved(store.load())
    assert [v.zone_id for v in again.visits] == ["g1_2", "g1_3"]                # no duplicates


def test_history_store_survives_garbage(tmp_path):
    from overlay.state import HistoryStore
    (tmp_path / "history.json").write_text("{nope", encoding="utf-8")
    assert HistoryStore(tmp_path / "history.json").load() == []
