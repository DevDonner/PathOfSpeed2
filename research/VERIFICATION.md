# Guide data verification (2026-11-30, patch 0.5.5)

Data: `data/guide/act1-4.yaml`, `data/popups.yaml`. Sources: `data/sources.yaml`.
Re-run checks: `python tools/validate_guide.py`.

## Method
1. **Skeleton** from two independent, MIT-licensed, 0.5.5 routes, downloaded to `research/sources/`:
   domistae's PoE2 Codex (D) and Exile-UI's act tracker (E).
2. **Zone IDs** from Exile-UI's area list (game area ids). 8 Act 1 names also confirmed by
   matching the player's own Client.txt (`Generating level ... area "G1_x"` + `[SCENE]` name).
3. **Cross-check** against Maxroll's 0.5.5 league-start guide (M, Acts 1 to mid-3 read verbatim)
   and DevilCat's 0.5 walkthrough (C, rewards only).
4. Each tip is tagged: `verified` (2+ sources agree), `single`, `disputed`, or `yours`.
   The validator rejects a `verified` tip with fewer than 2 sources.

Could not read: mobalytics.gg (HTTP 403) and poe2wiki.net (bot challenge).

## Result
115 verified, 42 single-source, 6 disputed, 1 player tip.

## Disputes found (kept in the data, with the disagreement in the tip text)
| Topic | D (domistae) | E (Exile-UI) | M (Maxroll) / C |
|---|---|---|---|
| Mud Burrow / Devourer | optional | optional | M: "Optional: Recommended" |
| Cemetery order | Draven first, re-enter for Asinia | Asinia first | M: any order |
| Mastodon Badlands vs Keth | Mastodon first, "Kabala drops Lv7 gem" | Mastodon first | M: Keth first; Lv7 gem from Zarka |
| Balbala | skip, use Deshar vultures' Barya | optional ("ascend late?") | M: kill Balbala |
| Trial of the Ancestors | +2 passive skill points | (not stated) | C: tattoo only |
| Plunder's Point | required for Verisium Anvil | optional on twink runs | - |
| Act 4 island order | Whakapanu first | Isle of Kin first | M: mostly any order |

## Errors in sources, not carried into the data
- D gives Venom Crypts "Area Lvl 35"; E's levels put it at 30-31. Dropped.
- D refers to Matiki as both "her" and "he"; the data uses no pronoun.
- C names the Act 2 lightning shrine "shrine of Kalo" (translation); D and M say Sisters of Garukhan.

## Gaps
- Acts 5-6 and 1.0 (2026-12-11): not covered; recheck everything after 1.0 lands.
- Single-source tips (mostly from D, which says its own speedrun tips "still need checking")
  are worth confirming in play. Change `conf` to `verified` once you have.
- Popup level thresholds (28, 33, 14, 29) come from D only.
