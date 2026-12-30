# Delegation: sub-agents and workflows

This file says what the producer of a port gives to sub-agents, what it keeps
for itself, and what every prompt must contain. Read it before the first
fan-out, and again before a review or a bug hunt. The evidence is six ports:
five used sub-agents, Red Alert used none. `+N` means minutes after the first
prompt of that session, read from transcript stamps with one-minute
resolution. All numbers are wall time; no session measured the token cost of
a fan-out. Harnesses differ: where there are no sub-agents or no workflow
tool, do the same steps yourself, in the same order. Facts about the badge
itself are in the `tanmatsu` skill.

## What to delegate, and what not

| Work | Delegate? | Evidence |
|---|---|---|
| Engine choice | No. Lead and human, before any fan-out. | OpenLara launched 5 readers at +3. The human chose another engine at +6. 3 of the 5 reports were obsolete. |
| Scouting upstream and the sibling ports | Yes: 7 or 8 read-only readers. | Reports back in 9 minutes (Duke3D, 7 readers) and 15 minutes (Shadow Warrior, 8). Both ports played on the first boot. |
| Writing the port layer | Only when a platform layer must be written new. | Shadow Warrior, 5 writers and 1 integrator: first link at +59. The five inline leads: +16 to +27. |
| Review of new code | Yes, while an upload or the badge queue blocks the lead. | Duke3D: 26 minutes during a 44 MB upload and the badge queue. Shadow Warrior: 35 minutes during queue and upload. |
| Anything that touches the badge | No. Never. | One badge, several sessions. A sub-agent cannot ask who holds it. |
| A bug that the human saw once on the badge | No. Add a log line and ask for one more try. | Duke3D, Enter did nothing in the video menu: 8 agents, 40 minutes, "35 000 fuzzed Right+Enter probes" on the PC. No cause, but four other mode-switch defects were found and fixed (`e571d6a`). The retest with a log line per key took 4 minutes, and the fault did not come back. Log first; hunt only if the retest shows it. |

Do not trust your own account of who did what. After two compactions the
Duke3D lead wrote that its port code "was written by a workflow of parallel
agents". The record shows read-only readers and a lead that wrote the files.

## Rules for every sub-agent prompt

1. **Say "read-only" unless the agent owns files, and then name the files.**
   No commit, no push, scratch files in one named folder. Shadow Warrior's
   fixer edited a file outside the places its task named. Builders that
   run at the same time each get a scratch folder with their own name, for
   test binaries too: one checker overwrote another's sanitizer build in a
   shared folder (badger-repl session, 2026-12-20). Two sessions in one
   working tree: a before-and-after comparison did not match, because the
   other session changed an earlier scene of the film in between. Build
   both sides from a copy of HEAD (`git archive HEAD src desktop`), with
   only your own files in the second, and the firmware for HEAD in a copy
   of the tree. Never stash in the shared tree (annejan/badger-repl
   NOTES.md, 2026-12-22; on the PC).
   A build script with a fixed `cd <repository>` works in that repository,
   also when an agent runs it from its own copy: look for such a line before
   you hand out a copy, and use `cd "$(dirname "$0")/.." || exit 1`
   (annejan/tanmatsu-eliteforce v0.1.0, `tools/build-game.sh`, and
   annejan/tanmatsu-rtcw v0.1.0, `tools/build.sh`, have this line; PC only).
   Give a reviewer a copy too: one that was told "read only" still ran a
   script that writes a file of the project
   (annejan/tanmatsu-brings-fire-back af8b3de, NOTES.md; PC only).
2. **Forbid hardware in plain words.** No badgelink, no `make install`,
   `make run` or `make flash`, no esptool, no `idf.py flash` or `monitor`, no
   `/dev/ttyACM*`. No MCP tool that changes the badge: `badge_claim`,
   `appfs_install`, `app_start`, `fs_upload` (tanmatsu-skills
   `mcp/tanmatsu_mcp.py`). The reason for the serial port is in the
   `tanmatsu` skill.
3. **No messages to peer sessions.** A sub-agent reports to the lead only.
   The lead checks a finding and sends it on. Duke3D's readers found two bugs
   in the Descent tree; the lead passed them on at +19.
4. **Every claim cites file and line, and the report ends with what was not
   checked.** A claim without a place cannot be checked in one step. One
   Shadow Warrior reader wrote "No GRP file on this machine, so GRP contents
   are NOT verified".
5. **State the build facts.** Target, compiler flags, which task runs on
   which core, stack sizes, tick rate. At the badge's 100 Hz tick
   `pdMS_TO_TICKS(8)` is 0, which made a Red Alert polling task spin and
   starve the USB host. Duke3D's review prompt states the tick rate.
6. **Say when a sibling tree has uncommitted work.** Duke3D's readers were
   told to read Descent's working tree, not its last commit.
7. **Allow an empty answer and cap the list.** The line "at most 12 findings,
   most severe first; an empty list is a fine answer" keeps style remarks out.

## Scouting readers

**Launch the readers after the engine is chosen, and scaffold while they
read.** Duke3D's lead copied and renamed the scaffold of the newest sibling
within two minutes of the launch, then read upstream's own platform files.

The default is these 8 readers. Duke3D ran 7: its input and prior-art
readers are rows 6 and 8, it merged scaffold and lessons, and it split
upstream into engine and game. Shadow Warrior ran 8 with no input or
prior-art reader: the sibling port reader covered input, and lessons and
game data had readers of their own.

| # | Reader | Reads | Must report |
|---|---|---|---|
| 1 | Sibling port layer | Every file of the newest sibling's port and shim folders, its build file, its `main/` | For each file: purpose, public API, task and core, memory placement, and "copy unchanged" or "specific to that game" |
| 2 | Scaffold and sibling lessons | Makefile, CMake files, sdkconfigs, partition table, metadata, CI and REUSE files of all siblings; README and full `git log` with bodies of every sibling | What differs between siblings; which copy of each shared file is newest; the app repository's metadata rules; a list of lessons without duplicates, each with its source |
| 3 | Upstream platform layer and build | The files upstream uses for video, palette, timer and events; its build files | Every symbol a replacement must define, with its meaning; frame buffer and palette contract; exact source list, defines and flags |
| 4 | Upstream memory and file I/O | Engine globals, cache allocator, archive reader | Every large static array with its size in bytes; heap use at start; every libc file call and relative path; the read pattern on the data archive |
| 5 | Upstream audio | Sound and music drivers; the sibling's audio task and music glue | Driver interface, mixer rate, threads and locks; the smallest seam to replace |
| 6 | Input | The sibling's keyboard, mouse and USB code; upstream's key tables | Key codes upstream expects; keys the badge does not have; the mouse path |
| 7 | Game layer and game data | `main()`, exit paths, config, saves, main loop; upstream's data detection; this machine, read-only | Start-up sequence with every file it opens; every exit path; busy-wait loops; stack-heavy functions; accepted data files with size and checksum; where a copy is |
| 8 | Prior art (needs web access) | Other ports of the engine to small devices | Base engine, memory use, what they changed to fit |

**No web access for the readers: run the first 7, and do prior art
yourself later.** Do it before the memory plan, from your own search or
from links the human gives. Duke3D's prior-art reader found the
microcontroller port that had changed the mixer from `double` to `float`.

**Let readers run the target compiler with `-fsyntax-only`.** Shadow
Warrior's readers did, and wrote nothing. They reported three build blockers
before a line of the port existed: two functions named `app_main`, an
"Unknown endianness" error, and a `fstatat` that libc declares but does not
have. The answers: tanmatsu-shadowwarrior:
components/shadowwarrior/CMakeLists.txt (`-Dapp_main=sw_app_main`,
`-DB_LITTLE_ENDIAN=1`) and components/shadowwarrior/port/sw_engine.c,
`fstatat()`.

**Save the reports to files with a script, then read only what you need.**
Shadow Warrior's 8 reports were 26 to 67 KB each, 3588 lines in all. The lead
read four and gave the writers the paths of seven. Not tried: a reader that
writes its own report file and returns a short summary.

Reader template:

```
Context: <game> is ported to the Tanmatsu badge (ESP32-P4, RISC-V 32-bit,
single-precision FPU, PSRAM, 800x480 panel, ESP-IDF <version>, SD card at
/sd, no working directory). Upstream <engine> is cloned at <path>. The
sibling port <path> is the model; it has uncommitted changes, so read the
working tree.
BUILD FACTS: target, compiler and flags, which task runs on which core,
stack sizes, tick rate (100 Hz: pdMS_TO_TICKS() below 10 is 0).
Rules: READ-ONLY. Do not create, change or delete any file. Do not build.
You may run the target compiler with -fsyntax-only and write nothing.
No badgelink, esptool, idf.py, make install/run/flash, no /dev/tty*. No
messages to other sessions. No sub-agents.
Task (<key>): read <files>. Report (1) ... (2) ... (3) ...
Report rules: every claim has file:line. Quote exact signatures, macro
names, sizes and numbers. No general advice. The reader of this report
writes the port without opening these files again. End with RISKS AND
NOT CHECKED.
```

## Parallel writers

**Pick the route by what the sibling ports already have.** Writers were
used once.

| When | Route | What it gave | What it did not give |
|---|---|---|---|
| The newest sibling's shim fits the engine. Duke3D: SDL 1.2, the same as sibling Descent, so edits to copied files. | Parallel readers, one writer: the lead writes the port layer. | The lead wrote for about 7 minutes from +18. First link at +27. | A lead whose context lasted: first compaction at +30. |
| A new platform layer must be written. Shadow Warrior: no SDL shim to reuse, so a native video layer and a native audio driver, all new files. | Parallel writers with a fixed contract, and one integrator. | 5 writers, then 1 integrator: 37 minutes, +22 to +59. A first link "with no missing or duplicate symbols" in one integration round. The lead's first compaction at +90; the five inline leads compacted between +30 and +57. | An earlier first link: +59 against +16 to +27 for the five inline leads. Clean seams: the integrator settled three patch conflicts, and the review found ten defects. |

Duke3D's producer: "Seven read-only agents mapped upstream and the sibling
ports. I wrote the port myself. I advise that: parallel readers, one
writer. A port is one coupled build where everything must fit together."

Shadow Warrior's producer: "the layer was ready in one round instead of
several. Each writer needed a fixed list of files it owned, a header with
every shared symbol and its owner, and one rule for upstream patches (one
patch call per file). One integrator owned the build loop. The conflicts
came exactly where that rule was loose, and a review afterwards found ten
defects at the seams." The three conflicts: two writers used the same find
text, two writers added the same first-run hook, and find texts that
included a semicolon.

Both ports played on the first boot, so the route is not what made that
happen.

The contract in detail, as one shared text in front of every writer's own
task. The integrator follows after it:

1. **Fixed decisions, made by the lead before the launch.** Data folder and
   accepted data files with size and checksum. Engine defines and flags.
   Video modes. Audio rates. Path handling. Tasks, cores and stacks. What
   goes in PSRAM. Every name. With the reports at hand this took 4 minutes.
2. **One file, one owner.** Only the build owner writes build files. The
   others return what they need as data: each upstream patch as file, exact
   find text, exact replace text, the count from `grep -F`, and why; linker
   wraps; compile definitions; open issues.
3. **Exact declarations per header.** "Extra declarations are allowed,
   changing these is not." Name a call that crosses two slices in both
   tasks. The result is in tanmatsu-shadowwarrior:
   components/shadowwarrior/port/: sw_tanmatsu.h `sw_tanmatsu_start()`,
   sw_layer.h `sw_layer_main()`, sw_input.h `sw_input_pump()`, sw_audio.h
   `sw_audio_drain_callbacks()`.
4. **Upstream stays an unmodified submodule.** Changes are find and replace
   pairs applied at configure time. The function stops when a text is gone:
   tanmatsu-duke3d: components/duke3d/CMakeLists.txt, `duke_patched_copy()`.
   Shadow Warrior's copy also stops when a file is patched twice:
   tanmatsu-shadowwarrior: components/shadowwarrior/CMakeLists.txt,
   `sw_patched_copy()`.
5. **No build while writers write.** Five agents share one tree and one
   build folder. A writer may check its own files: take the flags of a port
   file from the sibling's `compile_commands.json`, add `-fsyntax-only`, and
   write only in the scratch folder.

The five slices: build (build files, prefix header, `main`, sdkconfigs,
metadata), system (start, exit, paths, archive reads), video and timer,
input, audio. Display, audio task, SD log, crash log and USB mouse stayed as
copied from the sibling. Its other port files were reference material.

**One integrator runs after all writers, alone in the tree.** Its steps:

1. Check each find text with `grep -F` against the real upstream file, then
   put patches, wraps and definitions in the build file. Reject or repair
   what does not match. Make every contract symbol exist exactly once.
2. Delete the sibling's leftover files and grep the tree for its names.
3. Build until it links, then the release variant once. No stubs to get
   past an error: fix the cause.
4. Report the binary size against the 2 MB app partition (Shadow Warrior:
   debug 1,803,440 bytes) and the biggest objects in internal RAM.

Writer template:

```
PROJECT: <target facts>. Root <path>. Upstream is an unmodified submodule
at <path>: never edit it. Changes go in find/replace pairs in <build file>.
READ FIRST: <report files, one line each on what they hold>.
RULES: no hardware (list as above). No build in this phase: other agents
write at the same time. No commit. Write only the files you own.
DECISIONS (fixed): <data, defines, video, audio, paths, tasks, names>.
OWNERSHIP: <file>: owner <key>, built with <options>, declares exactly:
  <declaration>  // who calls it, on which task
RETURN: summary, files_written, patches (file, find, replace, count from
grep -F, why), link_wraps, build_notes, open_issues.
YOUR TASK (owner: <key>): reports to read in full: <...>. Real sources to
read: <...>. Details: <...>.
```

## Review

**Start a review when the code links, and let it run while you are blocked.**
The shape that worked in four ports: one finder per seam, then a sceptic that
tries to refute each finding. For the sceptic a finding is real only when
the cited code exists and the failing case can happen in this build.

| Port | Agents | Wall time | Result |
|---|---|---|---|
| OpenLara, first review | 3 finders, one verifier for each finding above "minor" | 14 minutes | Real: an audio task stack of 6144 bytes was too small. At least 2 findings refuted. |
| Duke3D | 5 finders, 5 sceptics | 26 minutes | 28 findings, 24 kept by the sceptics. The lead reported "18 verified findings". |
| Shadow Warrior | 7 finders, a sceptic for each finder with findings, 1 fixer, 1 docs writer | 35 minutes | 10 confirmed, 0 rejected, 8 fixed |
| Descent, USB input | 3 finders, one verifier per finding, then three more rounds | 4 rounds in 27 minutes | 8, then 5, then 2, then 0 findings |

1. **Pick the seams.** Video and input, sound and music, files with start-up
   and exit, platform and build. Shadow Warrior added three lenses: every
   upstream patch in its context, the whole start-up traced "as a debugger
   would", and memory and stacks from the map file.
2. **Give the reviewers a snapshot: a commit or a copy.** In Duke3D the lead
   edited the tree during the review. The sceptics marked 4 of 28 findings
   "not real", and all 4 reasons read "already fixed" in the tree. A count
   of refuted findings from a live tree is not a count of wrong ones.
3. **Wait for the review before you push or install.** Descent pushed
   `3162f4d`. One minute later the review confirmed 8 bugs in it, one of
   them memory corruption from the d-pad (tanmatsu-descent, fixed in
   `adac9fe`). OpenLara installed a build while its review ran; three
   minutes later the review found an out-of-bounds write in it (6 polygon
   corners in a 5-entry stack array).
4. **Check a finding against the code before you apply it.** Duke3D's lead
   counted each text it was about to patch with `grep -cF`. A count of 0
   shows a finding that points at code that is not there.
5. **Review the fixes too, until a round comes back empty.** In Descent the
   fixes for the first 8 findings held 5 new bugs, and the fixes for those
   held 2 more: 7 bugs in fixes. Check that an empty round is empty: a
   failed agent also returns nothing. Descent's lead opened the agent's
   record before it believed round 4.
6. **Name the fixer's files, and run the docs writer after it.** Shadow
   Warrior ran them side by side. The fixer renamed the settings file to
   stop the game from reading a DOS SW.CFG, and the README written at the
   same time kept the old name. The lead had to correct it before the first
   commit. A rename also orphans the settings of an earlier test run: tell
   the human.

**A review does not replace the badge.** Descent's USB input code passed
four rounds. In the first test on the badge, unplugging the mouse dongle
crashed the game. No round had reported it. The USB library reports "all
free" on every unplug, and the host task took that for shutdown:
tanmatsu-descent: components/badge_hid/src/badge_hid_host.c,
`usb_lib_task()` (`2d835f8`). Call a reviewed fix "not tested on the badge"
until the human has run it.

Finder and sceptic templates:

```
<Context and build facts: flags, cores, stacks, tick rate. Layout of the
port. "It links. It has never run on hardware.">
Rules: read-only, no builds, no hardware, no commit, no messages.
Your seam: <key>. Read <port files> and the upstream side: <files>.
Look for: <concrete fault classes for this seam>.
Report only defects you can point to in the code, with a concrete failing
case. No style remarks. At most 12 findings, most severe first. An empty
list is a fine answer. Per finding: id, severity, file, line, title,
failing case, fix.

SCEPTIC: <same context and rules.> Another reviewer reported the findings
below. For each one, read the code it cites and the upstream code around
it, and try to REFUTE it. Can the case happen in this build? Is there a
guard elsewhere? Is the fix right? Say real=false when the code does not
prove it. Per finding: id, real, confidence, reason, better fix.
```

## Anti-patterns

| Anti-pattern | Evidence | Do this |
|---|---|---|
| Fan-out before the engine choice | OpenLara: 3 of 5 reader reports obsolete 3 minutes after the launch | Get the "yes" on the engine first |
| The lead reads and writes everything | First compaction at +32, +42, +57, +32 and +30 for the five inline leads; +90 with readers and writers | Readers for the reading; files, not chat, for the reports |
| Fan-out to be faster to a first link | Shadow Warrior +59; inline leads +16 to +27 | Fan out for new platform code, not for speed |
| Push or install ahead of a running review | Descent: 8 bugs in a commit pushed one minute before. OpenLara: a second install 6 minutes after the first | Wait. If the human is waiting and you install anyway, say that the build is not reviewed |
| Review rounds counted as a test | Descent: 4 rounds, then a crash on the first unplug | Hardware test after the last round |
| Reviewers on a tree the lead edits | Duke3D: 4 of 28 findings "not real" because already fixed | Review a commit or a copy |
| A fixer with a loose scope | Shadow Warrior: an edit outside the named files, and a README that kept the old settings file name | Name the files; docs after the fix |
| A large hunt for a bug nobody reproduced | Duke3D: 8 agents, 40 minutes, no cause | Log line, one retest |
| Agents' diffs merged with `patch` | Amiga emulator: `patch` with fuzz put a DIVS hunk into DIVU's handler, without an error, when two diffs touched near-identical code (annejan/tanmatsu-amiga NOTES.md, 2026-12-23) | Merge three ways (`git merge-file` against the common base), then run the whole suite again |
| One agent for each fix, and the suite as the only check | Amiga emulator: a second agent for each fix found a regression the first one made (a register changed after an interrupt through an odd vector) that the whole suite did not show (annejan/tanmatsu-amiga NOTES.md, 2026-12-23) | A second reader for each fix, next to the suite |
| Parts merged that were each tested alone | Jedi Knight: the file layer read a whole 50 MB film to see whether it was there, so every film was "missing" (annejan/tanmatsu-jediknight NOTES.md, 5127d00; found on the PC) | Test the merged whole with the full game data |
| "The same as the library" taken as proof | Jedi Knight: libsmusher mixes the wrong neighbours in codec 48, and every film had wrong specks; a second agent found it with another decoder's source (annejan/tanmatsu-jediknight NOTES.md, df908e9; PC only) | Check against a second source of truth, not only against the library in use |
