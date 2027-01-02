# Input: badge keyboard, USB mouse and gamepad

How to give a 1990s PC game its keys, its pointer and its pad on the badge.
Read it when you write the input layer of a port, when a key stays down, when
"the mouse works in the menu but not in play", and before you add
`components/badge_hid`. The base `tanmatsu` skill already says that the badge
has six function keys, that a game reads SCANCODE events and tests
`BSP_INPUT_SCANCODE_RELEASE_MODIFIER`, and how `.ascii` differs from `.utf8`.
That is not repeated here. BSP facts are from badge-bsp 2.0.3, which all seven
ports use: the six, and Supaplex (tanmatsu-supaplex). "Not yet published"
means: in a local commit or working tree only.

## The badge is not a PC keyboard

The key list is in badge-bsp: `targets/tanmatsu/badge_bsp_input.c`,
`bsp_internal_coprocessor_keyboard_callback()`.

- **The badge has:** Esc, F1 to F6, backquote, the digits, minus, equals, Backspace, Tab, the letters, `[ ] ; ' , . / \`, Enter, two Shift keys, one Ctrl, two Alt keys, Fn, a meta key, four arrows, three space-bar keys, two volume keys and the power button.
- **The badge lacks:** F7 to F12, Page Up, Page Down, Home, End, Insert, Delete, Caps Lock, Num Lock, Scroll Lock, Pause, a right Ctrl and the keypad. A game whose default keys use them needs a second layer.
- **Keep the missing keys in the scancode table.** `bsp/input.h` has scancodes for F7 to F12, the navigation block, Caps Lock, Num Lock, Scroll Lock, right Ctrl and the keypad, but none for Pause. A USB keyboard sends them through the same queue, except Print Screen, Scroll Lock, Pause and Num Lock: `usage_to_scancode()` in `badge_hid` returns no scancode for these. If the game needs them, give them an Fn pair, or add the usages to `usage_to_scancode()`.
- **Fn is a key with its own scancode**, `BSP_INPUT_SCANCODE_FN` (0x55), with press and release. Use it as the layer key. Do not pass it to the game.
- **The three space-bar keys share one SPACE scancode**, down while any of them is down. Each also sends its own NAVIGATION event: `SPACE_L`, `SPACE_M`, `SPACE_R`. To tell them apart, take them from the navigation events and ignore the scancode. The volume keys are navigation events too.
- **Then the space bar of a USB keyboard is dead**, because the original `badge_hid` sends only the scancode. Found in review of Duke Nukem 3D (fcb608c). Two fixes exist: the newer `badge_hid` also sends `SPACE_M`, or the port counts the badge's own space keys and takes a SPACE scancode with none of them down as a USB space bar (tanmatsu-shadowwarrior: `components/shadowwarrior/port/sw_input.c`, `handle_scancode()`). Duke3D used that second fix too and dropped it for the newer `badge_hid` (e571d6a).
- **The power button is an ACTION event.** The ports leave the game on it. An app with a list of games can go back to the list instead: tanmatsu-frotz asks on the panel's bottom row, drawn over the story in the panel buffer only, and redraws everything after a "no"; a "yes" restarts the app into the list. Users asked for it at the first badge test with several stories (tanmatsu-frotz bf877f8; on the badge).
- **See what a quit saves before the power button uses it.** In Little Big Adventure 2 a quit request is `exit(0)` and saves nothing, and Esc saves the game. The button now leaves by the way of Esc (annejan/tanmatsu-lba2 2f1f811, `components/lba2/patches/04-game-loop.patch`; PC only).

### Missing PC key and the mapping each port uses

| PC key the game wants | Duke Nukem 3D | Shadow Warrior | Descent, Tomb Raider, Red Alert, System Shock |
|---|---|---|---|
| F7 to F12 | Fn + F1 to F6 | Fn + F1 to F6 | none |
| Page Up, Page Down | Fn + Up, Fn + Down | Fn + Up, Fn + Down | none |
| Home, End | Fn + Left, Fn + Right | Fn + Left, Fn + Right | none |
| Delete | Fn + Backspace | Fn + Backspace | none |
| Insert | Fn + Tab | Fn + Tab | none |
| Keypad 5 | Fn + Enter | Fn + Enter | none |
| Pause | Fn + P | Fn + P | none |
| Caps Lock | Fn + C | Fn + C | none |
| Scroll Lock | Fn + H | Fn + H | none |
| Num Lock | none | Fn + backquote | none |

Code: tanmatsu-duke3d: `components/duke3d/port/sdl12_events.c`, `fn_keys[]`
and `handle_scancode()`. tanmatsu-shadowwarrior: `sw_input.c`, `fn_keys[]`.
"None" means that the port has no Fn pair for the key: it works only on a USB
keyboard. Scroll Lock, Pause and Num Lock then do not work at all, because
`badge_hid` does not send them. Choose the Fn pairs from the game's default
bindings, not from this table: Fn + C is Caps Lock because that is auto run in
these two games.

If the engine runs a config script at start, with a console and `bind`
commands, give your default binds as lines of that script. Do not patch the
engine's key code. None of the six ports did this: their engines have no
such script. The player copies the game data, so write the file at first
start when it is not there, or run the lines from a string in the binary.
Give the file a name that no file in the DOS data has (see `symptoms/8-input.md`,
the `swbadge.cfg` row). Read the game's own default binds from its source or from
the shareware data before you choose.

If the engine loads a key map, change the map after it loads, not the
scancodes. Carmageddon drives with the keypad. Sending the arrows as keypad
keys would break text entry, because dethrace's `TypeKey()` moves the
cursor on the arrows and sends every other key to the letter typer
(dethrace-labs/dethrace `src/DETHRACE/common/input.c:807-830`, 74cc647).
tanmatsu-dethrace wraps `LoadKeyMapping()` and points the four driving
actions from keypad 8, 2, 4, 6 at the arrows, only where the map still has
the default; the camera actions that were on the arrows move to the keypad
keys, reached with Fn + 8, 2, 4, 6 (`components/dethrace/port/dr_input.c`,
`__wrap_LoadKeyMapping()`, 4b1236d; found in review).

**Press the game's main keys (use, walk, fire) in the first playtest.** A
scripted run does not find a missing binding. Steam's `valve.rc` has
`exec default.cfg` commented out, so a GoldSrc engine that trusts the
scripts starts with the arrows and no letters. Half-Life's port takes the
keys of the menu's "Use defaults" when no letter has a binding
(annejan/tanmatsu-halflife patch 0049; on the badge).

**Before anybody plays, write down which badge key gives each action of the
engine's key map**: arrows, Shift, Ctrl, Alt, Home, Page Up. Do it for each game
of a multi-game engine. A script that puts keys into the engine's own queue does
not find a missing one. Crusader ran on the badge by script in four runs, while
the port's keyboard code made the arrows move the pointer and never sent Shift
(run) and Ctrl (jump, roll, crouch) as keys (tanmatsu-scummvm 2d9db5a,
`port/tanmatsu_events.cpp`, `kArrowKeyGames`, `held_key()`; found in
the code, the repair not on the badge yet).

In ScummVM an event from `EventManager::pushEvent()` is never mapped: its source answers no to
`allowMapping()`. A test that pushes gamepad buttons that way sees nothing happen. Put them into the
backend's own event queue, or call `Keymapper::mapEvent()` and push what it gives (tanmatsu-scummvm da84545,
`port/tanmatsu_events.cpp`, `queuePad()`; upstream's `common/events.h`,
`ArtificialEventSource`; on the badge with a made-up pad, no real one).

### What the ports do with the keys that exist

| Badge key | Duke Nukem 3D, Shadow Warrior | Descent | Red Alert, System Shock | Tomb Raider |
|---|---|---|---|---|
| Left space | left Ctrl: fire | left Ctrl: primary weapon | left mouse button | Space |
| Middle space | Space: use | Space: secondary weapon | Space | Space |
| Right space | left Alt: strafe | left Alt: slide | right mouse button | Space |
| Arrows | arrows | arrows | move the pointer | arrows |
| Volume keys | speaker volume, steps of 5 | the same | the same | the same |
| Frame rate on screen | Fn + F | F6 | System Shock: Alt + F2 | F2 |

Tomb Raider also has F1 to leave the game and F3 to change the resolution
(tanmatsu-lara: `main/openlara_tanmatsu.cpp`, `poll_input()`). Give the frame
rate a key: the producer cannot see the screen, and the playtester can read
the number aloud.

### Rules for a layer of this kind

1. **A key releases what it sent when it went down.** Store that for each key. If Fn changes between press and release and the port looks the key up again, the game gets the release of another key and the first one stays down. Duke Nukem 3D had this with F (e571d6a). See `fn_keys[].sent` there and `sent[]` in `sw_input.c`.
2. **Keep Ctrl and Alt out of the modifier field of key events when the space bars are Ctrl and Alt.** The Duke Nukem 3D engine has desktop shortcuts on Ctrl-M and Alt-Enter. M and Enter are game keys, so both fired in play. tanmatsu-duke3d: `sdl12_events.c`, `event_mod()` (9bae467). Its Alt-F4 check is patched out of `game.c` in `components/duke3d/CMakeLists.txt` (fcb608c).
3. **Hold the release of a short tap for one pump when the engine reads a key-state array once a frame.** If not, the press and the release cancel before the game looks. tanmatsu-shadowwarrior: `sw_input.c`, `finish_taps()`. Or let each key change at most once a picture and leave the rest in the queue. The steps of a mouse wheel that press a key always need this (annejan/tanmatsu-jazz2 b85321f, `j2_input.c`, `j2_next_key()`; PC only).
4. **In the debug build, log each key that a menu gets, with the Fn state.** The producer cannot see which menu row has the focus. tanmatsu-duke3d: `sdl12_events.c`, `push_key()` (e571d6a).
5. **Make key repeat yourself, and only for the arrows.** A port of Heroes of Jin Yong to another P4 handheld learned three rules (Octo-o-o-o/m5stack_tab5_jinyong `docs/HANDHELD_PORT_PLAYBOOK.md`):
   - A repeater that sends every repeat it missed fired 15 moves after one 300 ms stall. Send at most one repeat each time the input is read (P-21, `:357-362`).
   - Only the arrows repeat; an action key fires once per press. With a repeat on every key and a 180 ms first repeat, one firm Enter went through two menus at once, and one arrow press moved two rows. 400 ms before the first repeat, then every 100 ms, fixed it (P-39, `:364-370`).
   - A source that reports a held key again (the Tab5's I2C keyboard; not badge-bsp 2.0.3, whose repeat thread is commented out, `badge_bsp_input.c:447-479`) must mark those reports as repeats (`repeat = 1`) when it makes SDL events. Otherwise one Enter confirmed two screens in a row (P-34, `:422-427`).

   OpenJazz on the badge ignores a second press of the same key within 100 ms, because the BSP reports many keys twice, as a navigation key and as a scancode. This also drops a real double tap faster than that (daandobber/openjazzfortanmatsu `main/main.cpp`, `push_key()`, fe09314). Filter by the key's state instead: a press of a key that is down, or a release of one that is up, is the other report (openjazzfortanmatsu 9331e83, not published; PC only).
6. **For buttons that the game reads once a frame, read the key's level.** `bsp_input_read_scancode()` returns whether a key is down now, from the coprocessor's keyboard state (badge-bsp 2.0.3 `targets/tanmatsu/badge_bsp_input.c:606-620`). It sees no repeats, but it misses a tap that starts and ends between two reads. The Game Boy emulators on the badge switched to it once a timed auto-release broke variable-height jumps (Irak4t0n/HowBoyMatsu `DEVLOG.md:329-358`; Irak4t0n/HowBoyAdvance `main/main.c:399-423`). Keep the events for menus and text.
7. **The BSP's scancodes are PC set 1** (Esc 0x01, A 0x1E, a release is the code with 0x80 set, extended keys as 0xE0xx; `bsp/input.h`). A DOS engine that reads port 0x60 takes one-byte codes as they are. Give an extended key as two bytes: 0xE0, then the low byte. Nicolai-Electronics/tanmatsu-xtulator passes the codes to its emulated keyboard controller (`main/xtulator/main.c:141-146`). It stores the code in a `uint8_t` (`main/xtulator/modules/video/sdlconsole.c:44,162`), so the 0xE0 is lost and the grey arrows arrive as keypad arrows. The volume keys send a scancode as well as a navigation event, 0xE030 for up and 0xE02E for down, and `scancode & 0x7F` makes the letters B and C of them. Such a game needs a list of the 0xE0 keys that may pass as their twin: Enter, Ctrl, `/`, Alt, the arrows and the navigation block (annejan/tanmatsu-duke2 446cad5, `has_twin()` in `components/duke2/port/dk_input.c`; found by reading, no volume key pressed on the badge).

8. **Let F2 save and F3 load, or say on the screen where they do not.** The human tries them, because the sibling ports have them: in Tyrian 0.1.0 "F2 doesn't seem to do anything just like F3". Since 0.1.1 they work between levels, and a level shows a hint (annejan/tanmatsu-tyrian 098c512; the report from the badge, the change on the PC only).
9. **Test the function keys with the run key held.** In the Duke Nukem 3D family, F1 to F10 with Shift, Alt or the logo key are the taunts of a network game and skip save and load (`G_HandleLocalKeys()`). A script that presses one key at a time does not find it. Leave the taunts to network games (annejan/tanmatsu-rr `components/rednukem/patches.cmake`, 259048e; PC only, no player reported it).

## The BSP queue has 32 places and drops events

**Start a task that empties the BSP queue at once into a larger queue of your
own.** `bsp_input_initialize()` makes the queue with 32 places. The send
functions use a timeout of zero, so an event that does not fit is lost
without a message (badge-bsp: `badge_bsp_input.c`, `send_scancode_event()`).
One key press is up to three events. A game does not read input while it
loads a level. A lost release is a key that stays down. The original
`badge_hid` makes it worse: a mouse sends one navigation event for every
report while a button is down. This was found in code review (tanmatsu-duke3d
fcb608c) and read from the BSP code. No playtest report of a stuck key is on
record for the six ports.

| Repository | Task | Own queue | Notes |
|---|---|---|---|
| tanmatsu-lara | `main/main.cpp`, `input_relay_task()` (4c9d616) | 512 | Moves every event. The same queue goes to `badge_hid_init()`. |
| tanmatsu-duke3d | `sdl12_events.c`, `drain_task()`, `start_drain()` (9bae467) | 256 | Keeps scancodes, actions, and the space and volume navigation events. |
| tanmatsu-shadowwarrior | `sw_input.c`, `drain_task()`, `start_drain()` | 256 | The same scancodes and navigation events. It does not forward ACTION events: the drain task handles the power button itself. Empties the BSP queue at start. When its own queue is full it sets a flag, and the pump then calls `release_all()`. |
| tanmatsu-supaplex | `components/opensupaplex/port/sp_input.c`, `drain_task()`, `start_drain()` (0e458a6) | 256 | Copied from Shadow Warrior: scancodes, the space and volume navigation events, the power button in the drain task. Sets a flag when its own queue is full. |
| tanmatsu-descent, tanmatsu-redalert, tanmatsu-shockolate | none | 32 | They read the BSP queue only when the game polls. Open as tanmatsu-redalert issue 5. |

- **Stop the drain task before a screen that reads the BSP queue itself**, such as the error screen: `sdl12_events_stop()`, `sw_input_stop()`.
- **Count power-button presses in the drain task.** The game sees the first press only when it next reads input. A second press leaves a game that hangs (tanmatsu-duke3d: `drain_task()`, fcb608c).
- **A game that fills both cores gets no keys.** One BSP task reads all badge keys and the power button ("Tanmatsu coprocessor interrupt task", `tanmatsu_coprocessor.c:228`). It has priority 0, so it runs only while a core has nothing to do, and it reads which keys are down, not what happened: a short press is over before it looks. Raise it above the game, the drawing and the sound in every port, at the start of its input:

  ```c
  char name[configMAX_TASK_NAME_LEN];  // FreeRTOS cuts the name to this
  strlcpy(name, "Tanmatsu coprocessor interrupt task", sizeof(name));
  TaskHandle_t reader = xTaskGetHandle(name);
  if (reader != NULL) {
      vTaskPrioritySet(reader, 7);
  }
  ESP_LOGI(TAG, "Keyboard task: %s", reader != NULL ? "raised" : "NOT FOUND");
  // Volume down comes by way of the timer task (priority 1)
  vTaskPrioritySet(xTimerGetTimerDaemonTaskHandle(), 7);
  ```

  In a menu of Jazz Jackrabbit 2 that took 99 and 95% of the cores, the task got 0 us in 4 of 14 logged seconds at priority 0. At 7 it got 35 us or more in every second, at the same 32.3 pictures a second. Then 62 of 62 real presses reached the game, and a short press of the power button left it (annejan/tanmatsu-jazz2 f7fdcd0, `components/jazz2/port/j2_input.c`, NOTES.md, "The badge, slot 6: keys"; on the badge). Esc did nothing in Unreal before, and arrived after (annejan/tanmatsu-unreal `components/unreal/port/ue_input.cpp`, ee11535; versions 26 and 27, on the badge). Do it also when a core seems to have time left: Tux Racer leaves core 0 idle for about 1 ms a picture, and that changes with the course (annejan/tanmatsu-tuxracer 3b2a110, `tr_input.c`, `tr_input_start()`; raised on the badge, not compared).
- **To tell a deaf task from one that hangs**, log each key where it arrives and where the game takes it, and once a second the loops of the input task and the running time of the BSP's (`vTaskGetInfo()`, with `CONFIG_FREERTOS_GENERATE_RUN_TIME_STATS`). That names the cause with nobody at the keys (annejan/tanmatsu-jazz2 f7fdcd0, `log_input()`; on the badge). Count the BSP's events by type (scancode, navigation, text) before any filter: "0 keys came in" behind one cannot tell a lost key from one that nobody pressed (annejan/tanmatsu-descent3 981f65c, `d3_input_log()`; on the badge, with keys by script). A key that the BSP's own task never read is still not in that count.
- **Keep the game task off the USB host tasks' core, or below them.** TaDOOM put its USB host tasks on core 0 (priorities 2 and 5), beside a game task at priority 5. To make sure that HID events come through, it lowered the game task to priority 1 and kept it on core 0 (nullislandspace/tanmatsu-tadoom c862160, `main/main.c`, `components/hidhost/src/hid_keyboard.c`). The six ports run the game at priority 5 on core 0 and the USB host tasks on core 1. The same goes for a renderer on core 1: the port kit's `usb_events` and `hid_events` run there at priority 2 (annejan/tanmatsu-port-kit c2030ba, `badge_hid_host.c:1007,1037`), so drawing at 4 leaves them only the gaps between pictures. Raise both above the drawing after `badge_hid_init()` (annejan/tanmatsu-descent3 c31b69c, `d3_input.c`, `usb_task()`; found by reading, the effect not measured). An emulator whose machine fills core 1 needs these tasks on core 0: annejan/tanmatsu-amiga builds its copy with `BADGE_HID_CORE=0` (9e7e7fe, `components/badge_hid/CMakeLists.txt`). The kit fixes core 1; a choice in Kconfig is only in its local branch `menu` (2aa78db, not published, not yet on the badge).
- **With the radio up, ESP-Hosted's tasks run at priority 23.** Disc-O-Matsu runs its USB host tasks at 20, because its author expects transfers to time out below that (daandobber/DiscoMatsu `main/usb_msc_scsi.c:465-473`; the 23 is the author's reading of the boot log).
- **A message screen waits for a new press.** Wait 500 ms, reset the queue, then accept presses only. The first version closed on the release of a key that was still held (tanmatsu-duke3d: `main/main.c`, `fatal_message()`, 9bae467; the bug is described in the commit message of fcb608c).

## A pointer without a mouse

Red Alert and System Shock need a pointer. Both make one from the badge keys,
and a USB mouse works at the same time. tanmatsu-redalert:
`components/vanillaconquer/port/wwkeyboard_tanmatsu.cpp`, `Handle_Scancode()`,
`Handle_Navigation()`, `Move_Cursor_With_Keys()`. tanmatsu-shockolate:
`components/shockolate/port/sdl_input.c`.

- The arrow scancodes do not go to the game. They set four "held" flags.
- Each frame the pointer moves by speed times the real time since the last move (`esp_timer_get_time()`), so the speed does not follow the frame rate.
- Red Alert: the speed is 150 px/s at first and rises to 600 px/s after one second held. System Shock: a quarter of the window width per second at first, up to the full width per second after one second.
- Divide the step by the game's mouse sensitivity when the engine applies that setting to every move. Red Alert does this, because `Move_Video_Mouse()` applies `Settings.Mouse.Sensitivity`. System Shock does not divide.
- Left space and right space are the mouse buttons at the pointer position. Middle space stays Space.
- In System Shock the arrows turn the view when mouselook is on.
- The cost: the game loses its own arrow-key commands. TIC-80 avoids it: the pointer lives on Fn. Fn+arrows move it, Fn+left and right space click, Fn+Shift+up and down scroll, Fn+middle space latches pointer mode so Fn need not be held, and without Fn the arrows and spaces go to the game. A USB mouse moves the pointer either way (annejan/TIC-80 `src/system/tanmatsu/keymap.c:36-50,238-365`). Its speed ramp counts frames (1, then 2 after 6 frames, then 4 after 20); for a game whose frame rate varies, keep the time-based ramp above. Write the pointer keys into the store description, as TIC-80 does.
- A game that needs the pointer only in its menus avoids the cost too. Supaplex moves the pointer with the arrows only out of a level, at 60 to 240 game pixels a second; in a level the arrows go to the game only (tanmatsu-supaplex: `components/opensupaplex/port/sp_input.c`, `move_pointer()`, the test of `gIsGameRunning`; 0e458a6).

**An emulated computer with a mouse: two things that the player should not have to do.** Give the double click a key and a pad
button of its own: two presses of the space bar 200 ms apart did not open the ST's disk, and Fn + space did (on the
badge). And let the arrow keys be the mouse or the joystick as the program asks: what it told the keyboard processor
says which, with a setting for the programs that this gets wrong (annejan/tanmatsu-atarist v0.1.0, `main/control.c`,
`machine_mouse_wanted()` in `main/machine.c`; PC only).

A DOS PC emulator with no INT 33h of its own needs a DOS mouse driver on
its disk, or games find no mouse. tiny386 has none (DOSBox has); FreeDOS
1.4 LiteUSB carries CTMOUSE only inside `packages/base/ctmouse.zip`, not
installed. tanmatsu-dosbox's image script unpacks `CTMOUSE.EXE` to
`/FREEDOS/BIN` (`tools/t386/mkfreedos.py`, fa9c3fe); Wolfenstein 3D found
the mouse after that (NOTES.md, playtest 2026-12-13; on the badge).

**Walk every menu with Enter alone, and no mouse.** An engine that gives the focus to the item
under the pointer has one in the top left corner from the start. In Quake III the first
picture of CHOOSE LEVEL moved the focus from FIGHT to an invisible item that covers the screen, so
Enter did nothing until an arrow key was pressed. Nobody with a mouse sees that. The repair: a
pointer that has not moved takes no focus. To compare the menus of two builds, print the focus
and the pointer at each menu's first picture and diff the logs (annejan/tanmatsu-quake3 324396c,
patch 0029; the fault on the badge, the repair on the PC).

**Then walk every menu with the badge's keys alone and with a pad alone, once with an empty save folder and
once with exactly one profile.** Descent 3 0.1.0 opened on a list of pilots with one line. The arrows stayed in
the list, no button was lit and only Tab left it, so the game looked dead although Enter worked. The repair: an
arrow that a control has no use for goes to the nearest control in that direction, the focus is drawn, and a
single profile is taken without a question. Take a picture after each key: a log line that the key arrived does not
show that a person sees what it did (annejan/tanmatsu-descent3 981f65c, patches 0058 and 0059; on the badge, also by hand).
A pad has no letters: let a box that asks for a name take an empty one and fill in a default, such as "Pilot 2" or
"Level 8, slot 2" (the same patch 0059; this part on the PC only). Or let Up and Down change the letter, Right add one and
Left take one away: with that a pad alone made a profile in Aliens versus Predator (annejan/tanmatsu-avp v0.1.0, `avp_menus.c` in
`patches/engine.patch`; by script on the badge).
Menus of DOS games also ask for Page up and Page down, which the badge has only where the port gives them an
Fn key, and for Y as "yes". Hocus Pocus takes Enter, which is also button A, as a yes and to turn a page, and
its help line says LEFT/RIGHT in place of PGUP/PGDN (annejan/tanmatsu-hocus 8fecf3f, `frontend()` in
`components/hocus/change_engine.py`; walked by keys alone and by pad alone on the PC).

**Menus that know only a pointer get a Tab key from their own hit test.** Find the one function that says whether the
pointer is in a button. Let it say no for one picture and write down each place that it is asked for: that is the list of
buttons, in every menu at once. Buttons that are tested only at a click must be named by hand. Replace the texts that say
"mouse" or "cursor keys" where the engine makes its table of texts, by comparing the text: other languages then stay as
they are (annejan/tanmatsu-magiccarpet v0.1.0, `mc_menu_button()` and `mc_text()` in `components/magiccarpet/port/mc_controls.cpp`).

While a menu moves, half of its buttons are not in the picture: let the jump wait until it stands still. Give the
button that nearly all players want the first place, and in a dialog that destroys something put "no" first. And press the
keys too early on purpose in one script: one that waits for each page never finds what an impatient player does
(annejan/tanmatsu-magiccarpet v0.1.0, `mc_menu_wait()` and `mc_menu_button()` in `components/magiccarpet/port/mc_controls.cpp`,
`host/scripts/m2mapkeys.txt`; on the badge).

**Random walks through the menus look for dead ends.** Use only what the player has (arrows, Enter and Esc, or the
pad), press Esc or B ten times at the end, log each menu and line, and compare what keys and pad reach. 290 walks of
200 to 400 steps through Forsaken's 38 menus always came out (annejan/tanmatsu-forsaken 9032019, `PORT_SCRIPT` in
`host/port/host.c`, NOTES.md; PC only).

## USB devices: components/badge_hid

For a new port, look at `badgeteam/usb-input` first
(badgeteam/esp32-component-usb-input, MIT, ec12d4d): a component
moved out of the TIC-80 port so that apps stop carrying copies. It is not in
the component registry and has no tag (2026-12-26), so name it in
`idf_component.yml` with `git:` and the commit as `version:`. It runs the
USB host and the HID driver, decodes with `badgeteam/hid-host`, and hands
keyboards (every key down, past six), mice (movement as changes) and
gamepads (a player number each) to one callback; up to four interfaces;
`usb_input_stop()` sends a disconnect for each device still in. No port of
the six uses it yet. The rest of this section is about the copies they
carry.

`badge_hid` runs the ESP-IDF USB host and the HID host driver for the USB-A
host port. A USB keyboard becomes BSP scancode events on the queue you pass
in. A mouse and a gamepad are decoded into one state struct that the game
polls. It comes from the konsool-HID project. A device can be plugged in and
taken out while the game runs. The newer copies use one mouse and one
gamepad: the first of each that connects.

```c
esp_err_t badge_hid_init(QueueHandle_t event_queue);  // the input queue
esp_err_t badge_hid_deinit(void);  // ESP_ERR_INVALID_STATE with a device in
void badge_hid_get_state(badge_hid_state_t* out);     // levels only
void badge_hid_take_state(badge_hid_state_t* out, bool mouse, bool gamepad);
```

`badge_hid_state_t` holds `sequence` (one more for each report),
`mouse_seen`, `mouse.buttons`, the running totals `mouse_x`, `mouse_y` and
`mouse_scroll`, `gamepad_seen`, and `gamepad`: sticks as bytes with 128 in
the middle, named buttons, `dpad_*`, and `usage_buttons` with bit n for the
pad's button n + 1. `badge_hid_take_state()` and the fields `mouse_pressed`,
`mouse_released`, `gamepad_pressed` and `gamepad_released` exist only in the
copies with latched presses (the table below). konsool-HID, where the
component comes from, does not have them (05bec01): its newer
`badge_hid_drivers.c` does not drop into a port that uses
`badge_hid_take_state()` ("mouse_report_t has no member valid", tanmatsu-snes
803052a).

### Start it

1. Add `usb_host_hid: "^1.2.1"` and `badgeteam/hid-host: "^0.3.0"` to `main/idf_component.yml`, and `CONFIG_USB_HOST_HUBS_SUPPORTED=y` to the sdkconfig. All seven ports have these three lines.
2. Build the component with `BADGE_HID_NO_NAVIGATION` (one line in its `CMakeLists.txt`) when the game polls the mouse and the pad itself. Without it each mouse report sends press-only navigation events into the 32 places: an arrow key when the mouse moves more than 100 counts, Page Up or Page Down for the wheel, and `GAMEPAD_A` or `GAMEPAD_B` while a button is down. A gamepad sends navigation events for its d-pad and its A, B, X, Y, Start and Select buttons.
3. Start the host from a short task, 3 s after the game. The ports do this to keep the USB host out of the game's start. The delay was not measured.
   If the engine lists its input devices one time at start, report the mouse and the pad as present from the start. If not, a device that the late host finds never works. The Shadow Warrior engine asks one time, in `CONTROL_Startup()`. The port reports the mouse and the pad as always there, with the axes and buttons of an SDL game controller (tanmatsu-shadowwarrior: `sw_input.c`, `initinput()`, `getjoyname()`; 0.1.1 reported no joystick, and so had no gamepad). Descent reports a joystick that is always there (see Gamepad).
4. In that task call `bsp_power_set_usb_host_boost_enabled(true)`, then `badge_hid_init()` with the input queue.
5. Call `esp_log_level_set("BADGE_HID_HOST", ESP_LOG_WARN)`. The component logs every report.

Glue to copy: tanmatsu-duke3d: `components/duke3d/port/usb_mouse.c` (mouse).
tanmatsu-descent: `components/dxx/port/usb_hid.c` (mouse and gamepad). It
takes the `SDL_HAT_*` bits from an SDL header: replace them for an engine
without SDL.

**A USB hub with full-speed devices.** ESP's host library has no transaction translator, so Liquid War runs the port at
full speed. `usb_host_config_t.fsls_only` gives `ESP_ERR_NOT_SUPPORTED` with ESP-IDF 6.0.2 and
espressif/usb 1.7.0. Its way: `--wrap=hcd_port_command`, and set `USB_DWC_HS.hcfg_reg.fslssupp = 1`
before each command, because a reset of the controller clears it (annejan/tanmatsu-liquidwar 9dd0c18,
`badge/lw_usb.c`; on the badge with a mouse straight in the port, a hub not tried yet).

### Stop it in this order

1. Call `badge_hid_deinit()`. It refuses while a device is plugged in.
2. Only when it returns `ESP_OK`, call `bsp_power_set_usb_host_boost_enabled(false)`.
3. If it refuses, leave the power on. The restart to the launcher resets the host.

Cutting the port power under a running host with a device plugged in crashed
the driver when Tomb Raider left the game (4c9d616). Code: tanmatsu-lara:
`main/main.cpp`, `app_main()`. tanmatsu-descent has the same test in
`components/dxx/port/usb_hid.c`, `usb_hid_stop()` (198c234). Descent cut the
power without the test before that commit. Tested on the badge: a quit with a
USB mouse plugged in goes back to the launcher (198c234, commit message).
Duke Nukem 3D, Shadow Warrior, Red Alert, System Shock and Supaplex never turn
the port power off at exit. Whether that matters after the restart was not
checked.

### The unplug crash

In the original copy, taking out the last USB device aborts the app. The USB
library sets `USB_HOST_LIB_EVENT_FLAGS_ALL_FREE` each time the last device is
freed, so on every unplug. `usb_lib_task()` took that for shutdown and called
`ESP_ERROR_CHECK(usb_host_uninstall())` with the HID client still registered.
The playtester found it with the first unplug of a mouse dongle in Descent.
The fix: leave the loop on `ALL_FREE` only after `NO_CLIENTS` was seen, and
log a failed USB call in place of `ESP_ERROR_CHECK`. tanmatsu-descent:
`components/badge_hid/src/badge_hid_host.c`, `usb_lib_task()` (2d835f8).
With the fix, a mouse and a gamepad were taken out and put back in play
without a crash (tanmatsu-shadowwarrior a90043f, commit message).

### The seven copies

| Repository | Published copy | Unplug crash | Latched presses | Mouse and pad navigation events | Safe `badge_hid_deinit()` | Not yet published |
|---|---|---|---|---|---|---|
| tanmatsu-descent | 198c234 | fixed (2d835f8) | yes (adac9fe) | off | yes (198c234) | none |
| tanmatsu-duke3d | e571d6a | fixed | yes | off | no | none |
| tanmatsu-shadowwarrior | a90043f | fixed | no | on; the drain task drops them | no | none |
| tanmatsu-lara | 655cd79 | fixed (655cd79) | no | on; the queue of 512 takes them | yes (4c9d616) | none |
| tanmatsu-redalert | 8c62ae8 | fixed (8c62ae8) | no | on; no drain task | yes (8c62ae8) | none |
| tanmatsu-shockolate | da86dde | fixed (c20e453) | yes (c20e453) | off (c20e453) | no | none |
| tanmatsu-supaplex | 0e458a6 | fixed | yes | off | yes | none |
| konsool-HID (the source) | 05bec01 | fixed (8d71594) | no | on | not checked | none |

- **Every port copy names the gamepad buttons wrongly.** Its `gamepad_button_names` table has the row `{14, 1u << 6}`: usage 14 is L1, 15 R1, 7 L2, 8 R2, 20 L3 and 19 R3. Found in the seven ports above and in tanmatsu-scummvm, tanmatsu-amiga, tanmatsu-esp32ami and tanmatsu-snes (`components/badge_hid/src/badge_hid_drivers.c`, 2026-12-08). On a Stadia the stick clicks read as L1 and R1, the real L1 and R1 as L2 and R2, and the triggers as the stick clicks (seen on the badge in konsool-HID before its fix). A, B, X, Y, Select, Start and the d-pad are right on a standard pad, so a game that uses only those needs no change. The right tables are in the port kit's `tpk_badge_hid` from v0.4.3 on. Those of konsool-HID (4ab163b, 1bb6239; see Gamepad) and of the kit before v0.4.3 have 19 and 20 the wrong way round.
- konsool-HID had the unplug crash itself until 8d71594 (PR #9), which ports tanmatsu-lara's 655cd79, the queue fix of 4c9d616 and the release of the mouse buttons on unplug. Seen on the badge: a mouse unplug crashed it before, and mice and a gamepad plugged in and out worked after. In the app repository, `com.annejan.usb-hid-host` 1.0.0 has the crash; 1.1.0 has the fix.

- The tanmatsu-descent and tanmatsu-duke3d copies were the same code until 198c234; only comments differed. tanmatsu-shockolate took the tanmatsu-descent copy in c20e453: the same `badge_hid_host.c` as tanmatsu-duke3d, one comment line different in `CMakeLists.txt`. tanmatsu-supaplex has the tanmatsu-descent code of 198c234 but for comments, and resets the queue as well. The header comment of `badge_hid_host.c` lists every change against the original. Since 8c62ae8 the tanmatsu-redalert copy is the tanmatsu-lara copy, byte for byte: the original with the unplug fix and the safe shutdown.
- "Safe `badge_hid_deinit()`" matters only when the port calls it. The tanmatsu-duke3d, tanmatsu-shockolate and tanmatsu-shadowwarrior copies delete the HID event queue in `hid_client_task()` while a device callback can still post to it.
- The newer copies (tanmatsu-descent, tanmatsu-duke3d, tanmatsu-shockolate, tanmatsu-supaplex) also release what a mouse, pad or keyboard held when it is unplugged, do not read a mouse report with another report ID (a battery level) as "all buttons up", and keep a second interface from replacing the pad's layout (adac9fe). The tanmatsu-shadowwarrior copy releases pad and mouse buttons, not the keys of a USB keyboard.
- Espressif's `hid_host` example, as copied into tanmatsu-c64 (`components/hidhost/src/hid_keyboard.c`), had three faults that the newer `badge_hid` copies do not have, now fixed there: on `HID_HOST_INTERFACE_EVENT_DISCONNECTED` of a boot keyboard, an all-zero boot report fed to the report handler releases every key and modifier (6dba837); `ESP_ERROR_CHECK_WITHOUT_ABORT` replaces `ESP_ERROR_CHECK`, so a device that cannot be opened is skipped and one that refuses `SET_IDLE` or `SET_PROTOCOL` is started anyway; and the event queue is made before `hid_host_install()`, or a CONNECTED event that comes first is dropped and that device is never opened (52dd1be).

**Start from** `components/badge_hid/` in tanmatsu-descent (198c234, five
files). It has the newer code and the two edits that tanmatsu-lara made in
4c9d616, so it needs no patch:

1. In `hid_client_task()`, `hid_event_queue` is set to NULL and the queue is not deleted.
2. In `hid_host_device_callback()`, `hid_event_queue` is read into a local one time, and the local is tested and used. This one is from reading the code. It was not seen as a crash.

Then fix the button names, which the tanmatsu-descent copy has wrong too:
take the three numberings and the detection from konsool-HID, or map in the
port from `usage_buttons`, as tanmatsu-snes does
(`components/snes/port/snes_port.c:306-340`; its `badge_hid_drivers.c`,
`badge_hid_gamepad_ds4_shaped()`). Gamepad, below, has the tables.

Seven ports hold seven copies in four states, because each port copied the
component at another moment. Before a release, compare your copy with the
newest sibling copy.

## Read the mouse so that no click is lost

- **Use `badge_hid_take_state()`, not `badge_hid_get_state()`, for buttons.** A click shorter than one poll is not in the levels. The take call returns the state with the pressed and released bits, and clears the bits, in one locked step. Two separate reads let one click arrive two times (adac9fe). In a menu use `badge_hid_look()`, with the rules below.
- **Replay the edges in this order: release, press, then the level as it is now.** That covers a tap, and also a release with a new press, between two polls. tanmatsu-descent: `components/dxx/port/sdl12_events.c`, `button_edges()`.
- **An engine that reads the buttons once a frame needs the two halves of a tap in different frames.** Duke Nukem 3D sends the first half at once and the second half two frames later. Its engine turns a button off by flipping a bit, so it must never get the same event two times. tanmatsu-duke3d: `sdl12_events.c`, `poll_mouse()`, `mouse_button()` (e571d6a).
- **Movement is a running total.** Take the first report as the start value. Drop the movement after a long gap: after a level load it is seconds of movement and the player spins round. Shadow Warrior drops it when the last poll was more than 250 ms ago (`sw_input.c`, `poll_mouse()`).
- **A poll task must sleep for at least one tick.** `pdMS_TO_TICKS(8)` is 0 at a 100 Hz tick. The Red Alert poll task then spun on core 1 and starved the USB host tasks. Use `vTaskDelay(1)` (tanmatsu-redalert: `main/usb_mouse.c`, 12be5f5).

**Map the buttons, and test each one by its own effect.** HID has 1 left, 2 right, 4 middle; SDL and engines
after it have 1 left, 2 middle, 4 right. X-Wing 0.1.0 passed the bits on as they were: left and movement worked, so
nobody saw that right and middle were swapped (annejan/tanmatsu-xwing aa85e83, `sw_usb.c`, `sw_port.h`; PC only).

**An engine that reads a state needs each change kept until it has looked.** Two calls, one for the press and one
for the release, do nothing when the receiver stores only the last state. A frame of the port is not a look of the
game: TIE Fighter does not read its buttons in every frame of flight. Learn of a look by `--wrap` on the function that
reads them, and end the change after 250 ms without one. "Let go and pressed again" between two looks must end as held.
The same goes for the pad's cross and triggers, of which `badge_hid` keeps no changes, and for keys that act as
buttons (same commit, `sw_latch.h`, `tools/host/input_test.c`; PC only).

**A menu looks seldom, so a pad's short press gets lost there.** It draws a page, reads a folder or unpacks a file between two
looks; keys wait in a queue, the pad is a state. From port kit 0.3.1 `badge_hid_look()` gives a menu one change for each
look, and `tpk_menu` uses it. A port that writes `tpk_menu_port_usb()` itself calls it there in place of
`badge_hid_take_state(&state, true, true)`, and keeps the old call in the game (annejan/tanmatsu-port-kit v0.3.1,
CHANGELOG.md, `test_look.c`; on the badge, the repair by hand with a gamepad and a mouse).
An engine with menus of its own needs five rules with it. Abuse, Blood and Dark Forces each met some of them in their
0.1.1 (PC only; two quick key taps in Abuse also by script on the badge):

- **One reader.** `badge_hid_get_state()`, and `badge_hid_take_state()` for what it is asked to clear, throw away the
  changes that wait for `badge_hid_look()`. A log task that read the state twice a second did that. Give other tasks a
  copy from the one that looks (annejan/tanmatsu-abuse v0.1.1, `latest` in `usb_mouse.c`), or read the mouse's way with
  `badge_hid_take_state(&state, false, false)`, which takes nothing (annejan/tanmatsu-blood v0.1.1, `bl_mouse_move()`
  in `port/bl_input.c`).
- **One press for each look of the engine**, counted in the function where the engine reads its input. NBlood's
  menu compares the pad's buttons with one button exactly, so two presses in one picture are both lost
  (`port/bl_presses.cpp` there). Keys need it too: Dark Forces leaves a second press in the queue for the next turn
  (annejan/tanmatsu-darkforces v0.1.1, `df_keys_pump()`). Abuse's menus skip a pointer move with another event behind
  it, so Down and Enter in one look chose the button before; its port says "nothing" once after an arrow (`arrow_out` in
  `ab_event.cpp`). In play hand over all changes at once, or the game lags behind the hand.
- **A tap stays down long enough to be seen**, 80 ms in Dark Forces' menus, and a new press of the same key ends the one
  before it first, so that two taps stay two (`codeDown()` in `df_input.cpp`).
- **What is down when a page, a film or the play begins does nothing until it is let go**, and so does a button that
  is down when its pad arrives (Blood, `first_look()`). Forget also what a pad or a mouse sent while the page loaded.
  The same when the port's own menu closes: its button B also opened the game's options. Look only at what is down
  then, and pass on the changes after it (annejan/tanmatsu-aitd v0.1.0, `only_look` in `components/aitd/port/ad_controls.c`;
  PC only).
- **A key that opens a menu can close it in the same picture** when the engine looks at the key twice. Clear it where the
  menu opens. And a list made for 480 lines does not fit 240: let it move with the chosen row (annejan/tanmatsu-avp v0.1.0,
  `AvP_TriggerInGameMenus()` and `TopOfInGameMenu()` in `patches/engine.patch`; PC only).
- **A character key that the port sends as down and up at once is never "held".** A game that asks for the state of a letter
  misses it, such as Full Throttle's Shift+V in ScummVM (`pumpKeyboard()` in `tanmatsu_events.cpp`, `insane_enemy.cpp`;
  from the code, not tried on the badge).
- **A click counts when `mouse_pressed` has it, and once.** `badge_hid_look()` can show the button one look before
  the click (Dark Forces, `pump_mouse()` in `df_usb.c`).

Test it on a PC: let the call that shows a page take 100 to 900 ms of the test's own clock. In Liquid War that showed the
lost presses, and two faults that the repair left: presses of two pads in turns became one, and a click overtook the way
of the mouse before it (annejan/tanmatsu-liquidwar 8d6762e, `host/run-tests.sh`, `LW_SHOW_MS`; six short presses of a
simulated pad then counted on the badge).

**Give the release a minimum time too.** A key queue that only makes each press last long enough leaves a gap of 1 ms
between two quick taps, and an old menu that polls every 50 ms sees one long press. Test press, release, press, release
in one moment against the same taps done slowly (annejan/tanmatsu-duke2 66a23a4, `components/duke2/port/dk_shell.c`,
`tools/tests/run.sh`; simulated taps on the badge).

**A tap can also stay down.** `badge_hid_take_state()` clears the presses but leaves `sequence` as it is. A reader that
merges the presses into the held buttons and returns early on an unchanged `sequence` shows the button as down until
the next report. Look once more after a press that is already over (tanmatsu-amiga 675ff70, `usb_hid.c`, `tapped`; PC only). Of some 45 ports read, only the Amiga ports had it.

**A stick used as a pointer takes its rest at plug-in.** An axis that rests off the middle gets a dead band of its
rest and a little more. One rule then covers a worn stick and a trigger that rests at one end (same commit,
`padmouse.c`; PC only).

## When the device moves but its buttons do nothing

Look at the game's bindings and its saved settings before the driver. Three
reports had this cause:

| Report from the playtester | Cause | Fix |
|---|---|---|
| Duke Nukem 3D: "mouse look works, but mouse shooting doesn't" | With no `duke3d.cfg` the game gives no mouse button a function, and then writes that to the new file. The DOS game came with a config file that had them. | tanmatsu-duke3d: `components/duke3d/port/duke_engine_tanmatsu.c`, `duke_tanmatsu_mouse_defaults()`, called after the game's `CONFIG_SetupMouse()` by a patch in `components/duke3d/CMakeLists.txt` (fcb608c). |
| Descent: mouse and pad work in the menus and not in flight | The pilot file was made by a build without USB input and has mouse and joystick off. On SDL 1.2 the engine turns only the keyboard on for a new pilot. | Delete the pilot file that the older build made. New pilots get both on from the patch of `playsave.cpp` in tanmatsu-descent `components/dxx/CMakeLists.txt` (3162f4d). The README tells owners of an old pilot where to turn them on. |
| Descent: "right stick does nothing" | The engine's SDL 1.2 joystick defaults bind two axes. | The patch of `kconfig.cpp` in the same file (2d835f8). |

Also try the device on a PC. In konsool-HID a mouse wheel did nothing; the
wheel of that mouse (Trust Wireless Mouse, 145F:02D5) was dead on Linux too,
and its descriptor was standard (8-bit wheel, usage 0x38 at bit 24).

A settings file from an older build keeps its old values after a fix of the
defaults. Delete it before the retest, or tell the playtester which menu to
open.

## Gamepad

Portals (a game written for the badge, through GraceLoader's `gl_input`)
has a full pad mapping worth copying: a dead zone of 0.2 with the rest of
the travel rescaled to full range, look squared and scaled by a 1 to 10
setting, an analog trigger counted as pressed at 128 or more, Start sent
as Esc everywhere, and outside play the d-pad, A and B sent into the BSP
queue as navigation press-and-release pairs, so menus need no new code
(annejan/tanmatsu-portals-grace `main/input.c:21-23,166-236`, ca68fd7). HID
does not name buttons: `gl_input` uses Stadia numbering, so on some pads a
name lands on another button.

An engine's menus can use the game's buttons: Crispy Doom's accept with
fire and go back with use (`src/doom/m_menu.c`, `joybfire`, `joybuse`).
With fire on the right trigger and use on A, A went back in every menu.
Send A and B as fire and use while the menu is up (`menuactive`)
(annejan/tanmatsu-doom `components/crispy/port/i_input_tanmatsu.c`, `poll_pad()`;
from the code).

**Bluetooth pads.** badgeteam/esp32-component-ble-hid-host brings up the
C6 radio, ESP-Hosted and NimBLE, pairs, and hands over the report map and
each input report as a USB device sends them: the USB HID parser reads
Bluetooth pads unchanged. Pairings are in the badge's one NVS partition
(namespace `ble-hid-host`), so a pad paired in one app reconnects in every
app that uses the component:
`if (ble_hid_paired()) ble_hid_start(&config);`. Pair in konsool-HID, the
badge's HID test app; a game needs no pairing page. Keep
`CONFIG_BT_NIMBLE_MAX_BONDS` at its default 3 in every app: NVS is one 16K
partition for the launcher and all apps (`README.md:16-26`, 4d14e47;
carry-over between apps not yet tested on the badge). The launcher cannot
pair: v0.3.1's `launcher.bin` is 1886K of its 2048K `ota_0` slot
(Nicolai-Electronics/tanmatsu-launcher release v0.3.1, `tanmatsu.zip`;
`partition_tables/esp32p4-16mb.csv`). It costs about 640K of
flash (10 AppFS pages), 21K of static internal RAM and 42K to 48K of
internal heap while it runs, no PSRAM (konsool-HID `README.md`, 0bcbbc8). It needs the sdkconfig block in its README,
including `CONFIG_BT_NIMBLE_CRYPTO_STACK_MBEDTLS=y`: with TinyCrypt a Stadia
pad refused to pair. Bluetooth LE only, so no DualShock 4, DualSense or
Switch Pro. Up to three devices at once, each in a slot that stays the same
while it is connected, so a slot can be a player number
(`BLE_HID_MAX_CONNECTED`, v0.2.0, 874c5b1; on the badge, a Stadia pad over
Bluetooth beside a USB mouse and a USB pad, not yet in a game).

**A pad that presses keys must ask the engine which key an action has now.** With
the default keys, jump and fire on the pad stop working once the player sets
other keys in the game's menu (openjazzfortanmatsu c709f65, `main/usb.cpp`, not
published; PC only).

### Button numbering

A HID pad gives button numbers, not names. Three numberings cover the pads
seen so far (konsool-HID `main/badge_hid_drivers.c:43,50,56`, 4ab163b and
1bb6239):

| Numbering | Buttons | Source |
|---|---|---|
| Standard (Stadia and most pads) | 1 A, 2 B, 4 X, 5 Y, 7 L1, 8 R1, 9 L2, 10 R2, 11 Select, 12 Start, 13 Home, 14 L3, 15 R3. The Stadia has no 9 and 10: its left trigger presses 20 and its right one 19; 17 is Assistant, 18 Capture. | Linux and Android names; SDL `SDL_hidapi_stadia.c`, which leaves the triggers' buttons out. 19 and 20: reports of a real one, annejan/tanmatsu-port-kit d3d93b8 `test/test_numbering.c` |
| PlayStation (DualShock 4, DualSense, clones) | 1 Square, 2 Cross, 3 Circle, 4 Triangle, 5 L1, 6 R1, 7 L2, 8 R2, 9 Share, 10 Options, 11 L3, 12 R3, 13 PS, 14 touchpad, 15 mute | the bits Linux `hid-playstation.c` reads |
| DualShock 3 (054C:0268) | 1 Select, 2 L3, 3 R3, 4 Start, 5 to 8 d-pad, 9 L2, 10 R2, 11 L1, 12 R1, 13 Triangle, 14 Circle, 15 Cross, 16 Square, 17 PS | Linux `hid-sony.c`, `sixaxis_keymap` |

Pick the numbering per pad (`gamepad_numbering()`, `:86`): Sony's vendor
054C with product 0268 is a DualShock 3; any other 054C product is
PlayStation; a pad whose descriptor is DS4-shaped is PlayStation too. DS4-shaped
means a hat, exactly 14 buttons with usages 1 to 14 in order, z, rz, rx and
ry present, and no brake or accelerator. So is a plain DirectInput pad with 12 buttons (a Logitech F310 in
its D mode): a hat, usages 1 to 12 in order, z and rz, and no rx, ry, brake or accelerator. The port kit
has that rule from 8948448 on (from annejan/tanmatsu-ink 3953225; `test/test_numbering.c`, PC only); an older kit
names nearly every button of such a pad wrongly. Every other pad is standard. Tested
on the badge: a Stadia (konsool-HID, and tanmatsu-snes 803052a) and a cheap
PlayStation clone whose vendor ID is not known. The DualShock 3 was tested
only on a PC.

- **Triggers.** The port copies read `lt` and `rt` from brake and accelerator only, and `axis_to_byte()` gives 128 for an absent field (tanmatsu-lara `components/badge_hid/src/badge_hid_drivers.c:58-60`). On a pad without those, such as a DualShock 4, the triggers sit at 128, which Portals' rule counts as held. A DualShock 4's triggers are rx and ry when the right stick took z and rz. konsool-HID reads them so and gives 0 for an absent trigger (`triggers()`, `trigger_to_byte()`, `:148,161`, 1bb6239). Found by reading the code and on a PC; not confirmed on the badge.
- **Each trigger does both jobs: 19 and 20 are the wrong way round.** A Stadia sends a trigger as an axis and as a button. The kit up to v0.4.2, konsool-HID and every copy of their table named 19 L2 and 20 R2. A port that takes "axis over the threshold, or the button" then sees both triggers at every press: in Quake II each one fired and jumped. A port that reads only the axes, or only the buttons, does not show it as such. Repaired in annejan/tanmatsu-port-kit d3d93b8 (v0.4.3), and confirmed by hand with a real Stadia in Quake II on the badge (2027-01-01). A port with its own copy of `badge_hid_drivers.c` needs the same change in `standard_names`.
- **A made-up pad proves the game's side, not the driver's.** The scripts pressed named buttons or sent reports that were written from the same wrong table, so more than thirty ports passed with the fault. Feed the driver the descriptor and the reports of a real pad: the kit's `test/test_numbering.c` has those of a Stadia (report 3, 11 bytes). When a pad does something odd by hand, the next test build logs the raw report beside the named buttons; that settles it in one try.
- **The Stadia's d-pad is a hat.** It comes in `dpad_up`, `dpad_down`, `dpad_left` and `dpad_right`. `buttons.up` and the other three merge the hat with the left stick (seen on the badge).

| | Tomb Raider | Descent |
|---|---|---|
| Code | tanmatsu-lara: `main/openlara_tanmatsu.cpp`, `poll_gamepad()` | tanmatsu-descent: `components/dxx/port/usb_hid.c`, `usb_hid_poll_pad()`; `port/sdl12_events.c`, `pump_pad()` |
| Shape | The engine's own default pad layout, from the named buttons (A, B, X, Y, L1, R1, L3, R3, Select, Start); its copy has the wrong names above, so on a Stadia the shoulder buttons and stick clicks land on other functions | One SDL 1.2 joystick: 4 axes, 1 hat from the d-pad, 32 buttons |
| Sticks | float, with a dead zone of 0.2 | `(byte - 128) * 256` |
| Triggers | the digital L2 and R2 stand in for the analog ones | buttons |
| Buttons | levels from `badge_hid_get_state()` | latched, from `badge_hid_take_state()` |
| Unplug | the port centres the sticks and releases every button, "or Lara keeps running" | the component latches a release for every button that was down |

Descent's defaults for a new pilot are twin-stick: the right stick pitches
(up is nose up) and turns, the left stick slides left and right and is the
throttle. Axes: 0 left x, 1 left y, 2 right x, 3 right y. Red Alert and
System Shock take no gamepad. Two traps from Descent:

- **Check the engine's array sizes against your counts.** DXX-Rebirth keeps the hat directions and two directions per axis as more buttons after the real ones: 32 + 4 + 8 = 44. Its array had 32 places, so the d-pad wrote past it. `DXX_MAX_BUTTONS_PER_JOYSTICK` is now 48 (tanmatsu-descent: `components/dxx/port/dxxsconf.h`, adac9fe).
- **Report a joystick that is always there.** The engine looks for joysticks one time, at start, before the USB host is up. The shim gives one whose axes stay centred until a pad is plugged in (`sdl12_events.c`, `SDL_JoystickOpen()`).

**A pad added later to a shooter that had only keys and a mouse** (four ports,
played by hand with a pad on 2027-01-02):

- **Look at what an old config file does to the new buttons.** Players have a
  config from before the pad, and it has no pad buttons or useless ones. Hexen
  II gives the buttons their commands when a pad is there and none of them has
  one (tanmatsu-hexen2: `port/h2_pad.c`). Half-Life keeps a cvar that says the
  config has them, and sets them one time without it (tanmatsu-halflife: patch
  0062, `joy_layout`). Both leave the player's keys alone.
- **The engine's own joystick code can be worse than none.** Duke Nukem 3D has
  SDL 1.2 joystick code, but an old `duke3d.cfg` has no settings for it, and two
  buttons for one action undo each other. The port sets the action bits and adds
  the sticks to the keys' movement instead (tanmatsu-duke3d: `port/duke_pad.c`).
  The price: the buttons are fixed.
- **Places that a pad cannot pass without help:** the name of a saved game (fill
  in the level's name), "press space" when the player is dead, yes or no
  questions, and a menu page with nothing chosen. In Half-Life's menu the first
  A did nothing there (patch 0063).

**A pad sent to the game as keys** (tanmatsu-dethrace
`components/dethrace/port/dr_pad.c`, 2e5582d and 3e43048; on the badge):

- **Two layouts and a rule for the switch.** Driving in a race, menus
  everywhere else. dethrace has no "menu up" flag: `DoInterfaceScreen()`
  runs while a menu is on the screen, so a `--wrap` of it gives one. A
  button held across a switch does nothing until it is let go, or the
  accelerator held over the finish line presses Enter on the results.
- **Sample the pad on a task every tick and keep "seen down since the last
  pump"**, ORed into the state the game task reads. A tap between two game
  frames is not lost then. Wait at least one tick between samples
  (`symptoms/1-black-screen.md`).

- **Menus that read keys only need the pad's buttons as keys there.**
  Rednukem's do: direction pad and left stick as arrows, A Enter, B Esc, and
  Start Esc everywhere. A button that went down as a key stays one until it
  is let go, and the axes are zero while a menu is open
  (annejan/tanmatsu-rr `components/rednukem/port/rn_layer.cpp`,
  `pad_buttons()`, 259048e; PC only).
- **A game with 40 keys**: the sticks, fire and the second button go to the
  engine as its joystick. One table turns the other buttons into the game's
  keys, with Back as a shift button. Take the engine's own dead zone away
  when the port has one, or the soft start of the curve is lost. The rule
  for the switch holds for the port's own settings page too: what is held
  when it opens or closes does nothing until it is let go
  (annejan/tanmatsu-xwing `components/game/port/sw_pad.c`,
  `components/game/prepare.py`, a424bc0; PC only). A mouse button needs it too: the click on
  "start" fired the first shot in Outlaws, and a test with the mouse alone found it (annejan/tanmatsu-outlaws
  4d10916, `controls()` in `port/ol_app.cpp`; PC only).
- **An engine can read analog sticks and still not bind them by default.**
  Look at the default bindings in the source, and ask for a race with the
  pad in the first playtest that has one (annejan/tanmatsu-wipeout-rewrite
  `components/wipeout/port/wo_input.c`, `bind_free_axes()`, 13db074; on the
  badge).

## Plug it, pull it, plug it again

The badge has one USB-A port, so every unplug removes the last device. That
is why the `ALL_FREE` crash hit every unplug. Run this list on the badge with
the playtester before you call USB input done, and before the long code review, not after it. Descent's USB code went
through four review rounds that reported 8, 5, 2 and 0 findings. The first
physical unplug after them crashed the app. No round had reported that.

1. Plug the device in after the game started. Use it in a menu and in play.
2. Click fast. Tap a pad button fast.
3. Hold a button and pull the device out. Nothing may stay down.
4. Plug it in again. Check that it works again, not only that nothing crashed. One session reported "works again after replug" before it had tested that, and withdrew it one message later.
5. Do the same with the other kind of device. With a hub, if you have one, also pull one device while another stays in; without a hub, this case cannot happen. Shadow Warrior's README once named a crash for a gamepad pulled while a mouse stayed connected; that described the case wrongly. The real case, the only device leaving, was tested in play with a gamepad and a mouse, unplugged and plugged in again, with no crash (a90043f).
6. Leave the game with the device still plugged in, and one time with none.
7. Fetch the log and read it. After an unplug with the fixed copy, the log had one line "USB HOST: EP command error: ESP_ERR_INVALID_STATE" and the game went on (seen once, not confirmed as harmless).

Say in the README which of these steps a human did.

**To ask if a pad is there, use `gamepad_seen` alone.** `device_connected`
goes false when any HID device is unplugged; only the pad's own unplugging
clears `gamepad_seen` (the kit's `badge_hid_host.c`,
`HID_HOST_INTERFACE_EVENT_DISCONNECTED`). A test of both leaves the pad dead
after a mouse beside it is pulled out. Many ports copied that test, so look
for it in a copied pad file: Tyrian and PicoDrive 0.1.0 had it
(annejan/tanmatsu-tyrian 2220cfb, case `mouse_leaves` in `host/test_pad.sh`;
annejan/tanmatsu-picodrive 0cff976, `input_pad_present()`; PC only), and so
have the released Carmageddon 0.3.0, OpenLara 0.3.1, Star Control II 0.1.0 and
wipEout 0.1.0. Their fix is public since 2026-12-26 (tanmatsu-dethrace
f721fde, tanmatsu-lara 5c4c2d4, tanmatsu-sc2 70e2260, tanmatsu-wipeout-rewrite
e46a5e6; PC only).

With a real SDL3, push no SDL event from the USB host's task: SDL's locks need
a pthread (`symptoms/3-crash-at-load.md`, "Failed to find current thread ID!").

An old menu made for a mouse with hot letters needs no new menu: let the arrows
move the pointer from button to button and make Enter a click
(annejan/tanmatsu-tuxracer 01cff1b, `tr_game.c`, `key_event()`; PC only).
Buttons that show only under the pointer work that way too, as in Team Arena's
menus (tanmatsu-quake3 b5a3ebe, `patches/team-arena/0109-menus-in-less-memory-and-by-keys.patch`,
`Menu_PointerKey()`, not published; PC only).

**Menus that read raw keys get pad and mouse in one place**: while no game is in play, turn each button into
the press and the release of a key. Then all menus, maps and questions work without a change to them. Take "in play"
from the game's main loop, cleared before each menu, and not from an event handler: Build's renderer calls
`faketimerhandler()` in menus as well. PowerSlave went by script through its menus, a new game and the way
out with the pad alone, and through menus and a load with the mouse; the events went in behind the USB driver
(annejan/tanmatsu-powerslave 6fdfb57, `take_buttons()` in `components/exhumed/port/ps_layer.cpp`, `psPlaying`; on
the badge).

**Say on the screen how a scene is skipped, in its first seconds.** Elite Force's key worked and was in the guide, and
the owner still did not find out how to skip a start of 100 s. The line now names the keys as they are bound. A
mouse button also fires, so it asks for a second click, or a player who still shoots loses the story
(annejan/tanmatsu-eliteforce v0.1.0, `SP_DrawSceneHint()` in `patches/bridge.patch`; the fault on the
badge, the line PC only).

## Menus over a running game: rules a second reader found

From the common emulator menu (annejan/tanmatsu-port-kit 1f18a74,
`components/tpk_menu`; each has a PC test that fails with the fault put back):

- **A click while no pointer shows must choose nothing.** The menu kept the pointer's
  old place, at first the middle of the panel, so a left click right after the menu
  opened chose the row there. In one app that can be "Leave". Let such a click only show
  the pointer. No test had found it: every test by mouse moved before it clicked. Let one
  click first.
- **At the menu's first look, read the pad and the mouse before the keys.** Otherwise a key
  in the queue ends the look, and at the next one a button held since the game counts as a
  press (Home closed the menu at once), and the mouse's way since the last menu as a move.
- **A list that opens on the item in use asks before a choice that restarts.** Enter twice
  is how a player leaves a list, and it threw the running game away (tanmatsu-amiga
  81a5635, `other_game()` in `components/port/amenu.c`).
- **"The menu is wanted since" is written before "the menu is wanted".** In the other order a watchdog on the
  other core can read the new flag with the time of the menu before, and leave the app. A review found
  it, no test (annejan/tanmatsu-dosbox f242ab0, `want_menu()`).
- **A list that is cut at N entries holds the first N in the card's order, not in the sorted one.** A
  newer file can be missing while older ones show, so say on the page that there are more. A test script picks
  a row by its letter, not by its number (the same, `gamelist.c`).
- **Ask on the PC if the game goes on well after minutes in the menu.** Let the host runner stand still for 120 to
  180 s in a scene with music, and compare every picture and the sound with a run without the pause. An
  engine that is called for each picture stands still by itself; one with tasks of its own needs them
  parked, and the parked time taken out of its one clock (annejan/tanmatsu-dosbox 4f094b4,
  `hosttest/harness.cpp`, `T386_STILL` in `tools/t386/hostrun.c`). The badge agreed: after 183 s DOSBox Pure ran at 70.6
  frames a second (70.5 before), and after 122 s tiny386 took 698 timer interrupts in the first second (700 before; 83a9d58, NOTES.md).

And from Descent 3's windows in flight (annejan/tanmatsu-descent3 7e0de1c, 0.1.2; by the badge's keys
on the badge, by pad on the PC):

- **A window that has only a key of its own cannot be reached by pad.** Give Esc and Start one
  small menu that leads to all of them, and keep the old keys (`FlightMenu()` in
  `Descent3/gamesequence.cpp`). It is shorter than more button combinations.
- **A screen that reads the stick itself needs its own "back".** Descent 3's port turns the pad
  into keys only while nobody reads the stick, so on the automap the way in worked and the way
  out did not. Let the engine tell the port that the screen is open (`D3_map_open`).
- **"Is Esc down" in the parent window closes it with the press that closed the child.** Keep a
  button's key down until the button is up, and let a window wait until the key was up once.

## Tilt steering

Tux Racer steers with the badge's accelerometer, and the owner played it that
way (annejan/tanmatsu-tuxracer 30ce318, `tr_tilt.c`, `tr_game.c`, NOTES.md; on
the badge where it says so). Neverball's upstream has an interface for tilt
(`share/tilt.h`).

- **Take the zero when the badge is still, and say on the screen that it was
  taken.** A player who switches tilt on is still moving the badge. The first
  version took the mean of 0.3 s: zero at -19.2 degrees, and then the badge was
  held at -8 to -12, so the game steered to the right for ten seconds (on the
  badge). Now the last 0.3 s must be still, with 1.5 s as the longest wait, and
  steering is straight until then (`look_for_zero()`). A key sets the zero again.
- **Switch it off in scripted runs**: a badge on a stand is not level.
- **Look up the dead zone that the game has for a stick**, and start past it.
  Tux Racer ignores a stick below 0.1 (`racing.c`), so steering starts at 0.11;
  otherwise two dead zones add up (PC only).
- **Let a key win over the pad, and the pad over the tilt** (`tr_steer()`). An old
  game may cancel a key and a stick to opposite sides: `racing.c` joins them
  with an XOR (PC only).
- **Check the sensor at rest first.** The three axes together must give 9.8 m/s2
  and stay within a few hundredths: 9.85 and 0.04 here (on the badge). That proves
  the reading, not the direction.
- **Test it without the sensor.** Keep the maths free of hardware, and let the bot
  lean a made-up badge with an offset and trembling hands (`made_up_tilt()`): it
  must still finish the course. Try a rule such as "still" with thousands of
  random hands, not with one: 3,600 leans gave 2 zeros that were off by more than
  the dead zone, and limits that were a little wider let a slow turn through now
  and then (`tools/host/test_tilt.c`; PC only).

## Gaps to look for in a scout

- DOS space simulators may have no key for steering at all. The port must
  make a stick out of held arrow keys (annejan/tanmatsu-xwing 90d645a; read in the engine's key map).
- The kit's HID host keeps one gamepad's state: two USB pads cannot be two
  players. Let the pad and the keys be the two (annejan/tanmatsu-picodrive NOTES.md, "The port"; read
  in the kit's `badge_hid_host.h`).
- A port that replaces an engine's frame loop must copy its small calls too.
  OpenTIE's loop also draws the menu pointer and calls
  `TieInput_UpdateCursor()`; without them the menus had no pointer
  (annejan/tanmatsu-xwing dd14785, `sw_game_tie.c`; PC only).
- A quit event that comes again at each poll hangs a loop "while there are
  events". Leave the loop at the first one (annejan/tanmatsu-pinball 3b72009,
  `play()` in `components/pinball/port/pb_app.c`; PC only).
