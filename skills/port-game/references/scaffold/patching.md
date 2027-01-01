# Scaffold: changing an unmodified engine from outside

Part of `../scaffold.md`, which has the start of this reference and the list of its
other parts. Other file names here are in `references/`, one folder up.

## The engine stays unmodified: ways to change it from outside

Never edit a file under the submodule. Reason: `git -C components/<engine>/<upstream> status` stays clean, an upstream update is a new pin, and every change is one readable entry in `CMakeLists.txt`.

**Look for `.git` in the submodule before any `git -C <submodule>` command.** A submodule that was not fetched has none, and git then goes up and works on your own repository: a `checkout` or `reset` meant for the engine hits the port. `git -C <submodule> rev-parse --show-toplevel` must print the submodule's own folder (annejan/tanmatsu-rtcw v0.1.0, NOTES.md; tried on the PC).

| Way | Use it for | Model |
|---|---|---|
| Find-and-replace at configure time | One line inside an upstream function | tanmatsu-shadowwarrior: components/shadowwarrior/CMakeLists.txt, `sw_patched_copy()`. Shorter: tanmatsu-duke3d, `duke_patched_copy()`; tanmatsu-descent, `dxx_patched_copy()` |
| `-Wl,--wrap=<symbol>` | A whole function, of the engine or of libc | tanmatsu-duke3d: components/duke3d/CMakeLists.txt, the `foreach(sym exit fopen open ...)` loop; `__wrap_*` in port/duke_tanmatsu.c |
| Force-included prefix header, shim headers | Types, macros, declarations; a whole library such as SDL | tanmatsu-duke3d: port/duke_prefix.h and shim/; tanmatsu-redalert: port/vc_prefix.h, shim/al.h |

**Find-and-replace patches.** The function reads the upstream file, replaces each text pair, writes the copy to `${CMAKE_CURRENT_BINARY_DIR}/generated/`, and the source list names the copy.

- **A missing anchor stops the configure step** with `"<file> changed upstream: "<text>" is gone"`. That is the point: an upstream update cannot drop a patch without a message.
- **A repeated anchor does not stop it.** `string(REPLACE)` changes every occurrence, and none of the three functions checks the count. Count first with `grep -cF '<text>' <file>` and make the anchor longer until the count is 1. tanmatsu-keen's `cg_patched_copy()` checks it: a text found twice stops the configure step, unless the text starts with `@ALL@`, which replaces every one (`components/commandergenius/CMakeLists.txt:51-107`, 9364174).
- **No semicolon in a text.** CMake splits a list at a semicolon, so one pair becomes three arguments. The first Duke3D configure failed on this. `sw_patched_copy()` stops when the argument count is odd. Anchor on the part of the statement before the semicolon. To patch in whole C statements, write a placeholder and turn it into `;` inside the function: `cg_patched_copy()` takes `@SEMI@`. Two semicolons pass the odd-count check and shift every pair after them, so the error then names a text that is not at fault. Or put the code in macros in a port header and patch in only the macro names: tanmatsu-dethrace's `DR_P2_BEGIN` and `DR_P2_END` (`components/dethrace/port/dr_p2_addr.h`; the `zb8p2ulb.c` patch in `components/dethrace/CMakeLists.txt`, 833223c).
- **Square brackets only in pairs**, for the same reason.
- **One line for each text.** Some upstream files have DOS line ends.
- **One call for each file, with all its pairs.** `sw_patched_copy()` stops on a second call for the same file.
- **Return early when `CMAKE_BUILD_EARLY_EXPANSION` is set.** ESP-IDF reads the component file twice; the first pass must make nothing.
- **Write to `<name>.new`, then `configure_file(... COPYONLY)`.** Otherwise every configure step compiles the copy again.
- **Keep the folders in the generated path** when two upstream files share a name (`src/config.c` and `jfbuild/src/config.c` in Shadow Warrior).
- **Give the copy `-iquote <original folder>`.** It sits in another folder and no longer finds its sibling headers. Use `-iquote`, not `-I`: Duke3D's audiolib folder has an `assert.h` of its own.
- **A changed copy of a header is not found first** by files that include it in quotes: the compiler looks in their own folder before all others. Put the copy in front with `-include`, and its include guard empties the original. Every file that sees the class must get it, the port's too (tanmatsu-heartofdarkness 925cd25, `HD_GAME_H` in `sources.cmake`, not published; on the badge).
- **Declare what a patch calls in the prefix header.**

**Linker wrap.** Add `target_link_libraries(${COMPONENT_LIB} INTERFACE "-Wl,--wrap=<symbol>")` and define `__wrap_<symbol>`; call `__real_<symbol>` for the original.

- **`--wrap` only redirects calls from other object files.** A call inside the object file that defines the function still reaches the original. System Shock had to wrap a second function because it calls the first one inside the same source file, and had to wrap five init functions because the loops they install are only reached through a pointer set in the same file (tanmatsu-shockolate: components/shockolate/port/fastmath.c and port/fastmap.c, header comments; 4997e4c and da86dde).
- **A C++ function is wrapped by its mangled name**: `-Wl,--wrap=_Z12Init_Networkv` (tanmatsu-redalert: components/vanillaconquer/CMakeLists.txt).
- **One `__wrap_<symbol>` for each symbol.** Two branches that each wrap the same function link alone and fail together. Keep one wrapper and let it call the other side through weak hooks. A weak undefined reference does not pull an object out of a static library: the file with the hooks must be linked for another reason (tanmatsu-dethrace `components/dethrace/port/dr_pipe.c`, the weak `dr_present_*` declarations; `speed` branch, 883407b; not yet on the badge).
- **The set that System Shock, Duke3D and Shadow Warrior wrap for an engine that opens files by relative path**: `exit fopen open opendir stat access unlink remove rename mkdir`. Red Alert wraps a smaller set plus `Resolve_File`. Descent wraps only `exit` and goes through PhysFS. The badge has no working directory, and `exit()` must go back to the launcher.

**Prefix and shim headers.** `-include <port>/<x>_prefix.h` in the options of the upstream sources.

- **Keep the prefix header small.** In Shadow Warrior it includes nothing, because upstream's own headers set feature macros that must come before the first libc header (tanmatsu-shadowwarrior: port/sw_prefix.h, header comment).
- **A shim header declares only what the engine uses**, with the library's names and values, and `port/` implements it. Red Alert's `shim/al.h` plus `port/minial.cpp` let upstream's two OpenAL backends build unchanged.
- **A PC build can find a header that the badge build does not have.** bstone's video header leads to `vulkan/vulkan.h`. The host build took the one in `/usr/include` and said nothing; the badge build had none. Replace the include with a forward declaration in the patched copy, and make a first badge build early, before the host build is finished (annejan/tanmatsu-blakestone, the last lines of `components/bstone/patches.cmake`; build only).
- **Replace a call in one upstream file only.** Force-include a header for that file, with a define that names the file, and let it hold `#define M_rename StrifeSave_Rename` and the like: `set_source_files_properties(<file> PROPERTIES COMPILE_OPTIONS "-DHOOKS_G_GAME;-include;<header>")`. The other callers keep the original, where `--wrap` takes the calls of every file. Let the header include `<stdio.h>` first when it renames a call such as `fclose`. It does not split a function from a caller in the same file: the macro renames both (annejan/tanmatsu-doom c21ba34, `components/crispy/engine.cmake`, `port/strife/strife_hooks.h`; on the badge).
- **An SDL2 engine that needs exact blits (colour key, per-pixel alpha, scaled, 32-bit ARGB): compile SDL 2's own surface code, write the rest.** Commander Genius builds SDL 2.32.10's `video/SDL_surface.c`, `SDL_pixels.c`, `SDL_blit*.c`, `SDL_fillrect.c`, `SDL_stretch.c`, `SDL_RLEaccel.c`, `SDL_bmp.c`, `file/SDL_rwops.c` and `stdlib/` from a submodule, 226 KB at `-O2` before gc, under its own `SDL_config.h`; `port/sdl2_*.c` has the renderer, window, events, threads, timer and `Mix_*` (tanmatsu-keen `components/commandergenius/CMakeLists.txt:286-318`, `sdl_srcs`, 9364174). Fallout's hand-written `sdl2_video.c` did not cover those blits. Compile SDL's sources with `-DDYNAPI_NEEDS_DLOPEN` and no `HAVE_DLOPEN`: that turns the dynamic API off. `SDL_config.h` cannot, because `SDL_internal.h` includes `dynapi/SDL_dynapi.h` first (`src/SDL_internal.h:47-55`), and `SDL_DYNAMIC_API` defined anywhere is an `#error` (`src/dynapi/SDL_dynapi.h:38-40`, `:68-69`; tanmatsu-keen `CMakeLists.txt:386-388`).
- **Keep upstream folders out of `INCLUDE_DIRS`** when they hold names such as `config.h`, `types.h` or `cache.h`. Pass them per source file as `-iquote`, so that ESP-IDF's headers cannot pick them up (tanmatsu-shadowwarrior: CMakeLists.txt, `upstream_include_dirs`). The name of a system header is the same trap: with `-I`, `<malloc.h>` finds OpenTitus' own `malloc.h` (annejan/tanmatsu-titus 200798e, `components/titus/sources.cmake`, `TT_ENGINE_OPTIONS`; build only).
- **Two headers with the same include guard**: include the system one first, then `#undef` the guard. Red Alert does this for `LIST_H` and `QUEUE_H`, which the engine and FreeRTOS both use (port/vc_prefix.h).

**Two more ways, from other P4 ports.**

- **Override a hot global with a definition of your own.** Under
  `-fcommon` an engine's uninitialised global is a tentative definition. A
  port file that defines the same name with an initialiser wins, the linker
  says so ("definition of asm1 overriding common"), and the variable lives
  where the port file's `.bss` lives: internal RAM, while the fragment sends
  the engine archive to PSRAM. Sizes must match the engine's. esp_duke moved
  ten per-pixel globals of the Build engine this way, about 4.9 KB
  (raoulh/esp_duke `components/duke_platform/esp_hot_globals.c:6-59`; the
  gain is in `storage-memory.md`). esp_duke keeps the file in a separate
  component that `linker.lf` does not map. In the layout above `port/` is
  part of the engine's archive: add the new file to `linker.lf` as
  `<file> (default)`, or its `.bss` goes to PSRAM with the engine
  (tanmatsu-duke3d: components/duke3d/linker.lf). Check with `nm`: the
  symbols must be at 0x4ff..., not 0x48....
- **Move old C code to `float` with a force-included header.**
  `#define sqrt(x) _Generic((x), float: sqrtf, default: sqrt)(x)`, and the
  same for `floor`, `sin` and the others, changes only the calls with a
  `float` argument; real doubles such as clocks stay. Add
  `-fno-math-errno` to get the bare `fsqrt.s`. Half-Life's `c2a1`: 12.4 to
  13.2 fps standing still (annejan/tanmatsu-halflife
  `components/xash3d/port/hl_float_c.h`, edf1c69; on the badge).
- **A whole C++ engine in `double` can be built as `float`.** bstone uses
  `double` for each position, angle and pixel. A force-included header takes in
  every system header that the engine uses, then has `#define double float`, and
  the files get `-fsingle-precision-constant`. A system header that comes after
  the define fails with "'long' specified with 'float'": `<iomanip>` and
  `<locale>` use `long double`. When the game's files have no numbers of eight
  bytes, remove the engine's readers and writers of them, with the check that
  `sizeof(double)` is 8. Compare pictures with a `double` build on the PC: 0 to
  67 of 80,000 pixels differed in 40 pictures. Then look with `nm` for
  `__muldf3` and its family in the objects. Not for an engine that checksums
  tables that it makes in `double` (`audio.md`) (annejan/tanmatsu-blakestone 20d11f4,
  `components/bstone/shim/bs_prefix.h`, `CMakeLists.txt`,
  `patches.cmake`; on the badge, at 70 pictures a second).
- **Before you remove a field as unused, search for `.name` and for
  `->name`** (annejan/tanmatsu-unreal; on the PC).
- **Replace a whole source file, never a header** (the one exception, a header that every file
  includes by its full path, is below). The Jin Yong port builds
  an overlay `.cc` in place of the upstream file of the same name. An
  overlaid header is a trap: quoted includes resolve from the including
  file's folder first, so upstream files that were not overlaid still see
  the old header. Two layouts of one class, no link error, random crashes. The playbook allows a header overlay only once no file left in upstream includes it
  (Octo-o-o-o/m5stack_tab5_jinyong `docs/HANDHELD_PORT_PLAYBOOK.md:457-461`,
  `firmware/game/components/hojy_core/CMakeLists.txt:4-29`). esp_duke
  forked `draw.c` the same way, as `duke_draw.c`, to drop a counter that
  never fires and cost 4 instructions a pixel (`docs/done/T7.6-rasterizer-optim.md`,
  f4af9e9). A forked copy no longer follows upstream: keep it identical
  except for the change, name the upstream commit it came from in its
  header, and diff it against upstream at every submodule bump.

**When upstream takes the platform layer.** TIC-80's Tanmatsu system layer
went into TIC-80 itself (nesbox/TIC-80 #3211, merged as 8c19b30), with CI
in the annejan/TIC-80 fork's `ci-tanmatsu` branch. That fit TIC-80: a
maintained project with a folder for each system under `src/system/`,
whose maintainer merged the layer. Most 1990s source ports are not like
that, so keep the submodule and the outside changes above as the default.
Offer a platform layer upstream only when the project is active and its
maintainer agrees to take it. This is the one allowed exception to
`SKILL.md` rule 4. tanmatsu-lara's in-place edits (section "Layout") are a
warning, not an exception.

Two other projects carry deep changes differently, and say so: tab5-pc
keeps a pinned commit plus a numbered patch queue that a fetch script
applies in order and stops on the first failure (yejun/tab5-pc
`tools/fetch_vendor.sh`); retro-go-tab5 vendors upstream whole and keeps a
script-made list of which of its 841 upstream files are identical (746),
changed (70) or dropped (25) (andjiang0083/retro-go-tab5 `README.md:268-278`).
For a frozen 1990s source release, the outside changes above stay simpler.

Smaller tools, all in use: a `-D` rename (`-Dapp_main=sw_app_main`, because the game's entry has the name of ESP-IDF's); leaving a file out and supplying its symbols from `port/`; reading the source lists out of upstream's own CMake files, so that an update needs no change (tanmatsu-shockolate: `ss_read_list()`; tanmatsu-redalert: `vc_read_list()`).

Three more, for patches applied at configure time. Make each patch a `CMAKE_CONFIGURE_DEPENDS` and let the copy's stamp name the list of copied parts, or a new patch does not reach the build until the build folder is deleted (annejan/tanmatsu-halflife `components/xash3d/upstream.cmake`). With a `file(GLOB)` of patches, name their folder there too, and look for the change in the built tree before a badge run: a patch that was not noticed cost Exult two runs (annejan/tanmatsu-ultima7 27f8de9, `components/exult/CMakeLists.txt`; on the badge). Fail the configure for a patched source that the build leaves out: Carmageddon's badge build compiled upstream's `displays.c` while the PC tree, which applies every patch, passed every check (annejan/tanmatsu-dethrace `components/dethrace/CMakeLists.txt`, c5b7015; NOTES.md, builds 42 and 43). And a GL engine runs on the host with no GPU, for memory and logic tests, behind a generated stub of its GL loader: one stub for each entry point, names that count up, compile, link and framebuffer status that succeed, and real values for the limits the engine divides by (`GL_UNIFORM_BUFFER_OFFSET_ALIGNMENT`); the heap then has no driver in it (annejan/tanmatsu-gta `engine/openrw/rwcore/gl/gen_gl_stub.py`, d8b7fae4; host).

To change one file of a component that a submodule brings with its own `CMakeLists.txt`, patch a copy at configure time and exchange it in that target: `get_target_property(... SOURCES)`, take the original out with `list(FILTER ... EXCLUDE)`, add the copy, `set_property(TARGET ... SOURCES)`. A copy with the same file name keeps its place in `linker.lf`, and `patch --fuzz=0` stops the build when upstream changed (annejan/tanmatsu-atarist v0.1.0, `main/CMakeLists.txt`; on the badge).

An engine setting read with `getenv()` in a static initialiser misses the `setenv()` of the badge's game task: read it at first use (annejan/tanmatsu-gta, engine/openrw `ObjectRenderer.cpp`, 1fd0141d; build only).

Give an engine its folders by `setenv()` before its `main`, when it has variables for them, and not by arguments: Little Big Adventure 2 takes an argument that it does not know for the name of a saved game (annejan/tanmatsu-lba2 890837b, `components/lba2/port/lp_engine.cpp`, `lp_run()`; PC only).

A game module that is linked into the app, in place of a library that the engine loads, needs its `.bss` set to zero and its `.data` set back at each load: the module counts on a fresh library. Quake III links cgame, qagame and ui with `ld -r` and a linker script that gives each module one section for `.bss` (in PSRAM) and one for `.data`, with start and end symbols; the loader keeps a copy of the fresh `.data` (annejan/tanmatsu-quake3 `q3_module.ld.in`, `components/quake3/port/q3_sys.c`; on the PC).

`-Wl,--wrap` works on a C++ function with the right ABI and no `extern "C"` tricks: declare the real and the wrapping function with their C++ types and give each its linker name, `__asm__("__real_<mangled name>")` and `__asm__("__wrap_<mangled name>")`. A member function takes `this` as its first argument. Take the mangled name from the riscv32 objects: `int32_t` is `l` there and `i` on x86-64 (annejan/tanmatsu-homm2 `components/fheroes2/port/fh_memory.cpp`, 0e7c04e; links, not run on the badge).

Text patches that CMake's `string(REPLACE)` cannot hold (semicolons, brackets, texts of many lines) go in a Python script that `execute_process` runs at configure time. Give each patch the count of places it must match, and stop the build when the count is wrong: an engine update that moves the text is then an error, not a silent miss (annejan/tanmatsu-julius `components/julius/patch_engine.py`, `patch()`, and `components/julius/CMakeLists.txt`, 739913e). Such a script can also make the tree for the PC build, so that both builds compile the same code; a PC build without CMake cannot use `string(REPLACE)` patches (annejan/tanmatsu-ultima7 f0b20f3, `tools/prepare_engine.py`; PC and build only).

A CMake patch function that takes pairs of old and new text must not read them through `set(args ${ARGN})`: that drops empty arguments, so a list with an empty replacement shifts by one and can still match. Walk `ARGV${i}` by number (annejan/tanmatsu-blood `components/nblood/CMakeLists.txt`, `nb_patch()`, d74e67e; tanmatsu-homm2's `fh_patch` has the older form).

An `SDL_image` shim must keep a palette PNG as an 8-bit surface when the game changes the palette later. stb_image's loader cannot give the palette; its zlib decoder can be used with an own PNG reader (tanmatsu-pop `components/sdlpop/port/sdl2_image.c`, 3745375, not published; no badge run).

An engine whose headers need patches: copy the whole tree into the build folder and compile the copy. Copies of single files do not see a patched header through a quoted include, which looks beside the including file first (annejan/tanmatsu-darkforces `components/tfe/patch_tfe.py`, ce94b14).
A changed copy of a header alone also works when every `#include` of it gives the full path from one root (`"ultima/ultima8/gfx/shape.h"`) and none a name beside the file; check that with `grep` first. Write the copy to `<build>/patched/engines/ultima/...` and put `-I<build>/patched/engines` before upstream's `-I` in the options of all sources that use the header, here one plugin (tanmatsu-scummvm c8293c0, `components/scummvm/CMakeLists.txt`, `patch_plugin_source()`, `first_include`; on the badge).
Set that `-I` by a rule, not by a plugin's name, and prove it: `ninja -t deps` may show no object that read upstream's copy of a changed header. The ScummVM port had set it for `ultima` only. When the Sierra plugin got changed headers too, its unchanged `dialogs.cpp` and `sci.cpp` still read upstream's, with no error, and saving stayed off on the badge. The PC build had hidden it, because its script copied those two files into the changed folder by hand: compile there with the options of the badge's `build.ninja` (tanmatsu-scummvm 9f2dc53, `components/scummvm/CMakeLists.txt`, `first_include`, NOTES.md (not published); the fault and the repair on the badge). A header that gets its changed copy later is not seen by an incremental build: ninja knows the header that each object read before, and only some objects get the new class. Remove the plugin's objects or build clean (56 objects still named upstream's; same NOTES.md; build only).

`idf_component_register` needs its include folders to exist. Make a folder
for generated headers first with `file(MAKE_DIRECTORY ...)`, and not in the
early expansion pass (`if(NOT CMAKE_BUILD_EARLY_EXPANSION)`)
(annejan/tanmatsu-syndicate `components/freesynd/CMakeLists.txt`, c3fcee3).

A patch step that puts a line in front of a copied source file breaks a file
that starts with a byte order mark (`'\U0000feff' does not name a type`).
Strip the mark in the copy (annejan/tanmatsu-rr 1e1ad88: `nb_patch()` in
`components/rednukem/CMakeLists.txt`; build only).

**An engine can lend a few functions without the rest.** Outlaws takes only wall clipping, wall sorting, camera and
light from The Force Engine: 8 unchanged files, built with `-ffunction-sections -fdata-sections`. `--gc-sections`
then drops the functions that would need its level, memory and game code, and an own `profiler.h` stands in for
the engine's (annejan/tanmatsu-outlaws ad42c7c, `components/outlaws/sources.cmake`, `shim/`; played on the badge).

**Two reconstructions from one disassembly can be joined.** They have the same names and the same
numbers for actors and sounds; compare those first. RigelEngine's C game logic has no shell, and
Duke2Reconstructed has the menus, score bar and bonus screens in 16-bit C. A force-included header
makes macros of the shell's global variables on the logic's one state structure, and a second one
renames the logic's functions that both halves have (`RG_` in front). The logic is compiled
unchanged. The shell is a copy that the configure step changes, and the build stops when a line to
change is not found (annejan/tanmatsu-duke2 d5476a6, `components/duke2/port/dk_shell.h`,
`rg_names.h`, `sources.cmake`; on the badge, all 32 levels by script).

**Make a patch with `git diff`, never by hand.** A hunk with a wrong line count made
`patch -s` drop the hunks after it with no error: the build was green, and half of the fix was
missing (annejan/tanmatsu-quake3 324396c, NOTES.md; on the PC). After you apply a patch, compare the
result with the tree it was made from.

## The LP core in a build

An LP core program (`ulp_lp_core`) needs `ulp` and also `esp_driver_uart`
in the main component's `REQUIRES`: `ulp_lp_core_lp_uart_shared.h` includes
`driver/uart_wakeup.h`, and without it the build stops with "BUG:
component_requirements.py" (annejan/tanmatsu-night-shift `main/CMakeLists.txt`, 2589f35; a build fault, the program runs on the badge).

## `--wrap` of a C++ member function, and of `getcwd()`

- `-Wl,--wrap=_ZN8cSurface4drawEss` works with the mangled name. The
  replacement is `void __wrap__ZN8cSurface4drawEss(cSurface* self, short,
  short)` in an `extern "C"` block; reach protected members with
  `#define protected public` around the engine's header in that one port
  file. `--wrap` only catches calls from other translation units: check
  with `grep` that the function has no caller in its own file
  (annejan/tanmatsu-fodder `port/of_surface.cpp`, 5749750; on the badge).
- ESP-IDF has no working folder. An engine that calls `getcwd()` and builds
  every path from it runs unchanged with `-Wl,--wrap=getcwd` returning the
  data folder on the card (annejan/tanmatsu-fodder `port/of_tanmatsu.cpp`, 7d00e1f;
  on the badge).

## A C++ engine as a plugin in PSRAM

An engine too large for the app slot can be a plugin on the card that a
small loader app reads into PSRAM: OpenRCT2 is 5.2 MB on the card, loads in
0.7 s, and the app is 14 AppFS pages (annejan/tanmatsu-rct
`components/openrct2/plugin/plugin.ld`, `port/app/rct_plugin.c`, 2459b9e;
on the badge).

- **Exceptions work.** Keep `.eh_frame` and `.gcc_except_table` in the
  plugin's link script, end `.eh_frame` with a zero word, and have the
  loader call `__register_frame_info(eh_frame_start, &object)` before the
  constructors. A `std::runtime_error` thrown in the plugin was caught in
  the plugin.
- **No thread-local storage.** Remove `thread_local` at configure time, and
  make the removed word `static` inside a function: a `thread_local` buffer
  that a function returns a pointer to is an automatic variable otherwise.
  `errno` is TLS too: redirect it to a function of the app in a forced
  header that comes before the C++ headers, or the link fails on
  `TLS init function for errno` (fecaba4).
- **The ELF hash is 9 characters.** `esp_app_get_elf_sha256()` gives 9 by
  default (`CONFIG_APP_RETRIEVE_LEN_ELF_SHA`), not 64: a plugin check that
  compares the whole hash refuses every plugin. Compare `strlen()` of what
  the app got.
- **Parts of which one is needed at a time can share one address.** Descent 3's 18
  level scripts are overlays at the end of the plugin's area (`--no-check-sections`):
  96 kB for one in place of all, 1.1 MB of PSRAM less in every level. The loader reads the level's
  script in 32 to 36 ms and runs its constructors each time. Each script is in a namespace of its
  own, so the link script finds its sections by name; shared templates stay
  with the engine. Check the relocations: nothing but the script itself and
  the table of scripts may name it (annejan/tanmatsu-descent3 5df4505, `plugin/link_plugin.py`,
  `tools/overlayrefs.py`; on the badge).
- **The profiler:** run the port kit's `tools/profile_report.py` twice,
  once with `application.elf` and once with the plugin's ELF; each resolves
  its own addresses and shows the other's as `??`.

In `.gitignore`, `host/` also ignores `tools/host/`: write `/host/` for a
folder at the top (d067957). `sdkconfig*` also hides a test's own
`stub/sdkconfig.h` (`release.md`, the checklist, step 6).

A game whose quit is `exit(0)` from the game thread while another thread
still runs (OpenFodder, `Source/Fodder.cpp`): on a PC build that is
"terminate called without an active exception"; on the badge
`-Wl,--wrap=exit` goes straight to the launcher and never runs the
destructors (tanmatsu-fodder `port/of_tanmatsu.cpp` `__wrap_exit`, three
exits; on the badge).
**A library that upstream switches on for all engines, wanted by one plugin**
(`USE_LUA`, `USE_FREETYPE2` in ScummVM): configure with it on, take the
switch out of `config.mk` or `config.h`, and compile it into that plugin
only (tanmatsu-scummvm `components/scummvm/CMakeLists.txt`: `scummvm_lua`,
`freetype_plugins`; built, not run on the badge).

## A patched clone in an ignored folder builds only on your machine

If the engine is a clone with your commits on it, not a submodule, give the repository a
script that makes it: fetch each source at one commit (`git fetch --depth 1 origin
<commit>`), then `git am` the files of `patches/` with a fixed committer name and
`--committer-date-is-author-date`, so everyone gets the same commits. Make the
folder under another name and rename it last: a fetch that breaks off leaves nothing that
looks complete. Then build from a fresh clone of your repository in another folder. For
Descent 3 that found headers that came from an old CMake folder and from the PC's
`/usr/include` (annejan/tanmatsu-descent3 27824c4, `tools/getengine.sh`, NOTES.md;
PC only). For Return to Castle Wolfenstein it found a header that had been copied in by hand,
outside the folder of the patch (annejan/tanmatsu-rtcw v0.1.0,
`tools/getengine.sh`, NOTES.md; PC only).

An upstream with a history of a gigabyte is a bad submodule. Copy the files that you need with a script, and write
the commit down beside them.

## A fault found in a port made from a sibling is a fault to look for in the sibling

Descent II was made from the released Descent port, and its three faults
were in Descent 0.1.1 too, measured on the badge at 800x480: whole-file
PhysicsFS buffers (PSRAM free 8.6 MB, 14.5 MB with the 64 KB cap); colour
fonts read again each frame (menus at 4 to 6 fps, 18 to 23 with the
check); the game stack (15.7 KB left of 256 KB after the load of level 1).
Carry each fix back, as its own commit (tanmatsu-descent 0b7d2a7;
on the badge).
