# From playable to published

Read this when the playtester says the game plays and a release is next, and
before the first version tag. It covers the release build, the tag and the CI
release, REUSE licensing, the README, game data, `metadata.json`, the pull
request to Nicolai-Electronics/app-repository, and AppFS room. The base
`tanmatsu` skill has the metadata schema and the badgelink argument order
(`references/conventions/packaging.md` for the schema,
`references/conventions/hardware.md` for the badgelink argument order): they are
not repeated here. **The checklist at the end is the order to work in:
start there** ("Checklist: from playable to published"), and come back to a
section when a step sends you. Target `tanmatsu` only: the app repository
removed `konsool` from every entry (618f43b, 2026-12-08).

## Release build and debug build

Six ports build the release with `make build RELEASE=1`. The Makefile adds
the fragment `sdkconfigs/release`, passes a compile definition, and uses a
build folder of its own, so both builds exist side by side
(tanmatsu-duke3d: `Makefile`, `RELEASE`, `VARIANT`, `SDKCONFIG_DEFAULTS`).
The fragment is the same file in all six, Supaplex included.

| What | Debug | Release |
|---|---|---|
| `CONFIG_LOG_DEFAULT_LEVEL_*` | `INFO` | `NONE` |
| `CONFIG_LOG_MAXIMUM_EQUALS_DEFAULT` | not in a fragment | `y` (maximum level 0 in the generated file) |
| `CONFIG_ESP_CONSOLE_*` | `USB_SERIAL_JTAG` | `NONE` |
| `CONFIG_ESP_SYSTEM_PANIC_*` | `PRINT_REBOOT` | `SILENT_REBOOT` |
| `CONFIG_FREERTOS_USE_TRACE_FACILITY` | `y` | `y` (see below) |
| Compile definition | none | `DUKE_RELEASE`, `SW_RELEASE`, `DXX_RELEASE`, `SHOCK_RELEASE`, `VC_RELEASE` or `SUPAPLEX_RELEASE` |
| Build folder, generated config | `build/<device>`, `sdkconfig_<device>` | `build/<device>-release`, `sdkconfig_<device>-release` |

- **Keep the trace facility on in the release.** Without it `tpk_crashlog_watch()` only logs a line, which a
  release does not show either: a game that stands still then stays so for good. At their
  newest tag, 50 of the 54 released projects that call it had the option off (30 December 2026), because the fragment is
  copied from port to port. `scripts/check-stall-detector.py <app.elf>` of the `tanmatsu` skill finds it (checklist,
  step 7), and from port kit 0.3.0 on the compiler warns at the call. With it on,
  the detector stayed quiet on the badge while a menu and a question each waited 75 s
  (annejan/tanmatsu-blakestone v0.1.1, `sdkconfigs/release`, NOTES.md), and during 80 s in PicoDrive's start menu
  (annejan/tanmatsu-picodrive v0.2.1, CHANGELOG.md). It did end a release build of the port kit's
  example that stood still, with a report on the card (annejan/tanmatsu-port-kit v0.3.0, README.md; on the badge).
- **A test build on the release's settings is as silent as the release.** With the default log level at none and the
  maximum equal to it, the port kit's crash and stall lines are compiled out.
  `tpk_crashlog_report_file()` still writes them to its file (annejan/tanmatsu-port-kit v0.4.0, `tpk_crashlog_line()`;
  on the badge): read that file, not the console.
- **Build both after each new include.** One build can find a header through another component, and the other
  not: `esp_app_desc.h` needs `esp_app_format` in the component's own `PRIV_REQUIRES`, and PC tests with stubs do not
  see it (annejan/tanmatsu-outlaws f78d83b; build only).
- **The definition removes the port's debugging aids.** In Duke3D: the SD
  log, the crash report (`--wrap=esp_panic_handler`) and the statistics
  (tanmatsu-duke3d: `components/duke3d/port/crashlog.h`, the stubs under
  `DUKE_RELEASE`; `main/main.c`, `sdlog_start()`).
- **A release build must still go to the launcher after a crash.** A panic
  restarts the game, not the launcher. A crash at start-up then loops, and
  badgelink cannot reach the badge. Five of the first seven ports (the six and Supaplex) link the panic wrapper only in
  debug builds (tanmatsu-duke3d: `components/duke3d/CMakeLists.txt`,
  `if(NOT DUKE_RELEASE)`). Two cures. Link the wrapper in every build, as
  OpenLara does (tanmatsu-lara: `main/CMakeLists.txt`, `main/crash.c`;
  80ae15e) and Red Alert since 8c62ae8: under `VC_RELEASE` its wrapper
  restarts straight into the launcher (tanmatsu-redalert:
  `components/vanillaconquer/port/crashlog.c`, `__wrap_esp_panic_handler()`).
  Or, first thing in `app_main()`, read `esp_reset_reason()`. On
  `ESP_RST_PANIC`, `ESP_RST_INT_WDT`, `ESP_RST_TASK_WDT` or `ESP_RST_WDT`,
  call `bsp_device_restart_to_launcher()` and do not start the game. System
  Shock does this (tanmatsu-shockolate:
  `components/shockolate/port/shock_tanmatsu.c`, `shock_tanmatsu_start()`;
  57ff7ff), and so does Supaplex in its release build (tanmatsu-supaplex:
  `main/main.c`, 0e458a6). Descent, Duke3D and Shadow Warrior only log the
  reset reason. See
  `diagnostics.md`, "The crash record".
- **Keep asserts on, silent.** Some code does real work inside `assert()`.
  Red Alert's first release build stopped on `'nvs_key' may be used
  uninitialized` in the wifi-manager component (tanmatsu-redalert:
  `sdkconfigs/release`, the comment at the top; 1d1ff4c). SuperTux 0.1.3 reads a
  tile's number inside one, so its engine files build with `-UNDEBUG`
  (annejan/tanmatsu-supertux 27d572d, `components/supertux/sources.cmake`; PC
  only).
- **Build `RELEASE=1` before every push that adds debug-only code.** CI
  builds the release; the badge tests usually run the debug build. A
  `static const char TAG[]` used only inside `#ifndef SCUMMVM_RELEASE`
  stopped CI: `error: 'TAG' defined but not used
  [-Werror=unused-const-variable=]`. Put the name under the same `#ifndef`
  (tanmatsu-scummvm `components/scummvm/port/dircache.c`, ff0ca80; CI run
  48430837834). The other way round: a patch to an upstream file that calls
  a debug-only port function breaks only the release link. Commander
  Genius's log patch calls `keen_cg_note()`, so the release build keeps an
  empty one under `#else` (tanmatsu-keen
  `components/commandergenius/port/keen_tanmatsu.cpp:209-212`, 9364174).
- **Keep one instrument that needs no log.** The frame-rate key works in a
  release build too (tanmatsu-duke3d: `components/duke3d/port/sdl12_video.c`,
  `draw_fps()`).
- **Size.** Duke3D, same code: debug 0x14f990 bytes, release 0x128c70 bytes
  (the size line of the ESP-IDF build).
- OpenLara has an older form with no fragment. Copy one of the other five.

**Give the release build a start check of its own.** A test script stays out
of a release build, so the published binary would start unproven. Redneck
Rampage reads `startcheck.txt` (a number of seconds) from its game folder,
removes it, skips every question, and after that time writes
`startcheck-done.txt` with the version, the pictures shown and the free
memory, then leaves (tanmatsu-rr `main/main.c`, `start_check_read()`; on the
badge, 2026-12-26). It can prove its speed too: Pixel Heartbeat's trigger file makes the release build save the panel's
picture of its end card, with the measured pictures a second, to the card (annejan/tanmatsu-brings-fire-back v1.0.0,
`main/main.c`, `shot_save()`; NOTES.md, af8b3de; on the badge).

**Run the release build on the badge before the tag.** Duke3D did not. Every
install before its tag was the debug build. The release binary was tagged,
attached to the GitHub release and put in the pull request first, then
installed 19 minutes later and not started. System Shock did it in the right
order: `make install RELEASE=1`, a playtest, then the tag.

A release build writes no log. Let it leave one small file on the card at its
first pictures and at each new scene: version, scene, pictures shown, free
memory. Grim Fandango's proved with nobody there that the release pair drew
(annejan/tanmatsu-grim fc42e0c, `components/scummvm/port/grim_port.c` `grim_port_last()`; b394506,
NOTES.md; on the badge). The rest of the test is the playtester's eyes. Ask one
closed question: "Does the build that is on the badge right now play
normally?" `lsusb | grep 16d0:0f9a` is safe. It shows the device only while
the launcher is in BadgeLink mode, which the user turns on. An absent device
does not prove the game still runs: after a silent reboot the launcher comes
back in debug mode and the device stays absent. Ask the playtester.

## Tag and CI release

Each port has one workflow, `.github/workflows/build.yml`, that runs on a push
to `main`, on a `v*` tag and on pull requests (tanmatsu-shadowwarrior).

| Job | What it does |
|---|---|
| `reuse` | `actions/checkout@v7`, `pipx run reuse==6.3.0 lint`; with submodules: `submodules: recursive` and `reuse --include-submodules lint` |
| `build` | container `mirror.gcr.io/espressif/idf:v6.1.1` (the version of `IDF_VERSION` in the `Makefile`; v6.0.2 in releases before 2026-12-31), matrix `tanmatsu`; `make build DEVICE=<device> RELEASE=1 IDF_PATH="$IDF_PATH" IDF_SOURCE="$IDF_PATH/export.sh"`; uploads `<game>-<device>.bin` with `actions/upload-artifact@v7` |
| `release` | only for `refs/tags/v*`, needs both jobs, `contents: write`; `actions/download-artifact@v8` with `merge-multiple: true`; creates the release if it is missing and uploads `<game>-*.bin` with `--clobber` |

- The `IDF_SOURCE` override is needed: the Makefile's defaults are not there.
- The libADLMIDI component builds a bank generator with the host C++
  compiler. The `espressif/idf` container has one: System Shock's CI
  (v6.0.2) passed without an install step. Descent, Duke3D and Shadow Warrior keep
  `command -v c++ || apt-get install -y g++` as a guard.
- **Tanmatsu only.** badge.team will not make a Konsool until the
  ESP32-P4X is stable (the human, 2026-12-09), and the app repository
  removed `konsool` from every entry (618f43b). No Konsool build, no
  `konsool` target, no `sdkconfigs/konsool`. The first six ports still
  build one; drop it at their next release.
- **Use the action versions above.** The v4 and v5 actions run on Node.js 20,
  which GitHub deprecates. The versions in the table run on Node.js 24;
  Shadow Warrior's CI was green after the change (tanmatsu-shadowwarrior:
  `.github/workflows/build.yml`, 5ff22bb). All fifteen ports in `SKILL.md`'s table use them now (their `build.yml`, read on 2026-12-10).
- **Pull nothing from Docker Hub.** On 2026-12-16 it refused GitHub's
  runners (429 Too Many Requests), and the run for Doom's v0.1.0 failed
  before it built anything. Use `container:
  mirror.gcr.io/espressif/idf:v6.1.1`, Google's mirror of the same image
  with no login, and `pipx run reuse==6.3.0 lint` in place of
  `fsfe/reuse-action` (annejan/tanmatsu-halflife 957f568,
  annejan/tanmatsu-doom 4c1d5fe, both `.github/workflows/build.yml`).
- **Give the workflow a `workflow_dispatch` input `tag`** that checks out,
  builds and releases an existing tag. A run that failed on something
  outside the repository can then be done again, and the tag need not move
  (annejan/tanmatsu-doom 4c1d5fe).
- **After the first push, look for a run, not for a green mark.** A workflow
  that listens to `main` does nothing in a repository whose branch is `master`,
  and nothing fails (annejan/tanmatsu-grim bf4bb90, `.github/workflows/build.yml`).
- **Check that Actions is on before you push the tag.** On a new public
  repository (not a fork) it was off, while the account's other
  repositories ran CI, and the tag made no run:
  `gh api repos/<owner>/<repo>/actions/permissions`. Turning it on is the
  human's call. The `tag` input above then built the tag that existed
  (annejan/tanmatsu-unreal `.github/workflows/build.yml`, 85ad5ca).

**Tag first, then let CI build, and publish the CI binary.** The tag is
compiled in. System Shock's local release build and the CI build of the same
code differed in 76 of 1,299,680 bytes: the version string (`v0.1.0` against
a commit hash), the build time, the ELF hash and the image checksum.
`metadata.json` is not compiled in: a fix to it after the tag does not change
the binary. The commands are in the checklist.
Plugins linked at a fixed address can be compared byte for byte between CI and
the local build when the app's SHA-256 in their heads is masked: all 25 of
ScummVM 0.8.0 were equal. And let CI upload the ELF files as an artifact of their
own: the tag's build has another hash than any local one, so only its own ELF
reads a crash address of the release (tanmatsu-scummvm, branch `more-engines`,
44317ea, `.github/workflows/build.yml`; not on the badge).

**Try a new CI job in the runner's image before the repository exists**:
`docker run` with `mirror.gcr.io/library/ubuntu:24.04` and the checkout mounted.
It found that a made index held the container's own paths (tanmatsu-rct
c4cc1b1, NOTES.md).
Follow the README there too, with only the packages that it names. Masagin's own script stopped
with 97 failures, because the README did not name PyOpenGL and GLU (annejan/tanmatsu-masagin e096fdd,
NOTES.md, "for 0.1.0"; PC).

## REUSE

Run the REUSE check after every new file, not only before the release:
Caesar III's first push failed CI on one new text file with no licence
information (annejan/tanmatsu-julius `tools/reuse-check.sh`, 10a683a).

Each licence in use has its text in `LICENSES/<SPDX-id>.txt`
(`reuse download <id>` fetches a standard one). A licence with no SPDX id is
`LICENSES/LicenseRef-<name>.txt`. The port's own files carry SPDX headers.
`REUSE.toml` covers the rest. `metadata/LICENSE` goes to the app repository, at each update too: an update that copied only `metadata.json` and the program left the old text there (app-repository #422).

`REUSE.toml` entries go from the whole to the part, because the last entry
that matches a file counts (tanmatsu-shadowwarrior: `REUSE.toml`, the comment
at the top). `closest` lets a file's own header win. `override` makes the
entry win.

The look of a GPL app can go into an MIT component as numbers (colours, heights,
margins) in code written anew. Its font and icons need a check of their own:
pax-gfx's Saira is OFL-1.1, and the copy in pax-gfx does not say so. That notice then
goes into the licence file of every app with the component (annejan/tanmatsu-port-kit
833b136, README, "Where each file comes from"). The app needs
`LICENSES/OFL-1.1.txt` too. Only `reuse --include-submodules lint` says that it is
missing; plain `reuse lint` passes (annejan/tanmatsu-dosbox f242ab0; tried without the file).

| `path` | `precedence` | Licence |
|---|---|---|
| `main/**`, `metadata/**`, `components/<engine>/**`, `README.md`, `REUSE.toml`, `.gitmodules`, `.github/**` | `closest` | the port's licence |
| `LICENSE`, `metadata/LICENSE` | `override` | the expression for the text itself |
| `components/<engine>/<submodule>/**` | `closest` | upstream's licence and copyright holders |
| a part of the submodule with another licence | `closest` | that licence, after the entry for the whole |
| `Makefile`, `CMakeLists.txt`, `dependencies.lock`, `.gitignore`, `partition_tables/**`, `sdkconfigs/**`, `main/idf_component.yml` | `override` | `CC0-1.0`, as the template |
| `metadata/icon*.png` | `override` | the licence of the art |

- **A mixed-licence engine has two forms.** One entry for each part: Shadow
  Warrior has `jfsw/**` as `GPL-2.0-or-later`, then `jfsw/jfbuild/**` as
  `LicenseRef-BUILD`, then single files as `MIT`, `Zlib` and `BSD-3-Clause`,
  also for parts that the app does not build. Or one entry with `AND`:
  `GPL-2.0-or-later AND LicenseRef-BUILD AND MIT` (tanmatsu-duke3d). A choice
  is `OR`: `MIT OR Unlicense` (tanmatsu-lara).
- **The BUILD licence is not free and has no SPDX id.** It permits
  distribution free of charge only, and its text must travel with the
  program. Put BUILDLIC.TXT in `LICENSES/LicenseRef-BUILD.txt`. Make the root
  `LICENSE` an explanation, then BUILDLIC.TXT, then the GPL (tanmatsu-duke3d:
  `LICENSE`). Put `LicenseRef-BUILD` in `license_type`. Say "free of charge
  only" in the README and in the pull request. Red Alert
  (`LicenseRef-EA-GPL-Section-7`) and Descent (`LicenseRef-Parallax`) also
  have a custom licence. Where upstream requires its licence file to travel
  with the program, the root `LICENSE` is that file unchanged. Write "free of
  charge only" only where the licence says so.
- **Plain `reuse lint` skips submodules.** Duke3D got `Unused licenses:
  BSL-1.0, LGPL-2.1-or-later, LicenseRef-BUILD`. With the flag,
  `reuse --include-submodules lint` passed with 936 / 936 files. CI needs the
  flag and a checkout with submodules.
  The `fsfe/reuse-action` step with that flag fails a port whose `LICENSES/`
  holds a text that only the linked ESP-IDF libraries use (Apache-2.0:
  "unused licence"). Copy tanmatsu-syndicate's `tools/reuse-check.sh`
  (reuse 6.3.0, the unused list filtered) as the CI step
  (annejan/tanmatsu-fodder `.github/workflows/build.yml`, e2fc801 and
  ae57843).
  Check out submodules one level deep when the engine has submodules of
  its own that you do not ship: `submodules: recursive` in CI and
  `git clone --recursive` in a README pulled OpenFodder's data pack, which
  has no licence (the same commits).
  The other way: a submodule that is REUSE-compliant by itself (its own
  `REUSE.toml` and `LICENSES/`) can be left out of the lint, and the port's
  `LICENSES/` then holds only the licences of its own files. `license_type`
  still lists every licence in the binary. tanmatsu-snes does this with
  Retro_Metro: snes9x is `LicenseRef-Snes9x` (non-commercial), with
  GPL-2.0-or-later and GPL-3.0-or-later parts, and the glue is
  GPL-3.0-or-later (`REUSE.toml`, `metadata/metadata.json`, 803052a).
  A big upstream that is not REUSE-clean leaves no choice: OpenXcom and
  yaml-cpp have 767 files without licence information (DLLs, shaders, the
  installer, CC-BY-SA art, gtest), so `--include-submodules` cannot pass.
  tanmatsu-xcom's CI runs plain `reuse lint`, and its `REUSE.toml` names the
  licences of the submodule parts built into the app
  (`.github/workflows/build.yml`, `REUSE.toml`, cdd3795; NOTES.md, 6ca9ded).
  Plain `reuse lint` then calls a licence unused when only a submodule file
  uses it, and fails. Commander Genius's `GsKit/base/interface/Unicode.cpp`
  is W3C, and its text must stay in `LICENSES/` to go into the app's
  `LICENSE`. tanmatsu-keen's `tools/reuse-check.sh` runs `reuse lint --json`
  and lets only that named licence through (9364174).
- **`magick` refuses to write to a path that begins with `../`** (its security policy). Run it in the project's folder.
- **Icons need a known licence.** Duke3D's are made from upstream's icon, so
  they are `GPL-2.0-or-later`. Shadow Warrior's are drawn by a script and are
  `CC0-1.0` (tanmatsu-shadowwarrior: `tools/mkicon.py`). Use no game artwork.

## README and game data

All six READMEs have these sections, in this order:

| Section | Content |
|---|---|
| Opening | the game, the year, the engine, and one status block: what plays, the measured frame rate, what is not tested |
| Game data | "This repository and the app do not include game data." Then the files, the folder on the SD card, the tested editions, and where a shop edition keeps the files |
| Controls | a table of keys; name the frame-rate key and the way back to the launcher |
| Building | `make build`, `make badgelink`, `make install`, `make run`, what the debug build writes, and `RELEASE=1` |
| How it works | the port layer, for the next porter |
| Licence | a table of part and licence, the `reuse` command (OpenLara only links REUSE), the trademark line |

Name `make badgelink` before `make install`: in a fresh clone the second stops at `cd: badgelink/tools: No such file
or directory` without the first (annejan/tanmatsu-brings-fire-back af8b3de, NOTES.md).

Write "tested" only for what the playtester confirmed. Duke3D's README names
one tested edition and says of the others "they are not tested yet".

**"Copy the folder of the CD" is no instruction for a shop's download.** GOG gives some old CD games as one file,
`game.gog`: an ISO image for Magic Carpet Plus, sectors of 2,352 bytes with sound tracks for Magic Carpet 2. Give the
player a small program that reads the shop's folder, an image and the CD, and compare its result with the files on the
card that you tested (annejan/tanmatsu-magiccarpet v0.1.0, `tools/unpack-cd.py`; Dune 2000 has one of the same name).

Follow a shop link to its end before it goes into the README. GOG no longer has
Duke Nukem 1 and 2, but the old product links do not give 404: they go with
status 302 to the list of all games, which answers 200. A product that is still
there also starts with a 302, to `/en/game/<name>`, so look at the last address
and not at the first status (`curl -sIL`). ZOOM Platform draws its product pages
with a script, so a fetched page does not show whether the game is for sale;
`https://www.zoom-platform.com/public/product/<name>` gives the product as JSON,
with `sales_allowed` and `price` (both tried on 30 December 2026;
annejan/tanmatsu-duke2, README.md, NOTES.md).

When the app reads converted files, check their version before you tell players
to copy them from the engine's own release, and let the app check it and say
so. The cache of Jazz2 Resurrection 3.9.0 has version 41 and the port's engine
needs 57 (annejan/tanmatsu-jazz2 6d6d460, `main/main.c`, NOTES.md).
A shop's copy can also bring an old data file of the engine itself. GOG's Toonstruck has a `toon.dat` of an
older ScummVM beside the game, the game's folder is searched first, and the engine ended with "Unknown
error". Let the engine look at every file of that name and take the one with the right version, and test with
the shop's folder as it is (tanmatsu-scummvm 49518f6, `components/scummvm/CMakeLists.txt`,
the patch of `engines/toon/toon.cpp`; PC only).

Start the app once without each folder that the README calls optional. Little Big
Adventure 2's documentation called the films optional, and the engine refused to
start without them; the app now names the missing file (annejan/tanmatsu-lba2 890837b,
`lp_missing_file()`; PC only).

**Game data is never shipped.** Not in the repository, not in a GitHub
release, not in the app repository entry (no `assets`). A free engine does
not make the data free. The one exception is below.

**Freeware data that upstream distributes can go as `assets`.** The binary
still holds no data. Supaplex's data was released as freeware, and
OpenSupaplex keeps it in its `resources` folder. The app repository entry
lists its 117 files (8.8 MB) as `assets`, with `"external_only": true`
because the package is too large for the internal storage. `tools/bundle.py`
writes the list into `metadata/metadata.json` and copies the files into
the app repository folder; `make install-bundle` puts them where the
launcher would, to test without the app repository (tanmatsu-supaplex,
be569d4). The launcher deletes the app's folder before it installs an
update, so the game writes nothing there (`storage-memory.md`). The asset
fields and the launcher code are in the base `tanmatsu` skill. An app
that first read its data from a folder of its own must look in the app's
folder first: the store puts the assets there. Nurd & New reads
`/sd/apps/<slug>/` and falls back to `/sd/nurdnew/` when that folder has
no `set.bin`. Test that layout before the pull request
(annejan/nurd-and-new-2026 `main/main.c`, 5eca211, version 2.1.0; on the
badge).

**Look inside an engine's own library before you ask the player to copy it.** Descent
3's engine finds its script modules through `d3-linux.hog`, 20.7 MB, of which 19.4 MB
are x86 modules that a plugin with the scripts inside never loads. The same list with
empty modules is 1.3 MB, small enough to go with the app. Give it a name of its own, so
the player's file in the game folder cannot take its place (annejan/tanmatsu-descent3 93d15da,
`tools/mkhog.py`; the release build reached its menu with it on the
badge).

**When an engine's own data may not be in the app, look in its Android package.**
An `.apk` is a zip that any player can open. Exult's three files hold pieces of
the games too; the README sends the player to `assets/data` in Exult's own
1.12.1 package (annejan/tanmatsu-ultima7 ba9ab46, `README.md`; compared with the
files made from the source, on the PC).

**Thousands of free files go as one archive.** OpenRCT2's own data, 2,175 files,
is one `.tgz` of 3.5 MB in `assets`. The app unpacks it at the first start and
decides by a `version.txt`, the last file in the archive: a cut unpacking is
done again, and a new version unpacks anew. It leaves the archive where the
launcher put it, because the launcher looks after its assets. Unpacking 2,144
files took 277 s on the badge, so show a bar. Give the archive no times and zero
the padding, and the same input gives the same bytes (annejan/tanmatsu-rct f960662,
`tools/make-openrct2-data.py`, `prepare_files` in `rct_app.c`;
the asset itself has not run on the badge).

An engine with a list of search paths needs no change for the two folders.
OpenTTD reads its free sets (58 files, 11.2 MB) from `/sd/apps/<slug>/`: the
port's `getcwd()` and `chdir()` give the engine that folder as the program's
own. Settings and saves go to `/sd/openttd`. The app makes that folder and
writes the first settings from a string in the app, never over a file that is
there. Leave the settings file out of a card zip too, or an update by zip
replaces the player's (annejan/tanmatsu-openttd
`components/openttd/port/app/ottd_first_run.c`,
`port/plugin/tanmatsu_os.cpp`; run 9 with the files put there by badgelink,
on the badge; an install by the launcher was not tested).

**A free set has its own licence to follow.** Ship its licence file, name its
source, and attach the source archive to your own release. OpenGFX and
OpenMSX are GPL-2.0, and cdn.openttd.org has a `*-source.tar.xz` beside each
binary zip. OpenSFX (CC BY-SA 3.0, some sounds under other licences) also
wants the authors named and a note on a changed copy
(annejan/tanmatsu-openttd `tools/make-release-card.sh`, which writes
`SOURCES.txt` and `CHANGED.txt`).

**A free ROM lets an emulator start on an empty card.** The Atari ST brings EmuTOS as two `assets` files beside the app: no room
in AppFS, and its GPL stays apart from the MIT app. The app looks in the player's own folder first, then in
`/sd/apps/<slug>` and `/int/apps/<slug>`. The project's own source archive, compared with its tag, is in the same
release and store folder. Then start the app once with an empty card: the list of files showed only the folders that the
app had made, and the way on was behind Esc. Now the menu comes first, with a line that says where the files go
(annejan/tanmatsu-atarist v0.1.0, `find_tos()` in `main/app.c`, `disks_any()` in `frame/disks.c`, `tools/get-emutos.sh`,
NOTES.md; PC only).
For the Atari 400 to 130XE, AltirraOS and Altirra BASIC (34 KB together) can be built into an app of any licence: Avery Lee's
sentence in each file is the FSF All Permissive License, which asks only that the notice stays. Keep it in the files and in
`LICENSE` (annejan/tanmatsu-atari8 v0.1.0, `main/rom/`, NOTES.md).

- Put `/gamedata` in `.gitignore` for a local copy (five of the six ports
  do). No port tracks a data file.
- The store description says "Bring your own data - <files> in /<folder> on
  the SD card", for example `DUKE3D.GRP` in `/duke3d`. With freeware assets
  it says that the data comes along and that the app installs to the SD card.
- Without data, the app shows where to put the files and returns to the
  launcher on a key (tanmatsu-duke3d: `main/main.c`, `fatal_message()`).

## metadata.json

The fields as all six ports use them (`metadata/metadata.json`):

| Field | Value |
|---|---|
| `name` | the game's name, no colon |
| `description` | what it is, then "Bring your own data - ...", then what is tested |
| `repository_url` | the port's public repository |
| `categories`, `icon`, `license_file` | `["games"]`; `icon16.png`, `icon32.png`, `icon64.png`; `LICENSE` |
| `version` | the tag without the `v` |
| `author` | the original makers, then "Tanmatsu port by <name>" |
| `license_type` | every licence in the binary, joined with `AND`. Plugins and other `assets` count: FreeType is linked into ScummVM's `zvision.plg` only, and still has a row in the README's licence table, with the option used, "FTL OR GPL-2.0-or-later; used here under the GPL" (tanmatsu-scummvm `README.md`, 5f876ff) |
| `application[0]` | `targets` `["tanmatsu"]`, `revision`, `bsp_version` `2`, `type` `appfs`, `executable` `<game>.bin` |

- `bsp_version` is the major version of badge-bsp in `main/idf_component.yml`.
  All six use 2.0.3. The schema has `repository_url` and `bsp_version` now.
- One entry serves both targets with the Tanmatsu binary, under the
  `executable` name.
- On a Tanmatsu with the second panel, the launcher's repository client will
  not install an `appfs` entry whose `bsp_version` is below 2 or missing
  ("Not compatible with this device"; Nicolai-Electronics/tanmatsu-launcher:
  `main/menu/menu_repository_client_project.c:95-121`,
  `appfs_app_incompatible_with_display()`; 3ceac92). It is an install-time
  check, not a check when an app starts.
- **Add-ons and episodes can be launcher entries of their own** without a
  second binary: a repository entry with `"type": "script"`,
  `"interpreter": "<the port's slug>"` and a data file as `executable` makes
  the launcher start the port with that file's path as its boot argument.
  TIC-80 supports carts this way (`tanmatsu` skill, `conventions/packaging.md`). An
  entry installed to internal flash passes `/int/apps/<slug>/<file>`, and a
  port that mounts only the SD card cannot `stat()` or open it: let the
  file name pick the game. Fallout 1 and 2 are two such entries for one
  engine, `fallout.game` and `fallout2.game` (tanmatsu-fallout
  `components/fallout_port/port/fo_tanmatsu.cpp`, `fo_tanmatsu_select()`,
  f35e000; on the badge). The data must be the project's own, such as carts or levels made for the port
  under a free licence; never game data (see "Game data is never shipped")
  and never the human's own copy.
- **`version`, `revision` and the Makefile's `APP_REVISION` are three numbers.
  Change them together.** OpenLara 0.3.1 has revision 6 in both files
  (31abbc5). Red Alert's Makefile said 1 while its metadata said 3 (1d1ff4c);
  0.1.3 has 4 in both (86bc12c). Shadow Warrior 0.1.1 kept revision 1 in
  both files (v0.1.1). On 2027-01-01 about 24 ports had a Makefile that lagged
  behind: only the label of `make install` shows it. DOSBox's workflow compares
  the two, and its first build of 0.4.3 failed on it (annejan/tanmatsu-dosbox
  f149eda). That check is worth copying.

Validator rules that failed a port:

| Rule | What happened |
|---|---|
| `description` matches `^[A-Za-z0-9_\- .!@#$%^&*()/\\]+$`: no comma, colon, semicolon or apostrophe | Four repositories needed a fix commit: tanmatsu-redalert 52c90eb, tanmatsu-descent d123826, tanmatsu-shadowwarrior 2b9aba5, tanmatsu-fallout 1cc2116. OpenLara hit it before its first pull request |
| `description` has at most 256 characters | Red Alert's rewrites measured 251 (bad characters), 261 and 257 before 250 passed. Check again at each update, before the tag: one sentence added for Outlaws 0.2.0 broke both rules (annejan/tanmatsu-outlaws 431f3d8) |
| `validate.js` opens `schema.json` by a relative name | Run from another folder it stops with `syscall: 'open', path: 'schema.json'` |
| `validate.sh` checks every app | A comma in another app on `main` failed the check of every open pull request |

The validator does not check that the binary or the icons exist, or that
`revision` went up. Check those by hand.

**Run the validator before the tag.** Shadow Warrior tagged first: it had to
cancel the run, fix the text, delete the remote tag and tag again. Descent's
`v0.1.0` tag still holds the text with commas. Write " - " for a colon and
"and" for a list comma. Check both rules, then run the validator. `rc=0` with
no output is a pass.

```
python3 -c 'import json,re,sys; d=json.load(open(sys.argv[1]))["description"]; print(len(d), bool(re.fullmatch(r"[A-Za-z0-9_\- .!@#$%^&*()/\\]+", d)))' metadata/metadata.json
cd <app-repository>/.validator && npm install    # once
node validate.js <port>/metadata/metadata.json; echo rc=$?
```

## Pull request to the launcher or another of the maintainers' code repositories

Show the human the diff and wait until they say that they read it. Keep it to the lines that the repair needs. No
AI co-author line in the commits: the maintainer closed a request for both reasons and asked for a new one
(Nicolai-Electronics/tanmatsu-launcher pull request 170).

## Pull request to Nicolai-Electronics/app-repository

**Install the exact CI binary first.** Download `<game>-tanmatsu.bin` from
the release, ask for the badge (`shared-badge.md`), upload that file with
`badgelink.sh appfs upload` and the revision from the metadata, and start it
once. Shadow Warrior did this in the minute before it committed the folder.
For an app on the SD card: `make install-sd BIN=<file>` (tanmatsu-descent:
`Makefile`, 3045db2), then `appfs delete <slug>` so that the launcher copies
the new binary.

**Name the released slug in a `make package` target.** Where a build without `RELEASE=1` has a test slug of its
own, `dist/$(APP_SLUG)` puts the release binary in a folder with the test's name (annejan/tanmatsu-liquidwar 4eea759,
`Makefile`, `DIST`; PC only).

Before the version is chosen and before the release is called done:

- **Take the version from the store's main branch, not from the project.**
  Another session had merged 3.1.0, revision 8, while the project's
  `metadata.json` said 3.0.1, revision 7: `git fetch upstream; git show
  upstream/main:<slug>/metadata.json`. Fetch the project's own origin too
  before a push or a pull request (annejan/nurd-and-new-2026 NOTES.md, "The
  tour of the effects", 2775cf5).
- **Prove that the release switch is alive.** `#ifndef NURDNEW_RELEASE`
  guarded the autorun, and no build defined it: `strings application.bin |
  grep autorun` showed the text in the release (annejan/nurd-and-new-2026
  `main/main.c`, 2775cf5; not fixed there).
- **Run the release build itself on the badge**, with an autorun that ends
  in the launcher and `badgelink_mode` after it: a clean exit with nobody
  at the badge. For a film or a demo, compare it with the last release, a
  picture every 0.5 s: only the scenes you meant to change may differ. Run
  one version twice first, to know which pixels differ by themselves
  (annejan/nurd-and-new-2026, versions 3.2.0 and 3.2.1; the session's report,
  2026-12-23).
  A release build has no console and no trigger script, so plan how you
  will see that it started: a script on the card with the one line `quit`
  brings the launcher back and the card's record shows the start
  (annejan/tanmatsu-fodder, release 0.1.0, 2026-12-26; on the badge), or a
  marker file written at the menu. Descent II 0.1.0 had only the microphone
  and the owner's word (annejan/tanmatsu-descent2 NOTES.md, "Release 0.1.0").
  A third way, with no script at all: start the release build, wait, and
  call `badge_recover` with the release ELF. The tool checks that the code
  at `bsp_device_restart_to_launcher` in memory is that ELF's before it
  moves the program counter: proof that this build was loaded, and the
  launcher is back. Ask the broker first when a person may be at the
  badge (annejan/tanmatsu-hexen2 NOTES.md, "Release 0.1.0", 2026-12-26; on the
  badge).
- **Keep frame dumps of a commercial game out of the repository from the
  start.** Hexen II had them in `docs/` in one local commit; they were
  filtered out of the history before the first push, which changed every
  later commit id, and the notes had to follow (annejan/tanmatsu-hexen2, 2026-12-26).
- **A publish step that the permission system refuses in a sub-session goes
  to the owner.** `gh repo create --public` with `git push` was refused
  there after the owner's "release plz" had been relayed. The session the
  owner talks to does not run it in the sub-session's place: it gives the
  owner the commands. So a sub-session prepares a hand-over: a folder with
  the store entry, the release notes and the pull request text
  (annejan/tanmatsu-hexen2, 2026-12-26).
- **The binary to test before the pull request is the CI one.** A local
  release build and the CI build of the same commit were the same size and
  not byte-equal. Install the release asset, start it once, then open the
  pull request with that file (annejan/tanmatsu-fodder, tag v0.1.0,
  2026-12-26; on the badge).
- **Do not tag before every review agent has reported.** The Amiga
  emulator's 0.16.3 was tagged and merged in the store, and the last
  reviewer then found a picture one line too high in a demo that 0.16.2
  had right; the pull requests said the pictures differ only where they
  are corrected (annejan/tanmatsu-amiga NOTES.md, 2026-12-23, "KNOWN FAULT IN
  0.16.3"; the fix is patch 64, in 0.16.4, 9e7e7fe).
- **Do not give a branch the tag's name.** With a branch `v0.16.4`,
  `git push origin v0.16.4` fails ("matches more than one"). Push
  `refs/tags/v0.16.4`, or name the branch otherwise (annejan/tanmatsu-amiga
  NOTES.md, 2026-12-23).

1. Ask the human before anything is pushed to the fork.
2. `git fetch upstream`. Make a branch from `upstream/main` in a worktree of
   its own: `git worktree add -b add-<game>-<version> <dir> upstream/main`.
   The main checkout is shared with other sessions.
   For an update, compare upstream's `<slug>/metadata.json` with the port's
   first: upstream edits merged entries (618f43b took `konsool` out of 66
   apps). Take its changes into the port's `metadata/` before you copy.
3. Make the folder `<slug>/`. Copy `metadata.json`, the three icons and
   `LICENSE` from the port's `metadata/`. That `LICENSE` holds the full
   text of every licence in the binary, not only an overview: the GPL, the
   LGPL and the Sustainable Use License each ask that their text travel
   with the program. A licence that asks for this goes into the GitHub release
   as well, next to the binary (annejan/tanmatsu-avp v0.1.0 `.github/workflows/build.yml`). tanmatsu-devilutionx `tools/mklicense.sh` (MIT) writes
   it from `LICENSE` and `LICENSES/*.txt`.
4. `gh release download v<version> -R <owner>/<repo> -p <game>-tanmatsu.bin
   -O <slug>/<game>.bin`.
   Every other file the app needs, such as an engine plugin, needs its own
   `assets` entry (`source_file`, `target_file`) and its file in the
   folder; a file without an entry is not installed. ScummVM 0.7.0 added
   `engines/made.plg` and `engines/zvision.plg` there (tanmatsu-scummvm
   `metadata/metadata.json`, 865d761). Write the entry when you add the
   plugin: with test builds, whose files are copied by hand, nobody notices
   that it is missing. The last check of 0.9.0 found two engines without one
   (0b42903), so compare the list with the built files by script.
   An engine file and its app belong to one build. Put the release's own engine
   file on the card before you start the release build as a check, and the
   installed version's back afterwards: Descent 3 0.1.5 went back to the
   launcher with the `d3.plg` of 0.1.4 and ran with its own
   (annejan/tanmatsu-descent3 7628370; on the badge). `port/app/d3_plugin.c`
   compares the two builds and names the file in a message.
5. Run the `tanmatsu` skill's `scripts/check-metadata.sh <dir>/<slug>/metadata.json`.
   It gives plain messages for the pattern, the lengths, the targets and
   `bsp_version`, then runs `node validate.js` from the main checkout's
   `.validator/`: the worktree has no `node_modules`. If it fails, fix the
   port repository too, so both hold the same text. Run it on the copy in
   the app repository folder, after step 4: the validator also checks that
   each `assets` `source_file` is there (Nicolai-Electronics/app-repository
   `.validator/validate.js:16-35`), so in the port's own `metadata/` every
   file that only CI builds shows as "Missing asset files". That is expected.
6. Commit only the app folder: the workflow `prevent_changes.yml` is there to
   close pull requests that change `.github`, `.gitignore` or `.validator`.
   Message: "Add <Name> <version>", and one line that says the binary is the
   release build from GitHub Actions.
7. Push the branch. `gh pr create -R Nicolai-Electronics/app-repository
   --base main --head <owner>:<branch> --title "Add <Name> <version>"`.
8. `gh pr checks <n> -R Nicolai-Electronics/app-repository --watch` until
   `verify_metadata` and `license/cla` pass. Then `git worktree remove <dir>`.

The body pattern of the six "Add" pull requests: the game and the engine;
what works, with a measured frame rate if there is one; what is not tested;
"No game data included" with the files and the folder; "Built against BSP
2.0.3 (`bsp_version` 2)"; the repository, the release tag and the commit of
the binary (five of the six; OpenLara's first pull request had no tag); the
licence, with any limit in plain words; that the validator passes.

For an update, name the branch `update-<game>-<version>` and the commit
"Update <Name> to <version> (revision N)". While a pull request is open, push
the next version to the same branch and change the title with `gh pr edit`.

After the merge the store answers 404 for a new slug until the repository's
Deploy workflow run ends, about 2 minutes: `gh run list -R
Nicolai-Electronics/app-repository`, then check (annejan/tanmatsu-julius
NOTES.md, a6e2b33; runs of 2026-12-23).

Write a merge message to its file in a step of its own, then
`gh pr merge --body-file <file>`. Amiga's `--body "$(sed ... file)"` read a
file that a refused earlier command was to have made: the squash commit
got only its title (tanmatsu-amiga b4794e8).

## An update: test the old version's files

The player's card holds saves and settings that the released version wrote.

- **On the PC, let the old code write and the new code read.** `git archive <tag>` gives the save and
  settings sources of the release. Build one small program twice, with those and with the tree's, and
  use each as the app does. PicoDrive's covers save states, battery RAM and 180 settings files of 0.1.1. Run
  controls too, the state loaded by the old version and the picture of a fresh start, or a game that
  stands still passes for nothing. Say what the test leaves out: there the file names, which `main.c` makes.
  Where the state reader builds for the badge only, compare its source with the tag's, and say that no file
  was read (annejan/tanmatsu-picodrive dd68fb1, `tools/host/test_compat.sh`; PC only).
- **What does the automatic save do to a file that this version cannot read?** Outlaws' wrote over it. Now that file
  gets another name first, and the list calls it "of another version", never "empty" (annejan/tanmatsu-outlaws ba88e99,
  `save_by_itself()`; on the badge).
- **A save that points into a level by numbers needs a mark of the level's edition.** Take it from the parsed level, not from the
  file: an older pack tool of Outlaws left out the levels' comments, so the bytes differ in the same level (a01c470, `edition()` in `ol_level.cpp`; PC only).
- **Something new can stand behind the end of a save's state, with a mark and a checksum of its own.** The format
  number stays, and the old version reads the new file too when it takes only the bytes of state that the head
  names. Outlaws 0.2.0 adds a picture that way (annejan/tanmatsu-outlaws 4d10916, `Behind` in `ol_save.cpp`; PC only).
- **Run a state test over every ROM at hand.** One ROM passes by luck: after a snes9x state load the first
  frame is drawn differently in two of nine free ROMs, with the released loader too, and the 399 after it are
  the same. The app does not show that frame. To see whether a 32-bit PC build has the badge's state
  layout, compare the structures' sizes: `riscv32-esp-elf-nm -S application.elf` against `nm -S` of a build with
  `-m32 -malign-double`. Sizes are not offsets, so load a state written on the badge too
  (annejan/tanmatsu-snes 4dd4f54, `hosttest/statetest.c`, NOTES.md, not published; PC only).
- **`program | tail -n 1` in a test script loses the program's exit status**: one printed "all tests on the PC: ok"
  under two FAILED lines. Write to a file, test the status, then print the last line (same commit, `hosttest/run.sh`).
- **A test build with a folder of its own proves the menu, not the update**: it never reads what
  the released version left. Put copies of real saves in that folder, or plan one start of the release build on a
  card with old saves before the store request, and write down what was not done. PicoDrive 0.2.0 loaded copies
  of three states of 0.1.1 (annejan/tanmatsu-picodrive 25db077, `CHANGELOG.md`; on the badge). With no old save on
  the card, build the tag with its write folder changed and let it make one.
- **A new default does not reach a player who has a settings file**, and an engine that writes all its settings at the first
  start gives every player one. Say in the changelog where to change it (annejan/tanmatsu-bytetactics v0.1.5, CHANGELOG.md).
- **Rebuild an old release before you write that CI cannot build it.** The build of Total Annihilation asked for the original
  exe. Without it the file differs in 89 bytes: version, times and checksums (annejan/tanmatsu-bytetactics 86ed2d2,
  `tools/host/gen_build.py`; PC only).
- **Let such a test take its choices from the save.** The Amiga's state names the machine, the Kickstart and
  the disks in its header, so no settings file has to match. One state at each start, the counter written before the state is
  read, a fixed last word in the log and a watchdog of 90 s: then a state that stops the app does not hold up
  the others. All nine starts left by themselves with nobody at the keys. Seven of the nine loads said "a damaged
  state"; the copies were the same as the originals byte for byte, and why is still open. Compare them before you
  blame the new version: a card reader can misread, and this one had that evening (tanmatsu-amiga d2b60f9, `docs/development.md`; on the badge).
- **To prove that a repair changes nothing in play**, let the old and the new version fly by themselves for 20 s
  a level on the PC, with addresses that are not random, save, and compare the saves. First compare the old version with
  itself under other addresses: values that were never set differ there too (annejan/tanmatsu-forsaken 118628b,
  NOTES.md "Repaired in 0.1.1"; PC only).
  What such a test may write is in the `tanmatsu` skill, `references/unattended.md`, "Give a test build its own save folder".

## AppFS room

- **The build refuses an app over 0x200000 bytes**, unless the port
  enlarges `ota_0`. It checks the image against the 2048K app partition of
  the template's `partition_tables/16M.csv`; tanmatsu-scummvm's own table
  gives `ota_0` 3200K. Red Alert
  0.1.1 was 2087008 bytes, 10144 under the limit. The launcher itself
  starts an app of up to 50 pages, 3200K (`scaffold/size-and-make.md`).
- **AppFS holds 8128K**, as `badgelink.sh appfs usage` printed on the test
  badge. Every usage figure seen was a multiple of 64K.
- **A badge holds five of these ports in release builds:** 7806K of 8128K
  (1470K, 1187K, 1852K, 1698K, 1599K). All six do not fit together in
  AppFS. Installed on the SD card they do (below).
- **A full AppFS fails with `Out of FLASH space`, and the failed install can
  erase the old copy of the same app.** Red Alert lost its copy this way.
- Run `appfs usage` before the first install. Duke3D uploaded 44 MB of data
  for ten minutes and then found no room for the app.
- Never delete another app without the human's answer. List the sizes and ask.
- **Or install on the SD card.** The launcher copies an app from
  `/sd/apps/<slug>/` into AppFS when it starts, so the ports on the card
  share AppFS in turn. The steps are in `shared-badge.md`, the launcher code
  in the base `tanmatsu` skill. After a new binary on the card, run
  `appfs delete <slug>` (above; `scaffold/size-and-make.md`, "Makefile targets").
- **A folder `/sd/apps/<slug>/` without `metadata.json` hides the AppFS app
  of that slug.** The launcher lists the folders first and then skips the
  AppFS entries whose slug it has seen (tanmatsu-launcher
  `main/app_metadata_parser.c:368-460`). When you copy assets there by
  hand, copy the whole package (annejan/tanmatsu-halflife, the v0.1.0 test;
  on the badge).
- **Give an asset's `source_file` a URL-safe name.** The launcher puts it
  into the download URL as it is, in a buffer of 256 bytes
  (tanmatsu-launcher `main/app_management.c:208-210`): a space breaks the
  download. Keep the real name in `target_file`
  (tanmatsu-themehospital `tools/bundle.py`; from the code, a launcher
  install was not tried).

## Checklist: from playable to published

1. The playtester says the debug build plays.
2. README: status, game data, controls, building, licence table.
   `metadata/`: `metadata.json`, three icons with a known licence, `LICENSE`.
3. Description: 256 characters at most, allowed characters only, "Bring your
   own data". Run the `tanmatsu` skill's `scripts/check-metadata.sh` now.
4. `version`, `revision` and `APP_REVISION` agree. Targets `["tanmatsu"]`.
   `bsp_version` 2. `metadata/LICENSE` has the full text of every licence.
5. `reuse --include-submodules lint` passes, or, for an upstream that is not REUSE-clean, plain `reuse lint` with `REUSE.toml` naming the built-in submodule parts (see "Plain `reuse lint` skips submodules"). `license_type` names every
   licence in the binary.
6. No game data, private paths or secrets in the tracked files. Assets only
   for freeware data that upstream distributes.
   Then clone the repository into an empty folder and run the README's first
   `make` target there. `include port-kit/port-kit.mk` stopped
   `make submodules`, the target that gets that file; `-include` lets it run
   (annejan/tanmatsu-wc1 f446006, `Makefile`; PC only).
   **Build and run the PC tests in such a copy too, before the first push.**
   The first CI build of Tux Racer stopped at `sdkconfig.h: No such file or
   directory`: `sdkconfig*` in `.gitignore` also hid the tests' own
   `tools/host/stub/sdkconfig.h`, which was there on the PC
   (annejan/tanmatsu-tuxracer dfd1f61). `git checkout-index -a --prefix=<empty
   folder>/` writes what git holds, before a commit too, but leaves the
   submodules empty: copy them in, or use `git clone --recurse-submodules`.
   `git ls-files -o -i --exclude-standard` lists what `.gitignore` hides.
   **A converter for the player's own files gets one command, and one run from an empty folder with the
   shop's file.** Forsaken's took a font from a path of one PC, and cut names at "/", which would have left out
   every file on Windows. Without a Windows PC: run it with `os.sep` and `os.path.relpath()` giving backslashes,
   and compare the bytes (annejan/tanmatsu-forsaken f1c144b, `tools/mkcard.py`, `tools/mkdata.py`; PC only).
   Try it with the file names in capitals too, as on a CD: a test for `oltaunt` in small letters let all of that
   archive in (annejan/tanmatsu-outlaws a01c470, `tools/pack.py`; PC only). Look at one converted picture of each kind:
   Pillow 13 reads an 8-bit BMP whose palette is black and white as one bit a pixel, without an error
   (annejan/tanmatsu-liquidwar ece4857, `opened()` in `tools/make-pack.py`; PC only).
   **Search the finished `application.bin` for the game's data too**, where the engine came with tables or
   texts of the original (`choosing.md`, "Tables and texts of the original program"). A script of 45 lines
   looks for the known texts and for any run of 10 bytes or more of the program's data segment with at least 4
   different values, and prints the place in both files. Read each hit: what was left in Hocus Pocus were file
   names, key names and other words that the port uses itself, and tables of ESP-IDF. It does not find single
   numbers in code (annejan/tanmatsu-hocus 8cb61df, `tools/find_original.py`; PC only).
7. `make build RELEASE=1` links for `tanmatsu`, under 0x200000 bytes (or
   the port's own `ota_0`). Run the `tanmatsu` skill's `scripts/check-stall-detector.py
   build/tanmatsu-release/application.elf`: exit 1 means that the program calls for the stall detector and it is
   empty. After a change in `sdkconfigs/release`, delete `sdkconfig_<device>-release` before you build again: an
   existing one wins over the fragment, and the build stays as it was.
8. The release build goes to the launcher after a panic: the wrapper in
   every build, or the reset-reason check.
9. Install the local release build. The playtester says it plays. If they played an earlier build by hand, write
   down what differs (`git diff --stat A B`, submodules too) and run the PC's picture test on the new one, for
   the notes of step 12. That holds for one pair of builds: do it again after each later commit
   (tanmatsu-amiga 268f220 changed the start questions after the hand test of 265a5f5).
   Put the ELF beside each binary that you give out, before the build folder goes: a crash report needs it. Return
   to Castle Wolfenstein's could be made again only from the same folder with the old version text put back, because
   `git describe` had changed; the binary holds the ELF's checksum to compare with (annejan/tanmatsu-rtcw v0.1.0, NOTES.md,
   "0.1.0"; on the PC).
10. Push `main`, without a tag. Wait for a green run of `reuse` and `build`: the
    first run of a new repository can fail on what only your PC had, and
    without a tag that costs no release (Tux Racer, step 6).
11. `git tag -a v<version> -m "..."` and push the tag. `gh run list --limit 3`,
    then `gh run watch <id> --exit-status` on the tag's run.
12. `gh release view v<version> --json assets` shows the binary. Replace the
    generated notes with `gh release edit v<version> --notes-file <file>`:
    what works, what is not tested, which data. CI attaches only what CI builds: add a file that is not in git, such
    as a demo's song, with `gh release upload` after the tag's run, and say in the README where it goes
    (annejan/tanmatsu-brings-fire-back af8b3de, NOTES.md).
13. Ask for the badge. Run the `tanmatsu` skill's `scripts/appfs-fit.sh
    <bin> <slug>`, or install on the SD card. Run its
    `scripts/check-page-tail.py <bin>` on the CI binary too: its size is not
    your local build's. Start the test build and the release build both: one can
    fail before `app_main()` where the other starts (`storage-memory.md`). Install
    the CI binary and start it once. Ask the playtester. Say when the badge
    is free. An app installed with `appfs_install` has no icon in the
    launcher, which reads metadata from `/sd/apps/<slug>` or
    `/int/apps/<slug>`: to see the package as it will land, `make install-sd
    BIN=<CI binary> SD_APP_DIR=/sd/apps/<slug> APP_EXECUTABLE=<name>.bin`
    (port kit), and upload `LICENSE` by hand (annejan/tanmatsu-unreal,
    v0.1.0; on the badge).
14. With the human's go-ahead: the pull request steps above. Then put the
    link in the README.
15. Next version: test the old version's files ("An update", above), change all three numbers, tag, wait for CI, then push to
    the open pull request or open an "Update" one.
- The licence list names the linked libraries too (ESP-IDF Apache-2.0,
  a sensor driver BSD-3-Clause), not only what is in the repository
  (tanmatsu-darkforces LICENSE section 5, 14dddba).
  That driver is Bosch's bmi270: badge-bsp links it into every app (`libnicolaielectronics__bmi270.a` in
  `application.map`), and its licence asks for the notice with the binary. Name it in `metadata/LICENSE` and add the
  text of `managed_components/nicolaielectronics__bmi270/LICENSE` (annejan/tanmatsu-brings-fire-back v1.0.0,
  `tools/mklicense.sh`).
  Make it from the linker map of the release build, each archive with its
  licence. For an engine without a licence this must be done before the first
  release: no GPL code by others may be in the map. Before the port's own GPL
  files get another licence, compare them with the engines they grew up next
  to. A copy with changed names does not show in such a search
  (annejan/tanmatsu-prehistorik2 82b258d, NOTES.md, "Licences").
- The launcher reads the size and revision of the card copy when its app
  list opens. Replace the app (`appfs_install` with `update_card_copy`)
  while that list is open, and it shows "[Mismatch]" until the list is
  opened again. `update_card_copy` replaces only the binary: upload
  `metadata.json` and `LICENSE` too (annejan/tanmatsu-darkforces NOTES.md,
  c632b64; tanmatsu-launcher `main/menu/apps.c:78-92,420`, 48da8e7; seen
  on the badge, the cause likely, not proven).

- reuse ignores files named `LICENSE`. A licence that only `LICENSE` and
  `metadata/LICENSE` carry, such as an emulator core's own, then counts as
  unused when its text is also in `LICENSES/`, and the lint fails. Keep that
  text in the two `LICENSE` files alone (tanmatsu-picodrive `LICENSE`,
  `REUSE.toml`; `reuse lint` passes). When a file of the port is under it, it
  is in use and belongs in `LICENSES/` (tanmatsu-snes `port/snes_state.c`,
  `LicenseRef-Snes9x`).

GOG's `game.gog` is a raw CD image. An engine that reads ISO images takes it
as it is, and the player has nothing to unpack: X-Wing and TIE Fighter need
only `game.gog` and `game.ins` (annejan/tanmatsu-xwing dd14785, `README.md`; X-Wing on the badge, 17334e4, TIE Fighter on the PC only).
