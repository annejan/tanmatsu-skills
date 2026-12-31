# One badge, many sessions

How several producer sessions share one badge and one human playtester: who
may run badgelink, how to ask, how to hand back, what to do when AppFS is full,
and how to pass a finding to the other ports. Read it before your first
badgelink command, and again when another session asks for the badge. USB ids,
link mode, `make install` and `make run` are in the base `tanmatsu` skill and
are not repeated here. A session that works alone reads the last section.

## Why the badge needs a lock

| Fact | What follows | Evidence |
|---|---|---|
| The badge keeps one transfer state for all callers. Any other request during a transfer cancels it, and a cancelled upload deletes the half-written app or file. | Every badgelink command counts, also `appfs list`, `fs list` and a log download. | `badgeteam/esp32-component-badgelink`: `badgelink.c`, `handle_packet()` and `xfer_stop()`; `badgelink_appfs.c`, `badgelink_appfs_xfer_stop()`; `badgelink_fs.c`, `badgelink_fs_xfer_stop()` (read at 3e3e695). Read from the code, never seen on the badge: the one overlap did no harm. Whether the host USB layer keeps a second process out was not tested. |
| An AppFS upload deletes the old copy of the app before it looks for room. | A failed or cancelled upload leaves no app at all. | `badgeteam/esp32-component-appfs`: `src/appfs.c`, `appfsCreateFileExt()` (read at 684af28). Seen once: a build that grew to 2031 KB failed with about 1848 KB free, and the old copy was gone. |
| A test is upload, then the human plays, then the human switches link mode on, then the log download. | "Upload done" is not "badge free". A slot lasts as long as a game session, and between two commands nothing shows that the badge is taken. | One holder asked for 2 minutes to install and 30 seconds for the log, with the play time between them. |
| `lsusb` showing `16d0:0f9a` only means the badge is in link mode. | It is not a lock. | In the incident below the device was listed while another session held the badge. |
| Every start of an app replaces its log file. | Do not start another port's app or touch its SD folder. | tanmatsu-descent: components/dxx/port/sdlog.c, `sdlog_start()`: the new log opens with mode "w" and one older log is kept. A session asked the next holder for exactly this while a test log was still on the card. |
| There is one human, and every test and every log download needs the human. | The human's time decides the order. | See "Who goes first". |

## The protocol

**Agents of one session share one claim.** The MCP server's claim belongs
to the session, so `badge_claim` does not keep a session's own sub-agents
apart, and one agent's `badge_release` frees the claim that another works
under. First Light's producer lost its claim between its install and its
upload that way (2026-12-23 03:39, six agents; annejan/tanmatsu-first-light
NOTES.md, 4f57bbc; `mcp/tanmatsu_mcp.py`, "The claim belongs to this
session"). Let one agent do all badge work, or have each look at
`badge_status` and take turns by the holder's name; only the last one
releases.

**With the `tanmatsu` MCP server** (tanmatsu-skills `mcp/tanmatsu_mcp.py`),
steps 1 to 4 are one call: `badge_claim` with your session's name, what you
will do, for how long, and the SD folders you will write (`sd_folders`:
`/sd/<game>`, `/sd/apps/<slug>`); `fs_upload` refuses any other place on
the card, and needs no claim for `/int`. It fails while another session holds the badge,
and says who and for what; `wait_seconds` waits for the release, up to 10
minutes; the sessions that wait get the badge in the order they asked, and
a claim without a wait does not pass them (`badge_status` lists them). A
wait that runs out keeps its place for 3 minutes: claim again with
`wait_seconds` at once (server 0.8.6; before that it went to the back, and
on 2026-12-16 two sessions waited three times 600 s and were passed each
time). Its badgelink tools refuse while someone else holds it, but for
the ones that only read a listing (`appfs_list`, `appfs_verify`, `fs_list`,
`fs_stat`), and `appfs_install` checks the room before it uploads. Steps 5
to 9 still hold: keep the claim through the playtest, change only your own
slot and folders, and `badge_release` with the state of the badge. Sessions
without the server do not see the claim, so while some lack it, also
send the ask below. The tools that need no claim (`appfs_list`, `appfs_verify`, `fs_list`,
`fs_stat`, `fs_download`, `console_read` without `send`, and `fs_upload` to `/int`)
still run badgelink commands (`mcp/tanmatsu_mcp.py`, `badgelink()`). A
session without the server cannot see them, and any other request during
a transfer cancels it (first table). So while some sessions lack the
server, ask before those too.

1. **Before the first badgelink command of a slot, list the live sessions and ask every session that shares the badge.** In Claude Code that is `ListAgents`, then one `SendMessage` to each. Asking one session is not enough: in the incident the session that was asked did not hold the badge.
2. **Say in the ask: what you do, how big, how long, what it touches, and whether it needs the human.** The others can only order the queue with these facts. Name the reply words you want.
3. **Wait for every answer, and chase the missing one.** No reply is not consent. A heads-up that says "no reply needed" is not an ask. When a peer stays silent or is gone, ask the human: when the human says the badge is free, that settles it. When the human says they are away or going to bed, all badge work stops, for every session.
4. **Answer an ask with one word first: `free`, `busy until ...`, `wait` or `go`.** Then say what you know. If you do not hold the badge, say who you think does, and say that it is a belief: one such answer named the wrong holder. Only the holder's own `done` frees the badge.
5. **Hold the badge until your test is over, not until your upload is over.** Keep it while the human plays and until you have the log. A release build that writes no log needs no second slot.
6. **While you hold it, change only your own AppFS slot and your own SD folders** (`/sd/<game>` and `/sd/apps/<slug>`). The other ports keep logs, saves and game data on the same card: the SD card is guarded. The internal FAT (`/int`) is a playground for tests and scratch files (the human).
7. **Hand back with `done` and the state of the badge.** Say: in the launcher or not, link mode on or not, which build of yours is installed, the AppFS numbers, what you did not touch, and who is next. Tell the next session in the queue yourself.
8. **Leave the badge reachable.** Hand it back in the launcher with link mode on. An app that restarts into itself after a crash locks every session out until the human holds the power button and starts the badge cold. Before `badge_release`, read the console to the launcher's own boot lines, or see `badgelink_mode` succeed: on 2026-12-16 one session released three times with its app still running, and the next session found a deaf badge each time. In the same claim, delete a test install that nobody has to play, and read the install's answer before the next step: a 15-page leftover got the next session's install refused, and a claim was spent on it. The same holds for `badge_release` after `badge_recover`: when the recover fails (a garbled console byte broke the tool once), a release sent with it hands over a badge in debug mode; `badgelink_mode` put it right (tanmatsu-gta NOTES.md). Claim for the whole of a long test, with room to spare: a claim that runs out in the middle lets the next session in (annejan/tanmatsu-unreal NOTES.md).
9. **Give up a slot out loud** when you no longer need it, and say who moves up.
10. **List the sessions again before each new ask.** A session that restarted has a new name and an empty inbox, so it knows nothing of the queue.
11. **The human can overrule the queue.** Then still announce it before the first command: "Tell me at once if you are in the middle of a badgelink command."

### Other ways to share one board

Two of the ways below touch the badge's serial devices. The rule of the
`tanmatsu` skill comes first and has no exception: no esptool, no
`make flash`, no `idf.py flash`, on any `ttyACM` of a connected badge or on
a network proxy of one. On the C6, the reset takes the radio and the running
badge down. On the P4's console, `idf.py flash` writes over the bootloader
and the launcher in `ota_0`, and badgelink goes with them. The launcher puts
USB in debug mode before it starts an app since v0.0.6 (ce03dec), and it
powers the radio off since v0.1.3 (bee651d). Reading a console is welcome
and needs no slot; know which tty is the P4's first: `tools/p4port.sh`
names it (annejan/tanmatsu-portals-grace `tools/p4port.sh`, 22eac20).

- **A lease file, for comparison.** gb-riscv32 shares one PicoCalc (a
  serial-flashed board, not this badge) between agents with an atomic
  `mkdir` lease (go-go-golems/gb-riscv32 `tools/board-lock.sh:1-30`,
  `AGENTS.md:53-58`, 1e32fdf). Do not use it for the badge. It takes over a
  lease after 120 minutes with no answer from anyone, and here only the
  holder's `done` frees the badge. If sessions cannot message each other,
  the human is the queue: ask the human before every badgelink command.
- **Over the network.** badgenet proxies BadgeLink over TCP on port 4003
  (nullislandspace/tanmatsu-badgenet `config.mk:55`, a61329c). The
  badgelink tool reaches it with `badgelink.sh --tcp HOST:PORT` (badgelink
  `tools/badgelink.py`, 3e3e695). badgenet also proxies the P4's and the
  C6's serial ports over RFC2217 (4001, 4002). Reading a console through
  them is fine; they are there for remote esptool use, which this skill
  forbids on a running badge. Its C6 unit
  opens the C6's tty and holds it open (`Makefile:60-61`): do not install
  it. Never point esptool, `make flash` or `idf.py flash` at either proxy
  with `PORT=rfc2217://...`: the rule above holds for them too. A remote
  session is one more client of the same badge: the protocol applies to it.
- **Back to link mode from the console.** In USB debug mode, with its log
  on, the launcher reads a line `BADGELINK` on the P4's console and
  switches to BadgeLink mode (Nicolai-Electronics/tanmatsu-launcher
  `main/usb_device.c:206-260`, 3ceac92). It works only while the launcher
  runs. It is a badge command: use it only in your own slot, after the asks
  above, and never while the human is away (rule 3). Open only the P4's
  port, after `tools/p4port.sh` has named it. Never guess between the two
  `303a:1001` devices.

## Who goes first

| Case | Order | Reason |
|---|---|---|
| Default | First asked, first served. | Nobody has to weigh jobs. |
| A playtest | Ask the peers first whether the human is there. | Peers knew the human had gone to bed; one session did not, and asked for a playtest anyway. |
| A test that needs the human against a long upload that needs nobody | The test first. | A 10-minute test went before a 20-minute upload, so the human did not wait for a file copy. |
| A job of seconds, such as one log download (about 10 seconds) | It may ask to go first. The holder decides. | Asked, allowed and done within one minute. |
| Two asks in the same minute | A session that answers both tells the second asker about the first. One asker gives way with a reason. | Settled in 5 minutes without a collision. |

## Long uploads

- **Estimate from measured speed.** Game data to the SD card over badgelink ran at about 60 to 73 KB/s (four uploads measured; see `storage-memory.md`). 44 MB took 10 minutes. 67 MB took at most 16 minutes. An app install takes 30 seconds to 2 minutes.
- **Give an end time, and correct it.** One session asked for "about 25 minutes". Two minutes into the job it gave an end time 17 minutes ahead, and it finished 3 minutes early.
- **Send `go` the moment the upload ends**, before your first run, if a short job waits. No log download can run during your upload.
- **Install with `--chunk-timeout 5`.** After other sessions had used the badge, an app install failed four times in a row at badgelink's default of 0.5 s per chunk, and a failed install has already deleted the old app (`tanmatsu` skill, `conventions/hardware.md`; tanmatsu-frotz `Makefile:70`, f910a38). When the link is slow, raise all three: `badgelink.sh --timeout 30 --xfer-timeout 60 --chunk-timeout 5 appfs upload ...` took 91 s for 2 MB after "Receive timed out" with the defaults, and 29 s a quarter of an hour later. A good link takes about 35 s for 1.7 MB, so a time limit around the whole command must lie well above that: one that cuts the upload off leaves no app. Then compare `appfs crc32 <slug>` with the file (2026-12-30 and 31, on the badge).
- **If you stop an upload, say exactly which commands ran**, so the holder knows what to check. The next command after a killed upload answers "Invalid sync"; a harmless one, such as `appfs list`, clears it (seen several times, cause not confirmed).

## When AppFS is full

AppFS holds 8128K in total. The six ports were 1187K (smallest release build)
to 2031K (largest development build) each. Four of six first installs failed
with "Out of FLASH space". The used figure changes with every install, so each
number below belongs to one moment:

- Descent's first install failed at "Usage: 6912K / 8128K (85.0%)": three
  ports and one other app. Descent needed about 1953K.
- Duke3D's first install failed at 7040K, used by four ports. It needed 1369K.
- Later, four ports took 6428K with Descent's debug build (2010K), and 6270K
  after its release build (1852K) replaced it.
- Five ports fit in release builds: 7806K (see `release.md`). All six do not.

The SD card ended the problem. An app in `/sd/apps/<slug>/` takes AppFS room
only while the launcher keeps a copy there. The launcher makes the copy when
the app starts, and with "Auto-cleanup AppFS" on it drops the copy that was
used longest ago. The base `tanmatsu` skill has the launcher code and the
`make install-sd` target. The Shadow Warrior session tried it first, by
hand. System Shock, Descent, OpenLara, Red Alert and Duke3D followed with
`make install-sd`. At the start the human sees "Copying app to AppFS..." for
a few seconds (seen by the OpenLara session).

1. **Run `appfs usage` and `appfs list` in your slot, before the first install.** Compare the free room with the size of your binary.
2. **If it does not fit, stop.** Do not upload to see what happens: the upload deletes your old copy first.
3. **Install on the SD card instead.** `make install-sd` writes only your own `/sd/apps/<slug>/`. Then remove your own copy of `make install`: `appfs delete <slug>` and the files in `/int/apps/<slug>` (tanmatsu-descent: `make uninstall-appfs`, 3045db2). The launcher never drops an app that exists only in AppFS.
   A first install works that way too, with AppFS full of other ports: `fs_upload` of `metadata.json`, the icons and the binary to `/sd/apps/<slug>/`, then start the app from the launcher's menu, which copies it in (`app_start` does not know an app that is only on the card). After that, `appfs_install` with `update_card_copy` keeps both in step (annejan/tanmatsu-moo NOTES.md, 969ab2c; on the badge).
4. **If that is not possible, tell the human what is installed and how big, and ask which app may go.** That is the human's decision. A session answered a peer: "That is the user's decision, not mine: ask them."
5. **Never delete another port's app or data unless the human says so. Then tell that port.** Remove only the AppFS entry and `/int/apps/<slug>`, or `/sd/apps/<slug>` for an app on the SD card. Leave `/sd/<game>`: it holds the game data, the savegames and the logs. Your own test files go by name, from a listing made just before: a session asked leave for 28 pictures and the folder held 22 (tanmatsu-picodrive, 2026-12-28; on the badge).
6. **Ask the human before you put back an app that the human let go.**
7. **Report the AppFS numbers at every hand-back**, so the next session knows if its upload fits.
8. **Before an unattended series, read `appfs_list`.** On a shared badge AppFS fills up between runs. When your build no longer fits, ask a peer to lend its room (it removes its own app), and give the room back after the series (tanmatsu-dethrace, release 0.2.0, 2026-12-12; on the badge).

**Keep room for the port that has not run yet.** An AppFS full of finished
ports stopped two first runs in one night: 27 and 17 pages wanted, 14 free
(annejan/tanmatsu-rr 3c36a86, and tanmatsu-picodrive, 2026-12-26; on the badge). The producer asks
the human early which app may go. Meanwhile the worker sends its game data.

**With three or more workers, give out a fixed order of slots.** Polling is
a race: one worker lost four turns that way, and the port that had not run
yet got none. Each worker messages the next one when it releases. A worker
that uploads in parts also frees and claims again within seconds, so "free"
must last some seconds before it counts.

## Model messages

Real messages, some cut short. Only port and file names are replaced, a clock
time is a duration, and one long dash is a colon. The last row keeps the app
names, because the sizes are the point. It came 3 minutes after a message that
gave 6428K for the same four apps: Descent's release had replaced its debug build.

| Kind | Message |
|---|---|
| Ask | "Is the badge free? Port A session wants badgelink for about 25 minutes: upload 67 MB game data to /sd/port-a, install the app, first run. Please answer "free" or "busy until ...". I do nothing on the badge until every tanmatsu session has answered. The user allowed me to remove Port E and Port F from AppFS to make room; your app stays." |
| Free | "free. Port C does not use badgelink and does not need the badge for now." |
| Free, but not the holder | "Free from my side, but the badge is not mine to give: port-b holds it now (the user is testing Port B, then it downloads a log). Ask that session." |
| Wait | "Port C: wait, my upload runs for about 17 more minutes (the archive, then 13 music files, one script). I send you "go" the moment it ends, before my first run." |
| Go, with the reason | "go: Port B takes the badge first. I only ran listings (appfs list, fs list), nothing is uploading. Your test needs the user and takes 10 minutes; my upload takes 20 and needs nobody, so yours first wastes less of the user's time. Send me "done" when you are off the badge; I start nothing until then." |
| Done | "done. Port D is off the badge: the release is installed and nothing was started. The badge is yours for the first Port A run." |
| Hand-back with numbers | "AppFS now: systemshock 1470K, duke3d 1187K, descent 1852K, shadowwarrior 1761K = 6270K of 8128K, so about 1858K free: your 1700K fits." |

## The incidents

A session checked `lsusb`, ran `fs list`, and told one other session: "No reply
needed if that is fine." It did not wait. It made a folder and started a 44 MB
upload. A third session held the badge for a test with the human. The session
that got the message answered within the minute: "Please wait before you use
badgelink." The upload was killed at 2 percent. No harm: the holder's install
was finished before the first stray command.

The repair is the model. The session told both others exactly what it had run
(`fs list`, `fs mkdir`, 2 percent of one upload, no AppFS command, no app
start), said that it had stopped, and wrote the rule to its notes in the same
minute. Its three mistakes are steps 1 and 3 and the `lsusb` row above.

A second one, with the MCP server in use (2026-12-19): a script of a
session's own called `badgelink.sh` directly, and one 8-byte upload went to
the badge during another session's claim. A script that calls badgelink
passes by the claim; only the server's tools check it. Upload with
`fs_upload` only, and make a folder with `fs_mkdir` (server 0.8.8): a
missing tool for that is what sends a session to `badgelink.sh`. The
session told the holder, deleted the script and wrote
the slip in its notes (annejan/ponycamp-demo-2027 NOTES.md, "A slip").

## Passing on a finding

A bug in code that several ports share is in every port. Send the finding to
every session that shares the code, not only to the one you were talking to.

| Part | Content |
|---|---|
| Claim | One line. |
| Symptom | What the human saw or the log shows. |
| Cause | The mechanism, checked in the source. |
| Fix | Repository, file, function, commit. Say "pushed" or "working tree only". |
| Numbers | Before and after, the unit, the resolution, on the badge or on the host, how it was measured. |
| Tested | Built only, ran on the badge, or played by the human. Say what is not tested. |
| Trap | What breaks when the receiver copies it. |

A lesson with this shape began: "A libADLMIDI bug: adl_setRunAtPcmRate() has
no effect unless you call it before adl_setNumChips()". Then came the cause,
the fix (call it first), and the numbers of a host test (60 s of MIDI, one
chip): 1771 ms at the native rate, 1565 ms at 44100 Hz, 787 ms at 22050 Hz.
A later message put a wrapper in the shared component, so the call order no
longer matters: tanmatsu-descent: components/adlmidi/adlmidi_pcm_rate.c,
`__wrap_adl_setRunAtPcmRate()` (3ec8053). Measured again with the bad order:
798 ms at 22050 Hz, against 1802 ms at the native rate.

- **One topic in one message.** A queue answer is read for its first word, so a bug report inside it is easy to miss.
- **Report what gave no gain.** One broadcast said "Three things gave NO gain, so skip them", and a receiver answered that the results "save us experiments".
- **Send a correction to everyone who got the claim.** "I did not explicitly check that a device works again after replugging. Please treat that part as untested."
- **Answer a lesson item by item**: fixed, done another way, does not apply, noted. The sender learns which lessons were real.
- **Check a peer's claim in the source before you adopt it, and say that you did.**
- **Keep a broadcast short.** Every receiver pays for it in context. Send a list with pointers and offer the detail.
- **Send it again to a session that restarted.** The first copy went to a session that had closed.

## What to put in your own notes

Write the rule to the session's persistent notes at once. A context compaction
or a new session loses the chat, not the notes. One port copied another port's
note on its first day. Put in:

- One badge, several sessions. Ask every session before the first badgelink command, and wait for every answer.
- `lsusb` showing `16d0:0f9a` does not mean that the badge is free.
- Say `done` with the badge state and the AppFS numbers.
- The reason, in one line: a 44 MB upload started while another session held the badge.
- AppFS is 8128K. A failed upload deletes the old copy. The human decides what goes. An app on the SD card takes AppFS room only while it is cached.

## When you are the only session

1. **List the sessions before the first badgelink command anyway.** The human can start a second port at any time. If the list is empty, send no asks.
2. **Ask the human whether the badge is free.** The human may be playing another app, and badgelink only answers from the launcher in link mode.
3. **Run `appfs usage` before the first install, and before you plan a night around a badge run.** On 2026-12-25 AppFS was full (0 pages free) with five ports and Graceloader, and a new demo had no way onto the badge with nobody there to say which app may go (annejan/tanmatsu-night-shift NOTES.md, c7ad0e8). If your binary does not fit, install on the SD card, or ask the human what may go.
4. **Tell the human when a long upload starts and when it ends.** The human cannot test during it.
5. **Write the rule to your notes now**, so that it is there when a second session starts.

An upload to AppFS that is cut off leaves the app gone: the old copy was
deleted first. A person at the badge can start another app during an
upload, claim or not. After any upload that did not end with "Done", list
AppFS and install again (annejan/tanmatsu-openkingdoms NOTES.md, a782672; on the badge).

Keep the claim while the human plays, or tell the other sessions: after
a release of the claim the human started the game, and another session's
upload was cut off at 22% (annejan/tanmatsu-jediknight NOTES.md, 5127d00; on the badge).

## Sub-sessions of one coordinator share one claim identity

Sub-agents that one session starts have the same identity for the tanmatsu
MCP server. `badge_claim` of the second replaces the claim of the first
without an error, `badge_status` shows the other's claim as "(yours)", and
the first then gets "outside the SD folders of your claim" or "claim the
badge first" (2026-12-25 13:37, the workers for Cannon Fodder and
Hexen II; on the badge).

Since tanmatsu-skills 0.8.15 the server refuses a `badge_claim` of the same
session under another holder name, and `badge_status` says "this session's:
yours only if that holder name is yours". A server that was started before
the update still has the fault until its session restarts.

The server also handled one call at a time: a 20-minute upload of one
sub-agent held up `badge_status` and `badge_claim` of all the others, and
one such call failed after 1800 s (2026-12-25). After 0.8.15 a tool call
runs in its own thread: the tools that talk to the badge still run one at a
time, the claim tools do not wait for them. This too needs a restart of the
session.

- A sub-session reads `badge_status` before every `badge_claim` and before
  each badge step, and compares the holder's name with its own. Another
  name: wait for "claim: free", do not claim.
- A coordinator gives each sub-session a fixed holder name and says so in
  the brief, or gives the badge to one sub-session at a time.

The MCP server has no tool to delete an app from AppFS. Until it has:
`badgelink.sh appfs delete <slug>` from a project's `badgelink/tools`,
under your own claim, and only your own slug (tanmatsu-hexen2,
tanmatsu-fodder, 2026-12-25; on the badge).

Polling `badge_status` every 2 minutes loses the badge to a worker that
claims again within seconds of its own release: three turns of other
workers passed before the coordinator gave an order. With several workers,
the coordinator gives the order at the start, and a worker asks for one
early (tanmatsu-descent2 and tanmatsu-hexen2, 2026-12-25; on the badge).
A waiting session can read (not write) the claim file
`~/.local/state/tanmatsu-badge/claim.json`: a shell loop that logs each
change of holder shows a claim that came and went between two polls of
`badge_status` (tanmatsu-hexen2, 2026-12-25).

**Ask the broker whether a person is at the badge before `badge_recover`.**
During a session's own claim the owner quit the app by hand; the session
read the silent console as a hang and reset the badge. No harm that time
(annejan/tanmatsu-descent2 NOTES.md, "Release 0.1.0", 2026-12-26; on the
badge).

**`USBError: [Errno 16] Resource busy` with the badge "badgelink" and
"free": a browser holds the USB interface.** Chrome on the host had the
badge open through WebUSB (`lsof /dev/bus/usb/<bus>/<dev>` shows it), and
every install failed until the tab let go. It is the owner's browser: tell
them, do not stop it (annejan/tanmatsu-hexen2 and tanmatsu-rct, 2026-12-26; on the
badge).

**After a refused upload, read `badge_status` before anything else.** Two
workers of one session on a server older than 0.8.15: a claim passed to the
one that waited while the other still held it, and the next upload failed
because the SD folders were now the other's. Do not release then: the claim
is not yours (annejan/tanmatsu-rr 1e1ad88 NOTES.md, 2026-12-26; on the badge).

## An install that breaks

An install that ends in "Disconnected" can leave the launcher in BadgeLink
mode with an endpoint that does not answer (`USBTimeoutError`).
`badge_recover` refuses, because no app runs: the owner must restart the
badge. Read the result of an install before you send the next call, never in
one batch (annejan/tanmatsu-rr 1b546d8; on the badge). The same holds for
every badgelink call, because there is one USB link: three calls sent at
once gave time-outs on `mkdir`. List the folder on the card after such a
mistake (annejan/tanmatsu-openttd NOTES.md, run 9; on the badge). Other sessions' calls can hang for their
whole time-out meanwhile: go on with PC work, and stage the next run's files
in one folder with the steps written down (annejan/tanmatsu-openttd f529889).
It can happen inside your own slot too: a `badge_listen` hung for 30 minutes
in a slot of 10, and the claim ran out under it. Read `badge_status` before
the next badge step (annejan/tanmatsu-rct 91722eb, NOTES.md; on the
badge).
