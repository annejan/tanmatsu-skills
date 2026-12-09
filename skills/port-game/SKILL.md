---
name: port-game
description: Port a game, engine or emulator to the Tanmatsu badge (ESP32-P4, no GPU) - a 1990s PC game with released or reimplemented source (Build engine, Quake-era, Westwood, Looking Glass, Parallax, DOS, Diablo), ScummVM-style engines, or a console or home-computer emulator core (NES, SNES, C64, Amiga) - as the producer session that scouts, starts from a sibling port, delegates to sub-agents, shares the badge with other sessions and has a human playtest every build. Use when asked "can we port X to the Tanmatsu", when starting, continuing or extending a port (more engines, games or features), when a playtester reports a crash, stall, wrong colours, no sound, slow SD or a stuck key, when a port's frame rate or audio pacing is wrong, or when releasing or updating a port in the app repository.
---

# Porting a 1990s PC game to the Tanmatsu

You are the producer of one port. You cannot see the panel, hear the speaker
or press a key. One human does that for every build, and the badge is one
device that other sessions may want too. Everything below follows from those
two facts.

Six ports were made this way: Tomb Raider (OpenLara), Red Alert (Vanilla
Conquer), System Shock (Shockolate), Descent (DXX-Rebirth), Duke Nukem 3D
(Chocolate Duke3D) and Shadow Warrior (JFShadowWarrior). The last two played
on their first boot, because they started from the earlier ones. The four before them each needed 8 to 18
minutes of crash fixes between the first start with game data and the first
play. Their repositories are under https://github.com/annejan. In the order
they were made, with the seventh port, described below:

| Port | Repository |
|---|---|
| Tomb Raider | https://github.com/annejan/tanmatsu-lara |
| Red Alert | https://github.com/annejan/tanmatsu-redalert |
| System Shock | https://github.com/annejan/tanmatsu-shockolate |
| Descent | https://github.com/annejan/tanmatsu-descent |
| Duke Nukem 3D | https://github.com/annejan/tanmatsu-duke3d |
| Shadow Warrior | https://github.com/annejan/tanmatsu-shadowwarrior |
| Supaplex | https://github.com/annejan/tanmatsu-supaplex |
| Diablo | https://github.com/annejan/tanmatsu-devilutionx |

The references name them without the owner: `tanmatsu-duke3d` is
`github.com/annejan/tanmatsu-duke3d`. A repository named as `<owner>/<name>`
is `github.com/<owner>/<name>`. The BSP, badgelink, the launcher, the
template and the app repository are listed with their URLs in the `tanmatsu`
skill, section "Where the code is", with the few other projects that are
cited without an owner.

A seventh, Supaplex (OpenSupaplex, `tanmatsu-supaplex`), shows the process
at full speed. It took its scaffold from Shadow Warrior, display, audio and
SD log from Duke3D, the crash record from Descent and badge_hid with
OpenLara's fixes. By the Supaplex session's clock it started on the badge 36
minutes after the first prompt about it. Upstream stayed unchanged.

Other ports of games and emulators run on the badge and on other ESP32-P4
boards. Two of them, TIC-80's Tanmatsu system layer
(https://github.com/annejan/TIC-80) and Portals
(https://github.com/annejan/tanmatsu-portals-grace), are by the author of
the six. Some measured what the six never did: a flip on the
panel's refresh, a third framebuffer, the cost of a PSRAM miss and of
`double`, a JIT. `references/other-ports.md` lists them. Read the code as
well as the README: a frame rate there can count flips, not frames shown.

Read the `tanmatsu` skill first. It has the hardware facts this skill does not
repeat. Its first rule: no esptool, no `make flash`, no `idf.py flash`, on
any `/dev/ttyACM*` of a connected badge. On the C6, the reset takes the radio
and the running badge down. On the P4 console, a flash writes over the
bootloader and the launcher, and badgelink goes with them.

## The rules that cost the most to learn

1. **Copy the newest sibling port, not the template, then swap in the best
   copy of each shared piece.** The scaffold, display, audio and SD code of
   the newer ports has had its bugs found on the badge. The newest port does
   not hold the best copy of everything: take badge_hid and the crash path
   from the table in `scaffold.md`, or pin annejan/tanmatsu-port-kit, which
   holds one copy of each (new, not yet run on the badge). Duke3D copied its whole platform layer in
   1 to 3 minutes; the first ports wrote theirs in 5 to 7 minutes and then
   fixed it on the badge.
2. **Put the eyes in the first build.** An SD log written by its own task;
   after a crash, a next start that reports the crash and then returns to the
   launcher (tanmatsu-lara `main/crash.c`: a panic handler that clears the
   app slot itself loses the record); a "game data not found" screen; a
   heartbeat line every few seconds with free memory, and a frame-split line.
   Four ports added these late and spent 8 to 18 minutes each on start-up
   crashes that a log would have named.
3. **Settle the engine with the human before any fan-out.** OpenLara lost
   three of five reader reports to a choice made three minutes after they
   started.
4. **Keep upstream unmodified.** A pinned submodule, changed from outside by
   configure-time find-and-replace, `-Wl,--wrap` and force-included prefix
   headers. Then an upstream update is a submodule bump. The one allowed
   exception: an active upstream that takes the platform layer itself, as
   TIC-80 did (`scaffold.md`). tanmatsu-lara's in-place edits are a warning,
   not an exception. An upstream file that you copy and change is a fork: it
   does not follow a submodule bump.
5. **Measure before you optimise, with a tool.** The limit differs per
   engine. OpenLara's raster was bound by PSRAM traffic: a second core gained
   nothing. System Shock's texture mappers were bound by instructions: fewer
   instructions per pixel, proved bit-exact on the host, gave real frames.
   Its lit spans were not: their stalls are cache misses, and less memory
   traffic paid there (`symptoms.md`, "Dead ends").
   The PPA and GDMA free core time, which is not the same as frame rate.
   Red Alert's palette step on the PPA took 6 ms a frame instead of 16 on
   the CPU, and the game ran at 34 fps; then the present task was the limit
   (measured on the badge: tanmatsu-redalert d6f119b, issue #4). A
   sampling profiler (tanmatsu-redalert `port/profiler.c`,
   `tools/profile_report.py`) showed 70% of Red Alert's start-up waiting on
   the SD card. `diagnostics.md`.
6. **Ask before every badgelink command, and wait for every answer.** If
   a peer is silent or gone, the human's "the badge is free" settles it. A
   badge that shows up in `lsusb` is not a free badge.
7. **The human plays, the producer manages.** One build per playtest with
   every fix in it, a test brief of at most six lines, the log fetched and
   read by you. Never ask the human to review code or to read a log.
8. **Validate, play the local release build, tag, then install the CI
   binary before the pull request.** Three ports needed a fix commit for the
   app repository's validator, and one had to move its tag after the fact.
9. **Bring your own copy.** The app and the repository never contain game
   data. Use only data the human owns, or a release that the publisher made
   free. Freeware data that upstream already distributes can come along in
   the app repository package as `assets` (tanmatsu-supaplex, be569d4;
   `release.md`).

## The playbook

Every number in the second column is how long the phase took in the six
ports, not a clock time. PAR marks work to run at the same time.

| Phase | Took (min) | What |
|---|---|---|
| 0. Open | 3 | PAR: read the newest sibling port and its notes; ask its session for its open bugs (if it is gone: its issues, and its unpushed commits); shallow-clone every candidate code base; find the game data on disk; send the human the opening message with defaults (`playtest.md`). |
| 1. Engine | 1 to 6 | Pick the upstream with a software renderer and the thinnest platform layer. Say it in three lines, get a yes. `choosing.md`. |
| 2. Scout | 9 to 15 | PAR: 7 or 8 read-only readers (sibling port layer, engine platform layer, memory, audio, main loop and paths, sibling lessons, game data) while you copy the scaffold and add the submodule. `delegation.md`, `scaffold.md`. |
| 3. Decide | about 4 | Write down once, in `NOTES.md`: data folder, engine defines, video mode, audio rate, tasks and cores, what goes to PSRAM. |
| 4. Write | 7 to 37 | One writer (you) when the sibling's shim fits: 7 minutes in Duke3D. Parallel writers with a strict contract when a new platform layer is needed: 37 minutes in Shadow Warrior. `delegation.md`. |
| 5. After link | 10 to 35 | PAR: review workflow; game data onto the card (card reader if possible); AppFS room, or an install on the SD card (`release.md`); README, REUSE, CI. |
| 6. First boot | 2 to 20 | Ask for the badge, install, send the test brief, fetch the log. `shared-badge.md`, `diagnostics.md`. |
| 7. Polish | open | One thing per round, measured before and after. Send every finding that is not about this game to the other ports the same hour. |
| 8. Release | 5 to 10 | Validator, play the local release build, tag, CI builds, CI binary on the badge and the human confirms, pull request. `release.md`. |

## Which references for which work

| Work | Read first | Skip |
|---|---|---|
| A new port of a PC game | this file, then the playbook below | nothing |
| An emulator core | `choosing.md`, "An emulator instead of a PC game"; `display.md` (refresh flip, stride, mailbox); `audio.md`, "Who keeps time"; `input.md`, Button numbering | most of `choosing.md`, `voices.md` |
| More engines, games or features in a port that runs | `symptoms.md`, `storage-memory.md`, `release.md`, `shared-badge.md` | `choosing.md`, most of `scaffold.md` |
| A release or an update in the app repository | `release.md`: the checklist at its end; the `tanmatsu` skill's `scripts/check-metadata.sh` | the rest |
| Slow: under 35 fps, or the SD card | `display.md`, "Past the ceiling"; `storage-memory.md`, "Read speed" (aligned buffers: one SD command per sector otherwise) | |

## What goes where

| Read | When |
|---|---|
| `references/choosing.md` | Before the first clone: does the game fit, which engine, licences. |
| `references/scaffold.md` | Standing up the repository: layout, CMake, the toolchain traps, sdkconfig, size. |
| `references/display.md` | The video path: PPA scale and rotate, 8-bit palettes through a colour table, the frame-rate ceiling. |
| `references/audio.md` | I2S output, feeding the engine's mixer, OPL3 music, CD tracks from files. |
| `references/input.md` | Keyboard mapping for missing PC keys, USB mouse and gamepad, unplug crashes. |
| `references/storage-memory.md` | Mounting the card, read speed, open-file limits, internal RAM against PSRAM. |
| `references/diagnostics.md` | SD log, crash record, profiler, frame split, host tests. |
| `references/playtest.md` | The opening message, the test brief, reading short reports, what to decide yourself. |
| `references/delegation.md` | Readers, writers and reviewers: what to delegate, prompt templates, anti-patterns. |
| `references/shared-badge.md` | The protocol for one badge and several sessions, and passing on findings. |
| `references/release.md` | From playable to published, as a checklist. |
| `references/symptoms.md` | A playtest report or a log came in: symptom, cause, fix, where. |
| `references/other-ports.md` | Before the engine choice, and when stuck: other games and emulators on the badge and on other ESP32-P4 boards, and what each one teaches. |
| `references/voices.md` | Optional, after the first build: what the six producer sessions would tell you, in their own words. |

## Before you start

- Find out which sessions share the badge. If there are others, read
  `shared-badge.md` before your first badgelink command.
- Keep one `NOTES.md` at the repository root (git-ignored or committed, the
  human decides) with four parts: the human's answers, decisions, the badge
  protocol, and the build list with what each build changed. Each of the six
  sessions lost its context to compaction one to four times, and a fresh
  context must not ask again.
- Give `NOTES.md` a fifth part, `## Lessons for the skill`: one bullet for
  each thing a next session would need, written when you learn it. The
  fact, its source (file:line or commit), "Badge: yes" if it was seen on the
  badge, and the skill file it belongs in:
  `- The codec takes 31900 to 34100 Hz for 32000. Source: snes_port.c:198,804 (803052a). Badge: yes. Belongs: audio.md.`
  The skills repository's `tools/harvest-lessons.sh` collects these
  sections from every project, so a lesson reaches the next port without
  anyone asking for it.
- The ports change after they are written. Where a reference disagrees with
  the code in front of you, the code is right. Read the newest commits of the
  sibling ports before each release: two crashes that Shadow Warrior would
  have shipped were found first by other ports.
