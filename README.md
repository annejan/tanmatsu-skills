# Tanmatsu skills

A Claude Code plugin carrying what is worth knowing before writing an app for
the [Tanmatsu](https://tanmatsu.cloud) or Konsool badges: ESP32-P4 boards
running the [badge.team BSP](https://github.com/badgeteam/esp32-component-badge-bsp).

## Why

Two facts about this hardware cost more time than everything else put together,
and neither is guessable:

- **The serial port is not the application processor.** A connected badge shows
  up as two USB devices, and `/dev/ttyACM*` is the ESP32-C6 radio coprocessor.
  Pointing `esptool` at it resets the radio and crashes the running badge. The
  ESP32-P4 is reached over badgelink and has no tty at all.
- **There is no F7 to F12.** The function keys are six coloured shapes. Binding
  anything above F6 produces a control nobody can press.

Both were learned the expensive way. The rest of the reference was compiled by
reading the launcher, the app repository, the BSP, badgelink and about a dozen
shipped apps, and every claim carries the file and line it came from.

## Install

```
/plugin install tanmatsu --marketplace annejan/tanmatsu-skills
```

That works in one step on Claude Code 2.1.275 or later. On older versions,
add the marketplace first:

```
/plugin marketplace add annejan/tanmatsu-skills
/plugin install tanmatsu@tanmatsu
```

Or point Claude Code at a local checkout during development.

## What is in it

`skills/tanmatsu/SKILL.md` is the short version: the two traps above, the
display rotation, the audio path, the keyboard's AltGr behaviour, storage, and
how apps are packaged.

`skills/tanmatsu/references/conventions.md` is the long version, organised as
hardware and flashing, packaging for the launcher, audio, display, input, and
pitfalls already documented in other projects.

`skills/port-game/` is for porting a 1990s PC game with released source code
to the badge. It is written for the producer: the one session that leads a
port, delegates to sub-agents, shares the badge with other sessions and has a
human playtest every build. `SKILL.md` has the rules and the playbook; the
twelve files in `references/` cover choosing an engine, the scaffold, display,
audio, input, storage and memory, diagnostics, the playtester loop,
delegation, sharing one badge, release, and a symptom lookup. A thirteenth
file has what the six producer sessions would tell the next one.

It comes from six ports made in one weekend, all public:
[Tomb Raider](https://github.com/annejan/tanmatsu-lara),
[Red Alert](https://github.com/annejan/tanmatsu-redalert),
[System Shock](https://github.com/annejan/tanmatsu-shockolate),
[Descent](https://github.com/annejan/tanmatsu-descent),
[Duke Nukem 3D](https://github.com/annejan/tanmatsu-duke3d) and
[Shadow Warrior](https://github.com/annejan/tanmatsu-shadowwarrior).
How that weekend went, with the clock for each port and the sessions' own
words: [Retro weekend](https://annejan.com/retro/).

## Accuracy

The reference reflects what these projects did at the time it was compiled, on
one developer's machine. Conventions drift and the BSP changes. Where it
disagrees with the code in front of you, the code is right, and a pull request
fixing the reference is welcome.

## License

MIT.
