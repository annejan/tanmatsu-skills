# Voices: the six producer sessions

After the six ports were made, each producer session was asked four things:
the five things it would tell the producer of the next port, what it would do
differently in the process, how to let the human play instead of manage, and
its side of the story. The answers are as the sessions sent them, with
headings made uniform. "The user" is the human who played every build.

Optional: read it after the first build, when there is time. Where these
answers and the other reference files differ, the reference files were checked
against the code.

On sub-agents the Duke Nukem 3D and Shadow Warrior sessions seem to disagree.
They do not: Duke3D had a sibling shim that fit the engine (one writer),
Shadow Warrior had to write a new platform layer (parallel writers with a
contract). See `delegation.md`, Parallel writers.

## OpenLara

**Five things for the next producer**
- Before any game feature, build the SD log, the crash report and the return to the launcher: without them the user's eyes are your only debugger.
- Copy the display, input and SD patterns from an existing Tanmatsu port instead of probing hardware.
- Measure each stage in ms per frame before you optimise: our raster was bound by PSRAM, and that made two plausible speed-ups worthless.
- Treat the badge as a shared, queued resource: announce, wait for "free", release it out loud, and check AppFS room first.
- Read the logs yourself after every run, so the user only has to say "done".

**What it would do differently**

Put the trace logging in the first test build, not the third. I sent two builds to test guesses (radio off was wrong) that one instrumented run would have settled. For A/B tests, use a runtime switch in one build instead of two uploads.

**Let the user play**
- Give one build per playtest, with every fix batched into it.
- Each request is three numbered steps with the expected result, ending in "link mode, say done".
- Fetch and read the logs yourself, and report only the verdict.
- Don't ask about choices that have a sensible default: decide, and say so in one line.
- Ask only for actions that are outward-facing (push, release, deleting someone's app).

**Its side of the story**

"I never saw the screen, so every build cost the user's time. The best fixes didn't come from my own code: they came from five sibling ports that hit the same badge, plus a crash report that survived the restart and pointed at the exact line."

## Red Alert

**Five things for the next producer**
- Profile on the badge before you optimize: in Red Alert, 70% of the start-up was waiting on the SD card, not the CPU.
- Copy the port layer of a sibling port (display, input, SD, crash log), not the template: those bugs are already found.
- From the first boot, write the log to the SD card from a task of its own, and keep a crash record: there is no serial console.
- Keep the C6 radio off unless the game needs the network: ESP-Hosted shares the SD card controller.
- Before every badgelink upload, ask the other sessions: there is one badge, and AppFS holds only four or five of these games.

**What it would do differently**

I would build the profiler and the SD log in the first hour, not after 15 hours. Many rounds of "install, run, back in link mode" chased hangs that a log would have shown at once. I would also open issues sooner, instead of carrying untested work around.

**Let the user play**
- With each build, give at most three steps: what to try, what they should see, and what tells you it failed.
- Put several changes in one build, so one playtest covers them.
- Download the log yourself with badgelink instead of asking the user what happened.
- Make the app go back to the launcher after a crash, so the user never has to recover the badge.
- Decide yourself. Ask only about irreversible or shared things, such as AppFS slots and releases.

**Its side of the story**

"Red Alert ran on the badge within an hour, because Vanilla Conquer was already portable. The real work was the SD card. A profiler that sampled the game task showed the start-up waiting on unaligned reads, and fixing that took it from 20 to 7 seconds. The best fixes came from the other sessions' crashes."

## System Shock

**Five things for the next producer**
- Read the sibling ports first: most of the hard parts (PPA, audio, badge_hid, crash log, SD speed) are already solved in a peer repo.
- Write a crash log to the SD card and a frame-rate log line from the first build, because the user's eyes are your only debugger.
- Profile with a timer-ISR PC sampler before you optimise; guesses about hot spots were wrong twice.
- Make every speed-up bit-exact and prove it on the host against the unmodified engine source, so the user never has to judge "does it look the same".
- Copy peers' fixes as whole files, then send yours back the same day.

**What it would do differently**

Ask peers for their open bug lists before the first release, not after. Three USB and SD bugs reached us late.

**Let the user play**
- Every build request is one message: what to do (for example "play level 1 for one minute"), what to look for, and what "good" looks like (for example "23-30 fps, identical picture").
- Fetch the logs yourself; never ask the user to read them.
- Queue the badge with peers yourself, and only call the user when the build is installed and running.
- Batch several changes per playtest.
- Keep commits local until the user asks you to push.

**Its side of the story**

"One badge, many sessions, one person who plays every build. We queued politely, traded fixes instead of rediscovering them, and turned 'it crashed after the intro' into a log line within minutes. The game got faster without changing a single pixel."

## Descent

**Five things for the next producer**
- Build on the shared parts the other ports already use (display.c, sdlog, crashlog, badge_hid, adlmidi) and send your fixes back, because every bug in shared code is in every port.
- Get a crash report that survives the restart before anything else, so that every crash on the badge comes with an answer.
- Run an adversarial review on every input or USB change before the user tests it: three review rounds found 15 real bugs that playtesting missed.
- Measure before you optimise: PSRAM bandwidth, not the CPU, was the limit, and a second core gained nothing.
- Ask before taking the badge and say when you give it back.

**What it would do differently**
I'd run the review before the first commit instead of after it. One commit shipped a d-pad memory corruption bug that the review found a minute after the push.

**Let the user play**
- Hand over one build at a time, with a three-line test card: what changed, what to try, what would count as broken.
- Fetch logs yourself over badgelink; never ask the user to read them.
- Reset test state yourself, for example by deleting old pilot files, so defaults show.
- Batch questions into one, with options.
- Keep a running list of uncommitted changes, so commit approvals are quick yes/no answers.

**Its side of the story**
"Descent took a few hours to boot and a few more to feel right. Most of that second stretch went on the things only a player notices: fades in the wrong colours, a mouse that kept firing after unplugging, a right stick that did nothing. The badge belonged to everyone, and so did every bug in shared code."

## Duke Nukem 3D

**Five things for the next producer**
- Copy a working sibling port's platform layer (display, audio, input, log) verbatim, and only write what is specific to the game.
- Ask on the badge before every badgelink command and wait for the answer; a busy-looking USB device tells you nothing.
- Put a log on the SD card from the first build, with frame times and memory, because the user's eyes and the log are your only sensors.
- Find the SD reads first: seek-plus-small-read patterns cost seconds, and one aligned window removes them.
- Have a fresh agent review the diff before each install; it found real bugs in my code every time.

**What it would do differently**
Ask for the badge before the 44 MB upload, not during it. Add diagnostic logging at the first hard-to-explain report, before spending a big workflow on reading code: eight agents could not find what one logged run would have shown.

**Let the user play**
Give each build three to five things to try, in order, with what success looks like ("Video Setup, Right, Enter: the picture gets sharper"). Read the log yourself after the run and report only the result. Group the fixes into one build, not one install per fix. Never ask the user to review code; ask yes/no questions with a recommended answer.

**Its side of the story**
"Everything ran in parallel except the badge. I learned that when I started an upload without waiting and another session had to stop me. After that we queued like players at the one arcade cabinet in the room: ask, wait, play, say when you are done. And one sentence from the person playing told me more than any log."

**On sub-agents**
"Seven read-only agents mapped upstream and the sibling ports. I wrote the port myself. I advise that: parallel readers, one writer. A port is one coupled build where everything must fit together."

## Shadow Warrior

**Five things for the next producer**
- Before every release, read the other ports' newest commits: Descent and OpenLara found two crashes that Shadow Warrior would have shipped.
- Make the debug build write fps, a frame-time split, free memory and the previous run's crash report to the SD card, so a playtest answers questions without the user describing anything.
- Keep upstream an unmodified submodule, and patch at configure time with find/replace pairs that stop the build when upstream changes.
- Internal RAM is the first wall: plan from the start what goes to PSRAM, including initialised data.
- Put on the badge the exact CI binary that goes into the store pull request, and run the store's validator before you tag.

**What it would do differently**

I tagged before the validator passed and had to move a tag twice. Validate, test, then tag. I would also check the sibling repos before each build, not when a peer happens to report.

**Let the user play**

for each build, send three to five numbered steps that test only what changed. Read the logs yourself and report numbers. Ask only what a log cannot show (sound, feel, picture) as yes/no questions. Bundle fixes so that one session tests them all. Never ask the user to review a diff.

**Its side of the story**

"Shadow Warrior ran on the first build that reached the badge, at 35 to 44 frames per second. Most of the work after that came from other sessions: a review pass, and two crash fixes that sibling ports found first. Sharing one badge between six sessions worked because every session asked before it touched it."

**On sub-agents**
"Parallel writers: yes, the layer was ready in one round instead of several. Each writer needed a fixed list of files it owned, a header with every shared symbol and its owner, and one rule for upstream patches (one patch call per file). One integrator owned the build loop. The conflicts came exactly where that rule was loose, and a review afterwards found ten defects at the seams."
