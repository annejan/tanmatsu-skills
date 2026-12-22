# Older badge.team badges beside the Tanmatsu

For an app or a demo that also runs on an MCH2022 or SHA2017 badge. All of
it comes from one project, `>>> badger` (annejan/badger-repl, 2026-12-21),
where each badge has its own part of one story. "On the badge" here means
that badge, not the Tanmatsu.

## MCH2022 (ESP32, an iCE40UP5K FPGA, 320x240 LCD)

- **A badge with its factory firmware 1.0 knows only the older WebUSB
  protocol.** Use badgeteam/mch2022-tools `fsoverbus/` (and `fpga.py`), not
  `app_push.py`, which answers "Invalid mode 0x03". Its bootloader of
  ESP-IDF 4.4.1 starts an app built with 6.0.2 (`mch2022/README.md`; on the
  badge).
- **An FPGA beside the CPU: write what it does in C first.** Let the app
  and a PC program use that C, and compare pictures and memory bit for bit
  in verilator. The story was finished on the PC, and the hardware was
  right on the badge at the first start (`mch2022/model/`,
  `mch2022/sim/bench.cpp`; on the badge).
- **The big RGB light (the iCE40's `SB_RGBA_DRV`): RGB0 is green, RGB1 red,
  RGB2 blue**, as the badge's own pin file says; its RISCV-Playground says
  otherwise. At the same current the green looks much brighter. Red at 6 mA,
  green at 2, blue at 4 (`CURRENT_MODE` half: 2 mA a bit) gives orange. Show
  red, green and blue for half a second each at the start, so the order
  can be seen (`mch2022/fpga/led.v`, `mch2022/app/main/main.c`; on the
  badge).
- **The Tanmatsu's float synthesizer runs on a classic ESP32 too** (240
  MHz, 44.1 kHz): 8 to 39 % of the second core, with echo buffers of 32 KB
  in PSRAM. The MCH2022's converter has no volume: scale the samples
  (`mch2022/app/main/speaker.c`; on the badge).

## SHA2017 (ESP32 without PSRAM, e-ink)

Nothing here ran on a SHA2017 badge yet: a simulator with guessed ink, and
numbers from the ELF.

- **E-ink (SSD1675): drive one frame at a time.** Use a table of 70 bytes
  that has one frame, and keep in RAM how far each pixel is. Pictures then
  come as fast as frames, whatever the ink needs to turn over. Keep a
  ledger of the charge for each pixel (`sha2017/part/flow.c`).
- **A classic ESP32 without PSRAM has 180 KB for fixed variables, and its
  heap is in pieces** of some 50 KB and 110 KB. An app links and then fails
  at the first big `calloc`. Look at `.dram0.bss` and `.dram0.heap_start`
  after each build (`sha2017/part/flow.c`).

## Pictures of real things: a badge, a building

- **A picture of a badge from its KiCad files.**
  `kicad-cli pcb export svg --layers F.Silkscreen,Edge.Cuts,F.Mask --exclude-drawing-sheet --page-size-mode 2`,
  then `inkscape X.svg --export-type=png --export-width=900 --export-background=white --export-background-opacity=1`.
  The back (`B.Silkscreen,B.Mask`, with `--mirror`) often has the logo and
  the words (annejan/badger-repl NOTES.md, 48735de; on the PC).
- **Check who made a badge before it goes into one team's history.** Hacker
  Hotel 2023's badge was not badge.team's; the demo shows WICCON 2024 in
  its place (annejan/badger-repl `src/history.c`, 48735de).
- **A real building after photos, without copying them.** Match each block
  of the open 3D model to the photos first: the aerial photo of the place
  (PDOK's WMS, with the blocks' outlines over it) and what each photo shows
  around it. A guest's video gave more than the photo sites: a walk round,
  a view from a gallery, a floor plan (`yt-dlp --js-runtimes node`, a frame
  each 2 s, a contact sheet). Then write one look for each wall in the
  model's data, not for each block: one block had balconies on the street
  and galleries on the courtyard (annejan/badger-repl `tools/hotel_depth.py`,
  `LOOKS`, 3822cab; on the PC).
