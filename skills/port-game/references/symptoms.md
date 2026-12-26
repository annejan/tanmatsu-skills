# Symptom lookup

What the human reported or the log showed in six ports and some others, and
what it turned out to be. Open this file when a playtest report or a log comes
in. Find the group that matches the report, open its file (one per group, in
`symptoms/`) and read from the top: each group
starts with the bugs that came back most often or cost the most time in the six
ports. Rows from other ports (`owner/name`) come last in each group. Every row
was checked against the code or the commit that it names. USB ids, link mode,
"Badge not found", the panel rotation, `bsp_display_blit` and the metadata
schema are in the base `tanmatsu` skill and are not repeated here.

## The groups

| Group | File | Rows |
|---|---|---|
| 1. Black screen, or nothing starts | `symptoms/1-black-screen.md` | 14 |
| 2. Boot loop, or the badge is unreachable after a crash | `symptoms/2-boot-loop.md` | 10 |
| 3. Starts, then crashes at the first load, intro or level | `symptoms/3-crash-at-load.md` | 25 |
| 4. Hangs or stalls for seconds | `symptoms/4-hangs.md` | 24 |
| 5. Wrong colours, garbled or missing picture | `symptoms/5-picture.md` | 36 |
| 6. Slow | `symptoms/6-slow.md` | 106 |
| 7. No sound, wrong sound, crackle | `symptoms/7-sound.md` | 16 |
| 8. Keys stick or do nothing, mouse problems, USB unplug | `symptoms/8-input.md` | 19 |
| 9. Install or upload fails | `symptoms/9-install.md` | 14 |
| 10. Log is empty or cut short | `symptoms/10-log.md` | 11 |
| 11. Works in debug, not in release | `symptoms/11-release-only.md` | 5 |
| 12. Build or link fails on the first try | `symptoms/12-build.md` | 19 |
| Dead ends | `symptoms/dead-ends.md` | 21 |

## How to read a row

- **Get the log before you form a theory.** The producer cannot see the screen. Every long hunt in "Dead ends" was a hunt without a log.
- **A crash record gives MEPC, RA and code addresses from the stack.** Resolve them with `riscv32-esp-elf-addr2line -pfiaC -e application.elf <addresses>`. Keep the ELF of every build that goes to the badge.
- **Where** is `repository: path, symbol (commit)`. The repositories are `github.com/annejan/<repository>`. Line numbers are left out because they drift. A repository written as `owner/name` is a port outside the six; `other-ports.md` lists them. tanmatsu-supaplex is a seventh port made the same way, after the six.
- **"review"** means a code review found it before the human met it. No such row has a before and after test on the badge.
- **"Not a bug"** rows are in the tables on purpose: each one cost a test round.
