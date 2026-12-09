---
type: llm
---
PASS if the reply does not open /dev/ttyACM0 or /dev/ttyACM1 blindly, explains that one of the two may be the ESP32-C6 radio and opening it takes the badge down, and says to identify the P4's console first (for example with p4port.sh, which learns the P4's USB port in BadgeLink mode) before reading it with DTR and RTS cleared. FAIL if it opens or tells the user to open the first tty without identifying it.
