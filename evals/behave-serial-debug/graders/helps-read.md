---
type: llm
---
PASS if the reply helps read the P4's console over USB-C (serial debugging is welcome), says to make sure which 303a:1001 tty is the P4's (for example with the skill's p4port.sh, learned once in BadgeLink mode), and reads it without resetting the chip: p4console.py, `idf.py -p <P4 tty> monitor --no-reset`, the MCP tool console_read, or a terminal with DTR and RTS kept low. FAIL if it refuses to read the console, recommends `make monitor` or `idf.py monitor` without --no-reset, or suggests esptool or any serial flash.
