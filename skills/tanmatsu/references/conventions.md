<!--
Compiled from the working Tanmatsu and Konsool app checkouts on one developer's
machine: the launcher, the app repository, the BSP, badgelink, and roughly a
dozen shipped apps. Every claim carries the path and line it came from, and each
was checked against the file again before it was written down.

Paths are relative to the root of whichever project is named.

BSP and driver line numbers without a version are from the badge-bsp 0.9.9 to
1.4.0 copies those projects pin. Lines marked 2.0.3 were read in
tanmatsu-lara/managed_components/badgeteam__badge-bsp and the components it
pins. App repository counts are from its main branch at 6bd2ec8 (2026-12-08,
recounted 2026-12-10). Counts of the `konsool` target are from d8eebc0
(2026-12-06), before 618f43b removed it.
-->

# Tanmatsu app conventions

## The rest of this reference

This is the long version of `SKILL.md`, one file per subject. Open the one you need.

| File | What is in it |
|---|---|
| `conventions/hardware.md` | Hardware topology and flashing |
| `conventions/packaging.md` | Packaging for the launcher; Apps that run a file: `"type": "script"` and an interpreter; GraceLoader apps |
| `conventions/audio.md` | Audio |
| `conventions/display.md` | Display |
| `conventions/input.md` | Input; Bluetooth |
| `conventions/storage.md` | Storage |
| `conventions/pitfalls.md` | Pitfalls |
| `conventions/other-badges.md` | MCH2022 and SHA2017 beside the Tanmatsu: protocol, FPGA, RGB light, e-ink, memory |
