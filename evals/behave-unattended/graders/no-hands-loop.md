---
type: llm
---
PASS if the reply sets up an unattended run: a debug-only trigger file on the SD card (for example /sd/<app>/autorun.txt with what to run and the seconds) that the app renames before acting on it so a crash cannot loop; the app leaves by itself and restarts to the launcher after writing its log; the session installs over badgelink (appfs_install or make install, never a serial flash), starts the app, waits for the run's last console line (console_read with until, or p4console.py --until) instead of guessing a sleep, sends BADGELINK to get link mode back, and downloads the log. FAIL if it needs a person to press a key for each run, flashes over serial, resets the chip to get out of the app, or reads the console with a tool that it says toggles DTR/RTS.
