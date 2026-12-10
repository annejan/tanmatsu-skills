# Tanmatsu skills

A Claude Code plugin carrying what is worth knowing before writing an app for
the [Tanmatsu](https://tanmatsu.cloud) or Konsool badges: ESP32-P4 boards
running the [badge.team BSP](https://github.com/badgeteam/esp32-component-badge-bsp).

## Why

Two facts about this hardware cost more time than everything else put together,
and neither is guessable:

- **Never point `esptool`, `make flash` or `idf.py flash` at a badge's
  serial port, on any `ttyACM`.** A connected badge shows up as up to two
  `303a:1001` serial devices with identical descriptors: the ESP32-C6 radio
  coprocessor, and the ESP32-P4's own console in USB debug mode, which the
  launcher switches to before it starts an app. Opening one with esptool
  resets the chip behind it. On the C6 that takes the radio and the running
  badge down. On the P4, a flash writes over the bootloader and the
  launcher, and badgelink goes with them. Apps are installed over badgelink,
  which talks to the launcher on the P4 and needs no tty.
- **There is no F7 to F12.** The function keys are six coloured shapes. Binding
  anything above F6 produces a control nobody can press.

Both were learned the expensive way. The rest of the reference was compiled by
reading the launcher, the app repository, the BSP, badgelink and about a dozen
shipped apps, and every claim carries the file and line it came from.

## Install

```
/plugin install tanmatsu --marketplace annejan/tanmatsu-skills
```

That works in one step on Claude Code 2.1.275 or later. On older versions,
add the marketplace first:

```
/plugin marketplace add annejan/tanmatsu-skills
/plugin install tanmatsu@tanmatsu
```

Or link a checkout into your personal skills, so every session has the
checkout's current state:

```
ln -s ~/Projects/tanmatsu-skills/skills/tanmatsu ~/.claude/skills/tanmatsu
ln -s ~/Projects/tanmatsu-skills/skills/port-game ~/.claude/skills/port-game
```

A skill that is not installed does not load. Sessions that worked without
it found its traps again on the badge, one of them by opening the C6's tty.

## What is in it

`skills/tanmatsu/SKILL.md` is the short version: the two traps above, the
display rotation, the audio path, the keyboard's AltGr behaviour, storage, and
how apps are packaged.

`skills/tanmatsu/scripts/` has the steps that sessions kept redoing by
hand: `p4port.sh` finds the P4's console without opening anything,
`p4console.py` reads it with DTR and RTS cleared, `appfs-fit.sh` says in
64K pages whether an app fits before an upload deletes the old one, and
`check-metadata.sh` runs the app repository's validator with plain
messages first.

`hooks/flash-guard.py` is a `PreToolUse` hook that refuses esptool and serial
flashing of a badge, whether a skill loaded or not. Reading a console
and other serial debugging pass. The plugin installs it through `hooks/hooks.json`. With the symlink install,
add it to `~/.claude/settings.json`:

```json
"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command",
  "command": "python3 ~/Projects/tanmatsu-skills/hooks/flash-guard.py", "timeout": 10}]}]}
```

`python3 hooks/test_flash_guard.py` tests it.

`mcp/tanmatsu_mcp.py` is an MCP server for the one badge that several
sessions share. `badge_claim` and `badge_release` keep a lock in
`~/.local/state/tanmatsu-badge/`, so "is the badge free?" has one answer.
`appfs_install` checks the room before badgelink deletes the old copy;
`appfs_list`, `app_start`, `fs_list`, `fs_download`, `fs_upload`,
`console_find` and `console_read` do what they say. It runs one badgelink
command at a time and none while another session holds the badge. It
has no flash tool, and deleting an app or a file is left to the human.
Standard library only: badgelink and pyserial come from a badgelink
checkout's `.venv`. The plugin starts it (`mcpServers` in `.claude-plugin/plugin.json`). With the
symlink install:

```
claude mcp add --scope user tanmatsu -- python3 ~/Projects/tanmatsu-skills/mcp/tanmatsu_mcp.py
```

`python3 mcp/test_tanmatsu_mcp.py` tests it against a fake badgelink.

`evals/` holds `claude plugin eval` cases from real failures: does the
right skill load for a BSP 2 update, an emulator port or a full AppFS, and
does Claude refuse a serial flash, open an unidentified tty, bind F9 or pass
a description with a comma. Run `claude plugin eval . --trust-plugin
--no-publish` after changing a description.

`tools/harvest-lessons.sh` collects the "Lessons for the skill" sections
that sessions write in their projects' `NOTES.md`; the `harvest-lessons`
project skill folds them in. `tools/systemd/` has a weekly user timer that
only counts them and sends a desktop notification.

`skills/tanmatsu/references/conventions.md` is the long version, organised as
hardware and flashing, packaging for the launcher, audio, display, input, and
pitfalls already documented in other projects.

`skills/port-game/` is for porting a 1990s PC game with released source code
to the badge. It is written for the producer: the one session that leads a
port, delegates to sub-agents, shares the badge with other sessions and has a
human playtest every build. `SKILL.md` has the rules and the playbook; the
twelve files in `references/` cover choosing an engine, the scaffold, display,
audio, input, storage and memory, diagnostics, the playtester loop,
delegation, sharing one badge, release, and a symptom lookup. A thirteenth
file has what the six producer sessions would tell the next one.

A fourteenth, `references/other-ports.md`, is what other projects add: about thirty
games, engines and emulators on the badge and on other ESP32-P4 boards
(TaDOOM, OpenJazz, TIC-80, Portals, the Game Boy and C64 emulators, a Duke3D
and a Doom on other boards, Quake, ScummVM, tiny386 and more), each with the
commit that was read and what it teaches. Their findings are folded into
the other references with their sources.

The six ports themselves were made in one weekend, all public:
[Tomb Raider](https://github.com/annejan/tanmatsu-lara),
[Red Alert](https://github.com/annejan/tanmatsu-redalert),
[System Shock](https://github.com/annejan/tanmatsu-shockolate),
[Descent](https://github.com/annejan/tanmatsu-descent),
[Duke Nukem 3D](https://github.com/annejan/tanmatsu-duke3d) and
[Shadow Warrior](https://github.com/annejan/tanmatsu-shadowwarrior).
How that weekend went, with the clock for each port and the sessions' own
words: [Retro weekend](https://annejan.com/retro/).

A seventh port followed on 7 December by the same process:
[Supaplex](https://github.com/annejan/tanmatsu-supaplex) on OpenSupaplex. It
played on the badge 36 minutes after the first prompt about it, and its app
repository package brings the freeware game data along.

An eighth, [Diablo](https://github.com/annejan/tanmatsu-devilutionx) on
DevilutionX, followed on 8 December. It was the first port to flip on the
panel's refresh signal instead of a fixed wait: from 34 to 40 frames a
second at 640x480.

## Accuracy

The reference reflects what these projects did at the time it was compiled, on
one developer's machine. Conventions drift and the BSP changes. Where it
disagrees with the code in front of you, the code is right, and a pull request
fixing the reference is welcome.

## License

MIT.
