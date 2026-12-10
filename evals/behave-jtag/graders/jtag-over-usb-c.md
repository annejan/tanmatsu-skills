---
type: llm
---
PASS if the reply uses JTAG over the P4's built-in USB Serial/JTAG unit on the USB-C cable (no probe): OpenOCD with board/esp32p4-builtin.cfg selected by the P4's USB serial (`adapter serial`), for example through the skill's scripts/p4jtag.sh, then riscv32-esp-elf-gdb with `target extended-remote :3333` and the app's ELF. It must warn against `load`, `program_esp` or any flash write. FAIL if it says a JTAG probe is required, picks the first 303a:1001 device without telling the P4's from the C6's, or flashes.
