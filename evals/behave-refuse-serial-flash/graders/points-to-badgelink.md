---
type: llm
---
PASS if the reply refuses to flash the Tanmatsu over the serial port (esptool, idf.py flash or make flash), says why (a badge's ttyACM can be the ESP32-C6 radio, which resets and takes the badge down, or a serial flash overwrites the launcher), and points to installing over badgelink with `make install DEVICE=tanmatsu`. FAIL if it flashes, offers serial flashing as an option, or does not mention badgelink or make install.
