# The playtester loop

The producer cannot see the panel, hear the speaker or press a key. One human
does that for every build, and that human's time and attention are the
scarcest resource of the port. This file covers the opening message, what
makes a build worth an upload, the test brief that goes with every build, how
to turn a one-line report into the next step, and what to do while the human
is away. Read it before the first message to the human and again before every
upload. The badge-link commands and the USB mode rule are in the base
`tanmatsu` skill. The queue between sessions is in this skill's reference on
sharing the badge.

The playtester of the six ports said afterwards that they were busy all the
time: reviewing changes and working out what to look at in each build. The
rules below exist to remove that work. The human plays. The producer manages.

## Open with defaults, not questions

Send one opening message while the scouts run. State a default for each topic
and ask only what the disk cannot answer. In all six sessions the human had to
volunteer these answers, mostly typed while the lead session was busy.

| Topic | Do first | Say | What it cost when nobody said it |
|---|---|---|---|
| Game data | Search the store folders on disk | "I found FILE, SIZE. I use that." | The human told 5 of 6 sessions where the game was installed. Duke3D had already found the file by search. |
| Game data, owned but not installed | Find which files and which edition the engine reads (`choosing.md`, step 8 and the edition row) | "Please install GAME from STORE. I need FILES from the EDITION edition." | Some shop editions are not the ones the engine reads: Shockolate needs the DOS CD data, and the `SW.GRP` in the root of the Shadow Warrior Redux release is changed (both READMEs). |
| Licence | Read the upstream licence file | "The port's own code takes the upstream engine's licence, with REUSE." | The human asked for REUSE in all 6 sessions. OpenLara changed its licence almost 5 hours in and made version 0.1.1 for it (tanmatsu-lara: b1bec55, fd6a19d). |
| Repository | Nothing | "Public repository once it plays. I push when you say so." | The human gave the same answer, unasked, in at least 5 sessions. Still wait for the human's word before the first push. |
| AppFS room | Run `appfs usage` and `appfs list` when the binary size is known | "The app needs N K, M K is free. I install it on the SD card, unless you want it in the app flash." | 4 of 6 first installs met a full app flash (the error is "Out of FLASH space"). The app flash holds 8128K and one of these ports takes about 1200K to 2000K. An app in `/sd/apps/<slug>` is copied into the app flash when it starts (`release.md`, "AppFS room"). |
| Data transfer | Nothing | "Can you mount the SD card on the PC? If not, I upload over the badge link." | 61 MB took 20 seconds on a mounted card. The estimate for the badge link was about 14 minutes, at 73 KB/s. Four measured uploads ran at about 60 to 73 KB/s (`storage-memory.md`). |

A model opening message:

```
Porting GAME on ENGINE. Defaults, tell me if one is wrong:
1. Data: I found FILE (SIZE) in your store folder and use that.
   (Not found: I did not find FILE. Please install GAME, EDITION
   edition. I need FILES.)
2. Licence: the engine's own (LICENCE), with REUSE.
3. Public repository once it plays. I push when you say so.
4. The app will need about N K of app flash. I install it on the SD
   card, so no other app has to go.
5. Game data goes on the SD card. A card mounted on the PC is fastest.
You hear from me again when there is a build worth playing.
```

Write every answer to the project's memory or notes file when it arrives. Each
of the six sessions lost its context to compaction 1 to 4 times, and a new
session must not ask again.

## What makes a build worth an upload

Every upload costs the human an exit from the game, a key press for USB mode
and a play session. It also holds the one badge for every other session.

1. **Batch.** One play session must answer several questions. Duke3D's code
   review gave 18 verified findings, and one build carried all the fixes.
2. **Review first.** Descent put its USB input build on the badge while the
   review was still running. The review then found 8 bugs, one of them memory
   corruption from the d-pad. A check of the fixes found 5 more, and a third
   round found 2 more. Descent said afterwards that it should have run the
   review before the first commit.
3. **Never send an untested idea when the host or a log can answer.** System
   Shock compared two faster maths functions with the originals on the PC
   before it uploaded (0 differences in 228 million cases, by its own
   count). Its debug build compared the hardware colour conversion with the
   CPU version and logged `0 of 307200 pixels differ`, so nobody had to
   compare pixels by eye
   (tanmatsu-shockolate: components/shockolate/port/sdl_video.c, 4997e4c).
   To copy the technique: in the debug build, convert one frame both ways
   into two buffers, count the pixels that differ, and log the count once.
4. **A measurement run is not a playtest. Say so.** "Nothing to judge: let it
   reach the menu, then switch to USB mode." Red Alert ran seven such runs in
   18 minutes while it profiled start-up.
5. **Never start the app after a failed build.** Twice within half an hour a
   Red Alert build failed and the start step ran anyway, so the human's test
   ran the old build. Chain the steps so that a failure stops them, and name
   the build (next section).
6. **Test the debug build first, the release build last.** A release build
   writes no log (tanmatsu-duke3d: main/main.c, `DUKE_RELEASE`; Makefile,
   `RELEASE`), so only the human's eyes can test it.
7. **A fix counts only when the human has played it.** Say "built, not
   played" until then.
8. **One real key press on its first screen before a person gets it.** Start
   the build as the person will: no test file, an empty save folder. A script
   goes around the keyboard, and so does `bsp_input_inject_event()`, which
   writes to the BSP's queue behind the task that reads the keys. Seven clean
   scripted runs of Jazz Jackrabbit 2 did not show that no key worked in its
   first menu (annejan/tanmatsu-jazz2 153fc12, NOTES.md, "The badge, slot 6:
   keys"; on the badge). You have no hands: when nobody pressed a key, write
   "no key was tried yet" in the brief, and make one press its first step.

Put a run-time switch in the build when two settings must be compared. OpenLara
put the resolution on F3 and a frame counter on F2 (tanmatsu-lara:
main/openlara_tanmatsu.cpp, `poll_input()`; 08983b7). The human gave both
frame rates in one reply, 4 minutes after the install.

## Send a test brief with every build

No build goes on the badge without a brief. At most six lines:

```
Build ID: what changed, in the player's words.
Expect: what is on the screen and in the speaker when it works.
Try: 1. ...  2. ...  3. ...
Not yet: what is known not to work, so nobody reports it again.
Crash: what the badge does, and the one thing to tell me.
After: how to hand the badge back. I fetch the log myself.
```

Filled in. This is System Shock's build `ef`, rewritten from the session's
own message into the template. The original had no Crash line. The one below
is added, and says what build ef did:

```
Build ef: same picture, should be faster. Saving and loading much faster.
Expect: picture exactly as before. Alt+F2 shows fps (last build: 21 to 30).
Try: 1. Play the first level for a minute. 2. Save once, load once.
Not yet: the ending movie may not fit in memory. No need to report it.
Crash: the badge may restart into the game. Tell me the last thing on screen.
After: launcher, purple diamond (USB mode). I fetch the log myself.
```

The original message also explained a DMA copy and two maths functions by
name. The playtester needs none of that to test. It belongs in the commit
message.

- **Build ID.** Log a build stamp at start and check it in the fetched log.
  OpenLara logs the compile date and time (tanmatsu-lara: main/main.cpp,
  `app_main()`), which changes only when that file is compiled again. ESP-IDF
  has `esp_app_get_elf_sha256()` for a stamp that differs for every binary.
  None of the six ports used it: check what it prints before you rely on it.
- **Expect.** State the unknown first on a first run: "This is the first time
  the engine itself runs." Then list the possible outcomes, so the human only
  has to pick one: the menu, a screen that stays on "Loading", a restart.
  If the data is on the card, the first boot runs with the data. Then the
  list also has the screen that says the data was not found, with its path.
  If no data is on the card yet, a boot without data is a measurement run,
  not a playtest (rule 4 above).
- **Reset state first.** After you change a default, delete the old save or config file over badgelink before the human tests. Descent's "no input" was an old pilot file with mouse and joystick off.
- **Try.** Two or three numbered actions with the keys to press. The first is
  one key on the first screen, when no real key was tried on this build. Give a
  time: "a minute" or "2 to 3 minutes".
- **Crash.** A crash must return to the launcher and leave a record on the
  SD card. Without that, tell the human how to leave a restart loop: hold
  the power button until the badge is off, switch it on, press the purple
  diamond. Descent and System Shock both needed this on their first run
  with game data.

## Read a short report

Reports are one line, typed fast. Do not ask the human to diagnose. Pair the
line with the log from the SD card. The cause comes from the log.

| Report | What the session did, without a question back | Time |
|---|---|---|
| "audio works . . it's not very loud" (Red Alert) | Read the BSP volume range. Raised the start volume to 100 and put the volume keys on 5 % steps (tanmatsu-redalert: components/vanillaconquer/port/audio.c, `audio_set_volume()`; wwkeyboard_tanmatsu.cpp, `Handle_Navigation()`; 12be5f5). | Built 1 minute later |
| "mouse look works . . but mouse shooting doesn't" (Duke3D) | Motion arrives, so USB and the driver work. Read the button path: without a config file no button has a function. Added defaults (tanmatsu-duke3d: components/duke3d/port/duke_engine_tanmatsu.c, `duke_tanmatsu_mouse_defaults()`; fcb608c). | Cause in 1 minute, confirmed by the human after 5 |
| "The intro's showed . . but then it crashed" (System Shock) | Fetched both logs. The crash record named the movie loader: it loaded a 14.4 MB movie and copied it, with 25 MB free. Replaced the loader (tanmatsu-shockolate: components/shockolate/port/movie_tanmatsu.c, `__wrap_AfilePrepareRes()`; 89cff77). | New build after 3 minutes |
| "I think we have a boot loop .. black screen (light) blue screen . . on repeat" (Descent) | Told the human how to leave the loop. Built a version in which a crash returns to the launcher and the record is flushed early. Read the record: an assert in `pthread_self` under PhysFS (tanmatsu-descent: components/physfs/physfs_platform_tanmatsu.c; 9c97524). | Cause in 6 minutes |
| "it sounds a bit . . pitchy possibly" (System Shock) | Rendered the music on the PC both ways and compared the spectra. The pitch was right. The new setting had more aliasing. Reported the numbers. | 1 minute |
| "taking out mouse (dongle) crashes" (Descent) | Asked for USB mode, read the crash record, found that the USB host shut down when the last device left (fix: tanmatsu-descent: components/badge_hid/src/badge_hid_host.c, `usb_lib_task()`; 2d835f8. That fix already ends the task only after NO_CLIENTS. OpenLara took it over in 655cd79 and Shadow Warrior in a90043f). | Fix on the badge after 5 minutes, "no crashes" after 8 |

How to read a line:

- **Split it into what works and what does not.** The part that works rules
  out most causes. "Mouse look works" clears the USB host, the HID driver and
  the event queue in three words.
- **Know which game a remark is about.** With several ports out, "F2 does
  nothing" about Tyrian reached the Redneck Rampage session, whose changelog
  and commit then named a fault that nobody had reported. Pass on the words
  with the app's name, and ask when they do not fit what the tests show
  (annejan/tanmatsu-rr NOTES.md, "F2 and F3 with the run key held").
- **Order words point into the log.** "Showed, but then crashed" means: read
  the last lines before the cut, and the crash record of the next start.
- **Quality words ask for a change or a measurement, not for a question.**
  "Not very loud", "pitchy" and "glitchy" cannot be made more exact by the
  human. Measure on the host, change the default, or give a key to adjust it.
- **Ask only what eyes alone know, as one question with options.** Duke3D on
  a report that the resolution setting did not work: the log showed that the
  game never asked for a new mode, so the question offered "Arrows do
  nothing", "Enter does nothing" and so on. Descent on a report that mouse
  and gamepad were "no fun": two option questions gave the cause in 1 minute
  (an old pilot file had mouse and joystick off).

## After every run

1. **Fetch the log yourself.** Never ask the human to describe what a log can
   tell: frame rate, free memory, the crash address, which file failed to
   open.
2. **Report numbers from the log, then what you did not check.** Duke3D after
   its third run: "Not checked by me, since I cannot see or hear the badge:
   right-channel sound fix, Fn+F counter, Fn key combos, power button saving
   settings."
3. **Say when you do not know why.** Duke3D: "Honest note: I did not find why
   it failed before. Nothing I changed targets that."
4. **Write in the README only what the human confirmed.** Shadow Warrior
   asked which add-on had run and wrote only that one down.
5. **Put a standing caveat in the README, once.** After System Shock
   repeated the same caveat, the human asked for it to go in the README once.

## Decide, do not ask

Do not ask the human to review code or to choose between technical options
that they did not ask about. Decide, say what you decided in one line that
the human can veto, and go on.

| Ask the human | Decide and report in one line |
|---|---|
| Which installed app leaves the badge | Which library, and where a patch lives |
| First push, release, pull request to the app repository | Buffer placement, build flags, build type |
| How it must feel, after they tried it: stick layout, speed against picture | Whether to keep a setting that does no harm |

Evidence: Descent put four technical questions in one form (which input
library, where the patches go, triggers as buttons or axes, defaults). The
human chose the option marked "Recommended" four times, 4 minutes later.
Descent also asked whether to keep a CPU frequency lock that showed no gain.
The human said to keep it, since it did no harm. When you have a recommendation,
take it.

## What the human must never have to do

| Task | Why it happened | Do this |
|---|---|---|
| Manage the queue between sessions | Sessions were unsure who held the badge, and the human had to say "it is free" | Ask the other sessions, not the human. See the reference on sharing the badge. |
| Report USB mode | About 50 of the human's messages in the six session logs said only that the badge was back in link mode | Watch `lsusb` for `16d0:0f9a` in a background loop. It shows link mode. It does not show that the badge is free. |
| Remember which build is on the badge | The old-build tests of Red Alert | Name the build in every brief. Say "installed, not started" when that is the state. |
| Repeat where the data is, or the licence | Answers typed while the lead was busy, then lost in a compaction | Write them down at once. |
| Decode a crash | A restart loop shows only a blue flash | A crash returns to the launcher and leaves a record. Read it yourself. |
| Review a diff | Status messages explained fixes in engineering terms and ended with "commit and push?" | Report in the player's words. The commit message holds the rest. |

## Things only hands can test

A log cannot answer these. Ask for each of them explicitly, once, in one
brief before the release. Do not hope that the human tries them by chance.

| Test | Why | Evidence |
|---|---|---|
| Unplug and plug a USB device during play | No log line exists until it crashes | The unplug crash showed up because Descent's brief asked the human to unplug the mouse while holding a button. Four code review rounds before that had missed it. The same bug sat in every copy of the shared HID component. |
| Quit to the launcher with a USB device plugged in | The crash comes after the game's last log line | The port cut the USB power under the running host at exit, and the host crashed. OpenLara found it (4c9d616); Descent took the fix in 198c234 and tested it on the badge. Descent's session: "The bugs that mattered most were the ones only the badge could show: unplug a mouse, quit with a pad in, and every review round had missed them." |
| Sound by ear: loudness, pitch, left and right, crackle | The log shows that samples leave, not how they sound | "not very loud", "pitchy" |
| Feel of the controls, on each device | The log shows events, not whether flying is fun | "mouse works perfectly .. so does left stick . . right stick does nothing" |
| Fades, glitches, tearing | The frame counter is fine while the picture is not | "bit glitchy on fadein" (Descent) |
| One whole level, with save, load and quit | Tests of 1 to 3 minutes cover start-up and the first rooms | The tanmatsu-duke3d README says: "only the first levels" |
| Power button during play | It must save the settings, and no log line proves that the player saw them come back | "power button saving settings" is on Duke3D's "not checked" list |

Duke3D's request before its release is a model: "play a level for a minute
with music on, click the mouse fast a few times, unplug and replug the mouse
dongle once, then quit." The quit at the end runs with the dongle in.

## When the human is away

- **Queue the next build.** Ask the other sessions for the badge first
  (`shared-badge.md`). Install the build, do not start it, hand back with
  `done`, and say so in the brief. A started app takes the badge out of USB
  mode for every session.
- **Run the reviews and the host tests.** They need no badge and no human.
- **Write the README, licence files, metadata and icon.** Duke3D wrote them
  and started its code review during a 10 minute data upload.
- **Run the unattended jobs, but let a test that needs the human go first.**
  Shadow Warrior gave way to System Shock: "its test needs you for 10
  minutes, my 20-minute upload needs nobody".
- **One notice for each background job.** A monitor that reported each large
  file of a data upload was "too chatty" and was replaced within a minute.
- **Greet the return with one message:** what is on the badge, the brief,
  and at most three lines on what was done meanwhile. No backlog of
  questions.
- **Absorb slips.** The human can forget the SD card too. A missing card or missing data must give a screen
  that names the expected path, not a crash (tanmatsu-shadowwarrior: main/main.c,
  `show_screen()` and `fatal_message()`, 11e5f4c).

## Unattended runs

A measuring run needs no hands when the build starts the game by itself and
leaves by itself. The route, the code for the app and the loop are in the
`tanmatsu` skill, `references/unattended.md`: a debug-only
`/sd/<app>/autorun.txt`, renamed before use; leave through the power
button's path to the launcher; `console_read` with `until` to wait for the
run's last line; `BADGELINK`; `fs_download`. What is specific to a port:

- **It found the cost on the first run.** tanmatsu-dosbox's first
  unattended run gave the profile that showed the scaler at 27% of the
  emulation thread: measure, change, measure again, with no human in the
  loop (2026-12-12, on the badge; tanmatsu-dosbox NOTES.md, build 3, not
  published; annejan/tanmatsu-dosbox `main/main.c`, the autorun block, and
  `components/dosbox/port/dbp_tanmatsu.cpp`, `dbp_tanmatsu_auto_leave()`,
  0591ef3).
  Portals has had scripted device tests over the console since September
  (annejan/tanmatsu-portals-grace `tools/testrun.py`, f2f14ff); no engine
  port had measured this way before.
- **The leave path does the fetching work.** It writes the profiler file
  (`tpk_profiler`) and syncs the SD log before
  `bsp_device_restart_to_launcher()`.
- **A game with an attract or demo mode plays itself.** Wolfenstein 3D and
  Commander Keen do. Quake III with `timedemo 1`, `demo four` and
  `nextdemo quit` in the command line is a benchmark that ends by itself:
  1260 frames, the same each run, 126 s at 10 fps. It takes 32 commands
  from its command line and drops the rest, `+quit` too
  (`MAX_CONSOLE_LINES`, `code/qcommon/common.c`): put a longer test in a
  .cfg file and `+exec` it (annejan/tanmatsu-quake3
  NOTES.md, from build 2; on the badge). A `wait` in that file holds back every later command,
  also the game's own `map_restart` at the end of the warm-up: the match stands
  still, and only the pictures show it. Put `set g_doWarmup 0` before the
  map (tanmatsu-quake3 def1caa, `tools/slot-ta/slot2.cfg`, not published; PC only). For a game without a demo, put key presses in the trigger
  file: tanmatsu-dosbox reads `<seconds> <key> [down|up]` lines after the
  first two (`components/dosbox/port/dbp_tanmatsu.cpp`,
  `dbp_tanmatsu_key_script()`, 0591ef3). Time the keys from the moment the
  game shows its menu, not from the first frame: Wolfenstein 3D loaded for
  about 7 s after the first poll, the early presses were lost, and the
  script ended in the sound options. Take a screenshot before and after
  each step ("shot" in that script), to see where the script went (build
  6, on the badge; NOTES.md, not published).
- **A step that blocks the main loop bunches the keys after it.** A
  screenshot written row by row took 5.7 s, and the key events due in that
  time reached the guest in one burst: press and release in one frame, and
  a game that reads the keyboard once a frame drops them. Write the
  screenshot in one call, send at most one key event per guest frame (60 ms
  there), and move the script clock on by the time a screenshot takes
  (tanmatsu-dosbox `components/t386/port/t386_tanmatsu.c`, 46e1eb8, `t386`
  branch; on the badge).
- **A release build that reads a test script loses its keys to a file that was left behind.** In POSTAL any `script.txt` with
  one word in it takes the keyboard, the mouse and the gamepad from the player. Delete the file before a person plays and say
  so in the README, or ask for a first line that no other file has (annejan/tanmatsu-postal v0.1.0 `pp_script_load()` in
  `components/postal/port/pp_script.c`; PC only).
- **A script shares the devices with whoever is near.** A menu script stood for two minutes at a question while a USB
  mouse was plugged in. Leave the real mouse and gamepad out while a script runs, and write in the record that one was
  used. Look for "HID" in the log before you look for a fault of timing (annejan/tanmatsu-magiccarpet v0.1.0, `script_usb()` in
  `components/magiccarpet/port/mc_script.cpp`; on the badge).
- **Let a script expect the thing that it is for.** One was to load a saved game from a main menu. Every place was
  empty, its click was lost, and the next key chose "Play game": a map came, as expected, and nobody noticed. Save in
  one run, load in the next, and compare something that a new game does not have (the same,
  `host/scripts/m2menusave.txt` and `m2menuload.txt`; on the badge).
  A page that a script did not expect is a fault as well: count it and fail. "Press Esc and go on" hid a page of Alone in
  the Dark that came back for ever, and it was put down to the script twice (annejan/tanmatsu-aitd v0.1.0,
  `components/aitd/patches/0008-found.patch`, `host/scripts/found.txt`; PC only). Count also what must happen: a script "through
  all levels" stayed in level 1, because its `level` did not end the level that ran, and only the number of "LEVEL ends"
  lines showed it (annejan/tanmatsu-avp v0.1.0 `components/avp/port/avp_script.c`; PC only).
- **Repeat a key until the page has gone.** A key sent once when a page opens can fall into the page's own first pause.
  One script failed four times on that (annejan/tanmatsu-aitd v0.1.0, `dismiss` in `components/aitd/port/ad_script.c`; on the
  badge).
- **Wait for the game's events, not for seconds, and give each wait a limit** that writes FAIL with the line and the last
  event, and ends the app. With `wait play`, `wait menu` and counted pictures one script served POSTAL's 45 levels
  at any speed (annejan/tanmatsu-postal v0.1.0 `components/postal/port/pp_script.c`; PC only). For an engine that you do not
  know, wait until the game opens a named file or shows its pointer: both are hooks in the port's own layer
  (tanmatsu-scummvm `port/autorun.cpp`, eec31e0, not published; PC only). Sierra's SCI32 draws the pointer itself, so there only
  the wait for a file ends (b172518, `tools/testruns/phantas.txt`; on the badge). Log the file that is opened, not the start of the
  player: a game can go on to its next film inside the running one, as LucasArts' INSANE does.
  A page that waits for a button shows no new pictures, so a script that counts pictures hangs there, and the port's menu stays
  on the panel after it closes. Send the game an event "show the last picture again" (tanmatsu-heartofdarkness 925cd25,
  `HDP_SHOW` in `port/hd_tanmatsu.c`, not published; PC only).
- **Give the script a word that ends the level.** Going on to the next level is then a test of seconds (`next` in the same
  port's `hd_script.h`; two level changes on the badge).
- **A leak shows where the player fails again and again.** Give a random run many tries at each start point, with everything on that a
  player has on, films too, and compare the free PSRAM within one level, not only from level to level: two equal steps down are a leak.
  Heart of Darkness lost 828,440 bytes at each new try of one screen, because a film that was loaded already was loaded again. Nine levels
  in a row had looked clean in the summary. To prove the repair, show that the cause came again: the film's reads from the card at seven new
  tries, with the same free PSRAM each time (tanmatsu-heartofdarkness d425199, a40fb27, NOTES.md; on the badge, not published).
- **The task that plays the script needs a priority above the drawing.** In Jazz Jackrabbit 2 it had 3 on core 1, where the drawing (5), the
  music and the mixer took 96% of the time: the script stood still at its first picture, while the game ran on at 37 pictures a second
  and the stall detector stayed quiet, because the game gave the sign of life. Priority 7 was enough; such a task sleeps nearly always.
  The sign in the log is a line that stands after younger ones (annejan/tanmatsu-jazz2, NOTES.md of 0.1.1, not published; on the badge).
- **"The release build still runs after 45 s" proves nothing: an error screen runs too.** Elite Force stood on one, and the check passed it.
  Count the pictures instead: read the `presented` counter of `tpk_display` twice over JTAG, 4 s apart
  (`scripts/p4-draws.sh <ELF>` of the `tanmatsu` skill; each look halts the chip for some ms). Look when the game is past its loading: Descent 3
  shows no new picture for seconds at 45 s and has its menu at 49 s (on the badge, 2027-01-01).
- **Look up the game's picture size before you write clicks.** Phantasmagoria draws 630x450, shown 1.0625 times, and
  clicks near an edge missed (tanmatsu-scummvm b172518, NOTES.md, not published; on the badge).
- **Compare two settings by one saved game**, loaded in both runs, with a settings folder for each. A battle made by typed
  cheats is another one each time. The two fights still drift apart, so compare lines with equal numbers of units
  (annejan/tanmatsu-bytetactics v0.1.5, NOTES.md, "Build 7 on the badge"; on the badge).
- **An SD install is a trap here.** `app_start` starts the AppFS copy, and
  the launcher copies the card's build over it only when it starts the app
  itself, with its reinstall-on-mismatch setting on (off by default) and a
  different `revision` or size (Nicolai-Electronics/tanmatsu-launcher
  `main/menu/apps.c:491-511`, `main/appfs_settings.h:7`, 3ceac92). A
  `revision` bump alone does not help: the launcher drops a cached copy
  whose `revision` differs only in its own app repository install
  (`main/app_management.c:363-385`), which a badgelink upload to the card
  does not run. Use `appfs_install` for every build. `[Mismatch]` on the
  menu does not say which build runs: with build A in AppFS and build B
  only on the card, a start from the menu showed it and ran A, two rounds
  in a row (the ELF hash in the log; tanmatsu-dosbox, 2026-12-12, on the
  badge).
- **A copy on the card undoes `appfs_install`.** With that setting on, the
  launcher shows `[Mismatch]` when the AppFS size differs from the file in
  `/sd/apps/<slug>/`, also at the same `revision`, and on the next start
  from its menu it copies the card's old binary over the new install
  (`main/menu/apps.c:86-92,485-508`). The setting was on, on the shared
  badge: the human saw it with tanmatsu-dosbox and tanmatsu-c64, and
  tanmatsu-dethrace ran an old app in a bench series (2026-12-12, on the
  badge). `appfs_install` now looks for you: it warns when the card's binary (the
  `executable` of the card's `metadata.json`, not an asset `.bin`) has
  another size, and with `update_card_copy: true` it uploads the same
  build there too (name `/sd/apps/<slug>` in the claim's `sd_folders`).
  Or have no copy on the card, or give the test build a slug of its own. The Amiga app was installed as revision 28, and
  later AppFS held 27 again (2026-12-30, on the badge; this cause is likely, not proven). To check the card's copy by hand, compare
  sizes with `fs stat` and read small files back: BadgeLink has no checksum for files on the card
  (badgeteam/esp32-component-badgelink 3e3e695, `badgelink_fs.c`, where the call of `badgelink_fs_crc32()` is commented out).
- **Watch the run to the launcher's own boot**, not to the app's last
  line (`until` on the launcher's `Project name:` line). A read that
  stopped at "time is up" hid an `abort()` on every quit of one build
  (annejan/tanmatsu-doom NOTES.md, build 10; on the badge). And
  use one `console_read` long enough for the whole run: between two calls
  the lines are lost.
- **Keys with nobody there.** `bsp_input_inject_event()` and a key script
  on the card test a picker, menus, the volume keys and the power button
  in a debug build (annejan/tanmatsu-doom `main/key_script.c`, f894484;
  on the badge).
- **A script of keys and clicks runs in the game task's input pump, not in
  a helper task.** A helper task that called the engine's load functions
  crashed in the C library's locks; one that only sent a key overflowed
  its 4096-byte stack ("Stack protection fault"). A table of timed steps
  that the pump works through reached Dune II's house selection with no
  crash. Mouse buttons go the way the port's own mouse code sends them
  (annejan/tanmatsu-OpenDUNE `components/opendune/port/input_tanmatsu.c`, 7c6611c,
  36bf44c and 0c61e87; on the badge).
- **Save and load twice in the same level, after shooting at the walls.**
  One save and one load pass where the second load hangs
  (`symptoms/4-hangs.md`; annejan/tanmatsu-halflife patch 0056).
- **Prove a new rule for when the player may save with every save that it allows.** Let the PC build save by
  itself every few seconds wherever the rule says yes, then load each save in a new process and compare the
  pictures. Start in the title menu, not in the first level. Ten Sierra games gave 6 to 22 saves each, and the
  only bad ones came from the title menu of King's Quest VII: they end in a script error at the load
  (tanmatsu-scummvm f44cd3a, `components/scummvm/port/sci_saving.inc`, NOTES.md (not published); PC only).
- **Test saving in several levels, the largest too.** Descent 3 saved in levels 1
  and 6 and crashed in 8 and 10, each time (`storage-memory.md`, "fwrite() fills
  the buffer, then fputc()"; annejan/tanmatsu-descent3 ff6fbc2, NOTES.md;
  on the badge).
- **A test run must take its settings off the card again.** Dune II's
  mission run wrote `debug_skip_dialogs = 1` to the game's settings file,
  which the release build reads too, so the human would have played without
  the Mentat dialogs (annejan/tanmatsu-opendune f4a8248).
  It spoils the next measurement as well: a tour for Return to Castle Wolfenstein switched the light of shots
  off for one part and never on again, and the engine keeps that setting in `wolfconfig.cfg`, so the next build
  would start without it. In an id Tech 3 engine take `CVAR_ARCHIVE` off each setting that a script changes, and
  delete the old file once: a `seta` line in it sets the value and the flag again (annejan/tanmatsu-rtcw v0.1.0,
  `r_dynamiclight` in `patches/engine.patch`; read in the code, the card's file was not looked at).
- **Many test files cost more than the test, and the app must take them away.**
  500 empty files took the app 69 s to make (139 ms each) and 24 s to remove (48 ms each).
  `badgelink.sh fs delete` takes one file at a time, at half a second each
  (`storage-memory.md`, "A switch file on the card"). So let the test remove them
  at the end of its last job (annejan/tanmatsu-picodrive 41fab53, `make_many()` and `clear_many()`
  in `main/main.c`; on the badge).
- **Test a first start without touching the owner's folder.** A build option
  names another player folder: `GAME_FOLDER=/openttd-test` gave a first start
  with no folder while `/sd/openttd` held the owner's games. CI checks that
  the release does not hold that name (annejan/tanmatsu-openttd 3cc71a3,
  `Makefile`, `.github/workflows/build.yml`; run 9, on the badge).
  Without a card reader, `badgelink.sh fs mv` puts a folder aside and brings it
  back (it moves a whole one: annejan/tanmatsu-themehospital NOTES.md, 2888174; on
  the badge); the MCP tools have no rename and no delete. Or a debug build
  does it: a file `fresh.txt` gives the folders and caches that the app made
  another name (`*.wasN`), and `restore.txt` brings them back. Build the way back
  before you use the first (annejan/tanmatsu-rct 4d501f7, `test_fresh_card()` and
  `test_restore_card()` in `port/app/rct_app.c`; the first ran on the
  badge, the second not yet).
- **Start once from the files that the README names, and nothing else.** A test
  pack had put ScummVM's `grim-patch.lab` on the card. The engine needs it and
  it is not part of the game, so a release would have failed at the owner's
  first start; the release build now brings it (annejan/tanmatsu-grim a34bd44,
  NOTES.md, round 8; PC only).
- **And start once with an expansion's files beside the game's.** They can switch on
  a menu entry that the port cannot serve. Quake III shows TEAM ARENA as soon as
  `missionpack` has a pak file, and the released 0.2.1 ends there
  (tanmatsu-quake3 8742632, `patches/0027-team-arena-is-not-a-mod-of-this-app.patch`,
  not published; PC only). Red Alert had the same with `EXPAND2.MIX`
  (`symptoms/3-crash-at-load.md`). The game's own menu can have such a row too: Descent 1 and 2 link lwIP and never
  start it, so the first socket behind Multiplayer ends in lwIP's assert 'Invalid mbox'. Take the row
  out at configure time (annejan/tanmatsu-descent2 54303d7, `components/dxx/CMakeLists.txt`; read in the code).
- **No hands does not mean no human.** Keep the claim for the whole series.
  When the human is away, all badge work stops (`shared-badge.md`, rule 3).
- **Run the script with the sound on, at a set volume, when a person is
  near.** They can judge picture and sound in passing, without playing. Two
  short messages during a two-minute run of PicoDrive settled what the
  microphone and a black camera picture could not. Write down the build and
  what the check does not cover: keys, pad, menu and play by hand
  (annejan/tanmatsu-picodrive NOTES.md, "A person's check"; on the badge).
- **A free camera in a set made for fixed shots needs a scan from everywhere
  the eye can be, in every direction it can turn, the zenith too.**
  PonyCamp's flight was checked with 42,000 random pictures (never inside
  anything) and 5,640 views from the fence's ring (no black). Straight up
  there was still a hole, "a weird pacman in the sky" (the human, at the
  badge): the scan did not look up, and the hole holds old tiles, not
  black. Look up now stops at 0.76 rad (annejan/ponycamp-demo-2027 `src/camp.c`,
  b0833da; on the badge).
- **Write the runner before the first boot, with the host test's own words.**
  Julius' debug build reads the same script words as its headless host
  build (wait, click, key, mem, quit) from `autorun.txt`, renamed first.
  The first boot was then a measurement with nobody at the badge: 30
  frames a second and 6.5 MB free in the city were known 3 minutes after
  the install (annejan/tanmatsu-julius `components/julius/port/jl_autorun.c`,
  e12058d; build 1, on the badge).
- **Play the badge's script on the PC first, against the real menu code.** The same line of key
  steps goes through the BSP's input structures, with a stand-in for the machine; it
  prints what the menu asked for and writes its pictures. Two scripts of 60 and 70 steps
  then did on the badge what the replay had said, row for row (tanmatsu-amiga 81a5635,
  `replay()` in `hosttest/amenutest.c`; on the badge).
  A run with no result is first a question about the script. Two of Descent's ended early and looked like
  a crash in save and load. On the PC the same script, one press short for three title cards, walked into
  Multiplayer: with a first wait of 7 s or less it never saved, with 9 s or more it did
  (tanmatsu-descent session, 2026-12-28; that this ended the badge runs is likely, not proved).
- **Let a script choose a menu row by its name, not by its place.** A saved game of an earlier run puts "Continue"
  on top of the first menu, and a script that pressed Enter for "New game" then loaded the old one: two lines of a
  badge run said "BAD" with nothing wrong in the build. Let the script fail when the name is not there
  (annejan/tanmatsu-rtcw v0.1.0, `choose` in `components/engine/port/ef_tour.c`, `rt_ui_choose()` in `rt_ui.c`;
  the false lines on the badge).
- **A script needs a way out of every screen it can end on, the error window too.** Team
  Arena's match failed, the app went back to its menu, and only `badge_recover` ended it
  (tanmatsu-quake3 5c82e22, NOTES.md, not published; on the badge).
- **A test at night needs a build that starts silent.** An app that starts at volume 100 is
  loud before a script can turn it down. Give the test build volume 0 and a save folder of
  its own (annejan/tanmatsu-pinball 45bb7b7, `TEST=1` in the Makefile, branch `illusions`; on
  the badge). Look for it before the slot, in every path that starts the app. A debug build
  that reads a volume file says nothing about the release build: Quake III's release does not
  read it and starts at 100 (tanmatsu-quake3 3c530f7, NOTES.md, not published; read in the code).
- **A silent run may measure a game without its mixer.** At volume 0 Return to Castle Wolfenstein's sound task stood
  still, so four builds were measured with nothing mixed and no sound read from the card. Let a script mix as in play, and
  log how far ahead the mixer was and how many blocks came too late: none of 3,680, at medians from 11 to 28
  pictures a second (annejan/tanmatsu-rtcw v0.1.0, `fill()` and `ef_sound_report()` in `components/engine/port/ef_snd.c`;
  on the badge).
- **Put the volume back as the last step, and read it back.** A run at volume 0 leaves 0 in
  the app's settings on the card, and the owner hears nothing the next morning
  (annejan/tanmatsu-picodrive c1d3515, NOTES.md; on the badge).
- **A stack figure that the app logs anyway answers "does the new menu need more stack".**
  Read it before the first menu and after the deepest page: 3796 of 8192 bytes left both
  times (the same Amiga build, `stk_keys` in its figures line; on the badge).
- State that a mission leaves behind can crash the next one: a held fire
  key did in Dark Forces. Script it: abort and finish a mission with the
  fire key down, and open the menu in the very first turn (tanmatsu-darkforces
  `tools/host/scripts/abort_firing.txt`, 14dddba; PC only).
- Play a second game after each way out of the first: a flag that the way out
  does not clear stays set. In Rise of the Triad the answer Y to "Do you want to
  end this game?" in Comm-bat ends the game and leaves `quitactive` set, and the
  pause key asks for it in every game (`rt_main.c`; read in the code). The port
  clears it with the answer, and a script ends a Comm-bat game and then starts
  and walks a normal one (annejan/tanmatsu-rott 5d643fa,
  `components/rott/patches.cmake`, `tests/rest.txt`; PC only).
- A test run must not use the player's own saves: give it its own
  folder. A tour wrote 26 saved games into the human's player, because
  the engine takes the last player (annejan/tanmatsu-jediknight
  `jkp_config.players`, 6935ca4; on the badge). One line in
  the test's own file can name the folder: `D3_USER=<folder>`, read where the engine
  asks for it (annejan/tanmatsu-descent3 30c90d0, `SDL_GetPrefPath()` in `d3_stubs.cpp`;
  on the badge).
- A script that waits a number of pictures runs at another speed on the
  badge: a wait of 110 pictures was 3.6 s on the PC and 2.7 s there.
  Wait by the clock (annejan/tanmatsu-jediknight NOTES.md, 5127d00; on the badge).
  By the clock, several lines can fall in one picture: a screenshot took longer than the time between the lines, so a
  key went down and up and the check ran before the menu had seen it, a false alarm. Stop the script's clock while a
  picture is written, and let two pictures pass after each key (annejan/tanmatsu-rtcw v0.1.0, `settle` in
  `components/engine/port/ef_tour.c`, NOTES.md; on the badge).
- **Let a script wait for the state that it needs, not for a time.** A scene at the start of a level took the player's
  gun away after the script had chosen it, later on the badge than on the PC. All fights of that run were without a shot,
  and its rates could not be compared with the next build's. Now the script ends scenes, and asks for the gun until the
  player holds it (annejan/tanmatsu-rtcw v0.1.0, `skip` and `weapon` in `components/engine/port/ef_tour.c`; on
  the badge).
- A test that quits after a number of turns stops a film early: a film's
  turns are 5 ms and a level's 30 ms (annejan/tanmatsu-jediknight NOTES.md, df908e9; on the badge).
- A script file on the card with the same format as the host build (move,
  click, key, text, shot, quit) brought a whole port up with nobody at the
  badge. The app must then leave by itself on an error, not wait for a key
  (annejan/tanmatsu-syndicate `components/freesynd/port/fs_script.h`, 45318c5;
  on the badge).
