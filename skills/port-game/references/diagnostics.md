# Diagnostics: logs, crashes and measurement

This file covers how the producer learns what happened on the badge: the SD
log, the crash record, the stall detector, the profiler, the frame-time line
and tests on the host. Read it before the first build, because most of it
belongs in that build. Read it again when the playtester reports something
with no clear cause.

Never run esptool, `make flash` or `idf.py flash` on any `ttyACM` of a
connected badge. On the C6, the reset takes the radio down, and the running
badge with it. On the P4's console, `idf.py flash` writes over the
bootloader and the launcher in `ota_0`, and badgelink goes with them.

The producer cannot see the panel. It has the P4's serial console over
USB-C while the app runs, unless the app takes the USB port as a host or as
a device. The SD log is what survives a crash, and a playtest away from the
PC. Before it starts an app, the launcher puts USB in debug mode (since
ce03dec, v0.0.6) and turns the radio off (since bee651d, v0.1.3)
(Nicolai-Electronics/tanmatsu-launcher `main/menu/apps.c`,
`prepare_device_for_app_launch()`). The P4's console is then a 303a:1001
device. The C6 adds a second 303a:1001 device when the app turns the radio
on. Only the serial number tells the two apart, and a reset of the C6's
port takes the badge down: see the base skill `tanmatsu`. Serial debugging
over USB-C is welcome: name the P4's tty with `tools/p4port.sh`
(annejan/tanmatsu-portals-grace) and read it with
`idf.py -p <tty> monitor --no-reset` or `p4console.py`, or with the
tanmatsu-skills MCP server's `console_find` and `console_read`. Only
writing a chip over serial is forbidden. The P4's console goes away when
the app makes the USB port a host for a gamepad or a drive
(badgeteam/tanmatsu-c64 `CLAUDE.md:131-134`, 5ef8625), and when the app
makes it a USB device (base skill `tanmatsu`, `references/serial.md`,
"When the console goes away"). JTAG runs over the same cable
(`serial.md`, "JTAG over USB-C"). For Portals, a GraceLoader app, it has sent nothing
(annejan/tanmatsu-portals-grace `README.md:234-236`). Then, and after a
crash or a playtest away from the PC, a file on the SD card and the
playtester's words are all the producer gets.

Citations give repository, path and symbol, and a commit for a fix.
"Published" means on the default branch of the public repository on
2026-12-07. "Minute N" counts from the first prompt of that port. Not in this
file: SD read speed and memory (`storage-memory.md`), the test brief for the
playtester (`playtest.md`), the release build (`release.md`).

## Put these in the first build

| Piece | Reason | Start from | State |
|---|---|---|---|
| "Game data not found" screen | Proves boot, BSP start, SD mount, blit and text rotation with no game code and no data on the card. It was the first thing on the panel for Red Alert (minute 27) and OpenLara (minute 30). It draws with pax-gfx, so it does not prove the engine's own present path. | tanmatsu-shadowwarrior: `main/main.c`, `show_screen()`, `fatal_message()`, `mount_sd_card()` | Published. The copies in tanmatsu-redalert and tanmatsu-shockolate close on a key release: do not take those. |
| SD log | The only record of a run. | tanmatsu-duke3d: `components/duke3d/port/sdlog.c` (fcb608c) | Published. Change its fsync rule: see "The SD log". |
| Heartbeat and failed-allocation line | Shows that the game task lives, and memory running out before the crash. | tanmatsu-fallout: `components/fallout_port/port/fo_tanmatsu.cpp`, `heartbeat_task()`, `alloc_failed()` (a2c5c46). Not Duke3D's `heartbeat_task()`: it logs the largest block (see "Log a heartbeat every 2 s" below). | Published. |
| Crash record that ends in the launcher | A crash at start-up loops without it, and badgelink cannot reach a badge that loops. | tanmatsu-descent: `components/dxx/port/crashlog.c` and `main/main.c`, `app_main()` (3162f4d). Smallest: tanmatsu-lara: `main/crash.c` (added in 80ae15e; take it at 4c9d616). | Published. Descent compiles it out of release builds. OpenLara has it in every build. |
| Exit that ends in the launcher | The log can only be fetched from the launcher. | tanmatsu-duke3d: `components/duke3d/port/duke_tanmatsu.c`, `__wrap_exit()`, `duke_tanmatsu_quit()` | Published. |
| Build stamp in the log | Ties a log to a binary. | None of the six has a good one. tanmatsu-supaplex, a seventh port: `components/opensupaplex/port/sp_tanmatsu.c`, `sp_tanmatsu_start()` (0e458a6). Portals too: see "Build stamp". | Published in tanmatsu-supaplex only. |
| Keyboard task raised, and its time logged once a second | Without it a game that fills both cores gets no key. The log proves it with nobody there. | annejan/tanmatsu-jazz2: `components/jazz2/port/j2_input.c`, `raise_readers()`, `log_input()` (f7fdcd0). Why: `input.md`, "A game that fills both cores gets no keys". | Published. |
| Frame-time line every 5 s | Says which part of a frame to work on. | tanmatsu-descent: `components/dxx/port/sdl12_video.c`, `SDL_Flip()` | Published. |

## The SD log

- **A log call only copies the line into a ring buffer. A task of its own
  writes to the card.** A task can log from inside FatFS: the SD driver
  reports a retry, or an allocation fails. That task holds the volume lock,
  and a write to the same card from it waits until FatFS gives up
  (`CONFIG_FATFS_TIMEOUT_MS=10000`: 10 seconds). Red Alert hung at a loading
  screen for this reason. Fix: tanmatsu-redalert:
  `components/vanillaconquer/port/sdlog.c`, `sdlog_vprintf()` and
  `writer_task()` (1d1ff4c). The ring is 32 KB of PSRAM. The file gets a count
  of the lines that did not fit.
- **Start it only when logging is compiled in**: `if (disk && CONFIG_LOG_MAXIMUM_LEVEL > 0)`. A release build
  otherwise leaves a folder with empty log files on the player's card (annejan/tanmatsu-brings-fire-back v1.0.0,
  `main/main.c`, `app_main()`; from the code).
- **fsync on a timer.** FatFS writes the file size to the directory only on
  fsync or close. After a crash, a log that was not synced is 0 bytes long.
  The duke3d copy syncs only after a warning, an
  error or `sdlog_sync()`. Its debug heartbeat calls `sdlog_sync()` every 2 s,
  which hides the gap. A build without that heartbeat loses INFO lines.
  Better rule: set a flag `unsynced` after each write, and fsync when
  `unsynced && (sync || stopping || 2 s passed since the last fsync)`. That
  form is in tanmatsu-redalert: `components/vanillaconquer/port/sdlog.c`,
  `writer_task()` (60c5825). Take that copy, or take the duke3d copy and
  change the end of its writer loop to this:

  ```c
  if (wrote) {
      fflush(log_file);
      unsynced = true;   /* declared before the loop: bool unsynced = false; */
  }
  TickType_t now = xTaskGetTickCount();
  if (unsynced && (sync || stopping || now - last_sync >= pdMS_TO_TICKS(2000))) {
      fsync(fileno(log_file));
      last_sync = now;
      unsynced  = false;
  }
  ```

  The writer must wake at least once a second (`ulTaskNotifyTake()` with a
  1000 ms timeout), or the timer branch never runs. tanmatsu-lara:
  `main/sdlog.c`, `writer_task()` (80ae15e) is published but does not use the
  better rule. It fsyncs on the timer only when it writes, so INFO lines from
  the last 2 s before a quiet period stay unsynced. It also has no lock and no
  `sdlog_flush()`.
- **Flush by hand during start-up.** A crash can come before the writer task
  runs. Descent's first upload crashed before the writer task ran, and
  `log.txt`, `log.old.txt` and `stderr.txt` were all 0 bytes. Call `sdlog_flush()` after the crash report and before the engine
  starts: tanmatsu-descent: `main/main.c`, `app_main()`. Do not call it from
  code that may hold the card's lock.
- **Keep the console the hook saw at the start.** If the app later points
  `stdout` at a file on the card, `vprintf()` in the hook writes to the card
  after all (tanmatsu-duke3d: `sdlog.c`, `sdlog_vprintf()`, `console`).
- **`std::cout` does not follow.** It keeps the stream that `stdout` had at
  start-up, so the file on the card stays empty. Send a C++ engine's log
  through `ESP_LOG` (annejan/tanmatsu-gta, engine `rwengine/src/core/Logger.cpp`,
  build 9; the empty file was seen on the badge).
- **Sync the engine's own files too.** A `stdout.txt` that nobody closes is
  0 bytes after an exit or a crash. Let the heartbeat fsync it
  (tanmatsu-duke3d: `duke_tanmatsu.c`, `game_messages_sync()`). With picolibc,
  `freopen()` on `stderr` does not take: assign `stderr = fopen(...)`
  (tanmatsu-descent: `main/main.c`, `app_main()`).
  A `fflush()` before `esp_restart()` is not enough. ScummVM's test builds did only that, so all 44 files with
  the engines' warnings came back empty, and with them the load times that a badge run was made for
  (annejan/tanmatsu-scummvm v0.9.1, `tanmatsu_back_to_launcher()` in `components/scummvm/port/tanmatsu_system.cpp`;
  on the badge, not repaired yet). Before the run, check that a new log line reaches the log that you will read.
- **Log a heartbeat every 2 s.** One line: internal RAM free, PSRAM free
  (`heap_caps_get_free_size()`), game stack left. Log each failed
  allocation through `heap_caps_register_failed_alloc_callback()`.
  **Never call `heap_caps_get_largest_free_block()` in it**, nor
  `heap_caps_get_info()`, `heap_caps_print_heap_info()` or
  `heap_caps_check_integrity()`: each walks every heap block under the heap
  lock with interrupts off. In Fallout, with thousands of small blocks, one
  walk took 15 to 27 ms, and the panel blinked light blue (`symptoms/5-picture.md`). Older ports log the largest block and did not blink because
  their heaps have few, large blocks; they are at risk all the same
  (tanmatsu-fallout `components/fallout_port/port/fo_tanmatsu.cpp:195-217`,
  `heartbeat_task()`, a2c5c46; NOTES.md builds 3 to 15; on the badge). Take
  the largest block once, at a moment you choose, if you need it. The
  failed-allocation callback is that moment: Fallout's `alloc_failed()`
  still logs the largest block of both heaps (`fo_tanmatsu.cpp:150-168`,
  a2c5c46). It runs only when an allocation fails, and logs at most 5 lines
  a second, so a burst of failures walks the heaps at most 10 times a
  second. tanmatsu-snes kept the same walk in its callback (a394517, commit
  message: "The calls left run once, when an allocation fails"). An engine
  that fails mallocs on purpose, as System Shock does at start, makes those
  walks often: log free sizes only there.
- **Start the clock of a counter per second when the heartbeat starts.** A "last
  time" that begins at 0 counts from the start of the badge, and the first line
  is then too low: 20,001 sound frames a second where the next lines had 44,053
  to 44,137. With the time set just before `tpk_heartbeat_set_extra()` the first
  line said 42,751 (annejan/tanmatsu-hocus 8cb61df, `last_extra_us` in
  `components/hocus/port/hp_tanmatsu.c`; on the badge).
- **A long log line is whole on the card from port kit a015847 on**: up to 1023 characters; a longer
  one ends in ` [cut]` and keeps its line end (`components/tpk_sdlog/src/tpk_sdlog.c`, `queue_line()`).
  An older kit cuts at 255 and takes the line end too, so the next line is glued on and looks lost
  (tanmatsu-dosbox NOTES.md, build 2, not published; annejan/tanmatsu-rct ce5124d,
  `port/app/rct_app.c`; both on the badge). With such a pin, split long lines.
  The kit's heartbeat line has 400 bytes, also in 3c4b4d4, and drops the rest without a word:
  keep `set_extra` under 200 bytes, and read one real line before a long run
  (annejan/tanmatsu-lba2 2f1f811, NOTES.md; on the badge).
- **Read the log on the card before the console's text.** The console lost 20 of the 856 lines of one run, several of
  them during loads, and the error that explained the stop was one of them. Send an error to both and flush the
  log at once, and let a run by script repeat its last error in its last line (annejan/tanmatsu-rtcw v0.1.0,
  `ef_error_note()` and `ef_tour_end()` in `components/engine/port/ef_tour.c`; the lost lines on the badge).
- **Put the free PSRAM on every engine log line while a load runs out of
  memory.** A heartbeat every 2 s shows only that the load used it all.
  `heap_caps_get_free_size()` and `heap_caps_get_minimum_free_size()` read
  counters and walk nothing, so they can go on each line. Commander Keen 5's
  load ended in a NULL surface; with "cg: <line> [PSRAM n free, lowest n]"
  one run showed the graphics step taking 16.5 MB (tanmatsu-keen
  `components/commandergenius/port/keen_tanmatsu.cpp:161-165`,
  `keen_cg_note()`, and the `GsLogging.cpp` patch in
  `components/commandergenius/CMakeLists.txt`, 9364174; NOTES.md build 4; on
  the badge). The cause is in `storage-memory.md`, "Symptom, cause, fix".
- **Count failed allocations; let the heartbeat log them.** The callback
  runs on the stack of whatever task asked, which may be a small one, so
  Keen's only counts and keeps the size, caps and caller of the last one
  under a spinlock; the heartbeat logs "n allocations failed; the last: …"
  and resets the count (tanmatsu-keen
  `components/commandergenius/port/keen_tanmatsu.cpp:140-178`,
  `alloc_failed()`, `log_alloc_failure()`, 9364174). It showed hundreds of
  failed 3,022,856-byte allocations a second in a Keen 5 level, with no
  crash and nothing on screen: `GsTilemap::drawTileBlended()` copied the
  whole tile sheet to change its alpha, and tried again for every tile
  (NOTES.md builds 8 and 9; on the badge).
- **Give a release build a record of rare events.** It has no log, so a key or
  a pad that does nothing leaves no trace. `tpk_sdlog_printf()` writes in
  every build: Redneck Rampage notes for each function key what the keyboard
  sent and what the game did with it (annejan/tanmatsu-rr
  `components/rednukem/port/rn_input.c`, `rn_layer.cpp`, 259048e). Tyrian
  writes the state of the USB port to `usb.txt` at each change, at most 60
  lines; `usb_host_lib_info()` also counts devices that the HID driver does
  not report, such as a pad in XInput mode (annejan/tanmatsu-tyrian
  `components/tyrian/port/usb_mouse.c`, 2220cfb). Both tested on the PC only.
- **Silence a component that floods the log.**
  `esp_log_level_set("BADGE_HID_HOST", ESP_LOG_WARN)`: that component logs
  every gamepad report, about 45 lines a second (tanmatsu-lara:
  `main/main.cpp`, `app_main()`).

## The crash record

On a shared badge, a crash record at an app's first start can be another
app's: RTC memory is the same for every app. Heroes II's build 5 reported
an assert on core 1 in `IDLE1` that no run of it seemed to make, and read
it as another app's (annejan/tanmatsu-homm2 NOTES.md, build 5, ddac8b0;
on the badge). A later reading of the record against the 84
ELFs on disk says it was probably its own: only Heroes II's ELF fits the
addresses. The assert is `assert(0)` in `esp_ipc_isr_release_other_cpu`
(ESP-IDF v6.0.2 `esp_ipc_isr.c:141`), called from `do_switch` in
`esp_pm/pm_impl.c`, a change of the processor's clock, before the panel
started (the panel's lock stops these changes). Any app with
`CONFIG_PM_ENABLE` and `CONFIG_PM_DFS_INIT_AUTO` runs this code at the
start; the launcher has power management off. Why the counter was wrong
is not known, and there is no fix (annejan/tanmatsu-bytetactics NOTES.md,
2026-12-23, not committed yet; the crash on the badge).

"`Illegal instruction` on core 1 in `IDLE1`" only says that an assert
fired in the idle task. Two such crashes had different causes: the one
above, and the Amiga emulator's `tlsf_free` from `prvDeleteTCB`, a heap
damaged by a notify to a freed task (`symptoms/3-crash-at-load.md`). Look
up the record's stack addresses in the ELF before you name a cause.

The port kit's `tpk_crashlog` has kept the app's identity in its records
since 8a93df8, the first four bytes of the ELF's SHA-256: an app drops
another app's record with one log line and starts normally
(annejan/tanmatsu-port-kit `components/tpk_crashlog/src/tpk_crashlog.c`,
8a93df8; on the badge with the kit's example). With an older kit, or a
crash record of your own making, check the record's addresses against
your own ELF before you look for the bug.

Three facts, in this order:

1. The launcher leaves the app to start in RTC retain memory, and a restart
   keeps it. So a panic restarts the game, not the launcher, and a crash at
   start-up loops. Descent's first upload did this: a black screen, a light
   blue screen, about once a second. Way out: hold the power button until the
   badge is off, then switch it on. A cold start gives the launcher.
2. `RTC_NOINIT_ATTR` memory survives that restart. A wrapped panic handler
   (`-Wl,--wrap=esp_panic_handler`) can keep the reason, the task name, MEPC,
   RA, MCAUSE, MTVAL and words from the stack there.
3. The record does not survive the launcher, which uses the free RTC memory
   as heap (`CONFIG_ESP_SYSTEM_ALLOW_RTC_FAST_MEM_AS_HEAP`, the ESP-IDF
   default). So a panic handler that clears the app slot, to restart into the
   launcher, loses its own record. OpenLara found this with a test build in
   which one key crashed on purpose: the report never showed.

A fourth, found later: the wrapper can fault itself, and then nothing is
kept. Set a "recording" magic before the first field, write the stack last,
and let a second panic in the same run keep the part that is there
(`symptoms/2-boot-loop.md`, the "Panic handler entered multiple times" row;
annejan/tanmatsu-port-kit a7a5024).

So report in a second run of the app, then go to the launcher:

1. In the panic handler: store the record, keep the app slot, call the real
   handler.
2. First thing in `app_main()`: call `crashlog_pending()`. True means the
   previous run crashed. The call marks the record as "reporting".
3. Mount the card and start the log. Call `crashlog_report()`,
   `sdlog_flush()`, `sdlog_stop()` and `bsp_device_restart_to_launcher()`. Do
   not start the game.
4. A panic while a record is pending or reporting clears the app slot. So two
   crashes in a row end in the launcher, not in a loop.

After a crash, `log.txt` holds the report and `log.old.txt` holds the run that
crashed. Descent, on the badge: a crash on a USB unplug, and the failing line
was known two minutes after the playtester's report (fix: 2d835f8).

| Repository | Debug build | Release build |
|---|---|---|
| tanmatsu-lara | Report in a second run (80ae15e). Tested on the badge. | The same code. |
| tanmatsu-descent | Report in a second run, with stack words and the stall detector code (3162f4d). | No wrapper. |
| tanmatsu-duke3d | The handler clears the app slot, so the record is likely lost. Not tested again. | No wrapper. |
| tanmatsu-shadowwarrior | Report in a second run, with stack words. Tested on the badge: the next run reported the `usb_events` unplug crash with MEPC, RA and ten stack words. | No wrapper. |
| tanmatsu-redalert | Report in a second run, then the launcher. A crash in that run goes to the launcher at once (8c62ae8). Tested on the badge by the Red Alert session. | The wrapper is linked in every build since 60c5825. It clears the app slot, so a crash goes straight to the launcher (8c62ae8). |
| tanmatsu-shockolate | Record, report in the next run, then go to the launcher. A second crash before the report is in the log clears the app slot, so the next restart is the launcher (57ff7ff). Not tested with a real crash. The two-run reports of tanmatsu-lara (tested on the badge) and tanmatsu-descent (stack words) are the better copies. | No wrapper. The reset-reason check goes to the launcher after a panic or a watchdog reset (57ff7ff). |

- **A release build without the wrapper can loop.** `sdkconfigs/release` sets
  `CONFIG_ESP_SYSTEM_PANIC_SILENT_REBOOT`, and nothing clears the app slot, so
  the game starts again. A crash at start-up would then loop. This is read
  from the build files and not confirmed on the badge. Two cures: link the
  wrapper in every build (tanmatsu-lara: `main/CMakeLists.txt`;
  tanmatsu-redalert: `components/vanillaconquer/CMakeLists.txt`, 60c5825), or
  check `esp_reset_reason()` at the start and go to the launcher after a
  panic or watchdog reset (tanmatsu-shockolate:
  `components/shockolate/port/shock_tanmatsu.c`, `shock_tanmatsu_start()`;
  57ff7ff, not tested with a real crash). tanmatsu-supaplex does the check
  first thing in `app_main()`, in release builds only (`main/main.c`,
  0e458a6).
  The check is short enough to write from here, after the log has started:

  ```c
  esp_reset_reason_t reason = esp_reset_reason();
  if (reason == ESP_RST_PANIC || reason == ESP_RST_INT_WDT ||
      reason == ESP_RST_TASK_WDT || reason == ESP_RST_WDT) {
      ESP_LOGW(TAG, "The previous run crashed (reset reason %d)", (int)reason);
      sdlog_flush();
      sdlog_stop();
      bsp_device_restart_to_launcher();
  }
  ```
- **Check the panic setting in the generated `sdkconfig_tanmatsu`, not in the
  fragments.** The template's `sdkconfigs/general` has
  `CONFIG_ESP_SYSTEM_PANIC_PRINT_HALT=y`. With that setting a crash freezes
  the badge and nothing restarts. OpenLara ran that way until 80ae15e. The
  debug build needs `CONFIG_ESP_SYSTEM_PANIC_PRINT_REBOOT=y`.
- **Test the crash path before a real crash needs it.** In one test build,
  let a key write to address 0. Check the log and that the launcher comes up.
- **Decode with the ELF of that build.**
  `riscv32-esp-elf-addr2line -pfiaC -e build/tanmatsu/application.elf <addr>...`
  MEPC is the place of the fault and RA is the caller. Stack words that point
  into code are a rough backtrace: old return addresses are among them.
- **Keep the ELF of every build that goes to the badge.** Copy
  `application.elf` to a numbered name at each install. The next build
  overwrites it, and another ELF gives a wrong line with no warning. If it
  is gone: revert the files changed since, rebuild, and compare the ELF's
  SHA with the one in the log. ScummVM got the tested ELF back exactly
  (780907d2bd725744) and `addr2line` worked (tanmatsu-scummvm session,
  2026-12-09).
- **A MEPC that decodes as printable ASCII is a buffer overrun into a
  return address.** ScummVM's crash logger crashed with MEPC 0x34783020,
  " 0x4": a jump into the text it was printing. `len += snprintf(...)` adds
  the length snprintf wanted, not what it wrote, and with 64 addresses the
  loop ran past `line[]`. Stop the loop before the buffer is full
  (tanmatsu-scummvm `components/scummvm/port/crashlog.c:253-260`, 21f50cc;
  on the badge).
- **The SD log cuts a line at about 200 characters.** Print stack addresses
  8 to a line (same commit).
- **"Does the release build do this differently?" has an answer on the PC.** Compare the
  functions concerned in both disassemblies, with the addresses left out (the operation and
  the names it refers to). Eleven functions from `bsp_device_restart_to_launcher` to the
  CPU's reset were the same in the Amiga app's debug and release builds
  (annejan/tanmatsu-picodrive NOTES.md, a0ca5e3; PC).
- Seen once, not confirmed: the toolchain's ROM ELF did not match the chip.
  ROM addresses in a System Shock profile fitted only after subtracting 0x5e4.
- **Read the profile's list "by caller (return address)" too.** It shows a
  small function that is called for every pixel. In OpenRCT2 a fifth of the
  samples returned to one line of `BlitPixel` from `PaletteMap::operator[]`,
  which was defined in another file, and the plugin build has no LTO. Moved
  into the header: 18.0 to 16.0 million PC instructions a picture
  (annejan/tanmatsu-rct ce5124d, `patch_engine.py`, Drawing.h; the
  profile is from the badge, the gain not timed there yet).
- **A profile shows code in the chip's ROM as "??".** `memset`, `memcpy` and
  the soft `double` routines run there. The return address names the
  caller. In Half-Life `memset` and `memcpy` were 4% of a level, 1% of it a
  32 KB send buffer cleared for each packet (annejan/tanmatsu-halflife
  NOTES.md, builds 66 and 72; on the badge). In POSTAL's parade `double` was 14.3% of core 0, and most of it was one
  search that sorted by a `double` (annejan/tanmatsu-postal v0.1.0 NOTES.md, "Badge run 2"; on the badge).

**An error screen must not point to a log that is not there.** A release build
often writes none. Show the engine's own error text on the screen, and write
it to a small file in every build, release too: with "the log is on the card"
alone, the cause of Grim Fandango's stop needed a run with the console open
(annejan/tanmatsu-grim e2980c6, `error.txt`).

## The exit path

An exit can stop half-way and leave no record. In two SNES builds the
power-button exit wrote `profile.bin` at 0 bytes, then nothing: no
"Leaving" line, no battery save, and no crash or stall record at the next
start. The build after it works, in 1.7 s (tanmatsu-snes
`components/snes/port/snes_port.c:593-625`, `leave()`, 803052a; on the
badge). An older build with the other order also worked, so the cause is
not known. What it does:

1. `crashlog_pause(true)`, so the stall watcher does not fire during the exit.
2. Write the save first: it is what the player loses.
3. Stop audio, then the USB host, then write the rest (the profile).
4. A log line and `sdlog_flush()` after each step, so the log shows where
   an exit stopped.

**See what the engine's quit saves before the power button uses it.** In Little Big
Adventure 2 it was `exit(0)` and nothing was kept. Leave play by the way that Esc
takes, which writes the current game (annejan/tanmatsu-lba2 890837b,
`components/lba2/patches/04-power-button.patch`; PC only).

**Do not let a C++ game's `atexit()` handlers run.** Descent 3's free all objects
while their scripts are still attached, and one script then read in front of a
table. On the badge let `exit()` go straight to the launcher, and save before it
(annejan/tanmatsu-descent3 5be7e6b, NOTES.md, `patches/0044-*`, `__wrap_exit()` in `d3_app.c`;
the fault on the PC only). First read what those handlers and the static destructors
write: Descent 3's settings file was among it (`symptoms/8-input.md`, "Settings are never saved").

**Test the settings over two starts.** One start never shows that they are lost. Change one on
each page, start again, and compare the pages and the file. With the code of Descent 3 0.1.1, 3 of
5 pages differed; 0.1.2 kept all six values over a restart on the badge (annejan/tanmatsu-descent3
f6a8a6a, `tools/settings.sh`).

## Build stamp

Log something at the start that changes at every link. `__DATE__ " " __TIME__`
in one source file does not: that file is not compiled again when only the
engine changes. OpenLara's logs showed the same build stamp in runs more than
a day apart. One of them had frame-time lines from code added 23 minutes after
that stamp. From the stamp the session concluded, wrongly, that the
playtester had run an old build.

None of the six ports has a link-time stamp. ESP-IDF has one ready:
`esp_app_get_elf_sha256()` in `esp_app_desc.h` gives the first hex digits of
the SHA-256 of the ELF file (9 by default, `CONFIG_APP_RETRIEVE_LEN_ELF_SHA`).
Checked on the build output of three ports, ESP-IDF v6.0.2: the 32 bytes at
offset 0xb0 of `application.bin` equal `sha256sum application.elf`. Log that
string; `sha256sum` over the saved ELF files then finds the build. For the
whole hash, read `esp_app_get_description()->app_elf_sha256`: ScummVM uses
it to refuse a plugin built for another binary (tanmatsu-scummvm
`components/scummvm/port/tanmatsu_plugins.cpp`, 29b6eb8).
tanmatsu-supaplex, a seventh port, logs it at start as "Build <version>,
ELF <16 hex digits>" (`components/opensupaplex/port/sp_tanmatsu.c`,
`sp_tanmatsu_start()`, 0e458a6). Copy that.

Portals (a GraceLoader app, so not an ESP-IDF app image) stamps its builds another way, in CMake:
every build writes `git describe --always --dirty --abbrev=10` and the UTC
build time into a generated `app_version.h`
(annejan/tanmatsu-portals-grace `CMakeLists.txt:74-92`). Its recordings
carry the stamp, and its test runner refuses to test a badge running
another build (`tools/testrun.py:9`).

## Stalls and start-up time

- **Stall detector.** The game calls `crashlog_progress()` on each frame and
  each file read. After 30 s without progress a watch task stores the name,
  state, core, saved pc, RA and 10 code addresses of every task in RTC memory
  and calls `esp_restart()`. The next run logs them. Nothing is logged before
  the restart, because the card may be the thing that hangs. It needs
  `CONFIG_FREERTOS_USE_TRACE_FACILITY=y`. Call `crashlog_pause()` around a
  wait that is on purpose (a Wi-Fi join). When a wrapped `read()` feeds it, let only the reads of
  the game's task count: a task that reads music would keep a dead game alive (annejan/tanmatsu-dune2000 v0.1.0,
  `__wrap_read()` in `badge/d2k_badge.cpp`; not provoked). tanmatsu-redalert:
  `components/vanillaconquer/port/crashlog.c`, `watch_task()`, started in
  `vc_tanmatsu.cpp`, `vc_tanmatsu_start()` (08cb968). Published. Descent,
  Duke3D and Shadow Warrior carry the code and never call `crashlog_watch()`.
- **Give the start its own limit, and let a release leave a report.** The detector begins after the start, and
  ESP-IDF ends the bootloader's watchdog before `app_main()`, but the panel's and the I2C driver have waits without
  an end. Mark each step of the start in RTC memory from the first line, restart the app after 20 s in one step, and let
  that next start write the step and the addresses to a file on the card and go to the launcher. The same file takes the crash
  record: compile the crash component and `main.c` with `LOG_LOCAL_LEVEL=ESP_LOG_WARN` and open the file only in the
  start after a crash, so that a release needs no log. Two builds with a fault on purpose showed both reports on the
  badge ("hung for 20 s in step 4, badge", and the crash with its MEPC), 2026-12-30
  (annejan/tanmatsu-blakestone v0.1.1, `main/start.c`, MIT, `main/main.c`, `main/CMakeLists.txt`). A hang before `app_main()` and a
  start without a card leave no report.
  The port kit has this from v0.3.0 on: `tpk_start_step("card")` names a step and gives it 20 s,
  `tpk_start_step_limit()` sets another limit, and `tpk_crashlog_report_file()` writes the report. A release build of its
  example ran on the badge with a hang, a crash and a stall: each left its report and ended in the launcher
  (annejan/tanmatsu-port-kit v0.3.0, README.md, "A start that hangs"). Give a long step three to four times its
  measured time, end the start at the first picture, and set no limit for a message that waits for a key, also for the one
  that the engine shows when it gives up in the start (annejan/tanmatsu-rtcw v0.2.0, `ef_fatal()` in `main/main.c`;
  no hang was tried with that game).
- **The detector's restart starts the same app again.** An app that runs a
  test at its start then loops for ever. Keep a flag in `RTC_NOINIT_ATTR`
  memory while the test runs, and leave for the launcher when the flag is
  set at start-up (annejan/tanmatsu-unreal `main/main.c`, `run_magic`;
  found in review). A stall anywhere in the start makes the
  same loop. Quake III notes the restart itself: a shutdown handler
  (`esp_register_shutdown_handler()`) sets a word in `RTC_NOINIT_ATTR`
  memory when the watch task is the one that restarts, and the next start
  goes to the launcher (annejan/tanmatsu-quake3 `main/main.c`,
  `on_restart()`, 6e1d446; on the badge). The port kit does this itself
  now: `tpk_crashlog_pending()` is true after a stall too, and
  `tpk_crashlog_report()` logs the stall with the crash
  (`CONFIG_TPK_CRASHLOG_STALL_TO_LAUNCHER`, default on; annejan/tanmatsu-port-kit
  a7a5024; the example with `stall` in its trigger file, on the badge).
- **Scan the stall stack deep.** Ten code addresses from the top of the
  stack reached only the FatFS and SDMMC frames. ScummVM scans 2048 stack
  words and keeps up to 64 addresses inside the app (0x40000000 to
  0x44000000) or its plugin area, and the next stall gave a full dump
  (tanmatsu-scummvm `components/scummvm/port/crashlog.c:138-143`,
  `STALL_CODE_WORDS`, 21f50cc; on the badge).
- **Call `crashlog_progress()` from the event pump, not from the present
  call.** A pause screen or a wait for a key loops without drawing a frame,
  and a detector fed by frames takes that for a stall. Red Alert and System
  Shock call it next to the present call. tanmatsu-supaplex calls it in
  `handleSystemEvents()`, which every loop of the game calls
  (`components/opensupaplex/port/sp_system.c`, 0e458a6). Feed it from the
  `fopen` wrapper too: a Carmageddon race loads for 40 s with no event
  poll, and the detector restarted build 4 at 30 s (tanmatsu-dethrace
  `components/dethrace/port/dr_files.c`, `__wrap_fopen()`, 4b1236d; on the
  badge).
  Measure the quiet stretches, do not trust the list of places. Descent 3 counted card reads and pictures of the flight.
  Its briefings, its windows to save and to load, and its main menu with the music off gave no sign at all; in the other
  menus the music, which is read from the card, hid that. So 0.1.0 to 0.1.2 end a game that waits there for four
  minutes (from the code and the PC's figures; nobody waited that long on the badge). Now the look at the keys
  and each picture count. A script on the PC leaves every window open, once with the music off, and prints each
  stretch of more than a second without a call (tanmatsu-descent3, branch `port-kit-0.3.0`, `tools/watch.sh`,
  `host/keys/waits.txt`, not published; PC only).
- **Step trace and slow-call warnings.** Wrap the engine's big start-up steps
  with `-Wl,--wrap=<mangled name>` and log the start and the end of each. No
  engine source changes. Wrap `fopen`, `fread` and `fseek` the same way: count
  them for each step, and warn about each call over 300 ms. tanmatsu-redalert:
  `components/vanillaconquer/port/trace.cpp`, `file_stats()`. Published.
- **Count file opens and stats as progress too.** A load that draws
  nothing (a menu set-up, a level) passed the stall detector's 30 s on the
  card, and the badge restarted in the middle of it. Half-Life calls
  `tpk_crashlog_progress()` from its wrapped `open` and `stat`
  (annejan/tanmatsu-halflife `components/xash3d/port/hl_cwd.c`, 4f9210b;
  build 3, on the badge). A long job without a picture must report too: OpenRCT2's
  list of objects took 17 minutes, and the detector ended the app after 240 s
  at every start (annejan/tanmatsu-rct 63c5224, `rct_host_loading` in
  `port/app/rct_app.c`; on the badge). The next such job was a
  park's first load, which copies its sprites to a cache: 200 s with one edition,
  and ended at 240 s with the other. Find them all by timing each phase of a
  first start on the badge with an empty cache, not with the cache of earlier
  tests (abdd28c, NOTES.md, "The slot of a new player's card"; the fault on the
  badge, the fix not yet).
- **Tick sampling profiler: measure before you explain.** The Red Alert
  session told the human that about 11 s of the start-up was computation.
  About 12 hours later the profiler showed that, in the 17 s before the intro,
  72% of the samples (12.2 s) were waiting, 68% (11.6 s) in the SD driver.
  The intro then went from 20.5 s to 7.0 s after the start. How: a task with
  a higher priority on the game's core wakes on every tick (100 Hz) and reads
  the game task's saved pc, RA and state, and 20 code addresses from its
  stack. The report lists the samples of the blocked task apart, by the
  function that waited. tanmatsu-redalert:
  `components/vanillaconquer/port/profiler.c`, `sample_task()`, and
  `tools/profile_report.py`; build with `VC_PROFILE_STARTUP=1` (1d1ff4c).
  Published.
- **Keep the ELF of each profiled build with its profile.** The next build
  moves every address: a 60 s Doom profile read against the next build's
  ELF was void. Copy `application.elf` next to `profile.bin` when you fetch
  it (tanmatsu-dosbox NOTES.md, 2026-12-14; on the badge).
- **For CPU hot spots in a frame,** sample `mepc` from a 1 kHz gptimer
  interrupt on the game's core into a ring in PSRAM, and let the heartbeat
  append it to a file. This does not show where a blocked task waits.
  tanmatsu-shockolate: `components/shockolate/port/profiler.c` (63c074e).
  How it works: create the gptimer
  (1 MHz resolution, alarm at 1000 counts, auto-reload) from a task on the
  game's core, because the interrupt goes to the core that registers the
  callbacks. In the `IRAM_ATTR` alarm callback, store
  `RV_READ_CSR(mepc)` (`riscv/csr.h`) in the ring and advance the head: the
  interrupt entry code saves mepc but does not change it. The heartbeat
  writes the new words as little-endian 32-bit values and fsyncs. On the
  host, `addr2line` turns them into functions; count them per function.
- **A profiled task may end before `tpk_profiler_stop()` from port kit 1bb031f on**: the samples end
  with it. An older kit goes on reading the task's control block, which is free memory then: at the
  power button The Ur-Quan Masters' game task ended first, and the app crashed. With such a pin,
  park the task (annejan/tanmatsu-sc2 `components/uqm/port/uqm_tanmatsu.c`,
  `uqm_tanmatsu_thread_ends()`, 4ea0ebb; on the badge).
- **The profiler of the port kit (`tpk_profiler`) has three traps.** It
  takes only flash addresses from the stack, so code that runs from PSRAM
  or IRAM gives a pc and no callers: group the samples by the inlined
  function at the pc (`addr2line -i`). To sample a task on the second
  core, give it that core (`tpk_profiler_start(task, core)`); it found 4%
  of GTA 3's drawing core in ROM `memset` (a depth clear) and 2% in
  `std::min({a, b, c})`, which goes through a stack array on RISC-V.
  `addr2line -f` names the innermost inlined function, so sort by line, or
  sum by whole function with the symbols from `nm`, app and plugin in one
  table (annejan/tanmatsu-descent3 d041801, `tools/badgeprofile.py`; on
  the badge). Do not name addresses in the ROM from the toolchain's ROM ELF: the
  badge's ROM can be another revision. Take the absolute symbols of
  `application.elf`, and the caller from the return address and the stack words of
  the sample. Descent 3's ROM time looked like soft double, and more than half
  was `memset()` (ea6960b, `tools/romcallers.py`; on the badge).
  And it can show an old place of a task: 10% of the samples of Unreal's
  drawing thread sat in `xTaskNotifyGive`, while a tick hook that counted
  `xTaskGetCurrentTaskHandle()` gave the display task 1%. Time each kind
  of work with `esp_timer` as well (annejan/tanmatsu-gta
  `components/openrw/port/rw_tanmatsu.cpp`, `start_profile()`, builds 37
  and 40a; annejan/tanmatsu-unreal NOTES.md; both on the
  badge).
- **Samples in the P4's ROM have no names.** Addresses at 0x4fc0xxxx are
  in no ELF, and the nearest symbol of the ROM's linker script is some
  other function's. Group those samples by the first app function on the
  sampled stack: in the first 20 s of a Half-Life level that put 30% of
  the samples in one loop of `double` compares (`CL_ParseClientData`'s
  dropped-frame loop; annejan/tanmatsu-halflife NOTES.md, builds 19 and
  20; tanmatsu-port-kit `tools/profile_report.py`; on the badge).
- **Soft `double` maths hides there.** The P4 takes `__muldf3` and the
  others from ROM. Count the calls in `objdump -d` of the app, and name the
  ROM addresses with `esp32p4_rev0_rom.elf`, with care: the badge's ROM does
  not match that ELF everywhere. In Half-Life it was 4.5% of a level
  (annejan/tanmatsu-halflife NOTES.md, build 66; on the badge).
- **The wait for PSRAM shows in a sampling profile by address.** All instructions of a loop run equally often, so what the
  loads and stores have above the median of the loop is waiting. In POSTAL that was at least 37 and 44% of core 0's
  drawing in two levels, which a count of instructions on the PC does not show (annejan/tanmatsu-postal v0.1.0 NOTES.md, "Badge run 3"; on the badge).
- **Do not log inside the callback of `heap_caps_walk()`.** The heap is
  locked, and the app crashes. Collect in the callback, print after
  (annejan/tanmatsu-halflife NOTES.md, build 72).
- **A step that takes seconds on the badge can hide in a PC run as a quarter of a second.** Time
  the same function in a slow and a quick level and compare the two. Forsaken's `Nodeload()` took
  261 ms on the PC in `ramqan` and 3 ms in others with files of like size: a search for the
  shortest way between all places that walks every way again. On the badge that was 11 s without a
  picture (annejan/tanmatsu-forsaken NOTES.md, "Why three missions load slowly"; the 11 s on the badge).

## Late refreshes: interrupts off, or slow memory?

A late refresh has two causes that look the same on the panel: the DMA
cannot read PSRAM in time, or the interrupt that restarts it runs late. The
Fallout session told them apart in three steps (tanmatsu-fallout NOTES.md,
builds 10 to 15; on the badge):

1. Time each refresh in the refresh-done callback, and log the longest gap
   and the count over 20 ms every 2 s. Late ones were 25 to 40 ms apart.
2. Run a 1 kHz gptimer interrupt on each core and log how late it fires.
   Late at the same moments as the refresh: interrupts were off. On time:
   the DMA is short of bandwidth.
3. Set `CONFIG_ESP_INT_WDT_TIMEOUT_MS=20` (a FreeRTOS tick is 10 ms) in a
   test build, so that interrupts off for longer panic. The MEPC of the
   panic names the culprit: here `spinlock_acquire` under
   `multi_heap_malloc_impl`.

A limit of 20 ms misses the short gaps. Count from 0.9 ms over the usual
16.68 ms: the size of the gap is a clue. About 1 ms over is a cache
write-back of a whole picture, several ms or more a lock or a heap walk
(`symptoms/5-picture.md`). Take the walks out first (annejan/tanmatsu-descent
91fcb84, `components/dxx/port/refresh_watch.c`; on the badge).

Half-Life counts late refreshes with no camera and names the code that
caused each one. Below chip revision 3 the DPI driver restarts the DMA for
every refresh with `dw_gdma_channel_enable_ctrl()`
(`esp_lcd_panel_dpi.c:102`): wrap that function with the linker and time
the calls. In that interrupt the first word of `pxCurrentTCBs[core]`
points at the interrupted task's saved registers, so a late refresh gives
its MEPC. It named `heap_caps_walk()` over PSRAM, 18 to 32 ms with
interrupts off, in the port's own memory report: 6 late refreshes in a
100 s run, 0 without it (annejan/tanmatsu-halflife `main/refresh_watch.c`,
a86ecaa; builds 59 and 60, on the badge). A report like that still runs in
a release build whose log is off: compile it out there
(`components/xash3d/port/hl_arenas.c`, 4bd2b15).

## Frame time

- **For an emulator, log the sample rate that its sound chip really made.** It
  shows the emulated speed when the drawn pictures do not. A C64 demo made
  18,176 Hz of 22,050 before the speed work and 22,015 after; its gritty sound was
  emulation speed, not the SID. Log it each second beside the drawn and the
  emulated pictures (badgeteam/tanmatsu-c64 `main/autorun.cpp`, 6bae9b3, NOTES.md; on
  the badge).
- **Log the frame split every 5 s.** Example from Descent, on one line:
  "24.6 fps at 800x480: 40.7 ms a frame, 28.3 game, 8.6 colour conversion, 3.8
  waiting for the panel". Add up the time in the conversion and in the present
  call; "game" is the rest. The line says which of the three to work on.
  Before the conversion moved to the PPA it read 48.9 ms a frame, 28.0 game,
  20.5 colour conversion. Copies: tanmatsu-descent: `sdl12_video.c`,
  `SDL_Flip()`; tanmatsu-duke3d: `components/duke3d/port/sdl12_video.c`,
  `SDL_UpdateRect()`. A 3D engine with its own pipeline can split further
  (update, transform, raster, present): tanmatsu-lara:
  `main/openlara_tanmatsu.cpp`, `openlara_run()`. All published, all in debug
  builds only.
- **Give the playtester a key for an fps overlay.** A number on the screen
  comes back with the scene it belongs to. Use a key that exists: the badge
  has F1 to F6 only (see the base skill `tanmatsu`). In use: F2 (OpenLara), F6
  (Descent), Fn+F (Duke3D, Shadow Warrior), Alt+F2 (System Shock). To draw the
  digits into the RGB565 picture, start from tanmatsu-duke3d: `sdl12_video.c`,
  `draw_fps()` and `sdl12_video_toggle_fps()`. If the engine has its own
  counter, toggle that (tanmatsu-descent).

- **When the engine's core helps to draw, add up the work of both cores.** "Drawing and waiting" is then no
  reserve: log the wait alone. In a multiplayer shooter of the id Tech 3 family it was 1 of 39 ms. Both cores did 239 ms
  of work a picture, and 12 pictures a second have room for 162: a third had to go, which no single cut gave. The
  engine's own part, 82 ms on one core, is a second limit. Measure the same scene with everything optional off in the same
  badge visit: that gave the price of the weapon and the status figures, 19 of 122 ms (on the badge).
- **Name in the log what each wait is for, and keep the worst picture with its parts.** POSTAL's "then wait" was read as the
  wait for the conversion and was the one for the other core (annejan/tanmatsu-postal v0.1.0, `extra()` in `pp_tanmatsu.c`;
  on the badge). A mean hides which part was slow: CEH keeps the time of each part of the slowest picture, and that named
  the drawing (annejan/tanmatsu-ceh 53fd322, `worst` in `main/main.c`; on the badge).
- **Count triangles and pixels for each shader before you make anything faster.** In the same game one line, the smoke of
  hits, was ten times the rest. A demo player can also draw what the game does not, there a help for keys with 1,100 triangles.
  A status figure that is missing only in busy scenes means a full triangle list, because it is drawn last: log how many were
  left out in each measured part (PC only).
- **Only `memcpy()` in the profile: look for assignments of whole structs** (`a.world = world`). An engine that draws a game
  with the renderer of its sequel copied 225 KB there and back for each picture (a 1990s flying game; PC only).

- **Count frames shown, not only frames made.** An emulator overlay shows
  "GAME 60 DISPLAYED 52" (adafruit/Adafruit_Retro_Metro
  `extras/DEVNOTES.md:1313-1323`). SuperTux made 60 on the badge and
  showed about 30: only the display's own count told (annejan/tanmatsu-supertux
  58dd49e, NOTES.md). A port with a refresh-driven flip
  (`display.md`) needs both numbers; with the fixed flip wait they are the
  same.
- **A logical frame rate hides skipped frames.** retro-go-tab5's headline
  "60 fps" GBA counts emulated frames. Its performance section shows the log
  line "FPS:61 (46+0+15)": 46 frames skipped and 15 drawn
  (andjiang0083/retro-go-tab5 `README.md:5,225-247`). Another line of the
  same README gives about 30 drawn after a later rework (`README.md:102`).
- **For an A/B on a noisy game, run long and alternate.** A 45 s capture
  measures the scene it caught; 3.2 minutes per build put every percentile
  within about 70 us. A real fixed cost moves the minimum. Alternate the two
  builds and pool the runs; one pair gave 1.1 sigma; pooled with a second alternating
  pair, the same difference reached 8.9 sigma (adafruit/Adafruit_Arcade_Machines
  `extras/DEVNOTES.md:1196-1214,5112-5120`; RP2350, the method holds
  anywhere).
- **Or let one run switch between the two ways.** Two runs of a robot player
  take different roads, so their frame rates do not compare. GTA 3 draws 16
  frames the old way and 16 the new way by turns, leaves out the first 3 of
  each turn, and logs both means. By eye, over two runs, a second-core build
  looked 5% faster; its successor, measured this way, took 7 to 17% less
  time in seven of eight blocks (annejan/tanmatsu-gta, engine `rwgame/RWGame.cpp`, `CompareFrames`,
  fefc6740; builds 23 and 24, on the badge). It also
  finds small gains: 2.2% over 22 windows for a change in the vertex stage
  (`RW_COMPARE`, build 45).
  Half-Life switches a cvar and logs the frames and the time at each
  switch (`s_core1`, `hl_mark`), in the order 1 0 0 1 1 0 0 1, and leaves
  out the first parts, while the level still settles. That showed a gain of
  1.7%, which two separate runs cannot show
  (annejan/tanmatsu-halflife `tools/badgerun/ab_sound.cfg`; build 76, on
  the badge).
- **Let the chip say whether to cut instructions or cache misses.** Read
  `mcycle` and `minstret` with `RV_READ_CSR()` around each phase, and the
  cache lines from the `CACHE_L1_*` and `CACHE_L2_*_ACS_NXTLVL_RD_CNT_REG`
  and `_WR_CNT_REG` registers (`soc/cache_reg.h`), after writing 0xFF to
  `CACHE_L1_CACHE_ACS_CNT_CTRL_REG` and 0xFFFF to
  `CACHE_L2_CACHE_ACS_CNT_CTRL_REG`. In GTA 3 pixels took 1.54 cycles an
  instruction: cut instructions. Physics took 2.83: cut misses
  (annejan/tanmatsu-gta `components/openrw/port/rw_perf.cpp`, `make PERF=1`;
  build 21, on the badge). The PonyCamp demo's rasteriser took
  1.5 cycles an instruction too: fewer instructions paid, fewer misses did
  not (annejan/ponycamp-demo-2027 `src/meter.c`, b41b71b; on the
  badge).
- **A PC profile by instructions overstates a gain in branchy C++.** Three
  cheaper searches gave GTA 3's physics (Bullet) less than half of the
  instructions on the PC. On the badge the physics took 11.2 against 12.7 ms
  a frame, 12%. The counters said why: 4.0 million cycles for 1.37 million
  instructions a frame (0.34 instructions a cycle), with 18,000 lines of
  code from the L2 cache and 4,000 lines from PSRAM. Count cycles,
  instructions and cache lines around the step on the badge before you
  spend time on its instruction count (annejan/tanmatsu-gta
  `components/openrw/port/rw_perf.cpp`, engine b37de2c4;
  builds 54 and 54b, on the badge).
- **See how busy each core is.** With
  `CONFIG_FREERTOS_GENERATE_RUN_TIME_STATS` the run time of the `IDLE0` and
  `IDLE1` tasks gives each core's idle time. One heartbeat line showed
  Half-Life's core 0 at 99% and core 1 at 41 to 58% idle, which a sampling
  profile of one task cannot show. Ask for a few tasks by name with
  `vTaskGetInfo(task, &info, pdFALSE, eReady)`. Do not use
  `uxTaskGetSystemState()`: it looks for the free stack of every task in a
  critical section, and with a 512 KB stack in PSRAM that made the panel's
  refresh late, 9 times in 100 s (0 in 95 s after the change). Keep it out
  of release builds (annejan/tanmatsu-halflife `main/main.c`,
  `task_load_log()`; builds 73 to 77, on the badge).
- **For an A/B on an emulator, hold the emulated speed and compare how
  busy the emulation thread is.** tanmatsu-dosbox ran the same key script
  at a fixed 1320 cycles and compared the thread's busy share over 21
  paired 5 s intervals: 61.8% against 62.5%, a difference of 0.76 points
  with a spread of 1.79. A time per frame misled there: the core's thread
  runs while the frontend waits for the audio ring, and the codec rate
  measured at boot (32041 or 34150 Hz for 32000) moves that wait
  (tanmatsu-dosbox NOTES.md, not published; 2026-12-12, on the badge).
- **An alarm from your own diagnostic is a hypothesis.** A stall detector
  fired at the same frame on every Galaga run and shipped as a known defect
  in a release note; the game was fine, its boot just moves no traced
  signal for about 500 frames (same file, `:5854-5897`).
- **"Bad file" in a log can be memory running out.** OpenRCT2 logged "Bad image
  table" from a `catch (const std::exception&)` around the allocation of 2 MB.
  Read what the `try` covers, and load the same file on the PC, before you call it
  bad (annejan/tanmatsu-rct abdd28c, NOTES.md, `ImageTable::Read`; on the
  badge).
- **Measure again after every change, and date each published number.**
  esp_duke withdrew "about 58 fps at 320x200". A later change that forced
  a full redraw each frame had brought it to about 30, and that resolution
  had not been measured again since (raoulh/esp_duke 225bd00).
- **Draw the last frame again on one core with parts left out, and read
  `mcycle` and `minstret`.** Without the pixels, or with the texels in
  internal RAM: one run says whether set-up, instructions or PSRAM is the
  limit (annejan/tanmatsu-wipeout-rewrite
  `components/wipeout/port/wo_render.c`, `wo_render_bench()`;
  `wo_os_esp.c`; on the badge).

## Fetch the log after every run

Badgelink only works while the launcher runs (see the base skill `tanmatsu`).
A game that hangs, halts or loops gives no log until someone power-cycles the
badge. This is why every exit and every crash must end in the launcher.

1. The playtester leaves the game and presses the purple diamond.
2. Fetch the files:
   `badgelink/tools/badgelink.sh fs download /sd/<folder>/log.txt <local file>`.
   Fetch `log.old.txt` and the engine's own files in the same way.
   `fs stat` shows the size without a download: 0 means it was never synced.
3. Keep every fetched log, named by build (`run1/log.txt`, `run2/log.txt`).
   A table or one grep over all saved logs finds the build in which an error
   first appeared. That is how OpenLara found SD error 0x106: the error was
   only in that day's builds, and also in a build without the suspect code.
   One grep over old logs beats any number of new test builds.
4. Only then start the app again. `sdlog_start()` deletes `log.old.txt` and
   renames `log.txt` to it, so two starts without a fetch lose a run. The same
   holds for another port's app: see `shared-badge.md`.
5. After a crash the app can start by itself, and a scripted run then opens its
   own log anew: Descent 3's was empty, and only the system log still had the
   crash. Fetch that one too, and give a run's log a name that the next start does not use again
   (annejan/tanmatsu-descent3 27824c4, NOTES.md; on the badge).

`grep` on this machine is ugrep, which prints the matches of several files
in the order it finishes them, not in the order of the arguments. It made
two logs look swapped (tanmatsu-devilutionx session). Grep one log at a
time when the order matters.

## Test on the host first

- **Build the engine natively before any ESP-IDF work.** Use the options
  planned for the badge (software renderer, no extras). Descent: the native
  binary linked at minute 6, and a headless run with shareware data
  (`SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy`) worked at minute 8. It found
  two upstream faults before any badge time was spent: one build option did
  not compile, and the software renderer did not link. It also gives the
  source list and the generated configuration headers.
- **Give the host build the badge's configure flags too, in 32 bits.** An
  engine can compile without an optional library and still need it: without
  FreeType, ScummVM's `ultima8` gets `nullptr` for its TrueType fonts, and
  Crusader stops in `TextWidget::InitGump` (tanmatsu-scummvm
  `engines/ultima/ultima8/gfx/fonts/font_manager.cpp`; seen on the PC).
- **An engine that detects a game may still not support that edition.** Read the flags of its
  detection entry, then start a new game on the PC before you copy the data to the card. ScummVM
  lists Crusader: No Remorse 1.01, the edition on GOG's CD image, but marks it `ADGF_UNSTABLE`
  and `ADGF_USECODE_ORIG`: the engine has no list of intrinsics for it, and a new game crashes. Version
  1.21 in GOG's installed folder is the supported one (tanmatsu-scummvm f9f85e9,
  `engines/ultima/detection_tables.h`, NOTES.md (not published); PC only).
- **Prove a speed-up on the host against the engine's own code.** System
  Shock: 198 million `fix_div` cases and 30 million `g3_vec_mag` cases, 0
  differences, before the code went to the badge. The playtester then does not
  have to judge whether the picture still looks right.
- **Let the host test alias the buffers the way the game does.** A System
  Shock security camera draws into a canvas that is also the texture of its
  monitors. A mapper that reads texels ahead of its stores then gives other
  pixels. The committed 2-pixel unroll had 106 mismatches in 300,000 host
  cases with the texture inside the canvas (the System Shock session's
  count). Fix: when the texture overlaps the canvas, keep the original loop
  (tanmatsu-shockolate: `components/shockolate/port/fastguard.h`,
  `fast_texture_in_canvas()`, d8efe4b). Host tests for a mapper must place
  the texture inside the canvas too.
- **Give the PC build ESP-IDF's rules where they differ.** Condition
  variables: `--wrap` the three calls, ignore the clock attribute, measure
  against the wall clock, and end the run when a thread asks for 2000 waits
  in a second that are over before they start. The badge's fault in
  `symptoms/4-hangs.md` ("Loading..." stays) then ends the PC run with a
  message (annejan/tanmatsu-wc1 2a9f3bf, `host/idf_cond.c`; PC only).
- **Look at the text screens on the PC before the first badge slot.** The
  footer of PicoDrive's list was 54 characters in a picture of 50 columns.
  Ten lines of test code around `main/menu.c` and a PNG showed it
  (annejan/tanmatsu-picodrive `main/menu.h`; PC only).
  Look at the error screens too, not only at their text in the log:
  `pax_draw_text()` does not break lines, and X-Wing's message for missing data
  ran off the panel. A throwaway build with an empty data folder, which wrote
  the pax buffer to a file, showed it (annejan/tanmatsu-xwing 7c138b9,
  `main/main.c`, `wrap()`; on the badge).
- **Run each new game or level set under the sanitizers before a person gets
  it.** The view of a whole table read 64 words past the video memory with Epic
  Pinball's tables. The pictures looked right, and the self test had no such case
  (annejan/tanmatsu-pinball 68bcd5f, `pb_view_table()`; PC only).
- **Keep the last release as a host build, and play it against the new one with
  the same keys.** Equal pictures, sound and end state clear all the old games:
  twelve pinball tables, 45 s each, after a second engine's worth of changes
  (annejan/tanmatsu-pinball 710f361, NOTES.md; PC only).
- **To prove that a second variant leaves the first alone**, build the first again
  and compare the files with `cmp -l`. Apart from build time and hashes each
  changed word must have a reason: 80 words in Descent 3's plugin, all from one
  function that had moved (annejan/tanmatsu-descent3 c31b69c, NOTES.md, "The play build";
  PC only).
- **A test folder with silent samples proves nothing about sound.** Compare the
  sound's hash with the real samples (annejan/tanmatsu-descent3 5be7e6b,
  `tools/cardfolder.py --silent`, NOTES.md; PC only).
- **Test an emulated processor against a second one.** Random instructions
  on both, then compare registers, defined flags and memory: it found within
  a second that Fake86, as in pbf-table, differs from a 386 in SBB, DAA, DAS,
  IDIV, IMUL's flags and shifts. In 40 minutes of play the final state was
  the same with and without the fixes, so do not blame the processor for a
  fault without a test (annejan/tanmatsu-pinball 3b72009, `host/cpudiff.cpp`,
  `components/pinball/engine/cpu_fixes.h`; PC only).
- **Prove a shortcut in an emulator against the machine without it.** Hash the
  memory and the video memory in each frame of both. When they differ, run
  the plain machine against itself before you call it timing. Pinball Dreams
  and Fantasies were checked this way over 2,400 to 2,800 frames a table
  (annejan/tanmatsu-pinball 6f16867, `host/pbhost.c`, NOTES.md; PC
  only).
- **Checksum the picture to prove a renderer change.** esp_duke takes a
  CRC32 of the whole 8-bit frame for 64 frames of the attract demo and
  compares builds frame by frame: 64 of 64 equal against the original
  `draw.c`. Two catches: the picture depends on the game clock, so pace the
  frames on a fixed grid that is longer than the slowest frame (esp_duke
  uses 150 ms, `components/duke_platform/esp_display.c`); and the frame
  buffer must be zeroed when allocated, or heap leftovers make frame 1
  differ (raoulh/esp_duke f4af9e9, 5f5a887). gpsp-esp32 checksums each 64-frame window of a
  benchmark run (midworld/gpsp-esp32 `docs/benchmark.md:34-36`). tanmatsu-c64
  builds the emulator on the host and requires byte-identical screenshots;
  pacing by sleep made two runs of one binary differ, so it waits until the
  emulation thread is parked (badgeteam/tanmatsu-c64 `CLAUDE.md:191-222`, 5ef8625).
- **Test at the badge's frame rate, not the PC's.** Portals' host tests ran
  at 50 fps while the badge ran 15 to 25, and a class of physics bugs showed
  only on the badge: a floor portal that pulled below 30 fps, faith plates
  half a metre short at 15 fps, a fizzler jumped at 10 fps. Its `make check`
  now replays every chamber's solution at 10, 15, 20, 25, 30 and 50 fps,
  and `make build` depends on it (annejan/tanmatsu-portals-grace bae9623;
  `Makefile:51`). For a port: run the engine's demo playback on the host at
  the frame rate the badge log shows.
  To ask "does this depend on the frame rate", force the frame time on the
  PC. Grim Fandango at 33, 80, 180 and 250 ms turned 350 degrees and walked
  0.400 units a second each time (annejan/tanmatsu-grim 3331975, `scout/rate.py`; PC only).
- **A host model is only useful once it copies the badge.** Z-fighting was
  "seen on the badge and never on the PC" until the host renderer used the
  badge's 16-bit depth and draw order, and the host's timing model had to
  add the badge's long first frame before a route failed as it did on the
  badge (a2e25ed, f300567, 18e908f).
- **Give a host clock of your own a mode with the badge's times.** With a clock on which a sleep and
  a picture cost almost nothing, a script that waited 4.5 s passed on the PC. On the badge it
  pressed its key while Blake Stone still counted the floor's statistics, and the key was lost. With
  `BS_SLOW=1` each sleep ends a millisecond late and a picture takes the 5.3 ms measured on the
  badge: the old script then failed on the PC in the same step. Run every script in that mode before
  a badge slot, and let it wait for a state, not for a time (`tanmatsu` skill, `unattended.md`)
  (annejan/tanmatsu-blakestone 107cf57, `tools/host/host.cpp`, NOTES.md, "The first run: the
  elevator"; the failure and the repaired script on the badge).
- **Replay a report instead of reading a log.** A speedrun report of "an
  invisible wall walking forward to the sliding door" was replayed from its
  recording, the cause found, and the moment pinned as a host test at every
  frame rate (ea53da2). An engine with demo recording gives a port the same
  tool.
- **A fixed run with a hash of every picture proves a set of speed
  changes.** tanmatsu-dethrace's bench race loads one race with no menu,
  drives it with a fixed seed and frame time, and chains a hash of every
  picture. Build the tree without the changes in its own folder, run both
  with the same options, and compare the chains (`docs/bench.md`,
  `components/dethrace/port/dr_bench.c`; `speed` branch, 883407b). The
  same race ran on the badge about 20 times in one unattended night.
  - Compare all levels, not those that you tuned. In Jazz Jackrabbit 2, 20
    pictures of 8 levels were equal and 1 of 86 over all 43 was not. An
    unstable sort makes two right engines differ too: build the old one once
    with a stable sort as the reference (annejan/tanmatsu-jazz2 e82de38, NOTES.md; PC only). Four of POSTAL's levels were
    equal too, and two of all 45 had a figure with more triangles than colours (annejan/tanmatsu-postal v0.1.0 NOTES.md; PC only).
  - A setting that you switch off for the comparison must change the picture. Three comparisons were equal only because its
    section was missing in the INI file (the same; PC only).
  - For an emulator, hash the machine too: memory, collision registers, clock and sound. A faster way to draw can give the
    same picture and miss a collision. The Atari 8-bit app compared 700 to 14,000 frames a run, old and new engine, with a
    game, two disks, BASIC, a test suite and a demo (annejan/tanmatsu-atari8 v0.1.0, NOTES.md, "Where the time goes"; PC only).
  - Fill each buffer with noise before the game draws: what it leaves out then shows. Dune 2000's new renderer gave the same
    22,000 pictures over 8 scripts (annejan/tanmatsu-dune2000 v0.1.0, `tools/same-picture.sh`, `host/pc_platform.cpp`; PC only).
  - Judge pictures of float code in a 64-bit build. A 32-bit x86 build uses x87
    floats, which change with the inlining: 11 to 13 of the 86 differed with the
    old code too. Turn the vector paths off (`-U__SSE2__`), or the loops that the
    badge runs are never tested (5080283, same file; PC only).
  - Lua 3.1 hashes tables by address, so another heap layout is another run of
    the game. For Grim Fandango the harness moves the break to a fixed address
    before the first allocation, runs under `setarch -R`, and gives binary,
    script and log fixed path names (annejan/tanmatsu-grim fc42e0c,
    `scout/hook.cpp` `fixedBreak()`, `scout/sp.sh`; PC only). The size of the
    caller's environment changed the pictures too: start the program with
    `env -i` (annejan/tanmatsu-grim 737d8b6).
  - Build the PC version once with `-ftrivial-auto-var-init=zero` and once with `=pattern`: a
    picture that differs comes from a local variable read before it is set. In Forsaken 139 of 13,154
    did, from a function that never set its output when a texture was missing. It does not cover the
    heap: fill `malloc()` apart (annejan/tanmatsu-forsaken 9032019, `GetLevelTexturePath()` in
    `patches/engine.patch`; PC only). POSTAL's second build has `=pattern`, `MALLOC_PERTURB_` and the source files in
    reversed order together, and compares a checksum of every picture; valgrind then names the line (annejan/tanmatsu-postal v0.1.0
    `host/CMakeLists.txt`, `STRICT`; PC only).
  - When the player ends elsewhere in the new build, write position, score and
    clock at each step in both builds, with the same keys at the same steps,
    and `cmp`. Then vary the picture times by a seed. OpenJazz's two builds
    were equal byte for byte; the step at which a timed key fell decided the
    place (local test harness, not published; PC only).
- **After a merge, build and run every check mode, not only the game.** A
  check tool that patches a source by text (it finds an anchor and inserts
  code) breaks when another branch moves that code (tanmatsu-dethrace
  `tools/pipe_trap.py`, same branch).
- **Before you make a wait lazy, measure the window.** A second-core
  renderer that waits at the end of each render call can wait at the first
  access to the picture instead. Build with every end lazy and let a page
  trap find the first access. In dethrace the 2D drawing touches the
  picture microseconds after the main scene and the mirror (no gain), but
  a scene for each car shadow comes right before the main scene (those
  waits go). Protect what the queued jobs only read (textures, tables)
  read-only, with their real sizes, and never flush from a fault on
  another thread: a guessed size covered the sound mixer's data and hung
  the game (tanmatsu-dethrace `components/dethrace/port/dr_pipe.c`,
  `dr_pipe_lazy()`, 5576109; `tools/pipe_trap.py`; on the PC).
- **Run the disk images and key scripts on the host before the badge.** A
  headless build of the same emulator core with the same ini, disks and
  key script found two faults in minutes (a FAT boot sector without
  geometry, a game option). Each round on the badge costs 5 to 10 minutes
  and other sessions' time (tanmatsu-dosbox `tools/t386/hostrun.c`, `t386`
  branch).
- **A timer-driven music player: count, then capture.** Count the IRQ 0
  raised and taken with `--wrap` of `i8259_set_irq` and `i8259_read_irq`,
  and the AdLib writes with `--wrap=adlib_write`: the song gives the pace
  to expect (Wolfenstein 3D's first song is 4661 events over 80 s, 58
  writes a second). Then keep 10 s of the codec's input on the card and
  compare its spectrum with a WAV from the host run. The counts cleared
  the timer and the capture found the fault (`symptoms/7-sound.md`, last
  row; tanmatsu-dosbox 1fe19c4, 3d60fb8, `t386` branch; on the badge).
- **Compare host and badge frame by frame.** Run the same input on both and
  compare a hash of every frame. retro-go-tab5's host interpreter and badge
  dynarec split at frame 301, before any input. The cause was a difference
  in cycle accounting. Users saw only that keys were read but the menu and
  cursor did not respond (issue #3) (andjiang0083/retro-go-tab5
  `retro-go-p4/gbsp/components/gbsp-libretro/CMakeLists.txt:36-44`). For a
  PC game, the engine's own demo playback is the fixed input. Engines with
  demo playback (Quake's `timedemo`, Duke3D's and Descent's demos) also give
  a frame rate that two builds can be compared on, scene for scene
  (espressif/esp32-quake keeps a 320x200 switch "for comparison with" the
  published DOS results).
- **A game's own recorded demo tests a rewritten game logic.** The demo is only the player's keys,
  so one step or one random number that differs loses it. Duke Nukem II's goes through four levels:
  the ported logic is right as far as the demo goes when the log names all four, on the PC and on
  the badge. Look for such a demo before you write a comparison (annejan/tanmatsu-duke2 d5476a6,
  `tools/autotest/demo.txt`, `tools/tests/run.sh`; on the badge).
- **Check the tests too.** A review of Portals changed the code 21 times on
  purpose; 4 of the changes still passed `make check`, and each got a test
  (051446b).
- **Use an emulator's slow path as the oracle for its fast path.** Force
  every line through the cycle-exact path, render the same frame with the
  normal build, and diff the two pictures line by line. In tanmatsu-c64 the
  fast path read screen RAM where the VIC draws from the matrix it buffered
  on the bad line: 116 lines of an Edge of Disgrace frame differed, 0 after
  the fix (badgeteam/tanmatsu-c64 `main/src/VIC.cpp`, 950e9ed; PR #18, not
  merged; host build).
- **VICE can judge a C64 test ROM in one command.** With `-debugcart
  -limitcycles N` its exit code is the value that the test wrote to `$d7ff`, or 1
  when the cycles ran out. The vice-mcp build of `x64sc` under Xvfb also writes a
  real `-exitscreenshot`; the plain one gave an almost black picture there
  (badgeteam/tanmatsu-c64 NOTES.md, `CLAUDE.md`, "VICE as an oracle", 288b67e; PC only).
- **A jam that moves with load timing can be the program's own.** Change the
  drive's speed in the reference emulator before you hunt it in yours. Colors by
  Lethargy jams on the badge because its frame interrupt can overwrite the
  registers it saved. VICE plays it at 300 turns a minute and failed the same
  way at 299 in one run of two (badgeteam/tanmatsu-c64 `CLAUDE.md`, "Colors by
  Lethargy", 288b67e).
- **Stub the badge for a front end of your own.** Frotz's text front end ran
  on the host with stubs of the BSP, pax and FreeRTOS headers: key events
  come from a script file through `xQueueReceive`, and the cell grid is
  dumped. Timed reads must get the script's keys too, because Beyond Zork
  waits with a time-out. For a pixel screen, a pax stand-in of about 60
  lines (a rotated 480x800 buffer, rect, set and get pixel, an 8x16 font)
  and a PPM dump of the panel buffer show what the badge will show,
  rotation copy included. The first badge build worked
  (tanmatsu-frotz NOTES.md, not published; 431b768, 540739f).
- **No badge? Run the badge's own ELF on the PC.** tanmatsu-dethrace's
  `tools/rv32sim.py` is an RV32IMFC interpreter in about 530 lines of
  Python. It loads the ELF's allocated sections, calls one function, does
  the ROM's soft-float and 64-bit calls in Python with the same IEEE
  results, and counts instructions, loads and stores. `tools/setup_bench.py`
  feeds it inputs recorded on the PC build (every 20th triangle set-up) and
  writes the globals after each call, so two builds compare byte for byte
  (c8ebf07). It has no caches and no timing: it compares work and proves
  equal results, it does not predict a frame rate.
  tanmatsu-gta has the same in C for a whole frame: `tools/rvsim` runs the
  rasteriser, built with the badge's compiler, on a captured frame. It
  counted 25.4 million instructions where the chip counted 26.7, with the
  PC's picture. Captured frames hold game textures: never commit them
  (0105835, not published; build 22, on the badge).
- **Find where the game touches a buffer that the other core still draws
  into.** On the PC, let the worker run only inside a flush, `mprotect()`
  the colour and depth buffers `PROT_NONE` while jobs are queued, and let
  the `SIGSEGV` handler log the faulting instruction with its callers,
  flush, and return. One race gave the complete list: one function faulted
  every frame (2630 times). It also proves a wait unneeded: without the
  sky's wait, 0 faults
  (tanmatsu-dethrace `tools/pipe_trap.py`, f415acb; NOTES.md, builds 23 and
  31).
  The other way round finds who writes what the other core still reads, while both
  really run: make the textures and lightmaps of the running picture `PROT_READ`, and let the handler
  print `backtrace()`, open the page and return. It named five writers in Descent 3 in three runs of
  at most 100 s, without valgrind (annejan/tanmatsu-descent3 8c71154, `tools/pixel-watch.patch`; PC only).
  A system call that writes into such a page returns `EFAULT` and does not reach the handler.
- **A renderer on the other core reads textures one picture longer than the
  engine thinks.** One hook before pixels are freed, which ends the picture, is
  enough. Test it under the address sanitizer with texture stores that are far
  too small (300 KB in Descent 3), so that they are freed all the time
  (annejan/tanmatsu-descent3 a54a4c3, `patches/0043-*`; PC only). Let the second thread start
  3 to 8 ms late as well (`D3_OTHER_LATE_US` in `host/host_main.cpp`), and check every texture of a list
  when it is handed over and when it is done. Clean in ten levels, that said the race can give
  a wrong pixel and reads no freed memory.
- **Check old code against new where there is no clean boundary.** When a
  second copy of the code exists anyway, such as the second core's renamed
  objects, build that copy from the old source and the first from the new
  one, and let the "draw both ways and compare" mode do the rest. Prove the
  check first with a deliberate one-pixel change: an off-by-one in the new
  trapezium code gave 1111 differing triangles, the real change 0 in 162 k
  (tanmatsu-dethrace `tools/c1_objcopy.py`; NOTES.md, build 18, 93cfa94).
- **A hang that ThreadSanitizer does not see, and that a serialised mode
  (flush after each job) does not have, is a lost wake-up.** "Wake the
  worker if the ring was empty" misses a worker that has read the head,
  found the ring empty, and is about to sleep. The worker sets a `sleeping`
  flag before it reads the head a second time; the producer wakes it when
  the flag is set; both sides sequentially consistent
  (tanmatsu-dethrace `components/dethrace/port/dr_pipe.c`, `worker()`,
  4a584ac).
- **Check that the test data reaches the code you changed.** A DOS game on
  DOS/4GW (Doom 1.9) never turned paging on in DOSBox: 0 of 3000 frames, so
  it could not test a TLB change. Quake 1.06 shareware runs on CWSDPMI,
  which uses paging: on in 2982 of 3000 frames. Count it in the harness
  with the core's `PAGING_Enabled()` (tanmatsu-dosbox `hosttest/harness.cpp`,
  `run_tests.sh`; NOTES.md, not published; host build). CWSDPMI
  also puts its flat memory high: all 3823 pages that Quake links were in
  one block at linear 256 MB, so a TLB that maps the low 16 MB directly
  still hashed every Quake access (`components/dosbox/patch/dbp_tlb.h`,
  d5ecae7; the address from the host's `TLB_DUMP`). The same port's
  frame comparisons of Doom and Quake said "SAME" for four builds and had
  compared a menu: a game folder as content stops in DOSBox Pure's start
  menu. Give the EXE as content, and look at one frame of every test.
- **Time the platform's memory traffic before you scale a desktop
  number.** One software 3D scene was 29 times slower on the P4 than on the
  desktop (68.99 against 2.36 ms), but a plain fill of a 400x240 RGB565
  frame in PSRAM about 80 times (5.84 against 0.07 ms) (ponycamp-demo-2027
  `bench/2026-12-14-build2-show-log.txt` and NOTES.md; the
  badge's numbers on the badge).
  Drawing in software costs memory traffic too. By instructions Dune 2000 should have taken 4.3 ms a million; it took 8 to 10.
  callgrind with the badge's cache sizes showed 2.2 MB in and out a picture, and the pass from RGB555 to RGB565 alone took
  7.8 ms (annejan/tanmatsu-dune2000 v0.1.0, NOTES.md, "On the badge"; the times on the badge).
- **A forecast from the PC, and where it fails.** For code that runs on
  both cores, count instructions on the PC in a build where the "both
  cores" call runs its two halves one after the other on one thread: (work
  outside the call) + (work inside it) / 2, times 3.6 to 4.2 ms for a
  million instructions, was right to within 0.5 ms for six seconds of one
  scene. callgrind's `--toggle-collect=<function>` counts only the thread
  that entered the function: with worker threads it shows one core's share
  and a gain that is not there (forecast 24.5 ms, the badge 26.1). A fixed
  factor is wrong for small jobs: a boat of 10 pixels was 0.001 ms on the
  PC and 0.15 to 0.3 ms on the badge, where pixel code was 70 to 75 times
  slower; float code that works a sample at a time was about 200 times
  (152 s of a small synth: 0.08 s on the PC, 10.9% of a core on the badge)
  (annejan/tanmatsu-first-light NOTES.md, runs of 03:07, 05:32, 05:49 and 06:08; 4f57bbc;
  the badge's numbers on the badge). The factor is not the next project's:
  Pixel Heartbeat's was 50 to 65 (annejan/tanmatsu-brings-fire-back
  af8b3de, NOTES.md; on the badge). Measure it again for each.
- **Compare a software renderer with the GL one at fixed times of the
  engine's own benchmark flight.** The same camera path gives the same
  frames: with `RW_DUMP=<dir>` OpenRW's benchmark writes screenshots at 3,
  8, 13, 18 and 23 s, and the two sets go side by side (annejan/tanmatsu-gta
  `engine/openrw/rwgame/states/BenchmarkState.cpp`; host).
- **Check a new decoder against FFmpeg on the game's own files before
  anyone listens.** GTA 3's IMA ADPCM came out at 67 to 72 dB PSNR and its
  MP3 bit-exact, but for a lost last frame of 26 ms (tanmatsu-gta
  NOTES.md, item 10; host).
  **When the file carries the decoder's state, count where it differs from the running state.** Dune 2000's films
  write the ADPCM step index, times 32, before each piece of sound. The engine read it as the index, its clamp made that a
  legal 88, and each picture began with a burst. The record showed no gap and no late picture; the owner heard "a bit
  crunchy". A difference is a fault in the reading, not a resync. FFmpeg alone is no judge of Westwood's ADPCM: it rounds the
  steps another way and drifts, by up to 4000 of 32767 (annejan/tanmatsu-dune2000 v0.1.0, `0007-film-sound.patch`,
  `tools/test-decoders.sh`, NOTES.md, "The sound"; fault and cure on the badge, the comparison PC only).
- **Measure host memory with `SDL_VIDEODRIVER=dummy`.** SDL's `offscreen`
  driver loads Mesa, which the badge never has: 5.6 MB of a Half-Life heap
  by the session's massif run (annejan/tanmatsu-halflife NOTES.md). In a
  heaptrack of a GL game, take the driver's frames out before you judge
  the engine: 2.7 MB of OpenRW's 138.5 MB peak at the first count, and
  more once the textures load (tanmatsu-gta NOTES.md).
- **A lookup table can go when code is proved equal on every input.**
  Xash3D's software renderer has a 1.5 MB alpha table; a host test ran all
  12,884,901,888 inputs against the replacement in 75 s
  (annejan/tanmatsu-halflife `tools/scout/blendtest/test.c`).
- **Write-protect what a queued job reads.** Carmageddon's
  `FunkThoseTronics()` decodes the next frame of each animated texture
  into the texture's own pixels, and those textures are not in BRender's
  registry: a hash of every registered texture missed it. A PC build that
  traps writes to what the queued jobs still read found it at once, 5
  exact faults in 600 frames (annejan/tanmatsu-dethrace
  `tools/pipe_trap.py`, 2c2585a; NOTES.md, build 48).
- **A job that runs later reads its pointers later.** After Carmageddon's
  swap stopped waiting for the jobs, the fog pass read `gRender_screen`
  after `RenderAFrame()` had put it back, in frames with the screen wobble
  only: wrong pictures on the badge, another hash chain each run. Give a
  job copies of every pixelmap struct and setting it reads
  (annejan/tanmatsu-dethrace `port/dr_depth.h`, f64a923; NOTES.md, builds
  46 and 47).
- **Run the host build with AddressSanitizer and UBSan before the badge.**
  It found an out-of-bounds read in upstream OpenRW in the first minutes of
  a new game: water heights, index 128 of 48 (annejan/tanmatsu-gta, engine
  `GameData::getWaterIndexAt`, 2026-12-16; on the PC).
  Add random keys and a virtual clock, and start in every level: this found
  what normal play did not. In REminiscence (2005) it found two reads past
  the end, one of them only after more than 100 runs; a run is half an hour
  of game time and takes 4 to 8 s (annejan/tanmatsu-flashback f6a9a15,
  `sources.cmake`, `video.cpp` and `collision.cpp`). In
  cyxx/blues it found a null animation pointer, which is a crash on the P4,
  and a read outside a table at the end of a level (tanmatsu-prehistorik2
  82b258d, `components/prehistorik2/sources.cmake`).
  A game that many have played is no exception. Tux Racer writes before its
  ring of tracks (`track_marks.c`, index -1), and Abuse has a dangling
  reference in its garbage collector; there all 22 levels take 75 s
  (annejan/tanmatsu-tuxracer 01cff1b, `tools/patch.py`; annejan/tanmatsu-abuse b98888a,
  NOTES.md). A line that a modern fork "cleaned up" is a
  suspect: compare it with the original source.
  Fix the seed, so that a finding comes back. Both PC only.
  Start at every checkpoint too. A read outside a table gives another value with each compiler: on x86 often the zeros
  between two tables, which are aligned to 32 bytes there, on RISC-V the next table. Heart of Darkness' engine had two
  such reads. Then play chains, level after level and title, play, quit, play: it kept a level's objects in lists that pointed
  into a pool which the next level started anew, an endless loop or a crash that no single level shows
  (tanmatsu-heartofdarkness 925cd25, `sources.cmake`, not published; PC only).
- **Test a save with little memory.** Take the memory at the moment when the program creates the file, after its own check
  has passed (wrap `open`, `fopen` and `rename`), give it back at the rename, and load the file in the same run. In Total
  Annihilation every save was whole, and the load after it failed (annejan/tanmatsu-bytetactics v0.1.5,
  `tools/host/army/badgeheap.c`, NOTES.md, "Saves with little memory"; PC only).
- **A PC run with a virtual clock cannot be slow, so it finds no slow screen.** Let the clock move by the instructions
  (`perf_event_open`) and the bytes read (`/proc/self/io`), with factors from one record of the badge, and give each
  screen a limit in the script. With 3.5 ms a million and 9.4 MB/s Dune 2000's old menu took 594 ms, where the badge took 705
  (annejan/tanmatsu-dune2000 v0.1.0, `tools/test-pace.sh`; PC only).
  **Let the walk count what cannot be right, not only crash.** For a new collision code, Outlaws starts at random
  places with random headings, jumps and pushes, and counts the ticks outside every sector, inside a
  wall, and with a leap: 10 minutes of play from 60 places in each of 16 levels. A second program opens
  every door from both sides, walks through, and prints only the doors that fail. A test player that hunts and
  shoots belongs to it, under the sanitizers (annejan/tanmatsu-outlaws b9179a0, `roam()` and `doors()` in
  `tools/host/host.cpp`, `ol_test_player()`; PC only).
  AddressSanitizer stops at its first error. For all of them in one run compile with
  `-fsanitize=address,undefined -fsanitize-recover=all` and run with `ASAN_OPTIONS=halt_on_error=0`;
  the run option does nothing without the other. Forsaken's write to `Ships[255]`, far behind the table,
  was found only with both sanitizers (annejan/tanmatsu-forsaken 9032019, `host/port/build.sh`;
  PC only). Do this with every script before the first badge build. An over-read of a few bytes gives a right picture on
  the PC and a load access fault on the badge: that was the crash of Jack in the Dark, and one such run named the line
  (annejan/tanmatsu-aitd v0.1.0, `components/aitd/patches/0009-jack-bitmaps.patch`; the crash on the badge).
  A table with a range check in the debug build only hides negative indexes in the same way (annejan/tanmatsu-postal v0.1.0,
  `QuickMath.h`; PC only).
  Play several levels in one run, with sounds that still play when a level ends: Aliens versus Predator freed the owners of
  its sounds first, and each sound then wrote into freed memory. No level alone showed it (annejan/tanmatsu-avp v0.1.0,
  `MainGame_Deinit()` in `patches/engine.patch`; PC only). The sanitizer reports each place once, so a
  harmless report in a hot loop hides a real one there. Give a loop that reads whole words
  `no_sanitize("address")` and a check of the exact bytes with `__asan_region_is_poisoned()` (annejan/tanmatsu-postal v0.1.0,
  `check_run()` in `pp_draw.cpp`; PC only). Let a test print its failures to stderr: `abort()` does not flush a stdout that goes to a pipe.
  Fly every attitude and fight for long, in each game of an engine: a flight
  with much roll and pitch found a read before a table in OpenTIE, and four
  minutes of fight a write outside the picture in its 8-bit drawing, where
  the 16-bit path has the check. The CPU paths that a port uses can be the
  least tested part of an engine (annejan/tanmatsu-xwing 4a3dcef,
  `components/game/prepare.py`, `tools/scripts/tie_pad.txt`, `tie_fight.txt`;
  PC only).
  For the port's own code: a soak program with the app's key and clock
  rules in made-up time and random keys plays hours in about a minute. Put
  the player near rare things by hand; random flight never reached them. It
  found no crash in Nurd & New, and the one bug anybody could see, a shadow
  that vanished in the middle of a window, was found by the human watching
  the film: sheets of frames 0.05 to 0.1 s apart then showed the cause
  (annejan/nurd-and-new-2026 NOTES.md, "3.2.1", 2775cf5; the soak program is
  not in the repository; on the PC).
- **Quit in the middle of every kind of playback, once, under valgrind.**
  ScummVM's `SmushPlayer` deletes its Theora decoder, and the base class then
  closes and deletes `_videoDecoder`, the same object while such a film plays
  (v2026.4.0, `engines/grim/movie/smush.cpp:36`, `movie.cpp:57`; found by
  annejan/tanmatsu-grim, 40e5a07; PC only).
- **Start every level by itself, and check the count.** An engine that
  "plays all levels" may not have been played to the end: the last level of
  OpenTitusCEnhanced hangs for ever while its camera is set, in both games.
  A tour with skip keys that stops one level short does not see it; random
  keys in each level did (annejan/tanmatsu-titus 200798e,
  `components/titus/sources.cmake`, the change to `scroll.c`; found on the PC,
  the repaired levels run on the badge, 43a5c0a).
- **Asserts that are compiled out hide the first fault.** Write each place to the log once and go on. It cost nothing that
  could be measured on the PC (annejan/tanmatsu-avp v0.1.0, `ourasert.h` in `patches/engine.patch`; PC only).
- **Count the calls of the soft-float library before you change `double` to `float`.** A counting build of POSTAL on the PC
  gave an estimate of 2.8 ms a picture for the worst level, so nothing was changed. The badge's profile then showed 8 to 14%
  of core 0 in it: take such an estimate as the least (annejan/tanmatsu-postal v0.1.0 NOTES.md).
- **A reference emulator runs with no screen.** Xvfb, `xdotool` for keys
  and `magick import -window root` for pictures drive fs-uae;
  `parecord --monitor-stream=<its sink input>` records its sound. The
  Amiga port compared its CDTV player with fs-uae this way
  (annejan/tanmatsu-amiga NOTES.md, 2026-12-15; on the PC).
  fs-uae needs `WAYLAND_DISPLAY=` (empty) and `SDL_VIDEODRIVER=x11` too, or
  its window opens on the human's desktop and Xvfb stays black.
  Start Xvfb with `-noreset`: it resets when its last client leaves, so a pointer that `xdotool`
  set before the program started jumps back to the middle (tanmatsu-scummvm
  `tools/autorun_pc.py`; on the PC).
  `xdotool key ctrl+F5` can reach SDL as a plain F5: SDL asks for the state of Ctrl when it reads
  the key, often after its release. Use `keydown ctrl`, `key F5`, `keyup ctrl` with 150 ms after
  each (tanmatsu-scummvm NOTES.md (not published), f9f85e9; PC only).
  Give each run that goes on at the same time a display number of its own. A second Xvfb on a number in use
  ends at once, but the script then finds the first one's screen and goes on: both games share it, and the
  pictures are wrong with no error (tanmatsu-scummvm cd28bf0, `tools/autorun_pc.py`, `--display`,
  NOTES.md (not published); PC only).
  Take SIGTERM in such a Python script: without a handler it ends the script before its `finally`, and the game and its
  Xvfb go on running (tried on the PC; `autorun_pc.py` has no handler yet).
- **Count cache misses on the PC.** `valgrind --tool=callgrind
  --cache-sim=yes --D1=65536,2,64 --LL=262144,8,64`, with
  `--toggle-collect` on the tick and on the frame. In GTA 3 it showed that
  74% of a tick's misses came from loops over all map objects, which the
  PC's time profile hides (annejan/tanmatsu-gta NOTES.md, build 10;
  on the PC). In Tux Racer, with `--I1=16384,4,64` and `--LL=262144,8,128`,
  it named the same waiting write as the badge's profile, in ten seconds for
  60 pictures. Ignore what is in internal RAM on the badge. The plain counts
  agreed too: 18 % less for core 0 on the PC, 20 % less time on the badge
  (annejan/tanmatsu-tuxracer 1cb7632, NOTES.md; one course).
  For a time: with `--LL=131072,8,128`, misses times 187 cycles plus the instructions gave 47 ms for a
  round of Liquid War that took 48 to 60 on the badge (annejan/tanmatsu-liquidwar 05948b6, NOTES.md).
  Read the misses of the code too: Jazz Jackrabbit 2's engine of 1.8 MB misses
  about 2,300 lines of code a picture, and from flash that is more waiting
  (about 8 ms) than all its data in PSRAM (about 5 ms) (annejan/tanmatsu-jazz2
  e82de38, NOTES.md; estimated from the PC's count of 64-bit
  code). The cure is in `scaffold/toolchain.md`, "Hot code runs faster from
  PSRAM than from flash".
  Count the update function alone before the first badge run too. In Glest two
  loops, the path finder's search of its lists and the idle units' search for
  enemies, were 70% of the world's steps. Cheaper searches and a fog of war
  without a root for each cell took a step with four computer players from
  1.192 to 0.252 M instructions (annejan/tanmatsu-glest ffd9712, NOTES.md,
  `components/glest/changes.cmake`; PC only).
- **Compare a battle, not a function.** With a fixed random seed, count the
  units at fixed steps before and after a faster path finder or search: Glest's
  numbers were equal at all 60 checks in 24,000 steps. A count does not see a
  unit that stands elsewhere; a sum over the places would (annejan/tanmatsu-glest ffd9712,
  NOTES.md; PC only).
- **A profile without `perf`.** Let a perf event send a signal every million
  instructions, walk the frame pointers and name the addresses with
  `addr2line` (annejan/tanmatsu-descent3 ff11507, `host/host_main.cpp`,
  `tools/hostprofile.py`; PC only).
- **Fill the picture with noise before each frame.** Pixels that nobody draws
  then show (annejan/tanmatsu-jazz2 cc462a2, `host/host.cpp`, `J2_DIRTY`; PC only).
- **Make sure that two compared runs had the same start.** Give each run an
  empty save folder, because a settings file of an earlier run changes the
  scenes. Set the random seed before the level loads, not after. Look once at
  the picture of every level: a name that does not exist can fall back to the
  menu and pass every comparison. Test the step from a level to the menu too:
  Jazz Jackrabbit 2 crashed there on a stale draw list, with every picture of a
  level right (annejan/tanmatsu-jazz2 d9faf3f, NOTES.md, `j2_run.cpp`;
  PC only).
- **Count renderer work at the badge's picture size.** At 1024x768
  Half-Life's wall cache seemed to overflow in every frame; at 400x240 it
  did not. SDL's `video.cfg` can override `-width` and `-height`
  (annejan/tanmatsu-halflife NOTES.md, build 63; on the PC).
- **Compare an inexact renderer change inside the game.** Link a scratch
  build that draws each scene with the old and the new rasteriser and
  prints the PSNR (annejan/tanmatsu-gta, build 11; on the PC).
- **A picture that differs between two builds can be a blinking light.** Run
  each build several times before you blame the change, with a fixed frame
  time: what two runs of the old build differ is noise (annejan/tanmatsu-unreal,
  engine `Engine.cpp`, `BADGE_FRAME_TIME`; on the PC).
- **A step that leaves work out needs a switch that leaves it in.** Elite Force's renderer skips triangles
  behind far tiles. A PC build option draws every band with and without the skip in the same run and compares
  the pixels: 445 pictures were wrong over 66 maps, and 0 after the repair. Two runs compared would not have
  shown it, for half of the pictures of one and the same program differ from run to run (annejan/tanmatsu-eliteforce v0.1.0,
  `SGL_CHECK` in `components/softgl/raster.c`; PC only. The repaired page was then
  seen on the badge).
  The same holds for traces, bones and sound: work out both answers and count the differences. The check must not
  write its result before the second way ran: in Return to Castle Wolfenstein the caller's start was the place of the last
  result, and the check itself made the only difference that it found (annejan/tanmatsu-rtcw v0.1.0,
  `RT_CHECK_CULL` and `RT_CHECK_TRACE` in `patches/engine.patch`, NOTES.md; PC only).
  And it must keep up the tables that the skipped step kept, once something else reads them: later the fog read the
  table of far tiles, and the check told of faults in three levels that were its own (annejan/tanmatsu-rtcw v0.2.0,
  `SGL_CHECK` and `fog_over()` in `components/softgl/raster.c`, NOTES.md; PC only).
- **Choose a test's level by its name, and print the name.** A test that chose map 9 played another map once
  the list was sorted anew, and still gave a good-looking result. What showed it was the control run, which no
  longer agreed with the one before (annejan/tanmatsu-liquidwar NOTES.md; PC only).
- **Copy a build folder with `cp -a`, not `cp -r`.** `cp -r` makes the objects newer than your last edit, and
  nothing is built again. Look for a string of the new code in the result (annejan/tanmatsu-eliteforce v0.1.0, NOTES.md;
  PC only).
- **Compare speed over a fixed number of frames.** With a fixed frame time
  and a script that presses the keys, two builds do the same work. Without
  the fixed number, two runs of GTA 3 ended in different places, and a
  rasteriser that cost 20% more looked equal (annejan/tanmatsu-gta `RW_FRAMES`,
  `RW_FRAMETIME`, engine `rwgame/AutoPlay.cpp`; on the PC, the
  script also on the badge).
- **To move `double` code to `float`, keep the `double` code and check
  each `float` result against it over a long scripted run.** Count the
  differences to stderr, then take the check out. Unreal's traces: 0 of 5.4
  million culled nodes wrong, and 5 of about 600,000 cylinder traces
  differed, each a hit exactly at the end of the trace
  (annejan/tanmatsu-unreal, engine `TraceRayModel.cpp`, `TraceTest.cpp`;
  on the PC).
- **Build the prototype with `-m32`.** Pointers then have the P4's size, and
  an `LD_PRELOAD` library with a heap limit shows if a map fits
  (annejan/tanmatsu-unreal, `badge/heapcap.c` in its engine; on the
  PC).
- **Build the app's own sources as a headless 32-bit PC program too.**
  Quake III's `host/badge` compiles the app's sources, patches and port
  files with about 40 lines of stub headers, so its memory use is the
  badge's. Before the first run on the badge it found that the engine
  refused to write any file and that large pictures did not fit the zone,
  and it showed that 26 of the 30 maps load with 4 bots
  (annejan/tanmatsu-quake3 `host/badge`, 5fe2bd1; on the PC).
  Descent 3 compares such a program with the 64-bit one by a hash of the
  game's state: equal in 868 and 934 frames (annejan/tanmatsu-descent3 ff11507,
  `host/`; PC only).
  Let CMake and the host's Makefile read one file of defines and wrapped
  functions, so that both build the same program (annejan/tanmatsu-tuxracer 01cff1b,
  `components/tuxracer/game_flags.mk`).
  Build 1 then played on the badge at the first try. The session's
  reasons: those sources had run for hours on the PC with the badge's
  limits (32 bits, 12 MB hunk, 3 MB zone, the same port files), the
  software GL was checked there picture by picture, and a file write, a
  missing file and a full heap each had a message on the card
  (annejan/tanmatsu-quake3 NOTES.md, build 1; on the badge).
- **Time a new fast path on the PC too, not only its result.** Quake
  III's port built the sound decoder's table "at the first call", and the
  test read an entry that is 0 by right (`steps[0][0]`), so the table was
  built at every call: 31% of a core. The result was bit-exact, so the PC
  test passed; only the profile on the badge showed it. With the test on
  the last row: 13.3 to 15.3 fps (annejan/tanmatsu-quake3 patch 0011, ef0080a; builds 5 and 6, on the badge).
- **To test code that frees objects, make it run far more often than in
  the game, under the address sanitizer.** Unreal frees deleted actors at
  400 of them. The test set the limit to 8 to 10 (`BADGE_DELETED`) in a
  64-bit build with `-fsanitize=address`: bot matches, the intro, level
  changes, save and load (annejan/tanmatsu-unreal, engine `Engine.cpp`,
  6dddf364; on the PC).
- **Test a save format with load, save again, compare the bytes.** In
  GTA 3 this also found a field that upstream never set: new script threads
  now start with all fields set (annejan/tanmatsu-gta, engine
  `rwengine/src/engine/SaveState.cpp`, c29d2f98; build 56,
  on the PC and on the badge).
  Outlaws' engine had no saves. Its save is the changed state over a fresh load of the level, and one function for each
  module counts, writes and reads. The test, in 16 levels after 60 s of fights: save, load and save give the same
  bytes, and so do 20 s of play after two loads. Files with changed bytes and a right checksum go through the sanitizers too
  (annejan/tanmatsu-outlaws 5540e06, `ol_state.h`, `ol_save.cpp`, NOTES.md; the test PC only, saving and loading by hand on the badge).
  A save that holds the values of a new game proves nothing: change weapons, health and ammunition in it first
  (annejan/tanmatsu-postal v0.1.0 NOTES.md; PC only).
- **A key script with fixed time steps runs on the PC and on the badge.**
  With pictures saved on the card it proves the badge's renderer against
  the PC's without a human (annejan/tanmatsu-wipeout-rewrite
  `components/wipeout/port/wo_autorun.c`, `wo_script.h`, d1e9567; on the
  badge). With the real clock a script walks another way on each build, and two builds cannot be compared: let the game's clock
  go on by a fixed time for each picture while a script plays (33 ms: annejan/tanmatsu-avp v0.1.0, `avp_script_ms()` in
  `components/avp/port/avp_script.c`; on the badge). A command that puts the player somewhere must also let
  go of the keys and set the player's speed to 0, or the next picture is from another place (`go()`, the same file).
- **PIE code can be checked while the badge is in use elsewhere.** Run the
  loop's instructions, as `objdump -d` gives them, in a small simulator of
  just those instructions (12 here, 60 lines of Python) against the C
  formula. The loop was right on the badge the first time
  (ponycamp-demo-2027 session, 2026-12-19; the simulator is not in the
  repository).
- **One measured ratio turns the PC bench into a budget, and the ratio is
  the project's own.** PonyCamp's story takes 0.77 ms a frame on the
  desktop and 32.6 ms on the badge: 42 times. Nurd & New on the same
  engine: 0.41 and 28.55 ms, 70 times, and 0.46 and 33.9 ms with all of
  version 2, 74 times. Measure it once on the badge; then a shot can be
  judged on the PC before any upload (annejan/nurd-and-new-2026 NOTES.md, the
  probes of 2026-12-19; `story --bench`; on the badge).
- **To compare a film before and after a change, hash every picture and the
  sound, and wait until the script engine is ready before each step.** Two
  runs of the same program differ when the sound and Python race
  (annejan/badger-repl `src/play.c`, `film`; on the PC).
- **Look for jumps in a film by numbers, not only on contact sheets.** Take the
  difference of each two pictures of the PC's video and compare it with the median
  of its neighbours. In Unbroken that found four faults that the sheets did not
  show: a trigger that slipped, a camera that raced, a fade in 32 steps, and points
  that jumped at the start of a morph (tanmatsu-unbroken session, 2026-12-27; PC only).
- **A picture that is skipped must change the state as a drawn one does**
  (counters, clocks, dice). If not, a film that skips is another film, and
  a test from the middle shows other pictures. Find it on the PC: start
  from many places with skipped pictures before, and compare with the
  whole film byte for byte (annejan/badger-repl `src/demo.c`, `src/term.c`,
  `src/cave.c`, b8dc961; on the PC).
- **Log on the badge what the PC logs at the start, and compare the two
  lines as text**: where each camera way begins, a hash of the map, how
  many rivers. Speed numbers say nothing about whether the badge shows the
  PC's picture. First Light's line showed that the badge's land had had no
  rivers and lamps for 35 minutes: a request for 5.5 MB of work room in
  PSRAM gave NULL after the song had taken 13.4 MB first, and the
  generator went on without (annejan/tanmatsu-first-light `src/demo.c`, `demo_ways()`,
  `main/main.c`, and NOTES.md, 04:25; 4f57bbc; on the
  badge). For a map that is the same to the last bit on both, compile its
  making without fast-math and without joined multiply-adds: `#pragma GCC
  optimize("no-fast-math", "no-math-errno", "fp-contract=off")` over
  that part (`src/land.c`). GCC 15.2 for the P4 stops with an internal
  error when an `always_inline` function compiled with fast-math goes into
  a function under that pragma: give that part its own copy (the session's
  report).
- **The same seed gives another world on the badge when the order of two
  calls is the compiler's own.** `f(dice(6), dice(9))`: C does not fix which
  argument is worked out first. One dice for each statement, and
  `-ffp-contract=off`; then a checksum of the world is equal on both sides
  (annejan/badger-repl `mch2022/common/story.c`, `src/history.c`; on the MCH2022
  badge). On the Tanmatsu the world of the same seed is not the desktop's:
  hash d237d8cd on the PC, 7ae84c3d on the badge (the session names newlib
  and RV32's fused multiply-add; the cause was not checked here). So to
  prove that a change leaves the world as it was, take the hash on the
  badge before and after, not only on the PC. Descent 3 is the same: its state
  differed from the PC's in the first frame, and two badge runs were equal in all
  934 (annejan/tanmatsu-descent3 c124ebc, NOTES.md; on the badge). Work cut into steps must
  keep the order of the dice (annejan/badger-repl `src/history.c`,
  `history_fill()`, 4ffca9a; on the badge).
- **A desktop model only proves what it shares with the badge.** On the
  MCH2022 the app gave the FPGA's answer to the story with its first 18
  bytes still on it; the PC film handed over the bare window. The film was
  right, and on the badge the badger felt the world 36 pixels beside him.
  Now one function takes the whole answer in both. What found it: the same
  trace line, printed by both programs (annejan/badger-repl `mch2022/common/send.c`,
  `send_window()`; on the MCH2022 badge).
- **Pictures through ffmpeg: rows that alternate lose their colour in
  4:2:0.** Scale up with `flags=neighbor` first (annejan/badger-repl `tools/video.sh`;
  on the PC).
- A host test cannot see SD timing, memory limits or the panel: use the log.

- **A headless host build with the port's own patches proves a format
  change before a badge is there.** Julius: system stubs, a script of
  frames and clicks, PPM pictures and a malloc count took about 15 minutes
  and showed the change of stored pixels from 32 to 16 bits correct, before
  the first install (annejan/tanmatsu-julius `tools/host/host.c`, `build.sh`,
  417498e; the session's time).

### A random player

A script command that plays at random in the host build (`monkey <seed> <ms>`) found a null pointer in BStone
1.3.4 within a minute: ending a game with F7 before any enemy had killed the player. The scripts of the normal way
never met it, and 0.1.0 was released with it. A random player that jumps between levels also makes states that the game does not know: check each find with a
script of real keys before you call it a fault (annejan/tanmatsu-blakestone v0.1.1,
`components/bstone/port/bs_script.cpp`, `tests/endgame-aog.txt`; the crash on the PC, the repair also on the badge).

## Add logging and ask for one more try

When a report has no clear cause, add log lines around the suspect and ask the
playtester for one more run. Do this before any hunt with many agents. Duke3D:
8 agents worked 40 minutes on a menu fault and returned "not reproduced, no
root cause". A build that logged each key and menu row, plus one retest, took
four minutes, and the fault did not show again. More in `delegation.md`.

**When an emulated program spins, read the loop it sits in.** Dump the
emulated machine's RAM, disassemble the loop (undocumented opcodes
included), and work its exit condition through by hand. In tanmatsu-c64 that
found a wrong `LAX zp,Y` in one pass, after probes of the hardware state had
given three wrong explanations (`symptoms/4-hangs.md`; badgeteam/tanmatsu-c64
`CLAUDE.md:275-301`, 144623d). A probe build with every member public
(`-Dprivate=public -Dprotected=public`) reads that state without a change to
the source (c64-konsool-harness `lab_probe/Makefile:5`, not published).

**A fault that goes away under JTAG can be a watchdog.** OpenOCD switches the
watchdogs off when it halts the chip. Read the registers of the running chip
over the system bus, with no halt: `riscv set_mem_access sysbus`, `init`,
`mdw 0x50116000` (LP_WDT; bit 31 of config0 is "on"; annejan/tanmatsu-supertux
NOTES.md, 591fd82; on the badge).

**A dump of the panel does not need the ELF of the same build.** The address of
the BSP's `mipi_dpi_panel` from an older build of the app is often still right.
Check the value there first: a pointer to internal RAM, with two PSRAM
addresses at +60 and +64 (annejan/tanmatsu-grim NOTES.md, c77d869; on the
badge).

## Measuring traps, and the port kit's

- A count of the game's pictures stands still in a film and when nothing moves:
  "0 pictures in 5 s" at rest was no stall. Measure while the figure walks
  (annejan/tanmatsu-grim NOTES.md, c77d869). A mean over a whole run must leave the load out: POSTAL's parade
  had 17.6 pictures a second with it and 18.9 without (annejan/tanmatsu-postal v0.1.0 NOTES.md, "Badge run 3"; on the badge). A mean over 5 s also counts a
  loading time and the engine's own `SDL_Delay()` as work: drop that window and
  take the waits out (annejan/tanmatsu-supertux NOTES.md, 591fd82).

- `tpk_profiler` before port kit 7a3b66c sampled once a tick: with
  `CONFIG_FREERTOS_HZ=1000` the file holds 6 s, not a minute,
  `tools/profile_report.py` gives times ten times too long, and the game
  is slowed; its stop could wait for ever when the sampler task could not
  start. Since 7a3b66c it samples every 10 ms at any tick rate. Update the
  kit before you read a profile (annejan/tanmatsu-port-kit
  `components/tpk_profiler/src/tpk_profiler.c`, 7a3b66c; on the badge at
  100 Hz with the kit's example, at 1000 Hz in Blood's copy; found by
  Blood and Prince of Persia on the same day).
  It keeps the last 6000 samples, a minute at 100 Hz, and writes over the older ones. To profile the
  start of an app, let the run end within a minute: a run of 138 s left a full file with nothing of
  Blake Stone's start (annejan/tanmatsu-port-kit 3c4b4d4, `tpk_profiler.c`, `MAX_SAMPLES`; on the
  badge).
- Code that runs from PSRAM is missing from `tpk_profiler`'s backtraces
  unless the app names it: call `tpk_profiler_code_range(from, to)` before
  the start (port kit 7a3b66c). The stall record has the same rule: call
  `tpk_crashlog_code_range(from, to)` with the code only, or a stall in
  such code is named after the wrong function (port kit ee1a3d2, on the
  badge with the kit's example; found by annejan/tanmatsu-blood NOTES.md,
  run 7 against run 4, 6ac253c).
- A memory limit on the PC build must also cover `posix_memalign`, or an
  engine with its own allocator never meets it (annejan/tanmatsu-openkingdoms NOTES.md, a782672; PC only).
- A 1 ms sleep looks like "ready" in a profiler that samples from the
  tick: the task wakes at that same tick. Read the sleep loop before you
  call it a spin (annejan/tanmatsu-darkforces NOTES.md, run 6,
  `frameLimiter_end()`, 529a315; on the badge).
- The kit's log and heartbeat tasks run on core 1 at priority 3 and 2. A
  busy task there silences the log just when it is needed. Put both on core
  0 above the game (`CONFIG_TPK_SDLOG_TASK_CORE`, `_PRIORITY`,
  `CONFIG_TPK_HEARTBEAT_TASK_CORE`, `_PRIORITY`). The stall record keeps 16
  tasks, and the game's own was not among them: set
  `CONFIG_TPK_CRASHLOG_STALL_TASKS` above the app's count, 28 there, at 284
  bytes of RTC memory each (annejan/tanmatsu-wc1 2a9f3bf, `sdkconfigs/general`;
  the fault on the badge, the settings not yet).
- `until ! pgrep -f name; do sleep 1; done` never ends in a shell that was
  started with that text on its command line: `pgrep -f` finds the shell. Wait
  for the process id (seen on the PC).
- `tpk_crashlog_progress()` does nothing until `tpk_crashlog_watch()` is
  called, and the build does not warn (tanmatsu-pop NOTES.md, 9f68737, not published).

### Count before the second theory

RollerCoaster Tycoon 2 scrolled three times slower with a window open. A cure
from reading the source gained nothing. A debug build that logged paints and ms
for each window class, the painted rectangles and the window flags found the
cause in one run of 50 s: upstream's `ColourSchemeUpdate()` sets
`WF_TRANSPARENT` on every themed window ("no side effects" on a PC), so each
step of a scroll painted the view under each of them again, and the window 14
times a picture. With the flag only where a window is see-through: 9 to 12
pictures a second became 30.

- The flag had also undone an earlier cure without a sign. After a cure that
  sets a flag, log the flag from the running game.
- Measure in the state that a player has. Every scenario opens a window; saved
  games and scripts that click it shut hid the slow case for two days.
- A shot taken while the engine paints shows half-painted columns. Wait after a
  scroll before a shot that is compared: 2,927 pixels differed, then 44.

(annejan/tanmatsu-rct NOTES.md, 9a1f371; on the badge)

## What you want to know, and how to get it

| Question | How to get the answer |
|---|---|
| Did the app boot at all? | The "Game data not found" screen on the panel, and the first line of `log.txt`. |
| Which build made this log? | The build stamp in the log against `sha256sum` of the saved ELF files. |
| Did it crash, and where? | "The previous run crashed" in `log.txt`, then `addr2line` on MEPC, RA and the stack addresses with the saved ELF. |
| What happened just before the crash? | `log.old.txt`: the run that crashed. |
| Why is the log empty? | `fs stat` gives size 0: nothing was synced. Fix the fsync rule and call `sdlog_flush()` during start-up. |
| Is memory running out? | The heartbeat lines and the failed-allocation line. |
| Did it hang, and in which task? | The stall report in the next run's log, or the last heartbeat time against the playtester's account. |
| Which start-up step is slow? | The step trace with file counts for each step, and the warnings for calls over 300 ms. |
| Is the start-up time CPU or waiting? | The tick profiler: samples of the blocked game task, by function. |
| Which part of a frame costs the time? | The 5-second frame split line. |
| Which functions are hot in a frame? | The timer-interrupt profiler, or counters around the suspects. |
| How fast is it in this scene? | The fps overlay key, read out by the playtester. |
| Does the engine run with this data at all? | A native build and a headless run on the host. |
| Is the faster code still correct? | A host test against the engine's own function, case by case. |
| Does the picture still match after a renderer change? | A CRC of each frame over a paced demo, against the previous build. |
| Why did the playtester see something odd once? | More log lines around it, and one more try. |

## An LP core program without a badge

An LP core binary can be tested on the PC: a simulator of about 100 lines
runs the `.bin`, compares its output with a PC build of the same source and
counts instructions. `memset` is in the LP ROM and must be supplied; the
program is loaded 0x200 bytes into the LP RAM. The program then ran on the
badge the first time. The simulator counted 18.5% load at one cycle for an
instruction; the badge measured 29.3%, so about 1.6 cycles each
(annejan/tanmatsu-night-shift `desktop/lpsim.c`, `tools/lpsim.sh`, 2589f35; on the badge).

## A stand-in on the PC must keep the real part's contract

Jazz Jackrabbit 2 lost one of its four picture buffers at each level load. The
PC's stand-in gave out buffers and never asked for them back, so 43 levels
passed there and the badge hung at the fourth (annejan/tanmatsu-jazz2 2ef35f3, NOTES.md; on the badge). The same goes for paths: let the PC build ask for
files as the card's FAT does, with one case for all names, or a fault in that
code waits for the badge (annejan/tanmatsu-ultima7 45f7c25, `U7_ONE_CASE`,
`tools/host/build.py`; PC only).
A static PC build of ScummVM does not have the options that its plugin manager sets for itself. `configure --enable-plugins
--default-dynamic` and `#define UNCACHED_PLUGINS` give one with the badge's manager. **Rehearse the failure first:** the PC must give
the badge's own message before a repair there means anything; the first repair sat in a class that the PC does not use
(annejan/tanmatsu-scummvm v0.9.2, NOTES.md, "Run 1 on the badge"; the failure on the badge).

**A PC build with its own display code cannot show a fault of the badge's.** The Atari ST's menu came out as stripes on the
badge: a page with lines of 800 pixels was handed over as one of 832. Compile the badge's own file on the PC
too, with stub headers and a display that knows the line length of each buffer; `-Wl,--gc-sections` drops what the test does not
call. Let each stub keep the real function's rule: one that never says "busy" hides a wait without end
(annejan/tanmatsu-atarist v0.1.0, `frame/test_badge.c`, 90be436, 1d13c9b; both faults on the badge). The stripes were
already in a picture that the first run's script had kept: after a run look at the menu's pictures too, not only at the game's.

**A budget in milliseconds that suits the PC can mean one step a picture on the badge.** Elite Force
skips a scene by running game steps for 12 ms a picture. One step takes longer than that on the badge, so
the skip was slower than the scene, and the tour's pictures showed only its dots. With 300 ms the scene was
over in 15 s (annejan/tanmatsu-eliteforce v0.1.0, `SP_SKIP_BUDGET_MS` in `patches/bridge.patch`; both on the badge). Look for
such budgets where an engine skips, catches up or streams, and try them on the PC with 0. The log had said
"loaded" for that level: look at the pictures before you call a level seen.

**To see a lock fault on a fast PC, slow down the step that is slow on the badge.** The Neverhood's loader
kept a lock while it unpacked, and the music waited for it. With only the card's reads slowed the repair looked
useless. With 1 us more for each unpacked byte, inside the lock, the PC showed the badge's hole (327 ms, the
badge 297), and the repair took it away there; on the badge 113 ms was left (tanmatsu-scummvm a697b89,
NOTES.md (not published); the session's build script, `SLOWCPU`; `audio.md`, "the archive's lock").
Let a model of a slow card cut large reads as the badge does. With 940 KB read in one piece two blocks of sound took
0.31 and 0.36 s on the PC; with pieces of 128 KB, the speeds measured on the badge and a faster unpacker there was
none over 20 ms, and the badge had no gap in 290 s (tanmatsu-scummvm NOTES.md, not published).

**A PC build that helps itself hides the badge's fault: give it the badge's files and limits.** Return to Castle
Wolfenstein had 8 places for files that stay open, and `chateau` did not load on the badge. The card of the test builds
had the game in 13 files, with which 11 of the 32 levels need 9 or 10 places; the four files that players make need 5,
so they were not hit. The PC had said nothing, for three reasons: a model that could not be opened came from a copy in
memory, one file took no place, and the last run of the whole game had the players' files. So let a fallback serve only the
one cause that it was made for, count the same places, set the badge's limit for open files (`setrlimit()`), and test with a
copy of the very card. The error text stood for three causes and cost a round on the badge: now it says which, no
place, cannot open (with the `errno`) or compressed (annejan/tanmatsu-rtcw v0.2.0, `Card_File()` and
`Card_Fault()` in `patches/engine.patch`, `open_files()` in `host/null.c`, NOTES.md, "Too few places for open files"; the
fault on the badge, the count of places on the PC).

**Count the open files at each level of a run of several levels, as you count the heap.** After six levels of Magic
Carpet 2 the badge could open no more files ("no free file descriptors", after 98 s), and the PC, which allows 1,024, had
said nothing. `fstat()` over the numbers gives the count on both. ESP-IDF answers `ENFILE` where Linux answers `EMFILE`. The
cause was a handle in a block that a `memset()` cleared: look for a `memset()` of a struct with a `FILE *` in it. And keep
`errno` right after the open, before the log changes it: the error page had guessed its reason (annejan/tanmatsu-magiccarpet v0.1.0,
`plat_files()` in `host/pc_platform.cpp`, `patches/0013-files-left-open.patch`, `mc_lost()` in `port/mc_front.cpp`; the
fault on the badge).

**Test vector code for its edges, and test the test.** A vector loop that counts down before it looks runs 2^32
times for a count of zero, where the C twin does nothing, so no PC run shows it: 14 of 106,561 of Masagin's pictures
crashed in the simulator. Let the C twin stop the PC's program at a count under one, and draw the scenes densely on
the PC after each change (`main/raster.c`, `first_block()`). Then break each vector function on purpose
once: one test copied only zeros, and passed with a function that never read its source (`main/vec.h`,
`vec_test_each()`; tanmatsu-masagin 1596e8a; the repaired code ran on the badge).

**The C library is a stand-in too.** glibc gives a block for `malloc(0)` and the badge gives NULL, so a stop at a
change of level in Return to Castle Wolfenstein showed on the badge alone. With NULL for 0 bytes in the PC's
`malloc()`, and a line that names the caller, the PC build stopped at the same place at once. Do it for the port's
own code only: the PC's libraries count on a block. The address sanitizer has its own heap, so that build needs
`-Wl,--wrap=malloc,--wrap=calloc,--wrap=realloc` (annejan/tanmatsu-rtcw v0.1.0, `nothing()` and `__wrap_malloc()` in
`host/stats.c`; the stop on the badge, the rest PC only).

## Cut the power on the PC

Count the writes and removals on the card's folder, stop the program at step N,
start it again and look if the old or the new game is there, whole; do this for
each N. Exult passes it for a first save, a save over an older one and the
emergency save. It does not test a write that the card did in part, or a
damaged FAT (annejan/tanmatsu-ultima7 99d12c4, `tools/host/cut_test.py`;
PC only).

Do the same for a full card: give the stand-in card n free bytes and let a write past them be cut
short, for a row of sizes from 0 to more than a save needs. After each run a new start must load the
old save (and the player saw a message) or the new one. Strife passes 11 sizes from 0 to 400,000
bytes and a cut at each of the 35 writes of a save: 27 times the old save, 8 times the new one, and
no leftover folders (annejan/tanmatsu-doom 8267203,
`tools/hosttest/test-strife.sh`, `limited_write()` in `host.c`; PC only).

## Two memory faults named by numbers

- **The size of a failed allocation names its owner.** 13,631,488 is 13 * 2^20:
  one buffer that doubles. The free memory in the log gave its rate, 4.5 KB an
  object, and that pointed at a list that waits for a flush which nobody calls
  during the job. Give such a buffer a limit of its own (annejan/tanmatsu-rct e502cf4,
  `kListPendingMost` in `rct_store.cpp`, NOTES.md; the numbers
  from the badge, the rest PC only).
- **"The breakpoint never hit" proves nothing before gdb printed "Breakpoint 1
  at".** A batch gdb that sets `break __libc_malloc` before `run` on a dynamic
  program answers that it is not defined, and goes on. Read the first lines
  (annejan/tanmatsu-rct c4cc1b1, NOTES.md; PC only).

## A host scout of an SDL 1.2 game without a debugger

Under Xvfb: `SDL_VIDEODRIVER=x11` (without it sdl12-compat could not set a
video mode), keys with xdotool, pictures with ImageMagick
`import -window root`. Such a game may ignore SIGTERM: `kill -9` by pid, or
old copies keep writing the same log. SDL makes a quit event of SIGTERM, and a
hung loop never reads it. `timeout -k` around a test script does not help: it
ends with the script, and the game runs on. Put the limit on the game itself,
in the script (annejan/tanmatsu-ultima7 8b328d7, `tools/host/run.py`; PC
only). Heap and frames where
`ptrace_scope 1` refuses a gdb attach: an `LD_PRELOAD` library that counts
`SDL_Flip`, prints `mallinfo2()` on SIGUSR1 and a backtrace for each
allocation over 200 KB (annejan/tanmatsu-descent2 `tools/host-probe.c`, e387649;
PC only).

## One input script for the PC and the badge

One script format for the host build and the badge's debug build
(`<ms> key|move|down|up|shot|end`) lets a walk through the menus be made
on the PC in seconds a try and then run unchanged on the badge, with kept
pictures (PPM on the card) as proof (annejan/tanmatsu-fodder `port/of_script.cpp`,
e78b163; on the badge).
A measuring run gains the same way: Outlaws' list of fixed views and walks shows a bad line or a missing file on the
PC first, and three of the badge's pictures differed from the PC's by 12 to 77 of 96,000 pixels
(annejan/tanmatsu-outlaws 5540e06, `tools/bench/measure.txt`, `ol_bench.cpp`; on the badge).

- **Compare every picture of the badge with the PC's by pixels, and explain each difference.** For an emulator, a cartridge
  that the test makes itself shows what the console reads from its controllers as bands of colour: two pictures then
  check a key, a gamepad's button or a paddle, and no assembler is needed. Of 79 pictures 67 were equal; the others showed
  the volume, which a person changed during the run, and games that had moved on
  (annejan/tanmatsu-atari7800 v0.1.0, `host/make_tests.py`, NOTES.md; on the badge).
- **A script's settings stay on the card.** The second run starts with the first run's choices, and the player's next start
  opens in the test's folder. On the PC use a new card for each run; on the badge let the script put its choices back
  (annejan/tanmatsu-atari7800 v0.1.0, `host/test_app.py`; on the badge).
  The other way round, a line that sets a value at the start hides the saved setting that the same script wants to
  test: leave the volume out of a script that asks whether the volume was kept.
- **A script can pass in front of a black screen.** After a saved game was loaded the picture stayed black until a key
  was pressed, and every "expect" line passed (a 1990s flying game; on the badge). Let the
  script fail on a picture with under 3% of its pixels lit, and look at all pictures of a run once, on one sheet.
- **Let the script walk the menus too.** Key names, waits and pictures found
  what a race test does not: buttons behind a box, and results lost because
  the folder was not there yet. Run the badge's own list of scripts on the PC
  under AddressSanitizer first: a script that started a race without the menus
  left their state empty, and the end of the next race read a null pointer
  (annejan/tanmatsu-tuxracer 01cff1b, `tr_game.c`, `key_script_frame()`,
  `next_run()`; the null pointer on the badge).
- **A script made on a fast PC plays another game on the badge.** An enemy
  hits, a life goes, and the next key lands in the wrong screen. Go to a level
  that must be tested in a script of its own, from the menu, with no play
  before it (annejan/tanmatsu-titus 43a5c0a, `tools/autotest/titus-last.txt`;
  on the badge).
- **Move an emulated pointer by a distance, not by a key held for some milliseconds.** The same script hit its icon
  on the PC and went 10 of 320 pixels too far on the badge. Its line "in the cockpit" was in the record all the
  same: a script's own words prove nothing, so compare its pictures with the PC run's, page by page
  (annejan/tanmatsu-atarist v0.1.0, NOTES.md, "On the badge", `host/scripts/speed.txt`; on the badge).
  And read how near the script goes before you call a miss a fault of the port: one stopped within 9 pixels of a small bag
  (annejan/tanmatsu-scummvm v0.9.2, NOTES.md; PC only).
- **Start each walk through the menus from the same saves.** A saved game adds
  a menu entry and moves every later step. Clean the saves between runs, or
  count from the last button (annejan/tanmatsu-abuse 31983e7, NOTES.md;
  on the badge).
  A script that saves starts with an empty save folder: Rise of the Triad asks "Overwrite?" when the
  slot is in use, and the second run of one script failed 3 of its 26 checks for that alone, 0 with
  the folder empty again (annejan/tanmatsu-rott 5d643fa, `tests/badge/run.txt`; on the badge,
  the cause read in the code, `rt_menu.c`).
  On the PC give each run a settings folder of its own too: a game speed that was saved made the same script fail
  (annejan/tanmatsu-dune2000 v0.1.0, `tools/first-mission.sh`; PC only).
- **Look for a key that goes on in every first screen and menu and does nothing in the level.** In
  Duke Nukem II that is Space: the script presses it 16 times, a second apart, and it does not
  matter how many first screens there are (annejan/tanmatsu-duke2 d5476a6,
  `tools/autotest/make.py`, `to_level_1()`; on the badge).
- **A test that walks must check that the player moved.** Two of Exult's passed
  while the opening scene held the player still (annejan/tanmatsu-ultima7 8b328d7,
  `moved` in `u7_script.cc`; PC only).
- **A measuring script must not write the player's settings**: it changes them
  for its runs (annejan/tanmatsu-tuxracer 01cff1b, `tr_game_may_save()`). It must not run with them either: the player's settings played a
  film of 2.5 minutes and a scene that holds the hero. Bring the test's own and
  put the player's back (annejan/tanmatsu-ultima7 b5c0903, NOTES.md; on the
  badge).
- **An error screen that waits for a key stops a test with nobody there.** Give
  it a time after which it goes to the launcher: 20 s in Exult's debug build,
  120 s in the release. It should also say what was saved and how to load it. An
  engine's error code can be 0, so do not take 0 for a normal end
  (annejan/tanmatsu-ultima7 45f7c25, `patches/9a-error.patch`, `main/main.c`;
  the 20 s on the badge, ba9ab46).
- To reach a death, the next level or the end, change a copy of the game's own
  script (annejan/tanmatsu-abuse b98888a; PC only). A test key that ends a
  battle must do all that a real death does: Glest counts a building until it
  is taken off its side's list (annejan/tanmatsu-glest ffd9712, `App::test()` in
  `components/glest/replace/app.cpp`; PC only).
  A test command that wins the level shows the results, the next level and the credits in a minute.
- **Let the script aim at things, not at places on the screen.** With "my unit 3"
  and "the nearest gold" as targets, a script played Glest's basic tutorial to
  its victory, and a change of the camera does not break it (`host/tests/basic.txt`
  and `App::test()` there; PC only).
- **Put the script between the engine and `SDL_PollEvent()`**
  (`-DSDL_PollEvent=u7_poll_event`). It then also runs in conversations,
  menus and films, where a hook in the main loop stands still. The scout's
  clicks had missed Exult's conversations for that reason (annejan/tanmatsu-ultima7
  f0b20f3, `port/u7_script.cc`; PC only).
- **A "shot" writes the last picture, not the next one.** A screen that is
  drawn once gives no next picture: Flashback's help screen looked black.
  Keep the last picture that was shown (annejan/tanmatsu-flashback f6a9a15,
  `keep_shot()` in `host/host_platform.c` and `port/fb_tanmatsu.c`; PC only).
- **Look at what a key does in the game before you measure with it.** "LEFT
  held" walked Grim Fandango's hero into a wall, and the degrees a second
  from it meant nothing. Log place and direction at each frame, and read the
  raw series before the sum (annejan/tanmatsu-grim fd87067, NOTES.md, "Round 6 on the
  PC"; the wrong number on the badge, its cause found on the
  PC).
- **To see whether a memory cut loses anything**, play one script in the
  build with the cut and the build without it. Compare a number made from
  the ground and the things around the hero at 16 places, each visited
  twice. Leave out people and animals, because they walk about
  (annejan/tanmatsu-ultima7 `port/u7_script.cc` `sum()`,
  `tools/host/tests/bg-sums.txt`, dc07269; the badge gave
  the same 33 sums as the PC, b5c0903).
  Read in all that the count looks at first (`ensure_chunk_read()` there): a
  build that reads ahead has more around the hero, which looks like a fault
  (0a1efe0; PC only).
  Descent 3's check hashes all objects and all polygons in each frame of a
  tour with fixed time steps, and keeps a picture at some views. Four things
  got past it or spoilt it (annejan/tanmatsu-descent3 1de3c16, `tools/cmprun.py`,
  `cmplog.sh`, `run32.sh`; PC only):
  - A refused sound leaves state and pictures equal. Compare the kinds of
    warnings in the two logs as well.
  - Script modules of another build do not load, and the game plays on without
    them, with fewer instructions and less memory. Fail on that log line.
  - An engine with its own signal handler can leave a crash with exit code 0.
    Look for the last line of the plan, not for the code.
  - A script read fields that nobody had set, so the state changed with every
    change of the heap's layout. Zero the heap in both builds, and give such an
    engine zeroed memory on the badge too.
  - Prove a shortcut a second way: a build that does the full work beside it and
    counts the differences (ea6960b, `host/build.sh check`; PC only).
  - A change from double to single precision is meant to differ. Compare it with
    chaos, not with zero: run the old build again with every robot moved by
    0.0001 units and see how far that grows (`tools/floatcheck.sh`; PC only).
- **A script that plays blind can press a destructive key in a menu.** A
  fight's keys reached X-Wing's menus, where Backspace opens Delete Pilot: the
  pilot of the script existed already, and the clicks had gone elsewhere. Check
  that the game is in flight before those keys (`must fly` ends the script),
  save an early picture, and test on the PC with the files that the card holds
  (annejan/tanmatsu-xwing 9d266b3, `components/game/port/sw_script.c`; NOTES.md,
  "On the badge, second slot"; on the badge).
- **Count each wait of a script from when the line before it was done**, not from
  the start: a level that loads slowly breaks fixed times. Let a cheat of the
  script (kill, go to a column) act only while the engine is in a level: the
  pointer to the last level can be one to a dead stack frame (annejan/tanmatsu-supertux 27d572d,
  `port/sx_script.c`, `sx_test()` in `port/sx_engine.cpp`; PC only).
  Or hold an order such as "finish this level" until the next step of a level, and carry it out
  there: given at a fixed time, it lands on a loading screen as soon as a bonus screen takes longer
  (annejan/tanmatsu-duke2 8782350, `test_wanted` in `components/duke2/port/dk_shell.c`; on
  the badge, through all 32 levels).
  Best is to wait for a screen by its name, with a limit, and to hold a click until the game has made two pictures with it:
  else one slow screen fails all that follows (annejan/tanmatsu-dune2000 v0.1.0, `until` in `port/d2k_script.cpp`; on the badge).
- **Look for the game's own cheats before you write test code.** PowerSlave's cheat line takes `LEVEL n`,
  and two scripts of 146 and 114 s went through 19 levels on the badge. `CREATURE n` puts a monster at the
  start, which made the fights for AddressSanitizer on the PC. They showed that monsters without a target look at
  sprite -1; the repair is one zeroed entry in front of the array. Type another letter before a cheat word: the
  game's matcher drops the letter on which half a match fails (annejan/tanmatsu-powerslave 6fdfb57, NOTES.md,
  `sprite_s` in `components/exhumed/patches.cmake`).
- **A copy of an engine's settings can change them.** The constructor of
  SuperTux's `PlayerKeymap` resets the global key table, so each copy of that type
  put the default keys back. Copy the plain values (same port,
  `port/sx_engine.cpp`; PC only).
- **Start every level or set once and press every key in it.** This sweep found
  five faults that stop Grim Fandango and that the scripted runs before it had
  not met: two in the reader of the set files, game files lost to the port's own
  language filter, a draw-call buffer too small for two sets, and a save
  before the game has a set. Start the game fresh for each of the 129 sets,
  because a jump from set to set leaves state behind (annejan/tanmatsu-grim
  a7547cd, after the inventory key's crash of ba7ae5b; PC only).
  For a game with rooms, put the player into every room, at the free point farthest from the walls, taken from the
  room data. That showed four engine faults of Alone in the Dark that a walk through the first floor does not
  (annejan/tanmatsu-aitd v0.1.0, `tools/rooms.py`; PC only).

## A timedemo of your own, and a Quake-family engine with nobody there

- A game without demos in its data (Hexen II) still gets a timedemo: record
  one on the PC with a script of `+forward`, `wait`, `-forward` lines
  (`record bench demo1` first, `stop` last) and put the `.dem` on the card
  (annejan/tanmatsu-hexen2 `SCOUT.md`, b1e0d3c; on the badge).
- A trigger file on the card with seconds and engine arguments
  (`110 +exec test.cfg`) and a cfg with `wait` lines between commands
  (`map`, `+attack`, `timedemo`) covers a level load, play and the timedemo
  in one unattended run, and leaves by the power-button path
  (annejan/tanmatsu-hexen2 `components/hexen2/port/h2_tanmatsu.c` `read_autorun()`,
  9670860; on the badge).
- An id Tech 3 server ignores a client's second command within a second, and the test then measures
  something else. Set `sv_floodProtect 0` on a test server (ioquake3 `code/server/sv_client.c`, 2d3151f), and do not run
  two measuring scripts at once: they share the server and the output.
- Three more traps of that family, all in ioquake3 2d3151f. `CL_Netchan_Encode()` reads `string[1]` of an empty server command,
  so a command list that gives `""` from read-only data makes wrong keys. `RE_EndRegistration()` binds every picture at the end
  of a load, and `GL_TextureMode()` many of them, so reading a picture at its first use saves nothing until both are
  changed. `GLYPHS_PER_FONT` has no brackets, so `GLYPHS_PER_FONT * 80` is a wrong number (`q_shared.h`; met in a sister game, PC only).

## Log the stack's high-water mark in the heartbeat

Descent II's level load used 244 KB of a 256 KB PSRAM stack that was enough
for Descent 1: 12 KB left, seen only because the heartbeat logs the mark.
Log it in every port and read it after the first level (annejan/tanmatsu-descent2 run 3
log, `dxx_tanmatsu.cpp`, 91934e3; on the badge).

sdl12-compat on the PC overruns its own texture when an SDL 1.2 game
changes from a small mode to a larger one in a window (valgrind: invalid
write in `SDL_UpdateRects`), and glibc aborts with "corrupted double-linked
list". It looks like a bug of the game: run valgrind before reading the
game's code, and test low modes on the badge (annejan/tanmatsu-descent2 NOTES.md, 9237585;
PC only).

## Build the patched tree for the PC too, and compare pixels

**Force a new code path for every input.** A path for large files only is hardly
tested by the few large files. In annejan/tanmatsu-rct two environment variables
(`RCT_OBJECT_FILE_FROM`, `RCT_RLE_PIECES_FROM`) lower the limit, so that every
object goes through it; the sprite pack must then be the same to the byte
(7085b5e; PC only). And do not run a test that makes and removes
a folder of links while another test reads it: 47 of 196 loads failed that way.

**Run every PC test before each release.** A test that copies the patched files breaks when a later patch needs a new
function of the port, and nobody sees it until it runs again. Blood's comparison of the demos stood broken from the CD music
to 0.1.1 (annejan/tanmatsu-blood v0.1.1, `tools/host/prepare.py`, NOTES.md; PC only).

**A menu tested by a script of the player.** Run it on the PC through the badge's own
event structures, with a clock that moves only when the menu waits. Two rules make it
strict: the menu that still waits at the script's end fails, and so do steps left
over when the menu returns. Then put faults in on purpose. One of ten was not found,
because the data was symmetric: slots 1 and 3 used, 2 and 4 empty, so Left and Right
gave the same record (annejan/tanmatsu-port-kit 833b136, `components/tpk_menu/test/script.h`;
annejan/tanmatsu-picodrive be768c4, `tools/host/test_menu.c`; PC only).
`tpk_menu_ask()` does not break lines: one with more than about 85 letters loses its middle. Break it with `\n`, and
look at each error page once; `tpk_menu_draw.c` makes its picture on the PC with a few lines of C
(annejan/tanmatsu-magiccarpet v0.1.0, NOTES.md, the page "Too many files are open").
`script.h` tests a menu in C++ too: include it inside `extern "C"`, and let the app take the card's
folder from a define that the test sets (`-DBS_SD_MOUNT=...`). `tpk_menu_ask()` takes no key in its
first half second, so the script waits 600 ms before it answers (annejan/tanmatsu-blakestone e910653,
`tests/menu/test_menu.cpp`, `run.sh`; PC only).

**Did the engine's code change at all?** Compare `objdump -s -r` of each object from
both builds after `objcopy -g`: the debug sections hold the build folder's name.
`objcopy -O binary` of an object that is not linked is no comparison, because its
sections all lie at address 0 and cover each other: 204 of 619 KB were compared.
Equal code is not equal timing, so the speed still comes from the badge
(annejan/tanmatsu-picodrive be768c4, NOTES.md, "The common menu"; PC only).

**A renderer of your own is compared with the original by eye.** Build the original engine for the PC with Mesa's software
OpenGL, and put one small file into both builds that makes pictures from the same places. For Return to Castle
Wolfenstein's fog, 27 levels with 4 to 6 places each side by side showed four faults that no number had shown
(annejan/tanmatsu-rtcw v0.2.0, `host/views.c`, `RT_VIEWS`, NOTES.md; PC only).

Build the patched engine for the PC with upstream's own build, and compare
screenshots with the unpatched build pixel by pixel after every patch. For
OpenRCT2 it found a `thread_local` crash, a wrong handle limit and a broken
patch before any badge time was spent. Compare pixels, not files: two PNG
files of one picture differed in metadata. First compare the program with itself. Descent 3
drawn on two cores differs from its own second run, because the game changes lightmaps while
the other core reads them; draw on one core for the comparison (annejan/tanmatsu-descent3 72bfd10,
`D3_DRAW=6`, NOTES.md; PC only). The limit of the comparison: the PC build linked
the real libzip, libpng and threads, so two faults passed it and showed
only on the badge. Give the PC build the badge's stubs too
(annejan/tanmatsu-rct `tools/host/build.sh`, 2459b9e; PC only).

To count pixels that a renderer never draws, draw the view twice over two clear colours and count
the pixels that differ. One "unused" colour is not enough, because the art can hold it
(annejan/tanmatsu-outlaws ef15644, `undrawn()` in `tools/host/host.cpp`; PC only).

A handle kept in a pointer field needs a limit below the lowest address the
process uses: on a non-PIE x86-64 program the image starts at 0x00400000,
so "below 0x01000000 is a handle" took a real pointer for a handle
(`rct_store.h`; PC only).

A `Stack protection fault` is in the port kit's crash record like any other panic. It is easy to miss:
the start right after the crash writes the report and goes to the launcher, and the next start by hand
renames that log to the old one (`log.old.txt` in the kit's example). Read the old log too; one more start and it is gone.
"Code addresses on the stack" can be missing, because the words there belong to the array that did
not fit; MEPC and RA name the function (annejan/tanmatsu-port-kit fb028e7, README.md, "A stack that
overflows is in the crash record", with a record of Tyrian's; the example's test `stack`, 2779480; on the badge).

**Measure a change with a switch in one run, not with two builds.** Script
commands (`engine threads 1|2`, `convert 1|2`) around the same scripted
scroll gave before and after on the same park, seconds apart. The scroll
must move the view by a fixed step a picture (`engine scroll dx dy
pictures`), not hold a key: a key scrolls by game ticks, so a slow picture
scrolls further and costs more (annejan/tanmatsu-rct `port/plugin/rct_engine.cpp`,
c070c5d; on the badge).
Keep the old path behind such a switch for one build. It also answers "is
this slower than yesterday": the old drawing gave 7.5 to 8.8 pictures a
second in the new build too, and yesterday's 10 to 13 came from another
route (annejan/tanmatsu-rct db4610f, script commands `toolbars` and `rows`, NOTES.md
run q1; on the badge).

Two shots of "the same view" taken seconds apart differ where the game
animates: 14 pixels of a moving sign there. Look at the box of the
differing pixels before you call it a fault (the same port, 438fa6e; on the
badge).

A static `std::condition_variable` that a detached thread still waits on
hangs the PC test build at exit: allocate it and never free it (the same
port, `core/rct_pair.cpp`; PC only).

**Time the parts of a frame from outside the engine.** `-Wl,--wrap=` on each
part's entry function (CPU cores, line renderer, sound chips), a macro that
subtracts the time of wrapped calls inside a wrapped call, and
`esp_cpu_get_cycle_count()` as the clock: `esp_timer_get_time()` twice a call
can cost more than the part. `--wrap` only catches calls between object
files; a call inside the defining file stays direct (annejan/tanmatsu-picodrive `TIMED` in
`components/picodrive/port/pd_core.c`, `wraps.txt`; on the badge).

**Take the include paths of the PC build and of the component from one
place.** PicoDrive's `unzip.c` includes `<zlib.h>`: the PC found it in
`/usr/include`, the badge build did not (the core has its own in `zlib/`;
same source, build only).

**Build the patched files for the PC before the first badge run.** Not only
upstream: the copies that the badge's configure step makes, with the port's
functions as libc calls. In Redneck Rampage it found a crash at the first
log line in two minutes (the port logged before the console existed; the
unpatched PC build did not have it), and it gives pictures, a heap peak and
a save and load test while the badge is taken (annejan/tanmatsu-rr 3c36a86:
`tools/host/prepare.py`, `hosttest.sh`; PC only).

**Reading the numbers** (annejan/tanmatsu-openttd a4ea5ca; on the badge):

- "Ready" samples at `esp_crosscore_int_send` under `vPortYield` are a task
  in `vTaskDelay(1)`, caught at the tick that woke it: idle time, not work.
- A figure "since the last stats line" includes a screenshot taken in
  between (2.5 s for 800x480 to the card). Log the stats before the dump.
- With nobody there, `badge_look` is black at night and `badge_listen`
  could not tell short beeps from the room. Frame dumps prove the picture;
  a loudest-sample figure in the heartbeat proves that the mixer makes
  sound, not that it is heard.

**Soak in a busy scene, with the game's periodic work in it.** Ten minutes
in an empty park passed. 28 minutes in a park with 250 guests found that
every autosave failed, file handles ran out and the music ran dry, all
without a crash. Search the log for the engine's own error lines too
(annejan/tanmatsu-rct 6b517b8; on the badge).

**A scripted scroll takes one step for each drawn picture.** The engine
asked for input more often than it drew: 60 steps were gone in 17 ms, and
all later numbers came from another path. Log the view's place before and
after a block (same port; on the badge). A script file that the app removes
after use must be uploaded for every run.

**Measure a scroll three times: there, back, there.** In OpenTTD the first
way over new ground cost 22.7 ms of drawing a tick, the way back 11.3 and
the same ground again 8.9. The difference is sprites that are read from the
card the first time (annejan/tanmatsu-openttd 6f3bfd5, NOTES.md run 8; on the badge).

**Log where the game is in every line of a timed run.** A scripted jump into
Grim Fandango's casino loaded it, and within 7 turns the game walked on to
another set by itself. Only the set's name in each line showed which set the
numbers belong to (annejan/tanmatsu-grim f23b516, `components/scummvm/port/grim_test.cpp`; on the
badge). Check the game's mode as well: with the whole intro on the card, the
casino phases of a later run measured a film (9fa84eb, "Fourth badge test"; on
the badge).

**The microphone needs daytime.** At 20, 35 and 45 % volume it could not
tell the game, or a 1 kHz tone, from the room. Plan that proof for when
nobody sleeps, and until then report the digital peak as only that (same
port; on the badge).

**Put several test jobs in one trigger file** (ROM, seconds, options, pad
script; one screenshot and one record line each): a 6 minute slot gave five
measurements. Compare the app's size in AppFS pages with the free pages
before the slot, not in it. When room is short, test with the release
build: it was 160 KB smaller, and `tpk_heartbeat_record` writes the numbers
to the card without a log (annejan/tanmatsu-picodrive `docs/badge-runs/`; on the badge).

**To find what grows in a long run**, on the PC: keep every live block with
its call stack (`backtrace()`, 8 addresses) in the malloc wrapper, dump the
live bytes per stack at the same place in the game twice, and subtract. One
73 s run named three causes that a peak figure had not shown (annejan/tanmatsu-grim
`scout/hook.cpp`, `scout/heapdiff.py`, ee7cca7; PC only).

Numbers to compare a Build engine port with: Redneck Rampage (Rednukem),
level 1, debug build with music and sound: 53 to 60 pictures a second at
320x200, 36 to 44 at 400x240, 24 to 35 at 640x384, 21 to 29 at 800x480;
the level loads in 1.2 s; 7.5 MB of PSRAM free at the lowest (annejan/tanmatsu-rr f65d410; on the badge).

To compare the CPUs as well, give the PC build and the badge build the same
fixed step, a constant `time()`, `-ffp-contract=off` and `-fwrapv`, and make
a checksum over all pictures. The 32-bit and the 64-bit x86 build of X-Wing
agree this way (annejan/tanmatsu-xwing dd14785, `tools/host`; not
compared with the badge yet).

### A script for a scene that comes late

- Give the script a command that runs the world without drawing. Glest's night
  battle, eight minutes in, came after 11 seconds (`skip`, in
  `components/glest/replace/app.cpp`); the whole run took 95 s.
- A profiler that keeps the last 60 s shows how the game ended, not its slowest
  minute. Write a script that ends in that minute (`tools/autotest/night.txt`).
- A battle of two computer players can end before the script: after 9 of 11
  minutes, and the last pictures were black. Test for the game's end, and look
  at the triangle count before a stretch counts.
- Read the settings file on the card before you put a test's setting back. The
  player had changed the volume since.
- One frame buffer read over JTAG can lack its overlay, because it is the one
  being made. Dump both.
- A picture written to the card can take longer than a scripted key press lasts.
  The next key is then lost and the script is one step behind for the rest of
  the run: Hocus Pocus 0.1.2 stood in its menu at 60 pictures a second and looked
  like a hang; the same script passed the second time (on the badge). Wait for a
  state ("expect", "wait menu") after each picture, not for a time.
- A silent console does not prove a hang either. Read the frame buffer and the
  task's place over JTAG, twice, before you call it one (same run).
- A pointer moved by time misses an icon when the emulated machine starts a
  little later. Insert the disk and press keys instead (annejan/tanmatsu-atarist
  0.1.1; on the badge).
- A fetched picture of 0 bytes is the fetch, not the game: look for "written" in
  the log and for the folder in the source first (annejan/tanmatsu-rtcw 0.2.2:
  `SHOTS` is `/sd/rtcw/shots`; on the badge).

(annejan/tanmatsu-glest NOTES.md, 4fef48b; on the badge)

The kit's `tools/profile_report.py` (c2030ba) hands every address to
`addr2line` on the command line. A profile of 6,000 samples with stacks fails
with "Argument list too long"; give the addresses on standard input.

## Test the input path, not only the engine

Put the mapping from the badge's events to the engine's in functions with no
task and no queue. That file builds on the PC with the BSP's real
`bsp/input.h` over three stub headers (`esp_err.h`, `freertos/FreeRTOS.h`,
`freertos/queue.h`). On the badge the same script lines go through
`bsp_input_inject_event()`, so the task and the queue are in the test too
(annejan/tanmatsu-openttd f529889, `ottd_input_map.c`; on the badge. annejan/tanmatsu-picodrive `tools/host/test_input.sh`).
Neither way tests the BSP's task that reads the keys (`playtest.md`, "What makes
a build worth an upload", rule 8).

Or run the badge's whole input file on the PC. About 300 lines of stand-ins for
queues, tasks and the BSP play a list of keys and leans through Tux Racer's
`tr_input.c`. That tests the wiring which a test of the maths leaves out: a
setting after a restart, messages, the raised keyboard task
(annejan/tanmatsu-tuxracer 30ce318, `tools/host/badge_fake.c`; f653759,
`test_keep.sh`; PC only). Descent 3 does the same, and logs the ship's speed and
turn, so that a script shows what every key does in the game (annejan/tanmatsu-descent3
c31b69c, `host/play_shim.cpp`, `host/ship.py`, `host/keys/`; PC only).
PowerSlave's PC build runs all of the badge's sources with a clock of its own: each FreeRTOS task is a
coroutine (`ucontext`), and `vTaskDelay()` moves the clock. All 20 levels, the film, the credits and every
menu ran there first, and no run on the badge crashed (annejan/tanmatsu-powerslave 6fdfb57,
`tools/host/host.cpp`, NOTES.md).
Outlaws runs the real files for app, input, video, sound and menu over a false queue, clock and panel, and plays every
scenario twice, by keys and by pad. That found four faults: a space bar that fired and jumped (`input.md`), a menu
opened again within 250 ms and drawn on an empty page, a button that closed the menu and also acted in the game, and
a volume number that did not change (annejan/tanmatsu-outlaws 2023306, `tools/host/badge/badge_test.cpp`; PC only).
Doom's test does it for Strife and Hexen with one file of stand-ins (722 lines, and 133 of false
`esp`, `bsp` and `freertos` headers), in 32 bits under AddressSanitizer and UBSan. It takes its list of
files out of the badge's `engine.cmake`, so a new file there is in the test too, and a script line
`expect map == 2` ends the run with a fault when it is not true. The clock moves only when the game
waits, so a script always plays the same game, and 53 s of Strife take 4 to 11 s (annejan/tanmatsu-doom
8267203, `tools/hosttest/host.c`, `build.sh`; PC only).

**Test a pad from its raw reports, with the port's own input code.** The kit's
`badge_hid` and `hid-host` run on the PC as they are, over stand-ins for
FreeRTOS's queue and about ten calls of Espressif's HID host driver. The
component's `test_native/test_descriptors.h` has the descriptors of real
controllers. Several ports do it (PC only). A menu that draws only on a change
gives a script no picture, so a pad test there proves nothing: start a level
and compare the scrolled picture (annejan/tanmatsu-abuse b98888a, `host/test_pad.sh`). Examples:

- Tyrian plugs devices in and out by script: before the start, after it, with
  a mouse beside the pad (annejan/tanmatsu-tyrian `host/usb_sim.c`,
  `host/test_pad.sh`, 2220cfb).
- X-Wing checks its table of buttons for five controllers
  (annejan/tanmatsu-xwing `tools/host/hid_test.c`, a424bc0).
- Redneck Rampage saves and loads by pad, and pulls the pad out with the
  stick held, with pictures as proof (annejan/tanmatsu-rr
  `tools/host/rn_host.c`, `prepare.py`, 259048e).

**Test the port's buttons on the badge with made-up USB reports, when nobody will play a small
fix.** The script is in a test build. Its bytes go through `badge_hid`'s own decoder, not to the
port's functions behind it, or a swapped button would stay hidden. The app then compares what the
engine saw, writes "18 good, 0 bad" and leaves by itself; a watchdog ends it when it hangs. Play
the same script on the PC first: that finds the faults of the script. X-Wing and TIE Fighter 0.1.1
were released on such a run, and their texts say that nobody played them by hand
(annejan/tanmatsu-xwing 72501da, `components/game/port/sw_usb_test.c`, `tools/scripts/`; on the
badge). It does not test the USB host or a real device.

A scripted run that reads the USB console leaves the USB host off. Say in the
notes of the first release that no test covered the two together
(annejan/tanmatsu-rr NOTES.md, "F2 and F3 with the run key held").

## Test records and timed runs

- **The test itself can slow the build that it measures.** Descent 3's key test read the free
  memory every 20 ms through a helper that also walked both heaps with interrupts off, so its
  pictures a second could not be given as the release's. Read what the test does on each poll before
  you quote its rates (annejan/tanmatsu-descent3 8c71154, `d3_keys.c`, `pause_ms()`; on the badge; how much it
  cost is not known).
- **A script and a person at the keys do not mix.** The owner took a scripted
  run of Grim Fandango for bad controls, and their keys spoiled the next
  measurement. Say when to keep off the keys and when it is their turn; do not
  count a run in which other keys came in. The script must not play in the
  owner's save slot (annejan/tanmatsu-grim c77d869; annejan/tanmatsu-supertux
  `tools/autotest/panel.txt`).
- **Say what a test picture shows before it counts as a pass.** A black picture
  with a box was called "the hallway" for a day; it was the game's own message
  box, too large for the panel (annejan/tanmatsu-grim NOTES.md, c77d869).
  The same for a test's input: a folder `gog`, made of links to Steam's files to try names in capitals, was
  taken for GOG's edition hours later. Run `ls -l` on it before you write "tested with" (annejan/tanmatsu-rtcw v0.1.0,
  NOTES.md, "Lessons for the skill").

- A test job must not write its record to the card while the thing that it
  measures is on the card: it waits for the card's lock, and the game with
  it (0.5 s and 31 underruns). Note it when the other task is done (annejan/tanmatsu-picodrive
  NOTES.md, the run of 12:38; on the badge).
  A single note is such a write too, in the caller's task: `tpk_heartbeat_note()` opens, writes and
  closes the file before it returns. Called inside a game step it made the longest step 28 to 39 ms,
  where periods without a note had 2.7 to 6.8 ms. Compare the longest step with and without a note
  before you look for a cause in the engine (annejan/tanmatsu-hocus 8cb61df, NOTES.md, "Run 1";
  on the badge).
- `tpk_heartbeat_note` takes a line of any length from port kit 91e977e on. An older kit cuts it at 240 characters, and the
  result is often at the end: put it first there (annejan/tanmatsu-picodrive NOTES.md, the same run; on the badge).
- Fix `time()` with `-Wl,--wrap=time` in a scripted host run: games take the
  random seed from it. A checksum over all pictures then proves that a
  faster renderer draws the same (annejan/tanmatsu-xwing 90d645a).
  To compare the PC with the badge a fixed seed is not enough: glibc and
  picolibc have different generators. Give scripted runs a generator of
  their own (`__wrap_rand`). Three PC runs with equal counts had proved
  nothing: they had started in the same second (annejan/tanmatsu-wc1 2a9f3bf,
  `components/wc1/port/wc_game.c`; PC only).
  A C++ engine can take the seed from `std::chrono`, which a wrapped `time()` does not reach:
  bstone's comes from `system_clock`. With a clock of your own in the host build, take the seed from
  that clock too, or two runs of one script differ (annejan/tanmatsu-blakestone,
  `components/bstone/patches.cmake`, `id_us.cpp`; PC only).
  Send every clock of the engine through the port's (`clock()`, `gettimeofday()`, `std::chrono`): one that is left out
  also lets the game's time pass in the port's own menu.
- A fixed step can make the badge run faster than real time. Speech plays in
  real time, so scripted clicks in the menus come too early, and X-Wing never
  left the concourse. Run the menus in real time and switch the fixed step on
  in the flight. Look at a picture of the run before you use its numbers
  (annejan/tanmatsu-xwing 17334e4, `tools/scripts/xw_speed.txt`; on
  the badge).
- Keep test pictures out of the measured part. One of 192 KB, written to the
  card line by line, took about 0.73 s; seven of them added 4 ms to the mean
  of 1260 frames (annejan/tanmatsu-xwing 17334e4, NOTES.md; on the
  badge). It holds up music that streams from the card too: in Little Big Adventure
  the longest sound block was 1.2 to 1.6 s in the stretches with a picture and about
  10 ms in the others. A run of 38 s without any picture had 11.1 ms at most. Judge
  sound only in stretches without one (tanmatsu-scummvm NOTES.md (not published), 9518ec4;
  on the badge).
- **A picture taken in play makes the sound gaps that the test then counts.** The game's own task writes it to
  the card and stands still for 0.2 to 0.6 s, and a ring of 65 ms runs dry: seven pictures in
  play, seven steps in the count, and none elsewhere (annejan/tanmatsu-picodrive 579419e,
  `docs/badge-runs/2026-12-28-menu-test-2.txt`; on the badge).
  Make the picture a pause, with silence into the ring and its time out of the figures: four
  pictures then made no step (fb2350b, `2026-12-28-menu-test-3.txt`; on the badge). Or copy the picture and let a
  task write it: Dune 2000 lost 180 to 220 ms a picture before (annejan/tanmatsu-dune2000 v0.1.0, NOTES.md; on the badge). What stays is a state
  loaded into the running game: 32 to 88 ms of the game's task for 141 KB, one gap or none.
- **A flight by script can measure sleeping robots.** Descent 3's level 8 gave 20 pictures a second
  in scripted flights, and 12.5 and then 16.1 in one where the robots were awake (another place, with
  snow outside). In the PC's instruction count a walking robot costs at least 13 times a standing one, and
  there were 24. Measure a fight, or force the state so that it repeats: `D3SCOUT_WALK=8`
  keeps them walking (annejan/tanmatsu-descent3 72bfd10, NOTES.md, patch 0056; the speeds on
  the badge, the cause and the switch PC only).
- **Bring the enemies to the player for a measured fight.** To stand the player where soldiers stand
  was not enough in Return to Castle Wolfenstein: none of them saw the player. A cheat of the port,
  `fight <n>`, puts the nearest n living enemies on a free place in view, turns them to the player
  and sets their sight of the player. Log how many fight in each tick, so that the figures show that
  they did. The same place went from 14.4 to 10.5 pictures a second (median) with three soldiers,
  and the slowest tenth from 11.7 to 5.7 (annejan/tanmatsu-rtcw v0.1.0, `Cmd_Fight_f()` in
  `game/ai_cast.c` of `patches/engine.patch`, `tools/tour.txt`; on the badge).
- **Log each gap in the sound with its time and length, and each picture over 90 ms with the time of
  its parts and the KB read.** On one clock they name the cause of a gap without a second run
  (annejan/tanmatsu-descent3 551e816, `port/play/d3_sound.c`, `port/plugin/d3_main.cpp`; on
  the badge).
- **Give each screen a stretch of its own, and the longest frame its time.** A mean of 92 ms over several screens hid a main
  menu of 705 ms. A longest frame of 171 ms stood in two records without a cause; with "at 2174 ms" beside it, it was the
  test's own line, which waited for the test's own picture (annejan/tanmatsu-dune2000 v0.1.0, `scripts/screens.txt`,
  `port/d2k_measure.cpp`; on the badge).
- **The longest picture of a measured stretch says nothing about a sound that did not play in it.**
  Blake Stone's stretches had 16.9 ms as the longest picture, while each AdLib effect stopped the
  game for about half a second: only digitised effects had played there. Count the starts of sounds
  and log the longest one by itself. Look also at each script step that takes far longer than on the
  PC with the badge's times: a step of 28.5 s was the only sign (annejan/tanmatsu-blakestone 20d11f4,
  the script line `sounds` in `components/bstone/port/bs_script.cpp`, NOTES.md, "The
  statistics, and the start of a sound"; on the badge).
- **Before you name a cause for a count, follow the count line by line.** The totals of
  those jobs had said "at Save, at Load and at a start that goes on", in two reports. The
  lines showed a step at each picture and nowhere else. Where two events lie between the
  same two lines, say that the record cannot part them (the same NOTES.md, "After the slot").
- callgrind with `--toggle-collect` lost part of the work in a program with
  its own scheduler (2.7 against 4.3 thousand million instructions).
  Compare the total with `perf_event_open` first (annejan/tanmatsu-xwing 90d645a).
- A developer option that starts a mission directly can skip set-up of the
  input. Check a normal start as well (annejan/tanmatsu-wc1 3f7fb99, `scout/hook.c`).
- **Saves made on the PC can test late levels on the badge** when the engine writes whole structures and their size and alignment
  are the same for the 32-bit PC compiler and the RV32 one. Compare `sizeof` of each type in both first. Dune 2000's
  last mission and a battle with 200 units ran that way (annejan/tanmatsu-dune2000 v0.1.0, `scripts/late.txt`, NOTES.md; on the badge).
- While the owner's data is on its way, test the port with a sister engine
  and its free data: one CMake variable for the engine's folder (annejan/tanmatsu-tyrian a549f3d).

## The badge's own object files in a simulator

Descent 3's badge objects link with a bare main and 200 lines of file calls, and
run on the PC in a small RISC-V simulator with the P4's caches. A level loads in
a minute. Level 8's state hashes equal the badge's, which no PC build managed.
Most parts of a picture came within 5% of the badge's times, objects 11% low, with
1.3 cycles for an instruction, 10 for a miss in the first cache and 187 for
PSRAM. It gives the cost and the cache misses of each function without a badge
(annejan/tanmatsu-descent3 08df721, `tools/rv/engine.sh`, `tools/rv/enginecost.py`;
compared with two badge runs).

It works before there is an app: Masagin's renderer ran in it with a bare main of 46
lines, and gave ms, cache misses and instructions by source line. With half of the work
for each core, the mean of each scene over 20 ms was 0.76 to 1.29 times the simulated
one on the badge, so it told which scenes are slow. A factor for each scene from the first
badge run did not make it exact: two scenes foretold at 20 pictures a second had stretches at
15 in the second (annejan/tanmatsu-masagin 6640403, `host/rv/`, `SCOUT.md`).

**A total can come close while its parts are far off, so fit the prices to the first badge log.** For
Forsaken the simulator foretold 46 pictures a second in the middle and 35 in the slowest tenth of one mission,
26 and 19 in a heavy one; the badge gave 48 and 36, 20 and 16. But the game's part took 8.9 and 26.4 ms
where the simulator had 2.8 and 12.3, because it charged a line of code from flash like a line from PSRAM.
Run the same tour in both, log one line a second, and do least squares on lines of data and lines of code: 104 seconds
gave 379 cycles for data from PSRAM and 1,872 for code from flash, beside a drawing core. That holds for core 0's
own work, game and triangles (1.8 ms off, rms); the drawing did not fit (8.7 ms). (Alone they are
187 and 1,305: `scaffold/toolchain.md`, "Hot code runs faster from PSRAM".) That named 5 and 8 ms a picture
of waiting for code. The next build, with that code in PSRAM and less work on light and corners, made
56 and 41, 29 and 23, with sound added (annejan/tanmatsu-forsaken bb154e1 and c742672, `SCOUT.md`, "On the badge";
on the badge).
One price was less than half of the truth: a film's decoder, 9 ms a picture by the simulator, took 20.5 on the
badge (annejan/tanmatsu-rtcw v0.2.0, NOTES.md, "The film").
Aliens versus Predator took Forsaken's prices for a line and 1.31 cycles for an instruction, and got ms by source line for the
whole game. It foretold 55 to 60 ms a picture in front of a waterfall; the badge took 50 (annejan/tanmatsu-avp v0.1.0 `tools/rv`, NOTES.md,
"Speed").

Such a simulator can check the heap too. Never give out a block twice, leave room between
blocks, keep one state byte for each byte, and print each access outside a block
with its callers. It sees faults in the badge's own C library, which the
address sanitizer of a PC build never runs: that is how a write behind a file's
buffer was found (`storage-memory.md`, "fwrite() fills the buffer, then
fputc()"; annejan/tanmatsu-descent3 2bdb455, `heap_malloc()` in `tools/rv/rvsim.c`,
`CHECK=1 tools/rv/play.sh`; PC only).

## A tour of every scene, and a log that can answer

- **Take every exit of every level by its own trigger.** Read the triggers from the map files, fire each
  from a fresh start, and compare the player before and after. For Elite Force that is two minutes on a PC for 168
  changes. It found a crash and three dead ends that loading the maps by name had not
  (annejan/tanmatsu-eliteforce v0.1.0, NOTES.md; PC only).
- **Compare the packed data with the original, not with what a run opened.** A run of 9 s in each mission does not open what
  a player meets later. List every file of the original paks that is not in yours, converted ones by the
  hash the engine looks up, and explain each. The same for the engine's fixed tables: one script over all skins
  found the one with 54 surfaces for a table of 32, a white leg that the engine only warned about
  (annejan/tanmatsu-eliteforce v0.1.0, `tools/pack.py`).
  Then play the same script from the pack and from the originals: results and sound must be equal in every level.
  And do not leave out an archive by its name: the shouts of Outlaws' enemies are in `oltaunt.lab`, which looks like
  multiplayer only (annejan/tanmatsu-outlaws b9179a0, NOTES.md, `tools/pack.py`; PC only).
- **A test must show that it tests.** The first comparison of fights gave the same health in every row: the command
  that places an enemy was not known, and later the enemy had no orders and stood still. Look at one picture
  before the numbers, and give a test enemy the campaign's own script (same source, NOTES.md; PC only).
- **Play every level in one session too.** Each of Elite Force's 66 missions was right alone; one after
  the other showed a sound table that was full after about 21, and a write past a string that broke the
  heap in one mission, both faults of the original game. A guard of 16 bytes behind each block of the
  engine's heap, looked at when the block is freed, names the block (annejan/tanmatsu-eliteforce v0.1.0, `host/stats.c`,
  NOTES.md; PC only).
- **id Tech 3 reads past the end of two small tables where it joins curved surfaces.** `R_StitchPatches()` asks for
  `widthLodError[k+1]` and `heightLodError[k+1]` also in the loops that count down from the last column or row;
  `[k-1]` is meant. The address sanitizer stopped there in one level of Return to Castle Wolfenstein, and in another
  at `weapAlts[]`, which has no entries for the weapons of monsters. The first fault is in ioquake3 too
  (`renderergl1/tr_bsp.c`), so repair it in each port of this engine (annejan/tanmatsu-rtcw v0.1.0,
  `patches/engine.patch`; PC only, ioquake3 read in the code).
  A run through all its levels found one more: `zombieHitTimes[anim][cs->animHitCount]` is read before the count is
  compared with 3, and `warriorHitTimes` too (same patch, `ai_cast_func_attack.c`; PC only).
- Let the engine's own console go through every scene under the address
  sanitizer. Little Big Adventure 2 asked for cubes 1 to 222 in 519 s of game time
  with no player: no error, 220 loaded. Its longest times are the sanitizer's, not
  the game's.
  Jump into a room in the way a saved game restores it, and the tour tests loading too. For the 241 places of The
  Neverhood that took 16 minutes, and it found a sound that played on from freed memory when its room closed: it had
  started again before its end, and the engine knew only the second one (annejan/tanmatsu-scummvm v0.9.1, `_olderHandles`
  in `components/scummvm/CMakeLists.txt`; the tour is not published; PC only).
- Read one full log on the PC before the badge slot, and ask whether it can answer
  the slot's questions. There a test picture, and then the loading, was the
  longest turn of every scene and hid the camera cuts. Take the pictures' time
  out, count the first turns of a scene apart, and log each long turn with its
  time in the scene.
- **Count, over all levels, the things that end up without a picture, and read their names.** Outlaws 0.1.0 had been
  played and tested, and 28 kinds of things were not drawn, tables, chairs and statues among them: they name no file, and have
  a picture under their own name (annejan/tanmatsu-outlaws 2403685, `ol_item()` in `ol_level.cpp`, `CHANGELOG.md`; PC only).
- Log every arrival of a USB device with its name, not only the first. After
  Descent 3's first flight by hand the log could not say which device was in
  (annejan/tanmatsu-descent3 08df721, `work/play1/d3-log.txt`; on the badge).

(annejan/tanmatsu-lba2 890837b, `components/lba2/port/lp_engine.cpp`, `lp_frame_begin()`,
NOTES.md; PC only, but for the last point)

From Forsaken (annejan/tanmatsu-forsaken 9032019, NOTES.md; PC only):

- **Ask the engine whether the tour's camera is inside the walls.** The middle of a room's box often is
  not: 11 of 48 rooms in one mission. From outside every room is in view, which gave 6,479 triangles in
  place of 3,190 and, in the simulator's estimate, a slowest tenth of 4 pictures a second in place of 19. Leave those rooms out, and log how
  many (`views()` in `run.c`).
  In an id Tech game take the places from the map's own entities, the first lump of the `.bsp`: where an enemy
  starts, a player can stand. A guessed place in Return to Castle Wolfenstein was inside a wall, and the missing
  ceilings looked like a fault of the renderer (annejan/tanmatsu-rtcw v0.1.0, NOTES.md, "Lessons for the
  skill"; its script `host/scripts/milestone4.txt` is not published; PC only).
- **Whether a mission can end can be worked out from its data.** After the load, dump triggers, doors,
  enemies, pickups and the ways between rooms, and compute what can be reached. Try the method on
  missions that are surely good first: all 19 of those came out with an end, and 9 of the 13 with enemies that
  the engine does not know came out without. It finds missions that cannot end; it does not prove that one can.
- **Then let the engine play its own triggers in a test build**: each enemy dies by the game's own function, and
  a test player goes through every trigger, pickup and door, also after a save and a load
  (`host/port/kill.c`). It found a fault of the original too: an area with a delay asked again at each
  picture and filled the queue of 210, and the other delayed triggers were lost.
