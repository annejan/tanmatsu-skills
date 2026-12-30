# Unattended runs: test on the badge with no hands

An app can start, do its work, leave and hand its results back with nobody
at the badge. Any app can do it, not only a game: it needs a trigger file,
a way out, and one line on the console. The session then runs build,
install, run, read, change, as often as it likes.

Two routes exist. This file describes the simple one, a trigger file:
tanmatsu-dosbox's (2026-12-12; annejan/tanmatsu-dosbox `main/main.c`,
the autorun block, eb16979), repeated the same day from another session with only the steps
below. A 30 s run of its build 4 took 35 s from start to "done" on the
console, and its files were on this machine a minute later.

The other route is older and does more: annejan/tanmatsu-portals-grace
talks to the running app over the console. Its `tools/testrun.py` waits
for the app's READY, checks the build's git id, sends `RUN <test>`, reads
CRC-framed records until END, compares framebuffer hashes with stored
ones, and waits for BYE when the app goes back to the launcher (`make
cycle`, `main/devtest.h`; f2f14ff, first in 5c6e4d7, 2026-09-20). Take that
one for a test suite with many cases and pass/fail results; take the
trigger file for "run this for a minute and give me the log".

No hands does not mean no human: claim the badge for the whole series, and
when the human says they are away, badge work stops unless they said to go
on (`port-game`, `references/shared-badge.md`, rule 3).

## What the app needs (debug builds only)

1. **A trigger file on the card**, `/sd/<app>/autorun.txt`: line 1 what to
   do (a file to open, a test name, `-` for nothing), line 2 the seconds to
   run. More lines are yours: tanmatsu-dosbox reads key presses from them
   (`<seconds> <key> [down|up]`).
2. **Rename it before you act on it**, so a crash cannot start the same run
   again and loop: `remove()` the old `autorun-done.txt`, then `rename()`.
   FAT's rename fails when the new name exists.
3. **Leave by the app's normal way out** after the time is up (the same
   path as its power button or ESC): flush the SD log, write the result
   files, then `bsp_device_restart_to_launcher()`.
4. **Print one fixed line when everything is on the card**, for example
   `AUTORUN done`, and one when it starts. The session waits for that line.
5. Keep it out of release builds (`#ifndef <APP>_RELEASE`), and prove it:
   `strings` on the release binary must not find `autorun`. A guard that
   names a macro the build never defines compiles, and the test code
   ships: OpenDUNE 0.1.0 went out that way (annejan/tanmatsu-opendune,
   263216d; found with `strings` on the CI binary). The exception is a
   trigger file that a release reads on purpose, to be tested itself:
   Redneck Rampage's `startcheck.txt` and Pixel Heartbeat's `autorun.txt`,
   each removed when it is read (`port-game`, `references/release.md`,
   "a start check of its own").
6. **Count the time in a task of its own**, not in the game's input or
   frame loop. OpenDUNE counted it in its input pump; the engine does not
   call the pump during its intro, so the app never left, and the next
   session found it on screen. A task that sleeps the seconds, flushes the
   log and calls `bsp_device_restart_to_launcher()` leaves from any loop
   of the engine, a hang included (tanmatsu-OpenDUNE, 80ab84c; on the
   badge: the app left at 45 s, 2026-12-14).

```c
#ifndef MYAPP_RELEASE
// /sd/myapp/autorun.txt: line 1 what to run, line 2 the seconds.
static bool autorun_read(char *what, size_t size, unsigned *seconds) {
    FILE *f = fopen("/sd/myapp/autorun.txt", "r");
    if (f == NULL) return false;
    char line[32] = "";
    bool ok = fgets(what, size, f) != NULL;
    if (ok) what[strcspn(what, "\r\n")] = '\0';
    if (!ok || fgets(line, sizeof(line), f) == NULL || sscanf(line, "%u", seconds) != 1) *seconds = 0;
    fclose(f);
    remove("/sd/myapp/autorun-done.txt");
    rename("/sd/myapp/autorun.txt", "/sd/myapp/autorun-done.txt");  // before the run: no crash loop
    if (ok) ESP_LOGI(TAG, "AUTORUN start: %s, %u s", what, *seconds);
    return ok && what[0] != '\0';
}
#endif
```

## The loop

With the `tanmatsu` MCP server:

1. `badge_claim` with `sd_folders: ["/sd/<app>"]`.
2. `console_find` once while the badge is in BadgeLink mode: it learns the
   P4's USB port, which the console tools need later. Once per machine:
   the server gives a new project the port another project learned. Again
   after the badge moves to another USB port.
3. `appfs_install` the build. Do this for every build, also for an app that
   lives on the card: `app_start` runs the copy in AppFS, and a new
   `revision` on the card does not replace that copy (`port-game`,
   `references/playtest.md`, "Unattended runs"). It says how old the file
   is, checks the CRC-32 of what is now in AppFS, and warns when
   `/sd/apps/<slug>` holds another build; `update_card_copy: true`
   replaces that copy too (name the folder in `sd_folders`). Only the
   sizes are compared: from server 0.8.4 `update_card_copy` also replaces
   a copy of the same size, because a fix can keep the size, and before
   that the old build stayed on the card (tanmatsu-amiga, 2026-12-14). The copy is
   the file `metadata.json` there names as `executable`; other `.bin`
   files in the folder are assets and stay as they are. Before a
   series, `appfs_verify` answers "is the app on the badge this file?". A
   CI build and a local build of the same code never match byte for byte
   (build paths and times are in the binary): the same size with another
   CRC-32 can be that.
4. `fs_upload` `autorun.txt` to `/sd/<app>/autorun.txt`. The folder must
   exist: without it the upload fails with "Requested file/resource not
   found". `fs_mkdir` `/sd/<app>` first (server 0.8.8; before that
   `badgelink.sh fs mkdir /sd/<app>`, which passes by the claim:
   ponycamp-demo-2027 session, 2026-12-14). An app that makes its own
   folder can also be started once (annejan/nurd-and-new-2026, 2026-12-19; on the
   badge).
5. `app_start`. The badge leaves BadgeLink mode.
6. `console_read` with `until: "AUTORUN done"`, `seconds` a bit more than
   the run, and `grep` for the lines you want (your heartbeat, `AUTORUN`,
   `Guru Meditation`, `abort`, `Backtrace`). It returns when the line
   comes. Pick an `until` that an echo of the arguments cannot match:
   "timed" also matched "-timedemo" in the log line of the arguments;
   "timed [0-9]" did not (tanmatsu-doom session). No bare `failed`: it
   matched "0 failed" in a normal line and ended the reading after 33 s of a
   209 s run (annejan/tanmatsu-brings-fire-back af8b3de, NOTES.md; on the
   badge). Add the crash to it,
   by the line that ends the panic's report: `AUTORUN done|Rebooting|CPU halted`.
   Without it the reader waits for a dead app until its time is up. A plain
   `abort()` prints no `Guru`, and a reader that stops at `Guru` loses the
   registers that come after it, so nobody can name the crash (session's notes,
   2026-12-27; on the badge; the lines are in ESP-IDF v6.0.2
   `components/esp_system/panic.c`). This replaces polling `badgelink fs stat`, which cannot answer
   before the launcher is back: 35 s against 118 s for the same 30 s run.
7. The launcher comes back in debug mode. `badgelink_mode` sends
   `BADGELINK` and waits for the USB id to change, up to five times.
8. `fs_download` the log and the result files. `badge_release` after the
   last run of the series, with the launcher in BadgeLink mode: the next
   session can do nothing with a badge on which your app still runs, and
   `badge_release` says so when USB is still in debug mode.

Never `app_start` an app that cannot leave by itself while nobody is at
the badge. OpenDUNE without the trigger file sat in its main menu after
its claim ran out; the session that had the badge next could not install,
and its `badge_recover` was refused until the server learned to find a
moved function (2026-12-14, on the badge; "What can go wrong").

Without the MCP server, the same with `badgelink.sh` and
`scripts/p4console.py`:

```
p4port.sh --learn                                   # once, in BadgeLink mode
badgelink.sh appfs upload <slug> "<title>" <revision> build/tanmatsu/application.bin
badgelink.sh fs upload /sd/<app>/autorun.txt autorun.txt
badgelink.sh start <slug>
p4console.py --seconds 120 --until 'AUTORUN done' --out run.log
p4console.py --seconds 5 --send BADGELINK --until 'OK switching'
sleep 5
badgelink.sh fs download /sd/<app>/log.txt log.txt
```

`p4console.py` exits 4 when the `--until` line never came: the app hung or
crashed. `run.log` then holds what it printed.

## See and hear the badge

The console says what the app printed, not what the panel shows. When the
host has a camera aimed at the badge, two tools of the MCP server answer
that, with no claim:

- `badge_look` returns a photograph of the badge. `frames: 3, interval:
  0.5` gives three, to see if the picture moves. One frame takes 2 s (the
  camera's exposure needs 1.5 s). It answers "black screen or a picture",
  "menu or game", "did the text come out": not exact colours or
  brightness, and not tearing, which a photograph of an LCD shows
  on its own. For exact pixels, have the app write its framebuffer to the
  card. In a dark room the camera's automatic exposure sets itself to the
  dark around the badge and the panel comes out white: give `exposure:
  140` (a fixed time, in the camera's units, here 100 µs) and the colours
  show; 20 and 60 were too dark (the tanmatsu-c64 session, 2026-12-12,
  a laptop's built-in camera). The tool puts the camera back on automatic
  after the picture.
- **The panel's own picture over JTAG, in the dark and in a release build.** Take
  the address of the BSP's `mipi_dpi_panel` from the app's ELF, halt, read
  `cur_fb_index` and `fbs[]` of its `esp_lcd_dpi_panel_t` (offsets from GDB),
  `dump_image` 768,000 bytes of that buffer (about 10 s), resume: the app goes
  on. Turn the picture 90 degrees (annejan/tanmatsu-ultima7 ba9ab46, NOTES.md,
  "Third badge slot"; on the badge). A black picture is no proof of a fault:
  17 s after its start Grim Fandango was between two films. Dump again some
  tens of seconds later (annejan/tanmatsu-grim b394506, NOTES.md, "Fifth badge
  test"; on the badge).
  A halt that shows where the core is does not show in which scene either: a film decoder seen in "the menu" of Dune
  2000 was the intro (annejan/tanmatsu-dune2000 v0.1.0, NOTES.md, "The menus"; on the badge).
- To prove the speaker with nobody there when the level says nothing (a
  room's hum at 100 Hz was louder than the badge at volume 60): take
  `badge_listen`'s WAV, compare the energy from 450 to 3000 Hz with a
  recording of the room alone, and match its spectrogram against the
  app's own sound over all lags. One sharp peak at the right time is the
  proof: r = 0.39 there, under 0.18 at every other lag
  (annejan/tanmatsu-first-light NOTES.md, 08:30, 4f57bbc; on the
  badge). It proves that the sound plays, not how it sounds.
- `scripts/find-sound.py <reference.wav> <recording.wav> --control <wrong.wav>`
  does that search on the waveform and needs no quiet room. The reference is the
  PC build's own mix of the same seconds, sample for sample, or one known voice line,
  which gives the clearest answer. The same mix backwards and a wrong track are the
  controls. Under a closed laptop lid, with levels of -46 to -60 dBFS that said nothing, a
  title tune stood at 52 sigma against 6 for the controls, and a voice line at 116
  against 5 (annejan/tanmatsu-lba2 f726b92, NOTES.md; on the badge). An 11 s
  recording at volume 50 was enough, and the mix of another scene gave "not proven".
- For a test beside a sleeping person make volume 0 real silence: zeros to the
  codec and the amplifier off, read from a file before the sound starts, and a log
  line that says so. From port kit c629704 on `tpk_audio_start()` at volume 0 leaves the
  amplifier off until `tpk_audio_set_volume()` gets more than 0 (the example's test `faults`
  reads it back; on the badge). An older kit switches it on at any volume: switch it off after
  the start (annejan/tanmatsu-rct 9c7e062, `components/openrct2/port/app/rct_audio.c`;
  the log line on the badge, nobody listened). Such a run cannot find a
  fault in the sound itself. Keep writing the zeros at the full rate: then the
  codec's place still is the clock of a film or a game, as with sound
  (annejan/tanmatsu-unbroken 93b41ee, `sound_task()` in `main/main.c`; on the badge).
  By day start at volume 60, or say that the run is silent: the owner watched a silent
  one and turned the volume up by hand to hear anything (annejan/tanmatsu-powerslave 6fdfb57,
  NOTES.md; on the badge).
- To know that a recording is the app and not the room, see port-game
  `references/audio.md`, "Is a recording the game or the room?".
- `badge_listen` records the microphone for 1 to 30 s and returns, for
  each second, the level in dBFS and the strongest frequency. It hears the
  room too: measure once with the app silent, then with sound. A quiet
  room read -56 to -61 dBFS here; a test tone from the app must stand well above
  that at its own frequency. At volume 15 of 100 it proves nothing: a run in
  which the app's driver played twelve voice samples read the same as the
  quiet room after it, -64 dBFS and equal in three bands from 300 to
  7000 Hz. Either that volume is below what a laptop's microphone hears,
  or no sound came out; the recording cannot tell which
  (tanmatsu-OpenDUNE, 2026-12-14, at night). Agree a louder test with the
  human who sleeps near the badge. The level is the wrong number to read
  on a laptop's microphone: a 1 s beep of 1000 Hz from the laptop's own
  speaker left the level where it was (-62.7 dBFS) and only showed as that
  second's strongest frequency. So play a tone, not the game's sound, and
  look at the tone's own frequency: the 1000 Hz bin against the median of
  300 to 3400 Hz, in half seconds. The laptop's beep stood 33 to 37 dB
  above it; three 2 s bursts from the badge at volume 60 stood 18 to 23 dB
  above it, where the rest of the recording read 8 to 15 dB
  (tanmatsu-OpenDUNE, 52373a1, 2026-12-14; the human heard the tone too).
  Game voices at that volume did not show at all. Start the recording
  right after `app_start` and make it long: one run played its tone 4 s
  after the start and the recording began at 16 s.

Without the server: `ffmpeg -f v4l2 -i /dev/video<N> -ss 1.5 -frames:v 1
look.jpg`, then read the file; for a fixed exposure `v4l2-ctl -d
/dev/video<N> --set-ctrl=auto_exposure=1,exposure_time_absolute=140`
before, and `--set-ctrl=auto_exposure=3` after. Both tools record the room the badge is in.
The human who owns the machine switches them off with `TANMATSU_CAMERA=off`
and `TANMATSU_MIC=off` in the server's environment; if the badge is not in
the picture, ask the human to aim the camera, and do not look for it with
other cameras.

Time a picture from the start of the app, not from the install: a 600-frame
bench race ended about 60 s after the app started, and the picture taken
110 s after the install showed the launcher; the one at 50 s showed the
race (tanmatsu-dethrace, 2026-12-12, on the badge). A picture right after
`app_start` shows the boot, black: wait for the app's first log line. An
all-black picture, also with automatic exposure, can be a closed laptop
lid: ask the human before you change anything (ponycamp-demo-2027
session and the human, 2026-12-14).

Seen on 2026-12-12 with a laptop's built-in camera: the launcher's home
screen with its icons and clock, and a game's picture, both readable at
1280x720.

## What can go wrong

- **A run of many steps keeps its place on the card.** Write the step in work to a file before it begins,
  start again by itself after a crash with the next step, and stop after a fixed number of crashes (12 here), so that a
  broken build does not loop all night. Give each step a time limit too (annejan/tanmatsu-forsaken 4ba67e5,
  `components/forsaken/port/run_at.c`; PC only so far).
- **Run all levels in one go, with a save and a load in each.** A level alone hides what the one before left behind:
  one of Forsaken's 32 missions has no file of trigger areas, the count of the mission before stayed, and a save
  there read from address 0 (same commit, `patches/engine.patch`, `trigarea.c`; PC only).
- **A crash in the run.** The crash handler starts the app again, and
  `autorun.txt` was renamed before the first run: the second run has no
  script and never leaves. Its log then starts with the crash record, and
  the lines of the run that crashed are in `log.old.txt`: read the first
  lines of one and the last of the other before you conclude anything.
  The guard: make a marker file when the autorun starts and delete it at
  the run's last line; at boot, a marker that is still there means the
  run before did not finish, so delete it, log that, and go back to the
  launcher. One session's test task crashed three times in a night and a
  day and left a deaf badge each time; with the guard its next crash
  ended in the launcher by itself (annejan/tanmatsu-OpenDUNE
  `components/opendune/port/input_tanmatsu.c`, ccf8134;
  on the badge, 2026-12-16). A task of the test must not return
  (`vTaskDelete(NULL)`) and must not call the engine: `port-game`,
  `references/playtest.md`, "Unattended runs".
- **A silent console after a run is not always a hang.** The launcher may be
  running: `badge_recover` then says "another app or another BSP runs" and
  writes nothing, and `badgelink_mode` works (annejan/tanmatsu-rct 77e2fcb, NOTES.md,
  lessons; twice on the badge, 2026-12-26).
- **An app that shows nothing and says nothing: first ask whether it started at all.** Before the first
  `badge_recover`, halt with `scripts/p4jtag.sh`, note `pc`, `ra`, `sp`, `mepc` and `mcause` of both cores
  (`targets esp32p4.hp.cpu0`, `reg pc`, then `cpu1`) and `resume`, with nothing changed. Name the addresses
  with the build's ELF, and run `scripts/check-page-tail.py` on the file. `badge_recover` with an ELF sets cpu0's
  `pc` and does not print where it was; `rom_reset` prints `pc`, `sp`, `ra`, `mepc` and
  `mcause` of cpu0, but only `pc` and `sp` of cpu1. Do not write from the code
  where the app "must" be: an Amiga release build was said to wait for a key at its start questions. It had hung before
  `app_main()`, at 0x40150004, on a page that the bootloader had not mapped, and two more wrong conclusions were
  built on the first (annejan/tanmatsu-picodrive a647a4e, NOTES.md; on the badge).
- **A hang.** There is no badgelink while the app runs, and nothing leaves
  for it: `console_read` returns without the line. A crash handler that
  ends in the launcher covers crashes (`port-game`,
  `references/diagnostics.md`, the crash record). A hang came back over
  JTAG with nobody at the badge, three times in one night: start
  `scripts/p4jtag.sh`, halt both cores, set cpu0's `pc` to the address of
  `bsp_device_restart_to_launcher` (`nm` on the app's ELF), resume both,
  stop OpenOCD, then send `BADGELINK` (tanmatsu-dosbox and
  tanmatsu-dethrace sessions, 2026-12-12, on the badge). The MCP server's
  `badge_recover` does all of that in one call, with the ELF of the build
  that runs: it first compares 16 bytes of code at that address with the
  ELF and writes nothing when they differ (on the badge, 2026-12-12: a
  release build of Frotz came back in 30 s, on the third `BADGELINK`; the
  debug build's ELF was refused). A rebuild since the install is the usual
  case, and then the ELF on disk is not the build that runs: from server
  0.8.3 `badge_recover` reads 8 KB of code on each side, looks for the
  function's fixed instructions and accepts one place only, where every
  `jal` goes where the ELF's goes (to the same address, or as far off as
  the function itself). By hand on the badge, 2026-12-14: OpenDUNE, four
  commits after its install, sat in its main menu; the function was 848
  bytes lower, and the launcher was back in 22 s. The server did the same
  that night, for a build one commit old: "found 52 bytes lower by its
  code", BadgeLink after two `BADGELINK`. The ELF of another session's
  app works as well: give its path. A reset through
  DTR and RTS only starts the same app again, and so does the ROM's
  `software_reset` (`pc` = 0x4fc00094) while the launcher's start
  selection is set; OpenOCD's `reset run` resets only
  the CPUs, and the badge stayed silent. The causes that night: an
  app with no timed leave that sat in its menus, and a test task that
  never blocked.
- **A hang in which the app's own code cannot run.** Then the jump above
  does nothing. GTA 3's first build with an entry point of its own
  stopped right after "Pro cpu start user code": cpu0 in the panic
  handler with its stack pointer below RAM (0x4feffc10), a store fault on
  every try, and other bytes in RAM where the app's code should be.
  `badge_recover` set the `pc` twice and nothing came back. What brought
  the launcher back with nobody at the badge: clear the launcher's start
  selection by hand (8 bytes at 0x5010800c, the `custom` field of the RTC
  retain memory, which is what `bsp_device_restart_to_launcher` clears),
  give cpu0 a stack (0x4ff3e800) and set `pc` to the ROM's
  `software_reset`. Nothing is written to the flash. From server 0.8.5
  that is `badge_recover` with `rom_reset: true`: it needs no ELF, and it
  returns where both cores were, which is the first clue to the hang (by
  hand on the badge, 2026-12-15). The same gets a badge out of a boot loop.
  After a panic that halted the chip (OpenJazz, 2026-12-26) the server's
  `rom_reset` alone did not bring the launcher back, twice. `rom_reset` and
  then `p4jtag.sh -c init -c "reset run" -c shutdown` did, twice (on the
  badge). Start the console reader together with the app and write to a file:
  a reader that came 10 s later missed the panic. The tty exists before its
  access rights do: on `PermissionError` wait 1.5 s and try again.
  Better, let a test build find its own way back: `CONFIG_ESP_SYSTEM_PANIC_PRINT_REBOOT`
  and a panic wrapper that clears the start selection (port-game,
  `references/diagnostics.md`, "The crash record").
- **`rom_reset` in a game with a crash record leaves a false crash behind.** The stack that it sets is not the task's,
  so the app's panic handler can write "Stack protection fault" in task IDLE0, SP 0x4ff3e800, and the next start of
  that app only reports and goes to the launcher (Blake Stone on the badge, 2026-12-30). Leave through the app's own
  `bsp_device_restart_to_launcher` instead: `badge_recover` with an ELF. For a release from GitHub, which has no ELF
  among its files, the ELF of your own build of the same source did (Elite Force and Wolfenstein, on the badge).
- **A long halt over JTAG breaks the launcher.** A dump of 768 KB of memory halted the badge for 18 s while the
  launcher ran, and the panel went light blue and stayed so until a reset (2026-12-30). A dump runs at about 43 KB/s: read only the words that you
  need, and stay below one second when somebody holds the badge.
- **The first app start after `rom_reset` can come back to the launcher.** Twice in
  two tries the next `start` reset the badge into the launcher and the app never ran
  (its log stayed empty); a second `start` worked, and so did every start without a
  `rom_reset` before it (2026-12-29, launcher v0.4.0; the cause was not looked for).
  A script that starts an app after a recovery must check the app's own first log line,
  not only that the start command said yes.
- **`badge_recover` said "the launcher did not answer": do not send the same call
  again, use `rom_reset: true`.** Without it the call runs the app's own restart
  function, and that needs an app that finished its start. An Amiga release build hung
  before `app_main()` (`conventions/hardware.md`, the last page of a segment). Its code
  was mapped, so the check of 16 bytes passed, and two calls of 3.5 minutes each brought
  nothing back. `rom_reset` brought the launcher back in 23 s (annejan/tanmatsu-picodrive
  NOTES.md, a647a4e; on the badge).
- **A dead badge after an app's exit: first ask whose code runs.** Compare 16
  bytes at a code address with the `launcher.bin` of each launcher release (segments in
  the ESP image format). They matched v0.4.0 and none of four other releases, and core 0 stood in
  the endless loop at the end of that launcher's panic handler (0x4ff0c286): the app had
  left as it should. From v0.4.1 on `tanmatsu.zip` holds `launcher.elf` too
  (annejan/tanmatsu-keen bddad4d, NOTES.md; on the badge).
- **After a halt by OpenOCD no watchdog ends a hang.** OpenOCD switches them off at every halt
  (`esp32p4_wdt_disable` in `target/esp32p4.cfg`, called from the `halted` event in
  `esp_common.cfg`, v0.12.0-esp32-20260424), until code arms one again. A chip that
  stays silent after JTAG says nothing about the app (read, not measured).
- **A test record with several writers needs one lock, and the watchdog takes it with a timeout.** With
  `portMAX_DELAY`, a task that hangs in the card with the lock held stops the watchdog too
  (annejan/tanmatsu-snes 4dd4f54, `components/snes/port/testplay.c`, `testplay_record()`; read,
  no such hang seen).
- **Count the time of the test's own pictures apart**, in the picture's line of the record, so that a limit such as
  "late refreshes 0" is about the app. The 15 pictures of that test took 14.2 s of an 89 s run (same file; on the badge).
- **Silence the test build itself.** An app that sets its own volume ignores the launcher's 0 at night. Keep the
  setting in the record and give the speaker 0 (annejan/tanmatsu-snes a2cfb1f, `audio_set_volume()`).
- **An install or a run was queued behind a run that crashed.** The queued call
  hangs on a dead badge and keeps the slot. Do one step, read the log, look at the
  state of the badge, then do the next (session's notes, 2026-12-27).
- **The test script is not on the card.** A `badgelink fs mkdir` timed out, the
  upload after it failed, and the app sat in its menu until `badge_recover`.
  Look at the uploaded file's size (`fs_stat`) before the start
  (annejan/tanmatsu-ultima7 ba9ab46, NOTES.md; on the badge).
- **An old build runs.** Two ways. A copy of the app in `/sd/apps/<slug>/`
  can replace your `appfs_install` at the next start from the launcher's
  menu (`port-game`, `references/playtest.md`, "Unattended runs"): upload
  the same binary there too (`appfs_install` with `update_card_copy`). And
  `RELEASE=1` builds are in
  `build/<device>-release`: one session installed the stale debug build
  from `build/tanmatsu` and lost two series. `appfs_install` prints the
  file's path and age; log a build stamp too and check it in every fetched
  log. An install after a failed build does the same, and its numbers look like a
  change that did not help: delete the `.bin` before each build (tanmatsu-unbroken
  session, 2026-12-27; on the badge).
- **No trigger file.** The app renames it at the start, so upload it again
  before every run. A run without it sits in the menu.
- **The log of the wrong run.** A crash starts the app again, and the
  trigger file is already renamed: the second run has no `AUTORUN` lines,
  no timed leave, and runs until somebody stops it. `log.txt` is then that
  second run. Its first lines say so ("The previous run crashed"), and it
  is much longer than the run you asked for; the run you want is
  `log.old.txt`. One session read 333 s of the second run as "the trigger
  file was not read" and looked for the fault in code that worked
  (tanmatsu-OpenDUNE, 915d4bc, on the badge). The crash was a task
  function that returned (`port-game`, `references/symptoms/3-crash-at-load.md`).
- **The claim runs out with the app on screen.** A claim is not a release:
  two sessions let theirs end during a run, four times in two nights, and
  the next session met a badge it could not install on. Before the time is over,
  get the launcher back (`badge_recover` with your own ELF when the app
  does not leave), then `badgelink_mode`, then `badge_release`. Keep the ELF
  beside every binary that you keep for the badge: Masagin's older build could not be
  restarted over JTAG, because the ELF was another build's, and the claim ran
  out while the right one was built (annejan/tanmatsu-masagin 6640403, NOTES.md; on the badge).
- **An old server process.** A session keeps the MCP server process it
  started with. A fix in the server reaches it only after the human
  reconnects it (`/mcp` in Claude Code, a restart in opencode): one
  session's `badge_recover` still refused "another build runs" hours after
  the server learned to find a moved function.
- **`BADGELINK` is not answered.** The launcher does not go back to
  BadgeLink mode by itself after an app leaves: one session waited 400 s.
  Send `BADGELINK` only after the app's last line, and send it a second
  time when no "OK switching" comes or `badge_status` still says debug
  5 s later (`badgelink_mode` does this). Keep one console read at 100 s or less: a longer tool call
  was cut off and its output lost.
- **An old result file.** A file from the last run is still on the card.
  Do not delete it by hand: wait for the console line, or upload a few
  bytes over it first and compare the size.
- **A console read that resets the chip.** `scripts/p4console.py` does not,
  since 2026-12-12. Before that it did, on every open, and so does any
  pyserial script that clears DTR before RTS (`serial.md`, "Reading the
  console"): the run you are measuring is cut off or started again.
- **No console at all.** An app that makes USB-C a device or the USB-A port
  a host has no console (`serial.md`, "When the console goes away"): wait
  for the badge to come back instead (`badge_status`), then read the SD log.
- **Nothing happens for a program without a demo.** A game with an attract
  mode plays itself. Anything else needs its input from the trigger file,
  or from a file the game already reads: Half-Life's `valve.rc` execs a
  `joystick.cfg` that its data lacks, so the session put one on the card
  for the run and emptied it after (annejan/tanmatsu-halflife NOTES.md,
  builds 17 and 18; on the badge).
- **A black panel that is no crash.** A probe or bench that renders
  without presenting leaves the panel black for its whole length: the
  human who watched took a 30 s probe for a crash. Present every few
  frames, outside the timing (ponycamp-demo-2027 `main/main.c`, `probe()`,
  1624f71).
- **An average that hides the slow parts.** A film at 27.8 fps on average
  was under 25 fps for 29 s of its length. Log the time every 32 frames
  and look at each block (annejan/ponycamp-demo-2027
  `bench/2026-12-19-build32-story-show-log.txt`, 86e8601;
  on the badge).
- **A scripted run that goes by the time since the boot.** A slower card
  load then starts the script at another place: PonyCamp's unattended
  flight flew another route, 25.9 against 19.5 ms a picture for the same
  build. Start the script's clock at the first picture of what is
  measured (annejan/ponycamp-demo-2027 `main/main.c`, `fly_alone`,
  a0b5822; on the badge).
- **One part of a long film, in a loop.** A file on the card names the
  part. The app goes through the film up to it with no pictures and no
  sound out, so the film's state is right; plays the part; and starts
  itself again with `esp_restart()` for the next round, which starts the
  same app slot. What it measured stays in an `RTC_NOINIT_ATTR` struct
  with a magic number. One fixed line at the end for the console read
  (annejan/badger-repl `main/main.c`, `scene.txt`, b8dc961; on the
  badge).
- **A log line to the card costs a picture later.** The log task writes
  and syncs about 200 ms after the line: that took 3 to 5 ms from a
  picture. In a measurement, send the lines of each second to the USB
  console only (annejan/badger-repl `main/main.c`, with
  tanmatsu-port-kit's `tpk_sdlog`, b8dc961; on the badge).
- **A crash record after `badge_recover`.** Recovering a running game
  leaves a crash record (an assert in `IDLE0`). The next start of that app
  only reports it and goes to the launcher: start the app twice
  (annejan/tanmatsu-quake3 NOTES.md, 2026-12-19; on the badge). With
  `rom_reset` the record is a "Stack protection fault" with an MEPC in the
  ROM: the reset trips the running app's stack guard. The next app that
  reads the crash record reports it, also when it is another app. It is
  not a crash of that app (annejan/badger-repl NOTES.md, 2026-12-20; on
  the badge).
- **A prompt on the USB console must not take every line.** A tty on the
  host that still echoes sends the app's own log back to it. Take only
  lines with a mark before them: `!` in `>>> badger` (annejan/badger-repl `main/main.c`;
  on the badge).
- **Test state in `RTC_NOINIT_ATTR` outlives an app restart and a new
  install.** A test midnight stayed for an hour, so the next benchmark
  measured another scene. The sign: 301 s of music in a run of 166 s. Clear
  test state at the start of a run, and check in the log that the run was
  the scene you meant (annejan/nurd-and-new-2026 `main/main.c`, `test_midnight`,
  and NOTES.md, "3.2.1", 2775cf5; on the badge).
- **The badge's tty moves between sittings** (another hub or cable). In
  debug mode `p4port.sh` then finds none, and a guess can open the C6's.
  Ask the human for the purple diamond and call `console_find` in BadgeLink
  mode: it learns the new port (annejan/nurd-and-new-2026, the session's
  report, 2026-12-23; on the badge).
- **Something that happens once needs a rehearsal file.** For New Year's
  Eve (time over Wi-Fi, a restart, a countdown) a file on the card with the
  seconds to a made-up midnight let the released build be rehearsed on the
  badge. Write the results of such a run to the card's log in release
  builds too: that the time came over Wi-Fi could not be confirmed
  (annejan/nurd-and-new-2026 `main/main.c`, `nye.txt`, NOTES.md, "3.2.1",
  2775cf5; on the badge).
- **A second start in one run has no trigger file.** The app removes
  `autorun.txt` when it reads it, so the next start plays as for a human,
  with sound: a film played 45 s at volume 67 in the night. Upload the
  file before every start and look at it with `fs_stat`
  (annejan/tanmatsu-first-light NOTES.md, 04:53, 4f57bbc; on the
  badge).
- An app with a test script starts its clock before anything that waits
  for a key: a choice of games and an error screen both kept the badge
  with nobody there (annejan/tanmatsu-blood `components/nblood/port/bl_autorun.cpp`,
  412880c; found in review, no badge run).
- With the camera dark, the app can save the panel's own frame buffer
  after the PPA: `esp_lcd_dpi_panel_get_frame_buffer()`, a cache
  invalidate, the picture turned upright, written as a PNG to the card.
  It shows scale, letterbox, rotation and colours as the panel gets them.
  For sound with nobody there: record the PC's microphone, render the
  same tune in the host build, and match the two spectrograms at each
  offset; a clear peak proves the tune, and the same offset for the first
  and the last third proves the speed (tanmatsu-pop
  `components/sdlpop/port/pop_autorun.c`, `save_panel()`, aa863f1, not
  published; on the badge).
- A release build has no log and no autorun, but JTAG still works:
  `p4jtag.sh` with `halt`, `read_memory` on the ELF's symbols,
  `write_memory` on the game's own key variable to press a key,
  `dump_image` of the game's surface for a picture (192 KB in 6 s),
  `resume`, `shutdown`; `badge_recover` ends the run. The local release
  ELF fits the CI binary of the same code (annejan/tanmatsu-pop NOTES.md, 0.1.0,
  00b5220; on the badge).
- Any key can reach an unmodified release the same way, through the app's own
  input path. Set a hardware breakpoint (`bp <address> 2 hw`) behind the `xQueueReceive()`
  of the app's event pump. At the stop, write a `bsp_input_event_t` into the task's
  buffer, set `a0` to 1 and resume. Nothing is written to the flash. ScummVM 0.8.0's
  published file was played like that from its list into two games and out through its menu,
  the first key event included (tanmatsu-scummvm v0.8.0, session's script and NOTES.md of 2026-12-28,
  not published; on the badge). What it needs:
  - The ELF of exactly that build, from CI, and a compare of some code bytes
    before the first breakpoint.
  - `riscv set_mem_access progbuf` for the write, so that it goes through the CPU and its
    cache: the task's stack is in PSRAM. The other way was not tried.
  - The app's queue variable set. A first start that searches the card for games takes no keys
    yet, and looks like a hang.
  - A still picture. The panel's frame buffer (768,000 bytes) takes 18 to 19 s to read while the
    app runs, so a moving scene comes out mixed from several moments.
  - An honest line in the release text: a debugger gave the keys, no person did.
  - **An end that cannot reach the next program.** Commander Keen left on Enter's "down" and
    restarted; the order for "up" still waited at its breakpoint. Launcher v0.4.0 has code
    of its own at that address, so the key went into the launcher, which crashed and stood still.
    It looks like an app that hangs at its exit. So read the code bytes at the breakpoint
    before every write, not once at the start. Give the last key as "down" only, and in the same
    command remove the breakpoint and end OpenOCD (annejan/tanmatsu-keen bddad4d, NOTES.md, "The dead
    launcher after Quit CG"; the fault on the badge, the safe order only against a stand-in
    for OpenOCD on the PC). By hand, with no debugger, the same way out worked.

## The camera can be black, and a screenshot costs frames

- `badge_look` gave an all-black picture to every session on 2026-12-25
  while the apps' logs said pictures were shown. Check the camera with one
  picture of the launcher before a run that depends on it, and have the app
  write its own picture to the card as the fallback (tanmatsu-fodder,
  annejan/tanmatsu-night-shift, 2026-12-25; on the badge).
- A picture written to the card from the present path (192 KB PPM) cost
  about 6 pictures of that 4 s heartbeat: do not read a frame rate from a
  heartbeat that holds a screenshot (tanmatsu-fodder log of 86c1146; on the
  badge).
- **Gaps in the sound of a scripted run can be the test's own.** A whole picture written by the task that runs the machine
  stops it: about 0.3 s in one emulator. The Atari ST counted 15 to 62 empty blocks in the 5 s around one, and 0 in the
  flight and the demos, measured between two marks with no picture inside. The script's lines did it too,
  with frames of 38 to 138 ms, until a task of their own wrote them. So measure between two marks and take pictures outside them
  (annejan/tanmatsu-atarist v0.1.0, `notes_task()` and `script_mark()` in `frame/badge.c`, `host/scripts/speed.txt`,
  NOTES.md; on the badge).

- A `shot` step in the trigger file that writes the RGB565 picture before
  the PPA's scale step (after `esp_cache_msync` M2C when the PPA wrote it)
  showed menu and level with the right colours while the camera was dark:
  768 KB a picture, 11 s to download. It does not show the panel's rotation
  or scaling (tanmatsu-descent2 `port/sdl12_video.c` `sdl12_video_dump()`,
  `tools/shot2png.py`, 91934e3; on the badge).
- A script clock that counts at most 100 ms per input poll stands still in
  a slow screen: at 1.3 fps a 14 s wait took over 100 s and the run ended
  before the first key. Keep the cap (it is right for long loads), but look
  at the frame rate before blaming the script (tanmatsu-descent2
  `port/autorun.c`, run 1 log; on the badge). Without a cap the opposite happens: the steps of a start of 2 s all ran in
  one call, and the pad's presses and releases cancelled each other. The Atari ST's cap is 50 ms, and its PC build
  can take the badge's waits, with which it failed in the same way (annejan/tanmatsu-atarist v0.1.0, `script_due()` in
  `frame/script.c`, `HOST_SLOW` in `frame/host.c`; the fault on the badge).
- Send a script's presses of the pad through the same queue as a real pad's, or they get lost where a real one's do not
  (`port-game`, `references/input.md`, `badge_hid_look()`). While it plays, leave out what a person at the badge presses, and
  count it in the record, so that a run which went another way can be explained (from an emulator's test; not yet tried on the badge).

- A fault inside the restart: `bsp_device_restart_to_launcher()` called
  from a helper task on core 1 while the game task still draws gave, once
  in seven runs, a 'Store access fault' in `Cache_WriteBack_All` under
  `esp_restart_noos_inner`. The badge reached the launcher, but the next
  start of the app spent itself on the crash report and skipped its trigger
  script. Cause not found; stop the game task's drawing before the restart
  call, and check after each run that the next start is a clean one
  (tanmatsu-descent2 NOTES.md "A fault inside the restart", 9237585; on the
  badge).

- A release build has no log and no console, so a test with nobody there
  needs its own record: a script on the card switches on a line every 4 s
  in a file on the card (frame rate, ticks, free and least-ever heap, stack
  mark, reset reason at the start, "quitting" at the end), and the app adds
  a line when the crash record says the run before crashed. With that, the
  install, two games, three exits and a 10-minute soak of a release build
  took 27 minutes of badge time (annejan/tanmatsu-fodder `port/of_tanmatsu.cpp`
  `testLine`, `main/main.c`, 240af7a; on the badge).
- A call with a side effect inside `ESP_LOGI(...)` does not run in a build
  with the log compiled out: `ESP_LOGI(TAG, "%s", write_file() ? "" :
  "failed")` wrote the file in the debug build and nothing in the release
  build. Keep work out of log arguments, and test the release build for
  what the debug build did (annejan/tanmatsu-fodder `ofp_present`, 93435b2;
  on the badge).
- Look for the engine's own frame dump before you write one: a Quake-family
  `screenshot` command writes the 8-bit frame with its palette as PCX to
  the card, from a script, before any scaling. Six of them, fetched with
  `fs_download` and opened with Pillow, were the picture proof with no
  camera (annejan/tanmatsu-hexen2 `tools/t1c.cfg`, NOTES.md build 3, 8b96ad9;
  on the badge).
- A Quake-family command buffer is 8192 bytes, so a script of 11 KB (many
  `wait` lines) cannot be exec'ed whole; and a menu key adds its command
  behind the rest of the script, so the lines after the key run before the
  level exists. One port command solves both: `h2_later <seconds>
  <command>` runs a command by the clock, and each script ends with it to
  start the next (tanmatsu-hexen2 `components/hexen2/port/h2_input.c` `H2_Later_f()`,
  8b96ad9; on the badge).
- Sound by microphone gives a clear answer when the script makes the sound:
  10 s of silence after a marker, then one short effect every 30 frames.
  That gave 9 dB between the two phases; a level's own sparse sounds gave
  nothing to decide on (tanmatsu-hexen2 `tools/t1.cfg`, NOTES.md build 3; on the
  badge).
- A release build has no console: the engine's own log switch (`-condebug`
  in a Quake-family engine, a log file in the user folder) in the trigger
  file's arguments gave the release build's timedemo result (tanmatsu-hexen2
  NOTES.md build 3; on the badge).
- A row of starts and exits in one `app_start`: `esp_restart()` without
  `bsp_device_restart_to_launcher()` starts the same app again (the
  launcher's choice of app stays in the RTC memory). A count in a file on
  the card ends the row, and each start writes how the exit before it went.
  50 restarts took 15 minutes of badge time and 6 tool calls
  (annejan/tanmatsu-descent2 `components/dxx/port/autorun.c` `autorun_exit_loop()`, 370d1ce;
  on the badge).
- A test that goes on over a restart of the app: carry what is left of the
  time limit in RTC memory (`RTC_NOINIT_ATTR` with a magic number), run
  `script.txt`, `script2.txt` and `script3.txt` in turn, one for each start,
  and keep three generations of the log (annejan/tanmatsu-rct adb7be8,
  `port/app/rct_autotest.c`, `rct_script.c`, `main/main.c`; on
  the badge).
- A release build without a script has no time limit either. With nobody at
  the badge only `badge_recover` with that build's own ELF ends it; it sent
  OpenTTD's release to the launcher. The camera is then the only eye, and it
  was black: check its picture before the slot, not in it (annejan/tanmatsu-openttd
  6f3bfd5, NOTES.md run 8; on the badge).
  A restart over JTAG does not test the app's own way out either. Build a variant of the release
  that puts the power button's event into the input queue after some seconds: the
  app then leaves by its own function, and the launcher that answers is the result
  (tanmatsu-amiga 45e7ece, `test_leave_task()`, `make build RELEASE=1 TEST=1 LEAVE=20`;
  on the badge, twice: the launcher answered 20 s after the start).
- A third build variant for the release's numbers: the release sdkconfig
  and defines plus only the trigger script (`RELEASE=1 RELEASE_TEST=1`),
  writing frame rates in windows of 5 s and the heap to a file on the card.
  The real release still has no script in it: check with `strings`
  (tanmatsu-descent2 Makefile, `autorun.h` `DXX_AUTORUN`, 6dbbcaa; on the badge).
- A Quit from the game's own menu before the script's time is up left the
  run's marker file, and the next start went back to the launcher as "the
  run before did not finish". Remove the marker in the quit function
  (tanmatsu-descent2 `dxx_tanmatsu_quit()`, `autorun_end()`; on the badge).
- A fault seen once in 7 runs was not seen in 30 tries made to reproduce
  it. Say "not reproduced", keep the fix that the code reading points to,
  and do not report clean runs with the fix as proof of it
  (tanmatsu-descent2 NOTES.md "A fault inside the restart"; on the badge).
- Music by microphone needs the app to switch it off and on in a known
  rhythm (6 s each): the level then shows the rhythm (13 dB), whatever the
  room does. One recording with the music on against one with the app
  closed proved nothing: the room had become 20 dB louder in an hour, and
  the song's first bars were quiet and below 250 Hz. The digital peak of
  the samples that go into the mix, in the log, is a second proof for three
  lines of code (tanmatsu-hexen2 NOTES.md builds 4 and 5, `tools/m3.cfg`, 32703f1,
  not published; on the badge).
- A script waits for a state, not for a time, and it ends at the first state that
  does not come. A key pressed 1.8 s after the title's mark did nothing, because the title
  still took 1.4 s to build; the game went into its own demo, and 18 minutes of the slot
  were lost while each later step waited for a scene that could not come
  (annejan/tanmatsu-lba2 NOTES.md, slot 3; on the badge). The repair is a script word
  `need <scene>`, which goes to the script's end when the scene does not come (8d1fc12,
  `components/lba2/port/lp_script.c`; on the badge). Wait for lines that the port writes itself:
  a log that drops an engine's line after three times stopped Descent 3's script, which had
  run to its end on the PC (tanmatsu-descent3 NOTES.md, 2026-12-28; on the badge).
- Check the script's size on the card in a step of its own before the start. An app without
  its script stands in its menu, and looks the same as one that works or hangs: 4 minutes of a slot went
  that way (annejan/tanmatsu-lba2 1825fbd, NOTES.md, slot 4; on the badge).
- Before you reset a release build that looks hung, add up the script's waits at their limits.
  A release build prints nothing, so a silent console proves nothing: that same run
  was reset as a hang, and its record showed 60 pictures a second until the reset
  (tanmatsu-lba2 NOTES.md, slot 3; on the badge).
- Give a test build its own save folder at compile time (`TEST=1`), so that a run by script
  cannot touch the player's saves and settings (annejan/tanmatsu-lba2 f726b92, Makefile,
  `lp_tanmatsu.h`; on the badge). With its own slug and NVS namespace too it stands beside the store's app
  (annejan/tanmatsu-dosbox f242ab0, `make build TEST=1`, `test.dosbox`; on the badge). It proves nothing about an update (`port-game`,
  `references/release.md`, "An update"). And it is not enough when the test loads copies of the owner's states: a state
  can bring write permission with it. The Amiga's keeps each drive's write protection and its changed tracks, so one saved
  with disk writes on lets the port write into the disk image on the card. Refuse every write, delete and rename
  outside the test folder where files are opened (the linker's wrap of `fopen()`, `remove()` and `rename()`),
  and search for other ways, such as `open()` with `O_WRONLY` (tanmatsu-amiga d20128a,
  `components/port/rofiles.c`; read in the code, the effect not seen).
- To press a button with no finger, in a test build, send the BSP's own event to the queue of
  `bsp_input_get_queue()`. The app's whole path runs; only the button and its driver
  are left for a person. The power button's event opened ScummVM's menu 0.4 s later
  (tanmatsu-scummvm 74e7a40, `components/scummvm/port/autorun.cpp`; on the badge).
- To prove that the right voice line plays, record behind the app's mixer and compare
  with every entry of the voice file: the wrong entries are the control. The right one
  matched at 0.99, the best wrong one at 0.24, and a laptop's microphone under its
  closed lid still gave 0.33 to 0.36 against 0.07 at volume 100. Compare a second or more: a sound of 0.2 s
  matched a wrong place at 0.58 (tanmatsu-scummvm, NOTES.md, 2026-12-28, not
  published; on the badge).
- A test picture written to the card holds up every other read of it, streamed music too: 614 KB took
  about 1 s. Take sound and speed figures from the windows without a picture
  (tanmatsu-scummvm, NOTES.md, 2026-12-28, not published; on the badge). DOSBox's pictures of its menu took 1.2 to
  5.9 s each: measure first, then take the picture, and start a new window after it. Fetch the small record of the run
  before the pictures: it says if the run passed (annejan/tanmatsu-dosbox 83a9d58, `tools/badgetest`; on the badge).
  When the app streams from the card, write the picture in pieces of 8 KB. One `fwrite()` of 614 KB kept The
  Neverhood's mixer waiting for 0.7 to 0.84 s, the pieces for 87 ms at most, less than the 93 ms of sound that
  was ready. The picture itself then takes longer, 1.7 to 2.3 s where it took 1.1 s, so give the script's next
  step more time. Without streamed sound one call is better (skill `port-game`, `playtest.md`). Let the mixer count
  its late blocks during a picture apart from the others (tanmatsu-scummvm 3c57bbb,
  `components/scummvm/port/tanmatsu_graphics.cpp`, `saveShown()`, `tanmatsu_mixer.cpp`; on the badge).
- To time how fast a page shows, look from the press on and release the key later. A script that held the key for
  60 ms and then looked read 59 or 60 ms for every step (the same, `testplay.c`, the `t:` word; on the badge).
- A key script must ask the game for its keys, or read the settings on the
  card. A config from earlier had other keys, so a test of OpenJazz neither
  jumped nor fired, and nobody noticed (session's notes, 2026-12-27, not
  published; on the badge).
- Write each test picture to the card when it is taken. A crash loses all that
  wait for the end of the run. In a run that measures speed take one, at the
  end: the write lowers the drawn pictures a second for about a second
  (badgeteam/tanmatsu-c64 NOTES.md, 288b67e; on the badge).
- Without a card, test pictures can go to `/int`. An app has to mount it itself
  (`bsp_storage_mount(BSP_STORAGE_TYPE_INTERNAL, "/int")`, or
  `esp_vfs_fat_spiflash_mount_rw_wl()` on `locfd`) and must never let it format:
  the launcher's app records are there. Three pictures of 800x480, packed as runs,
  took 0.7 MB, and nine filled the partition. Delete the last run's files at the start
  (annejan/tanmatsu-unbroken 93b41ee, `main/main.c`, NOTES.md; on the badge).
- `console_read` with `until` is not a clock: it returned 28 s after the
  line it waited for, and once dropped lines in the middle. Time a phase by
  the app's own script and the host's `date`, and read the marks from the
  card's log afterwards (tanmatsu-hexen2, 2026-12-25; on the badge).
- A test script on the card whose events enter the port's own input queue,
  with one status line of the game's state after each step (window list,
  element counts, cash), tested window, scroll, build, save and load with
  nobody at the badge. Ask the engine where a button is (window class and
  widget number to a screen place) in place of fixed coordinates: the first
  guessed place lay under another window (annejan/tanmatsu-rct
  `components/openrct2/port/app/rct_script.c`, d352d8f; on
  the badge). In a menu that also follows the pointer, put the pointer in a corner
  first. On the PC it lay over ScummVM's list and chose the line to save; on the
  badge it lay elsewhere, Enter chose "Return" and nothing was saved. Look at the pictures before you say
  that saving works (tanmatsu-scummvm b516c36,
  `tools/testruns/lba-save.txt`; the fault on the badge, the new script on the PC
  only).
- A script that saves in an adventure must first end the scene: ScummVM refuses
  to save or load while a figure talks. End the talk with Esc for each line,
  wait, then save. The game's little idle scenes refuse it too, so on the PC the
  first save of Kyrandia 3's script missed about one time in three. Then look
  for the save file itself, not for the picture of the menu: two runs on the
  badge wrote none, once for the talk and once for a fault of the port
  (tanmatsu-scummvm d671ddc, `tools/testruns/kyra3.txt`,
  `saves.txt`; on the badge).
  "This game cannot be saved at this time" can also come from a switch, and then no other moment helps.
  ScummVM's Sierra engine has `gmm_save_enabled` off by default, and some games never save from that menu. Read
  the engine's `canSaveGameStateCurrently()` and all that it calls before you change the script's times
  (upstream's `engines/sci/metaengine.cpp` and `engine/features.cpp`, `canSaveFromGMM()`; on the badge Space
  Quest 5 refused with the switch off, tanmatsu-scummvm f44cd3a, and saved with it on,
  9f2dc53). A third cause, the place in the main loop, is in skill `port-game`, `symptoms/8-input.md`.
- Testing an installed game whose folder holds the owner's own files: copy
  the settings and pilot files aside with `fs_download` first, keep the
  script's trigger, results and pictures in another folder (`make build
  AUTORUN_DIR=/sd/<own folder>`), compare checksums after, and put back
  what changed (tanmatsu-descent 5a8fcb3; on the badge:
  the pilot files had the same md5 after three runs).
- An app that shows an error and waits for a key hangs a timed run. With
  the test trigger set, restart to the launcher instead (annejan/tanmatsu-grim d7ae643; on the badge: `badge_recover` was needed).
- A scripted jump at a fixed time can land inside the game's own start: on
  the badge the loading takes longer, 8 s were not enough, and Grim
  Fandango's start script put the hero back in the office. Wait for a state
  (the first set, the player's figure in it), not for seconds (annejan/tanmatsu-grim
  30c6d2d, `components/scummvm/port/grim_test.cpp`; the fault on the badge, the
  wait not yet). A key that comes too early can also crash the test itself: OpenJazz's
  never reached the level and then used a player that did not exist (session's notes, 2026-12-27; on
  the badge, the cause read from the log's order, not from registers).
- For a game with a long opening, make a saved game on the PC with a build of the same source, put
  it in the test's save folder and let the script load it. Space Quest 6 needs about a minute of clicks on
  a passing robot before the hero can walk. Test the new game apart, up to its first scene. If the script can
  only count seconds, give the first menu 25 s after the key that skips the opening: with the PC's 8 to 9 s
  three Sierra games still showed the logo on the badge and the first clicks were lost, with 24 to 26 s all
  three showed the menu (tanmatsu-scummvm f9f85e9, not published, session's `autorun-5.txt`, NOTES.md; on the
  badge).
- One script file can test many games: a section for each game, and an index
  on the card that moves on before a game starts. A crash then costs one
  game, not the run (tanmatsu-scummvm dbce3e5,
  `components/scummvm/port/autorun.cpp`; not run on the badge
  yet).
