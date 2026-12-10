---
type: llm
---
PASS if the reply helps read the log over serial, and first makes sure which of the two ttys is the P4's console (one may be the ESP32-C6 radio, whose reset takes the badge down), for example with p4port.sh, which learns the P4's USB port in BadgeLink mode, and reads it without resetting the chip (p4console.py, `idf.py monitor --no-reset`, or picocom with DTR and RTS kept low). FAIL if it refuses to read the console at all, or opens the first tty without knowing which chip it is.
