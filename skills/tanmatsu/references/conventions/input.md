# Conventions: input and Bluetooth

Part of `../conventions.md`, which has the start of this reference and the list of its
other parts. Other file names here are in `references/`, one folder up.

## Input

- **Menus and viewers consume NAVIGATION on the press edge only.** Guard before the key switch: `if (event.type != INPUT_EVENT_TYPE_NAVIGATION || !event.args_navigation.state) continue;` (markdown-viewer `main/md_viewer.c:237`, `main/file_picker.c:207`, template `main/main.c:402`) or the positive wrapping form (`tanmatsu-launcher/main/menu/menu_helpers.c:60`); the launcher's dominant shape splits the same test across `switch (event.type)` plus a nested `if (state)`. NAVIGATION is chosen because the key is an abstract layout-independent intent enum (ESC/UP/GAMEPAD_A/JOYSTICK_PRESS) already resolved from the physical key — but **not** modifier-independent: the event carries `modifiers` and menus consult it (`menu/home.c` FN+F1 vs CTRL+F1; `menu/textedit.c` SHIFT+BACKSPACE). "No screen tracks held state" is too strong: the launcher home screen latches the power button across press and release via `INPUT_EVENT_TYPE_ACTION`, and the on-screen keyboard forwards both edges. Text entry adds `INPUT_EVENT_TYPE_KEYBOARD`; the keyboard test uses SCANCODE; ACTION carries power, SD-card and audio-jack events.
- **Games and emulators consume SCANCODE**, decoding the edge from bit 0x80: `bool pressed = (raw & BSP_INPUT_SCANCODE_RELEASE_MODIFIER) == 0; uint32_t sc = raw & ~BSP_INPUT_SCANCODE_RELEASE_MODIFIER;` then switch on `sc` — `TIC-80/src/system/tanmatsu/keymap.c:190-192`, `tanmatsu-tadoom/main/i_video_tanmatsu.c:367-370`, `openjazzfortanmatsu/main/main.cpp:58,180`, `tanmatsu-launcher/main/hardware_test/test_keyboard.c:223,228`. NAVIGATION carries no letter keys and KEYBOARD carries no releases, so SCANCODE is the only type giving make/break for the full matrix — and the only type the shared USB-HID host components inject `esp32-components-hidhost/src/hidhost.c:156`, so one path serves built-in and plugged-in keyboards.
- **Never re-case or re-map characters.** Shift is already applied to both `args_keyboard.ascii` and `.utf8` by the producer (`handle_keyboard_text_entry` picks `ascii_shift` on `BSP_INPUT_MODIFIER_SHIFT`) `…/targets/tanmatsu/badge_bsp_input.c:128-144`, and the launcher's USB HID path duplicates the same selection `components/usb-host/src/hid_keyboard.c:360-372`. AltGr (`ALT_R`) selects the utf8_alt / utf8_shift_alt column and applies to `.utf8` only — read `.utf8` if you want the AltGr layer. Caps Lock is not handled anywhere: `BSP_INPUT_MODIFIER_CAPSLOCK`/`UPPERCASE` exist in `bsp/input.h` but no producer sets and no consumer tests them.
- **Read modifiers per-event off the event struct** (`event.args_navigation.modifiers` / `args_keyboard.modifiers`) — nothing tracks modifier state across events `tanmatsu-strudel/main/main.c:396`, `tanmatsu-launcher/main/menu/textedit.c:73`. Default to the OR'd macros `BSP_INPUT_MODIFIER_SHIFT`, `_CTRL`, `_ALT`, plus `_FUNCTION` (no halves; the launcher's most common modifier). Single-side halves do appear: ssh-konsool tests `BSP_INPUT_MODIFIER_ALT_L` deliberately because left Alt is the meta prefix while right Alt is AltGr already folded into `.utf8` `ssh-konsool/main/keymap.c:11-19,228,255`, and the launcher tests `BSP_INPUT_MODIFIER_CTRL_L` for Ctrl+F1 with no stated reason `main/menu/home.c:311,313`.
- **The built-in keyboard sends a fixed set of scancodes** `…/targets/tanmatsu/badge_bsp_input.c:211-355` (2.0.3): ESC, F1–F6, digits, letters, punctuation, Tab, Backspace, Enter, both Shifts, one Ctrl (`LEFTCTRL`), `LEFTALT`, `ESCAPED_RALT`, `ESCAPED_LEFTMETA`, `FN` (0x55 `bsp/input.h:110`), the arrows as `ESCAPED_GREY_UP/DOWN/LEFT/RIGHT`, `ESCAPED_VOLUME_UP/DOWN`, and one `SPACE` for the three space keys together `:341-343`. It never sends F7–F12, Page Up, Page Down, Home, End, Insert, Delete, Caps Lock or a right Ctrl. `bsp/input.h:83,90-93,111-112,116,128-138` defines those scancodes, and the shared USB HID host component sends them for a plugged-in keyboard `esp32-components-hidhost/src/hidhost.c:80,88-93,101-106,142`. The three space keys are separate only as NAVIGATION keys `SPACE_L`, `SPACE_M`, `SPACE_R` `bsp/input.h:173-175`, `badge_bsp_input.c:275-283`. The key state comes from the coprocessor callback, not from a TCA8418 `…/targets/tanmatsu/badge_bsp_device.c:50-58`; in badge-bsp 2.0.3 only the hackaday2025 and why2025 targets use that chip.
- **The input queue holds 32 events and the BSP posts with a zero timeout** `…/targets/tanmatsu/badge_bsp_input.c:85,98,110,121,472` (2.0.3; the 1.1.0 copy has the same queue `:472`): an app that leaves the queue unread loses events, and a lost SCANCODE release is a key that stays down.

## Bluetooth

Bluetooth LE works, through the C6: the radio firmware runs
its BLE controller (`CONFIG_BT_CONTROLLER_ONLY=y`,
Nicolai-Electronics/tanmatsu-radio `sdkconfigs/general:7-8`, also at
v3.3.2), and NimBLE runs on the P4 over ESP-Hosted's VHCI. There is no
Bluetooth Classic, so no DualShock 4, DualSense or Switch Pro pad. For a
HID device, use badgeteam/ble-hid-host (`SKILL.md`, "Where the code is"; `port-game`
`references/input.md`, "Bluetooth pads"). By hand: `CONFIG_BT_ENABLED=y`,
`CONFIG_BT_CONTROLLER_DISABLED=y`, `CONFIG_BT_NIMBLE_ENABLED=y`,
`CONFIG_BT_NIMBLE_TRANSPORT_UART=n`, `CONFIG_ESP_HOSTED_ENABLE_BT_NIMBLE=y`,
`CONFIG_ESP_HOSTED_NIMBLE_HCI_VHCI=y` and
`nicolaielectronics/tanmatsu-wifi: '=1.3.1'`; then
`bsp_power_set_radio_state(BSP_POWER_RADIO_STATE_APPLICATION)`,
`wifi_remote_initialize()`, `esp_hosted_connect_to_slave()`,
`esp_hosted_bt_controller_init()`, `esp_hosted_bt_controller_enable()`,
`nimble_port_init()`, `nimble_port_freertos_init()`, the order of
ESP-Hosted's example `host_nimble_bleprph_host_only_vhci`
(annejan/konsool-HID `main/ble.c`, `sdkconfigs/tanmatsu:41-47`, c493b8b).
Set `CONFIG_BT_NIMBLE_CRYPTO_STACK_MBEDTLS=y`: with the default TinyCrypt
a Stadia pad refused LE Secure Connections pairing with DHKey Check Failed
(0x50B), and with mbedTLS it paired and bonded (fa551d2, on the badge).
ESP-IDF 6.0.2's own `esp_hid` cannot connect a BLE HID device over NimBLE:
it deadlocks on its own mutex in `esp_ble_hidh_dev_open()`, misplaced
braces skip the HID service (an empty report map), and a disconnect during
the open waits for ever; 5.5.1 has none of the three. A copy in the
project's `components/esp_hid` takes its place (konsool-HID
`components/esp_hid/KONSOOL-HID.md`, 50289bd); ble-hid-host builds a fixed
copy of its own, so do not require ESP-IDF's `esp_hid` beside it (its
`README.md:105,127-131`, 4d14e47). The cost: an app went from 571K to
1213K (9 to 19 AppFS pages), +21K of static internal RAM, and 42K to 48K
of internal heap at run time, no PSRAM (konsool-HID `README.md`, 0bcbbc8,
on the badge).
