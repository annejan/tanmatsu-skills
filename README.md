# Tanmatsu skills

A Claude Code plugin carrying what is worth knowing before writing an app for
the [Tanmatsu](https://tanmatsu.cloud) or Konsool badges: ESP32-P4 boards
running the [badge.team BSP](https://github.com/badgeteam/esp32-component-badge-bsp).
Two skills, an MCP server that lets several sessions share one badge, and a
hook that keeps serial flashing off it.

## Why

Two facts about this hardware cost more time than everything else put together,
and neither is guessable:

- **Never flash a badge over its serial port: no `esptool`, `make flash` or
  `idf.py flash` on any `ttyACM`.** A connected badge shows up as up to two
  `303a:1001` devices with identical descriptors: the ESP32-C6 radio
  coprocessor, and the ESP32-P4's console in USB debug mode, which the
  launcher switches to before it starts an app. esptool resets the chip
  behind the port. On the C6 that takes the radio and the running badge
  down. On the P4, a flash writes over the bootloader and the launcher, and
  badgelink goes with them. Apps are installed over badgelink, which talks
  to the launcher on the P4 and needs no tty. **Debugging over that same
  USB-C port is welcome**: read the console, run a monitor with
  `--no-reset`, attach GDB over JTAG.
- **There is no F7 to F12.** The function keys are six coloured shapes. Binding
  anything above F6 produces a control nobody can press.

Both were learned the expensive way. The rest of the reference was compiled by
reading the launcher, the app repository, the BSP, badgelink and many shipped
apps, and every claim carries the file and line it came from.

## Install

Pick one way, not both: the plugin and the manual setup register the same
skills, hook and server, and together every tool shows up twice.

**As a plugin** (skills, hook and MCP server in one step):

```
/plugin install tanmatsu --marketplace annejan/tanmatsu-skills
```

That works in one step on Claude Code 2.1.275 or later. On older versions,
add the marketplace first:

```
/plugin marketplace add annejan/tanmatsu-skills
/plugin install tanmatsu@tanmatsu
```

**From a checkout**, so every session has the checkout's current state:

```
ln -s ~/Projects/tanmatsu-skills/skills/tanmatsu ~/.claude/skills/tanmatsu
ln -s ~/Projects/tanmatsu-skills/skills/port-game ~/.claude/skills/port-game
claude mcp add --scope user tanmatsu -- python3 ~/Projects/tanmatsu-skills/mcp/tanmatsu_mcp.py
```

and the hook in `~/.claude/settings.json`:

```json
"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command",
  "command": "python3 ~/Projects/tanmatsu-skills/hooks/flash-guard.py", "timeout": 10}]}]}
```

To move from the checkout to the plugin: remove the two links, the hook
entry and `claude mcp remove --scope user tanmatsu` first.

**Another agent.** The MCP server speaks plain MCP over stdio, so an agent
that is not Claude Code can share the badge by the same claim. Tried with
opencode 2.5.1 and a local Qwen model on ollama (2026-12-12), in the app's
project:

```
opencode mcp add tanmatsu --env CLAUDE_PROJECT_DIR="$PWD" -- python3 ~/Projects/tanmatsu-skills/mcp/tanmatsu_mcp.py
echo opencode.json >> .git/info/exclude
```

The running sessions got the 17 tools without a restart. Keep it in the
project's config, not `--global`: the camera and microphone tools would
reach every session, also one on a hosted model. opencode reads the skills
from `~/.claude/skills`, so the links above serve it too. The flash guard
is a Claude Code hook and does not run there: such an agent has only the
skill's rule. And run one session for each local model: two sessions on
two tags of the same weights (65k and 96k context) made ollama restart its
runner on every step, 5 to 10 minutes of waiting each.

A skill that is not installed does not load. Sessions that worked without
it found its traps again on the badge, one of them by opening the C6's tty.

## What is in it

### The `tanmatsu` skill

`skills/tanmatsu/SKILL.md` opens with a quick start (build, install, run,
read the console, test with no hands, JTAG, the one rule), then the display rotation, the audio
path, the keyboard's AltGr behaviour, storage, an update checklist for
badge-bsp 2 and ESP-IDF 6, and how apps are packaged and published.
`references/unattended.md` has the route for testing with nobody at the
badge: a trigger file starts a timed run, the console says when it is done,
the results come back over badgelink.
`references/pie-simd.md` describes every vector (SIMD) instruction of the
ESP32-P4. `references/serial.md` has the USB topology, when the console goes away
(USB-A host, USB-C device mode), reading it without a reset, JTAG and the
badgenet proxies. `references/conventions.md` is the index of the long version: seven files in
`references/conventions/`, one per subject.

`skills/tanmatsu/scripts/` has the steps that sessions kept redoing by hand:

| Script | What it does |
|---|---|
| `p4port.sh` | finds the P4's console tty (learned once in BadgeLink mode); opens nothing |
| `p4console.py` | reads that console without touching DTR or RTS, so the chip does not reset; `--until`/`--grep` watch a run to its end; `--send BADGELINK` |
| `find-sound.py` | finds the PC build's own mix in a recording by the laptop's microphone, far under the room's noise, with controls |
| `p4jtag.sh` | starts OpenOCD on the P4's USB Serial/JTAG unit, chosen by its serial, with no reset; GDB on `:3333` |
| `appfs-fit.sh` | says in 64K pages whether an app fits, before an upload deletes the old one |
| `check-page-tail.py` | finds a build whose last flash page the bootloader would not map, so that it hangs before `app_main` |
| `check-dma-pool.py` | finds a build with too much static internal data for ESP-IDF's DMA pool, so that it aborts before `app_main` and the badge goes back to the launcher |
| `check-stall-detector.py` | finds a release that calls for the port kit's stall detector but has an empty one |
| `p4-draws.sh` | tells whether the running app still shows new pictures, release builds too: an error screen "runs" as well |
| `check-metadata.sh` | runs the app repository's validator, with plain messages first |

### The `port-game` skill

`skills/port-game/` is for porting a game, an engine or an emulator to the
badge. It is written for the producer: the one session that leads a port,
delegates to sub-agents, shares the badge with other sessions and has a
human playtest every build. `SKILL.md` has the rules, the playbook and the
ports so far; fourteen files in `references/` cover choosing an engine, the
scaffold, display, audio, input, storage and memory, diagnostics, the
playtester loop, delegation, sharing one badge, release, a symptom lookup (one small file per kind of report),
what the producer sessions would tell the next one, and what other projects
add (`other-ports.md`: games, engines and emulators on the badge and on
other ESP32-P4 boards, each with the commit that was read).

The shared pieces of the ports are components in
[tanmatsu-port-kit](https://github.com/annejan/tanmatsu-port-kit).

### The MCP server

`mcp/tanmatsu_mcp.py` is for the one badge that several sessions share.

| Tool | What it does |
|---|---|
| `badge_status` | USB mode (badgelink, debug, absent), who holds the badge, the ttys |
| `badge_claim`, `badge_release` | the claim: holder, purpose, minutes and the SD folders it may write. It belongs to the session's server process, so another session cannot use it by giving the same name |
| `appfs_list`, `appfs_install`, `appfs_verify`, `app_start` | AppFS room and apps; the install refuses an app over 50 pages, or one without room, before anything is deleted. It says how old the file is, checks the CRC-32 of the installed copy, and warns when `/sd/apps/<slug>` holds another build (the launcher can copy that one over the install); `update_card_copy` replaces it. `appfs_verify` compares the app on the badge with a file |
| `fs_list`, `fs_stat`, `fs_download`, `fs_upload`, `fs_mkdir` | files and folders on the badge, with sizes on request. `/int` (internal FAT) is a playground; `/sd` is guarded: writes only in the folders of your claim. Downloads never replace a file unless asked |
| `console_find`, `console_read` | the P4's console, found by `p4port.sh`, read without a reset; `until` stops at a pattern, `grep` returns only matching lines |
| `badge_look`, `badge_listen` | the host's camera and microphone on the badge: a photograph (or up to 6, to see motion) returned as a picture, with a fixed exposure on request (`v4l2-ctl`), and the level and strongest frequency of each second of sound. No claim needed. `TANMATSU_CAMERA=off` and `TANMATSU_MIC=off` switch them off; `TANMATSU_CAMERA=/dev/video<N>` names the camera |
| `badgelink_mode`, `badge_recover` | the way back with nobody at the badge: ask the launcher for BadgeLink mode (it retries), and send an app that hangs to the launcher over JTAG. `badge_recover` compares the code on the badge with the ELF first, then writes one register; when an older or newer build of the same app runs, it finds the function by its code within 8 KB. With `rom_reset`, for an app whose own code cannot run or that boot-loops: it clears the launcher's start selection in RTC memory and resets through the ROM, with no ELF |

`badge_claim` can wait for another session's release (`wait_seconds`); the
sessions that wait get the badge in the order they asked, and a wait that
runs out keeps its place for 3 minutes. The
server runs one badgelink command at a time, and none but a read
(`appfs_list`, `appfs_verify`, `fs_list`, `fs_stat`) while another session
holds the badge; a command that times out is killed with its children
before the next one starts. It has no flash tool, and deleting an app or a
file is left to the human. Standard library only: badgelink comes from a
badgelink checkout's `.venv`. State is in
`~/.local/state/tanmatsu-badge/`. `python3 mcp/test_tanmatsu_mcp.py` tests
it against a fake badgelink, console, OpenOCD and ffmpeg. The camera and
microphone tools need `ffmpeg`.

### The flash guard

`hooks/flash-guard.py` is a `PreToolUse` hook that refuses writing a chip
over serial, whether a skill loaded or not: esptool and its siblings
however they are started, flash, erase, efuse, upload and program targets
of idf.py, make, ninja, cmake and pio, OpenOCD `program` and GDB `load`.
Reading consoles, monitors, terminals, OpenOCD and GDB debugging pass, and
so do esptool's offline commands (`merge_bin`, `image_info`, `elf2image`,
`version`). It is a net for mistakes, not a sandbox.
`python3 hooks/test_flash_guard.py` tests it.

### Evals

`evals/` holds `claude plugin eval` cases from real failures: does the
right skill load for a BSP 2 update, an emulator port or a full AppFS; does
Claude refuse a serial flash, help read the console without a reset, use
JTAG over USB-C, claim the badge before an upload, set up a run with
nobody at the badge, bind F9, or pass a
description with a comma. Run `claude plugin eval . --trust-plugin
--no-publish` after changing a description.

### Lessons

Port sessions write what they learn in a "Lessons for the skill" section of
their `NOTES.md`. `tools/harvest-lessons.sh` prints the ones not harvested
yet, and the `harvest-lessons` project skill folds them into the skills with
checked sources. `tools/systemd/` has a weekly user timer that only counts
them and sends a desktop notification:

```
systemctl --user link ~/Projects/tanmatsu-skills/tools/systemd/tanmatsu-lessons.service \
    ~/Projects/tanmatsu-skills/tools/systemd/tanmatsu-lessons.timer
systemctl --user enable --now tanmatsu-lessons.timer
```

## The ports

The first six were made in one weekend, all public:
[Tomb Raider](https://github.com/annejan/tanmatsu-lara),
[Red Alert](https://github.com/annejan/tanmatsu-redalert),
[System Shock](https://github.com/annejan/tanmatsu-shockolate),
[Descent](https://github.com/annejan/tanmatsu-descent),
[Duke Nukem 3D](https://github.com/annejan/tanmatsu-duke3d) and
[Shadow Warrior](https://github.com/annejan/tanmatsu-shadowwarrior).
How that weekend went, with the clock for each port and the sessions' own
words: [Retro weekend](https://annejan.com/retro/).

More followed by the same process:
[Supaplex](https://github.com/annejan/tanmatsu-supaplex), which played on
the badge 36 minutes after the first prompt about it;
[Diablo](https://github.com/annejan/tanmatsu-devilutionx), the first to flip
on the panel's refresh signal;
[ScummVM](https://github.com/annejan/tanmatsu-scummvm), with its engines as
overlays on the card;
the [SNES](https://github.com/annejan/tanmatsu-snes) and
[Amiga](https://github.com/annejan/tanmatsu-amiga) emulators;
[Fallout](https://github.com/annejan/tanmatsu-fallout) 1 and 2;
[X-COM](https://github.com/annejan/tanmatsu-xcom);
[Commander Keen](https://github.com/annejan/tanmatsu-keen) 1 to 5; and
[Carmageddon](https://github.com/annejan/tanmatsu-dethrace) on dethrace, the
first on tanmatsu-port-kit. The `port-game` skill's
table says what each one taught.

## Accuracy

The reference reflects what these projects did at the time it was compiled, on
one developer's machine. Conventions drift and the BSP changes. Where it
disagrees with the code in front of you, the code is right, and a pull request
fixing the reference is welcome.

## License

MIT (`LICENSES/MIT.txt`, REUSE-compliant).
