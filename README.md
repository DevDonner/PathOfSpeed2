# PathOfSpeed2

A campaign speedrun overlay for **Path of Exile 2**. While you play, it shows:

- a **zone timer** and your **zone history** with split times
- **speedrun tips for the zone you're in** (Acts 1-4): route, rewards, what to skip
- a **clear-or-skip** call based on your level versus the area level
- **popups** at key moments, such as "Level 28: go do your Ascendancy"

**[Download](https://github.com/DevDonner/PathOfSpeed2/releases/latest)** · **[Website](https://devdonner.com/lab/pathofspeed2)**

![PathOfSpeed2 overlay](docs/screenshot.png)

> **Status:** in testing. Acts 1-4 data is for patch 0.5.5. Path of Exile 2 1.0 (December 11, 2026)
> may change zones and rewards; the data will be re-checked after it releases.

## Is it allowed?

PathOfSpeed2 works the same way as long-standing community tools such as Exile-UI and
Awakened PoE Trade. It **only reads the game's log file** (`Client.txt`), which the game writes
to disk for this kind of use. It never reads game memory, never modifies the game client, and
never sends keys or clicks to the game. One action is one keypress, and it's always yours.

You use it at your own risk, as with any third-party tool. It is not affiliated with Grinding Gear Games.

## Requirements

- Windows 10 or 11
- Path of Exile 2 set to **Windowed Fullscreen** or **Windowed**
  (an overlay can't draw over exclusive fullscreen)

## Install and run

### The easy way: the installer (no Python needed)

1. Go to [**Releases**](https://github.com/DevDonner/PathOfSpeed2/releases/latest) and download
   `PathOfSpeed2-v…-Setup.exe`.
2. Run it. It suggests `%LOCALAPPDATA%\Programs\PathOfSpeed2` (no admin needed), but you can pick
   any folder you like. Optionally tick *Create a desktop shortcut*.
3. Start **PathOfSpeed2** from the Start Menu.

The first time, Windows may show *"Windows protected your PC"*. That happens because the setup isn't
code-signed (signing costs money every year), not because anything is wrong. Click **More info**,
then **Run anyway**. The full source is in this repository if you'd like to check it or build it yourself.

- **Updating:** when a new version is out, a bar at the bottom of *Settings > General* links to it.
  Run the new Setup and it updates your existing install in place (close PathOfSpeed2 first, or
  let the setup close it). Your settings and layout are kept.
- **Settings** live in `%APPDATA%\PathOfSpeed2`, separate from the program, so updates and
  reinstalls don't touch them.
- **Uninstalling:** *Windows Settings > Apps > Installed apps > PathOfSpeed2 > Uninstall*. It asks
  whether to delete your settings too.
- **Never added to Windows startup.** The only registry entry is the standard uninstall entry that
  makes it appear in *Installed apps*, under your user account.

### Portable: the ZIP

Prefer no installer? Download `PathOfSpeed2-v…-windows.zip`, unzip it anywhere and double-click
**`PathOfSpeed2.exe`**. The portable copy keeps its settings in the `state` folder beside the exe and
writes nothing anywhere else, registry included. To update, unzip the new version and copy your old
`state` folder into it. To uninstall, delete the folder.

Switching from the ZIP to the installer? Copy the files from the ZIP's `state` folder into
`%APPDATA%\PathOfSpeed2` (paste that into the Explorer address bar) to keep your settings.

### With Python (run.bat or a terminal)

You need [Python 3.10 or newer](https://www.python.org/downloads/); tick "Add python.exe to PATH" when installing.

1. Download this repository: green **Code** button, then **Download ZIP**. Unzip it anywhere.
2. Double-click **`run.bat`**. The first time, it installs what it needs (PySide6 and PyYAML).

Or from a terminal:

```
git clone https://github.com/DevDonner/PathOfSpeed2.git
cd PathOfSpeed2
pip install -r requirements.txt
python -m overlay
```

### Finding the game's log

PathOfSpeed2 finds the game's log by itself, in Steam libraries on any drive or the standalone
client. If it can't, it asks you to pick `Client.txt` once and remembers your choice. You can also
pass the path when starting it:

```
PathOfSpeed2.exe --log "D:\SteamLibrary\steamapps\common\Path of Exile 2\logs\Client.txt"
python -m overlay --log "D:\SteamLibrary\steamapps\common\Path of Exile 2\logs\Client.txt"
```

or set the `POE2_LOG` environment variable to that path.

## Using it

Start it before or after the game. It rebuilds your current session from the log, then follows along live.
A gold **Q** icon sits in the system tray: double-click it for settings, right-click for the menu.

While Path of Exile 2 isn't running, the overlay hides and stays idle: no boxes, no ticking clock,
and the Ctrl+Alt hotkeys pass through to other programs. It wakes up when the game starts. You can
turn this off in *Settings > General*.

| Keys | Action |
|---|---|
| Alt + mouse wheel | Scroll the zone history (wheel down = older zones). Only while PoE2 is the active window |
| Ctrl+Alt+S | Settings |
| Ctrl+Alt+M | Move mode: drag boxes, press again to lock (positions are saved) |
| Ctrl+Alt+G | Show or hide the placement grid (turns on move mode) |
| Ctrl+Alt+T | Show or hide the current zone's tips |
| Ctrl+Alt+O | Hide or show the whole overlay |
| Ctrl+Alt+Q | Quit |

The hotkeys only work while Path of Exile 2 (or the overlay's own settings or move panel) is the
active window. In any other program, Ctrl+Alt+letter goes to that program as normal. The tray icon
works everywhere.

Use the **left** Alt key for these. AltGr (right Alt on many European keyboards) types characters such as `@`, so it never triggers a hotkey.

The overlay is click-through: your mouse goes straight to the game except in move mode.

### The boxes

There are five separate boxes: zone timer, zone tips, zone history, clear-or-skip and popups.

- **Placing them:** in move mode, drag a box to place it anywhere.
  - Hold **Shift** while dragging to snap it to the grid and to other boxes' edges.
  - **Ctrl+drag** moves every box joined to the one you grab.
  - Boxes that snap together stay joined: when the tips box grows, the box under it moves down.
  - *Settings > Layout > Snap all back together* restores the default layout.
- **Styling them:** each box has its own settings tab for show/hide, width, text size,
  background colour and opacity, and border.
- **Tips:** they collapse 45 seconds after you enter a zone. You can turn that off to keep
  them open (turning it off also shows the tips straight away), and filter which kinds of tip you see.

### Zone timer and history

A new row starts each time you enter a zone. Dying or reloading a checkpoint in the same instance
continues the same row and counts the death (shown as `x2`). Towns and hideouts are grey.

The history is kept: closing the overlay or restarting the game doesn't clear it. A zone you were in
when the game closed ends at the game's last activity, so time away isn't counted. The *session*
time and *zone total* in the timer box count from when you last started the game.
*Settings > History* resets the history.

### Clear or skip

You get full experience while your level is within **3 + (your level ÷ 16)** levels of the area
level, above or below (the division is rounded down). Outside that range experience drops sharply.
The box shows that range and gives one of two calls:

- **CLEAR:** you're in the range. Kill the packs on your route, blue (magic) packs first.
- **SKIP:** you're over-levelled, or far under-levelled. Run to the objectives.

This is the long-standing Path of Exile formula. Community guides say PoE2 uses it too, but GGG
hasn't confirmed it officially. You can widen or narrow the range in settings.

### Your character, not your party's

The game's log never says which character you're playing, not when you log in and not when you
enter a zone. It only names a character when one levels up or dies, and in a party those lines can
be about your party members. So PathOfSpeed2:

- learns your character from your level-ups, and after that ignores level-ups and deaths for any
  other name until you log in again;
- ignores players it knows aren't you: anyone the log shows joining or leaving your area, and
  anyone writing in party chat.

After a relog the level shows as `23?`, and level-based popups wait until your next level-up
confirms it. One case it can't tell apart: right after a relog, if a party member who was already
in your area levels up before you do, the overlay follows them until your own next level-up after
the next login. Solo play is never affected.

## The guide data

Tips live in `data/guide/act1.yaml` to `act4.yaml` (164 tips across 47 zones) and popups in
`data/popups.yaml`. Every tip records its sources and a confidence level:

| Marker | Meaning |
|---|---|
| *(none)* | verified: two or more independent sources agree |
| `(1 src)` | only one source says it: plausible, unconfirmed |
| `(disputed)` | sources disagree; the tip says how |
| `(yours)` | a tip you added yourself |

How the data was checked: [`research/VERIFICATION.md`](research/VERIFICATION.md).
The ZIP download leaves out the raw copies of the guide pages the tips were checked against.
To get them, `git clone` the repository; they're in `research/sources/domistae/`.

### Add your own tips

Add a line under the zone in `data/guide/actN.yaml`:

```yaml
- {kind: speed, text: "Do the worm first, follow the tracks on the ground", conf: yours, src: []}
```

`kind` is one of `route`, `reward`, `speed`, `nav`, `skip`, `optional` or `danger`. Then check the file:

```
python tools/validate_guide.py
```

## Troubleshooting

| Problem | Fix |
|---|---|
| Overlay doesn't show over the game | Set the game to Windowed Fullscreen |
| Hotkeys do nothing in game | If you run the game as administrator, run PathOfSpeed2 as administrator too |
| "PathOfSpeed2 is already running" | It's in the system tray (gold Q). Only one copy runs at a time |
| "Couldn't find Client.txt" | Pick the file when asked, or use `--log` / `POE2_LOG` (see [Finding the game's log](#finding-the-games-log)) |
| "Windows protected your PC" | The setup and exe aren't code-signed. Click **More info**, then **Run anyway** |
| Level shows `?` | Normal after a relog; it clears at your next level-up |
| An error message, or it closed by itself | Details are in `crash.log` in your settings folder (`%APPDATA%\PathOfSpeed2`, or `state` for the ZIP). Please attach it to a [GitHub issue](https://github.com/DevDonner/PathOfSpeed2/issues) |
| Boxes off-screen after a monitor change | *Settings > Layout > Snap all back together* |

## Privacy

Everything stays on your PC. PathOfSpeed2 reads `Client.txt` and writes only its own settings,
your zone history (`history.json`: zone names, times and death counts, no character names) and the
list of popups you've seen: in `%APPDATA%\PathOfSpeed2` when installed, or in the `state`
folder of a portable copy or a source checkout.

It makes one network request: at startup it asks GitHub's public API for the latest release
(`api.github.com/repos/DevDonner/PathOfSpeed2/releases/latest`). That request carries nothing
about you, only `PathOfSpeed2/<version>` as its User-Agent. If a newer version exists, a small bar
appears at the bottom of *Settings > General* with a download link. It never downloads or installs
anything by itself. To turn the check off, untick *Settings > General > Check GitHub for a newer
version at startup*.

## For developers

```
pip install -r requirements.txt
python -m pytest tests            # logic + headless UI tests (Qt offscreen)
python tools/validate_guide.py    # guide data vs. game zone IDs and your log
python tools/logdump.py --replay  # print parsed log events, for exploring what the log contains
python -m overlay --screenshot out.png --demo move   # render the boxes to a PNG
```

Building the exe, the installer and the portable ZIP:

```
pip install pyinstaller
winget install JRSoftware.InnoSetup     # for the installer (packaging/installer.iss)
python packaging/build.py               # -> dist/PathOfSpeed2-v<version>-Setup.exe and -windows.zip
```

The code is in `overlay/`:

| File | What it does |
|---|---|
| `logparse.py` | Parses the log and finds `Client.txt` |
| `state.py` | Tracks zones, timers, level and deaths; saves the zone history |
| `guide.py` | Loads tips and decides which popups fire |
| `xp.py` | Makes the clear-or-skip call |
| `layout.py` | Snapping, grid maths, keeping joined boxes together when one resizes |
| `app.py` | The boxes |
| `settings_ui.py` | The settings window |
| `move_panel.py` | Move mode: the instructions/grid panel and the box outlines |
| `update.py` | The once-at-startup check for a newer release |
| `winapi.py` | Hotkey hooks (they only observe input), game window detection |

## Credits

The guide data is built on the work of these authors:

- **[domistae](https://github.com/domistae)**: the
  [PoE2 Leveling Campaign & Endgame Guide](https://github.com/domistae/poe2-leveling)
  ([live site](https://domistae.github.io/poe2-leveling/)). Most of the campaign steps, rewards and
  speedrun tips were adapted from it. MIT License, Copyright (c) 2026 domistae.
- **[Lailloken](https://github.com/Lailloken)**: [Exile-UI](https://github.com/Lailloken/Exile-UI).
  Its PoE2 area ID list maps the game log to zone names, and its act-tracker guide was used to
  cross-check the route. MIT License, Copyright (c) 2022 Lailloken.
- Facts were also cross-checked against [Maxroll's league start leveling guide](https://maxroll.gg/poe2/getting-started/comprehensive-league-start-leveling-guide)
  and [DevilCat's campaign walkthrough](https://devilcatpoe.com/en/starter/campaign-walkthrough).

Full license texts are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). These authors are not
affiliated with PathOfSpeed2 and do not endorse it.

## License

[MIT](LICENSE). Path of Exile and Path of Exile 2 are trademarks of Grinding Gear Games.
PathOfSpeed2 is an unofficial fan project, not affiliated with or endorsed by Grinding Gear Games.
