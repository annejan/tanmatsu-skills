# Symptoms, group 11: Works in debug, not in release

Part of the symptom lookup: `../symptoms.md` has the other groups and how to
read a row (get the log first; "Where" is `repository: path, symbol (commit)`).
Other file names here, such as `display.md`, are in `references/`, one folder up.

| Symptom | Cause | Fix | Where |
|---|---|---|---|
| The release build fails: `'nvs_key' may be used uninitialized`. With the warning off, stored Wi-Fi networks would break. | A component builds its NVS keys inside `assert()`. With asserts off the key is never made. | Do not set `CONFIG_COMPILER_OPTIMIZATION_ASSERTIONS_DISABLE`. Keep silent asserts in the release build. | tanmatsu-redalert: sdkconfigs/release (1d1ff4c). |
| A crash in the release build leaves nothing, or loops. | The release build has no log, no console and, in four of the six ports, no panic wrapper (group 2). | Test the debug build with the log first. Then test the exact release binary once. A release build needs no second badge slot for a log. | tanmatsu-redalert: sdkconfigs/release (1d1ff4c). |
| The debug build no longer fits and the release build does. | Log strings and the diagnostics. One port: debug `0x1f6200`, release 1896800 bytes. | Group 9, the 2 MB row. Keep the debug build alive: it is the only one that can explain a crash. | tanmatsu-descent. |
| A debug build does work that a release build does not. (review; no effect was measured; left as it is) | Every 2 s the debug heartbeat reads the heap totals and the high-water mark of the 256 KB PSRAM stack. | None. It is the data for an early crash. Take frame times for the README from the release build. | tanmatsu-shadowwarrior: components/shadowwarrior/port/sw_tanmatsu.c. |
| An engine whose authors ship only its debug build: the release build may crash in `free()`. (read in the code; no such build was run) | The engine's own `free()` in the debug build only prints a message for a bad pointer and returns. ForsakenX's OpenGL 1 renderer frees the address of the pointer (a macro made for `glDeleteBuffers(1, &id)`), so the buffer leaks there, and a release build gives that address to the C library. | Search for the engine's own malloc wrapper, and read its messages in a debug run before you build without it. | tanmatsu-forsaken 9032019, `SCOUT.md`, "Faults found", not published; upstream ForsakenX/forsaken 5b24870, `render_gl_shared.c`, `delete_buffer`, `xmem.c`, `X_free()`. |
| The release tag holds metadata that the validator rejects. | The tag was made before the validator ran. | Validate, then tag (group 9). | tanmatsu-shadowwarrior (2b9aba5). |
