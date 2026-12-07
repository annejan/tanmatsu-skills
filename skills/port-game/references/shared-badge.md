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

1. **Before the first badgelink command of a slot, list the live sessions and ask every session that shares the badge.** In Claude Code that is `ListAgents`, then one `SendMessage` to each. Asking one session is not enough: in the incident the session that was asked did not hold the badge.
2. **Say in the ask: what you do, how big, how long, what it touches, and whether it needs the human.** The others can only order the queue with these facts. Name the reply words you want.
3. **Wait for every answer, and chase the missing one.** No reply is not consent. A heads-up that says "no reply needed" is not an ask. When a peer stays silent or is gone, ask the human: when the human says the badge is free, that settles it. When the human says they are away or going to bed, all badge work stops, for every session.
4. **Answer an ask with one word first: `free`, `busy until ...`, `wait` or `go`.** Then say what you know. If you do not hold the badge, say who you think does, and say that it is a belief: one such answer named the wrong holder. Only the holder's own `done` frees the badge.
5. **Hold the badge until your test is over, not until your upload is over.** Keep it while the human plays and until you have the log. A release build that writes no log needs no second slot.
6. **While you hold it, change only your own AppFS slot and your own SD folder.** The other ports keep logs, saves and game data on the same card.
7. **Hand back with `done` and the state of the badge.** Say: in the launcher or not, link mode on or not, which build of yours is installed, the AppFS numbers, what you did not touch, and who is next. Tell the next session in the queue yourself.
8. **Leave the badge reachable.** Hand it back in the launcher with link mode on. An app that restarts into itself after a crash locks every session out until the human holds the power button and starts the badge cold.
9. **Give up a slot out loud** when you no longer need it, and say who moves up.
10. **List the sessions again before each new ask.** A session that restarted has a new name and an empty inbox, so it knows nothing of the queue.
11. **The human can overrule the queue.** Then still announce it before the first command: "Tell me at once if you are in the middle of a badgelink command."

### Other ways to share one board

- **A lease without messages.** gb-riscv32's agents share a board with an
  atomic `mkdir` lock outside the repository: `board-lock.sh acquire OWNER
  [WAIT_MIN]` polls every 20 s, only the owner releases, a lease older than
  120 minutes is taken over and the takeover announced. The rules beside
  it: hold it for about 30 minutes at most, install your own build at the
  start of each slot, and never hold it during host-only work
  (go-go-golems/gb-riscv32 `tools/board-lock.sh:1-30`, `AGENTS.md:53-58`).
  It suits sessions that cannot message each other; the protocol above
  stays the one for sessions that can.
- **Over the network.** cavac's badgenet proxies BadgeLink over TCP (port
  4003, `badgelink.sh --tcp HOST:PORT`) and both consoles over RFC2217
  (nullislandspace/tanmatsu-badgenet `README.md`, port in `config.mk:55`). A remote session is one
  more client of the same badge: the protocol applies to it.
- **Back to link mode without the human.** In debug mode the launcher takes a
  line `BADGELINK` on the P4's console and switches to BadgeLink mode
  (Nicolai-Electronics/tanmatsu-launcher `main/usb_device.c:206-260`). It
  works only while the launcher runs, so after the game has exited or
  crashed back to it, and only on the P4's console, never on a guess
  (`tanmatsu` skill).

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
- **If you stop an upload, say exactly which commands ran**, so the holder knows what to check. The next command after a killed upload answered "Invalid sync" once and worked on the retry (seen once, cause not confirmed).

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

1. **Run `appfs usage` and `appfs list` in your slot, before the first install.** Compare the free room with the size of your binary.
2. **If it does not fit, stop.** Do not upload to see what happens: the upload deletes your old copy first.
3. **Tell the human what is installed and how big, and ask which app may go.** That is the human's decision. A session answered a peer: "That is the user's decision, not mine: ask them."
4. **Never delete another port's app or data unless the human says so. Then tell that port.** Remove only the AppFS entry and `/int/apps/<slug>`. Leave `/sd/<game>`: it holds the game data, the savegames and the logs.
5. **Ask the human before you put back an app that the human let go.**
6. **Report the AppFS numbers at every hand-back**, so the next session knows if its upload fits.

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

## The one incident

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
- AppFS is 8128K. A failed upload deletes the old copy. The human decides what goes.

## When you are the only session

1. **List the sessions before the first badgelink command anyway.** The human can start a second port at any time. If the list is empty, send no asks.
2. **Ask the human whether the badge is free.** The human may be playing another app, and badgelink only answers from the launcher in link mode.
3. **Run `appfs usage` before the first install**, and ask the human what may go if your binary does not fit.
4. **Tell the human when a long upload starts and when it ends.** The human cannot test during it.
5. **Write the rule to your notes now**, so that it is there when a second session starts.
