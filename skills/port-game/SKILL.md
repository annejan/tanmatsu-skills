---
name: port-game
description: Port a game, engine or emulator to the Tanmatsu badge (ESP32-P4, no GPU) - a 1990s PC game with released or reimplemented source (Build engine, Quake-era, Westwood, Looking Glass, Parallax, DOS, Diablo), ScummVM-style engines, or a console or home-computer emulator core (NES, SNES, C64, Amiga) - as the producer session that scouts, starts from a sibling port, delegates to sub-agents, shares the badge with other sessions and has a human playtest every build. Use when asked "can we port X to the Tanmatsu", when starting, continuing or extending a port (more engines, games or features), when a playtester reports a crash, stall, wrong colours, no sound, slow SD or a stuck key, when a port's frame rate or audio pacing is wrong, or when releasing or updating a port in the app repository.
---

# Porting a 1990s PC game to the Tanmatsu

You are the producer of one port. You cannot see the panel, hear the speaker
or press a key. One human does that for every build, and the badge is one
device that other sessions may want too. Everything below follows from those
two facts.

Fifteen ports were made this way. Their repositories are under
https://github.com/annejan. The first six, Tomb Raider to Shadow Warrior,
are "the six" in the references: most numbers in this skill were measured
in them. Duke Nukem 3D and Shadow Warrior played on their first boot,
because they started from the earlier ones. The four before them each
needed 8 to 18 minutes of crash fixes between the first start with game
data and the first play. In the order of their first commit:

| Port | Repository | Engine | What it taught | Read |
|---|---|---|---|---|
| Tomb Raider | https://github.com/annejan/tanmatsu-lara | OpenLara | A raster bound by PSRAM traffic gains nothing from a second core; the smallest crash record | rule 5; `diagnostics.md` |
| Red Alert | https://github.com/annejan/tanmatsu-redalert | Vanilla Conquer | The palette step on the PPA; a sampling profiler; an SD log written by its own task | `display.md`; `diagnostics.md` |
| System Shock | https://github.com/annejan/tanmatsu-shockolate | Shockolate | Fewer instructions per pixel, proved bit-exact on the host | `symptoms/dead-ends.md` |
| Descent | https://github.com/annejan/tanmatsu-descent | DXX-Rebirth | A two-run crash report; mouse and gamepad glue | `scaffold.md`; `input.md` |
| Duke Nukem 3D | https://github.com/annejan/tanmatsu-duke3d | Chocolate Duke3D | The whole platform layer copied from a sibling in 1 to 3 minutes | `scaffold.md` |
| Shadow Warrior | https://github.com/annejan/tanmatsu-shadowwarrior | JFShadowWarrior | Parallel writers with a strict contract; the "game data not found" screen | `delegation.md` |
| ScummVM | https://github.com/annejan/tanmatsu-scummvm | ScummVM | Engines as plugin overlays on the card, past the 50-page limit | `choosing.md`; `symptoms.md` |
| Supaplex | https://github.com/annejan/tanmatsu-supaplex | OpenSupaplex | The process at full speed (below); freeware data as `assets` | `release.md` |
| Amiga | https://github.com/annejan/tanmatsu-amiga | esp32ami, Musashi 68000 | A refresh-signal flip at 44 to 50 pictures a second; 5.7 MB save states in 1.5 s | `display.md`; `storage-memory.md` |
| SNES | https://github.com/annejan/tanmatsu-snes | snes9x from Retro_Metro, an unchanged submodule | The codec's real rate, measured per boot; skip drawing by cost | `audio.md`, "Who keeps time"; `choosing.md` |
| Diablo | https://github.com/annejan/tanmatsu-devilutionx | DevilutionX 1.5.5 | The refresh-signal flip: 33-34 to 40-41 fps at 640x480 | `display.md`, "Past the ceiling" |
| Fallout | https://github.com/annejan/tanmatsu-fallout | fallout1-ce and fallout2-ce | A heap walk in the heartbeat made the panel blink | `diagnostics.md`; `symptoms/5-picture.md` |
| X-COM | https://github.com/annejan/tanmatsu-xcom | OpenXcom | `shared_ptr` without mutexes; a PC engine brought under 28 MB | `symptoms/3-crash-at-load.md`; `storage-memory.md` |
| Commander Keen | https://github.com/annejan/tanmatsu-keen | Commander Genius, SDL 2's own blitters | Free PSRAM on every engine log line found each copy that filled it: sprite sets, pre-rendered sound, font scales | `storage-memory.md`; `diagnostics.md`, "The SD log" |
| Carmageddon | https://github.com/annejan/tanmatsu-dethrace | dethrace, BRender's software renderer | An asm-to-C renderer made faster step by step, each step bit-exact on the host; triangles drawn on the second core; the first port on tanmatsu-port-kit | `symptoms/6-slow.md`; `diagnostics.md`, "Test on the host first" |

The references name them without the owner: `tanmatsu-duke3d` is
`github.com/annejan/tanmatsu-duke3d`. A repository named as `<owner>/<name>`
is `github.com/<owner>/<name>`. The BSP, badgelink, the launcher, the
template and the app repository are listed with their URLs in the `tanmatsu`
skill, section "Where the code is", with the few other projects that are
cited without an owner.

Supaplex (`tanmatsu-supaplex`) shows the process at full speed. It took its
scaffold from Shadow Warrior, display, audio and SD log from Duke3D, the
crash record from Descent and badge_hid with OpenLara's fixes. By the
Supaplex session's clock it started on the badge 36 minutes after the first
prompt about it. Upstream stayed unchanged.

Other ports of games and emulators run on the badge and on other ESP32-P4
boards. Two of them, TIC-80's Tanmatsu system layer
(https://github.com/annejan/TIC-80) and Portals
(https://github.com/annejan/tanmatsu-portals-grace), are by the author of
the six. Some measured what the six never did: a flip on the
panel's refresh, a third framebuffer, the cost of a PSRAM miss and of
`double`, a JIT. `references/other-ports.md` lists them, and the later
ports by the same author, such as Doom with Strife, Hocus Pocus, Duke Nukem
II, Rise of the Triad and Blake Stone. Read the code as
well as the README: a frame rate there can count flips, not frames shown.

Read the `tanmatsu` skill first. It has the hardware facts this skill does not
repeat. Its first rule: no esptool, no `make flash`, no `idf.py flash`, on
any `/dev/ttyACM*` of a connected badge. On the C6, the reset takes the radio
and the running badge down. On the P4 console, a flash writes over the
bootloader and the launcher, and badgelink goes with them.

## The rules that cost the most to learn

1. **Start from tanmatsu-port-kit's components plus the closest sibling
   port, not the template.** annejan/tanmatsu-port-kit holds one copy of
   each shared piece: `tpk_display`, `tpk_audio`, `tpk_audio_ring`,
   `tpk_sdlog`, `tpk_crashlog`, `tpk_profiler`, `tpk_badge_hid` (all but
   `tpk_audio_ring` on the badge in tanmatsu-dethrace; the gaps it found are
   in `scaffold.md`). The closest sibling is the port in the table
   above with the same kind of engine: the same SDL version, the same
   engine family, or an emulator. Take its scaffold, its engine glue and its
   `NOTES.md`. After the copy, grep the port's own files for the sibling's
   name and prefix, and look at the first screen once: RollerCoaster
   Tycoon 2's start screen said "The Settlers II" through ten badge runs,
   because every check read a log line or a frame of the game
   (annejan/tanmatsu-rct 07d4c40; seen by the owner). Without the kit, take each shared piece from `scaffold.md`,
   "Best copy of each shared piece": no one port holds the best copy of
   everything. Duke3D copied its whole platform layer in 1 to 3 minutes;
   the first ports wrote theirs in 5 to 7 minutes and then fixed it on the
   badge.
2. **Put the eyes in the first build.** An SD log written by its own task;
   after a crash, a next start that reports the crash and then returns to the
   launcher (tanmatsu-lara `main/crash.c`: a panic handler that clears the
   app slot itself loses the record); a "game data not found" screen; a
   heartbeat line every few seconds with free memory, and a frame-split line.
   Four ports added these late and spent 8 to 18 minutes each on start-up
   crashes that a log would have named.
   **And the ears: raise the BSP's keyboard task above the game** (it has
   priority 0). A game that fills both cores gets no key and no power button
   otherwise, and no scripted run shows it (`scaffold.md`, "First build, in
   order", step 8).
3. **Settle the engine with the human before any fan-out.** OpenLara lost
   three of five reader reports to a choice made three minutes after they
   started.
4. **Keep upstream unmodified.** A pinned submodule, changed from outside by
   configure-time find-and-replace, `-Wl,--wrap` and force-included prefix
   headers. Then an upstream update is a submodule bump. The one allowed
   exception: an active upstream that takes the platform layer itself, as
   TIC-80 did (`scaffold/patching.md`). tanmatsu-lara's in-place edits are a warning,
   not an exception. An upstream file that you copy and change is a fork: it
   does not follow a submodule bump.
5. **Measure before you optimise, with a tool.** The limit differs per
   engine. OpenLara's raster was bound by PSRAM traffic: a second core gained
   nothing. System Shock's texture mappers were bound by instructions: fewer
   instructions per pixel, proved bit-exact on the host, gave real frames.
   Its lit spans were not: their stalls are cache misses, and less memory
   traffic paid there (`symptoms/dead-ends.md`).
   The PPA and GDMA free core time, which is not the same as frame rate.
   Red Alert's palette step on the PPA took 6 ms a frame instead of 16 on
   the CPU, and the game ran at 34 fps; then the present task was the limit
   (measured on the badge: tanmatsu-redalert d6f119b, issue #4). A
   sampling profiler (tanmatsu-redalert `port/profiler.c`,
   `tools/profile_report.py`) showed 70% of Red Alert's start-up waiting on
   the SD card. `diagnostics.md`.
6. **Ask before every badgelink command, and wait for every answer.** If
   a peer is silent or gone, the human's "the badge is free" settles it. A
   badge that shows up in `lsusb` is not a free badge. With the
   tanmatsu-skills MCP server, take the badge with `badge_claim` (name
   your own SD folders in `sd_folders`) and install with `appfs_install`,
   which checks the room first. While some sessions run without the
   server, ask them as well (`shared-badge.md`, "The protocol").
7. **The human plays, the producer manages.** One build per playtest with
   every fix in it, a test brief of at most six lines, the log fetched and
   read by you. Never ask the human to review code or to read a log.
   Before a build goes to them, one real key press on its first screen, or
   say in the brief that no key was tried: scripts go around the keyboard
   (`playtest.md`, "What makes a build worth an upload", rule 8).
8. **Validate, play the local release build, tag, then install the CI
   binary before the pull request.** Three ports needed a fix commit for the
   app repository's validator, and one had to move its tag after the fact.
9. **Bring your own copy.** The app and the repository never contain game
   data. Use only data the human owns, or a release that the publisher made
   free. Freeware data that upstream already distributes can come along in
   the app repository package as `assets` (tanmatsu-supaplex, be569d4;
   `release.md`).
10. **Commit after every build, and at every stop.** Commit each build,
   each playtest result in `NOTES.md` and any work in progress before you
   stop, even half done: the commits are how the human sees where the port
   is. Pushing is the human's call. tanmatsu-OpenDUNE left a night of
   display work uncommitted, so nobody could see where it was (2026-12-11).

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
| 6. First boot | 2 to 20 | Ask for the badge (`badge_claim` with `sd_folders`, when the MCP server runs), install (`appfs_install`), check in the log that the keyboard task was raised, send the test brief with a key press as its first step, fetch the log. `shared-badge.md`, `diagnostics.md`. |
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
| Measuring on the badge with no one pressing keys | `tanmatsu` skill `references/unattended.md`; `playtest.md`, "Unattended runs" | |

## What goes where

| Read | When |
|---|---|
| `references/choosing.md` | Before the first clone: does the game fit, which engine, licences. |
| `references/scaffold.md` | Standing up the repository: the first build in order, which sibling, the best copy of each shared piece, the layout. Its four parts in `references/scaffold/`: `patching.md` (changing an unmodified engine), `toolchain.md` (at a compile or link error), `sdkconfig.md` (day one), `size-and-make.md` (at a size error, before the first install). |
| `references/display.md` | The video path: PPA scale and rotate, 8-bit palettes through a colour table, the frame-rate ceiling. |
| `references/audio.md` | I2S output, feeding the engine's mixer, OPL3 music, CD tracks from files. |
| `references/input.md` | Keyboard mapping for missing PC keys, USB mouse and gamepad, unplug crashes. |
| `references/storage-memory.md` | Mounting the card, read speed, open-file limits, internal RAM against PSRAM. |
| `references/diagnostics.md` | SD log, crash record, profiler, frame split, host tests. |
| `references/playtest.md` | The opening message, the test brief, reading short reports, what to decide yourself. |
| `references/delegation.md` | Readers, writers and reviewers: what to delegate, prompt templates, anti-patterns. |
| `references/shared-badge.md` | The protocol for one badge and several sessions, and passing on findings. |
| `references/release.md` | From playable to published, as a checklist. |
| `references/symptoms.md` | A playtest report or a log came in: the index of thirteen files in `references/symptoms/`, one per kind of report, each with symptom, cause, fix, where. Open only the group that matches. |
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
  `- The codec takes 31900 to 34100 Hz for 32000. Source: snes_port.c:730,828 (803052a). Badge: yes. Belongs: audio.md.`
  The skills repository's `tools/harvest-lessons.sh` collects these
  sections from every project, so a lesson reaches the next port without
  anyone asking for it.
- The ports change after they are written. Where a reference disagrees with
  the code in front of you, the code is right. Read the newest commits of the
  sibling ports before each release: two crashes that Shadow Warrior would
  have shipped were found first by other ports.
