# Scaffold: toolchain traps and engine statics

Part of `../scaffold.md`, which has the start of this reference and the list of its
other parts. Other file names here are in `references/`, one folder up.

## Toolchain traps on riscv32-esp-elf

Set engine options per source file with `set_source_files_properties(... COMPILE_OPTIONS ...)`. Port files keep ESP-IDF's own options. A port file that includes engine headers is built like the engine (`port_engine_srcs` in Duke3D and Shadow Warrior).

| Trap | Symptom, or the reason in the build file | Fix | Where |
|---|---|---|---|
| `int32_t` is `long`, not `int`. Old code declares with one and defines with the other. | `error: conflicting types for 'AfileGetAudio'` (System Shock, first compile) | In the prefix header: `#undef` and `#define` `__INT32_TYPE__` as `int`, `__UINT32_TYPE__` as `unsigned int`, and the same for `__INT_LEAST32_TYPE__` and `__UINT_LEAST32_TYPE__`. Both types are 32 bits and C linkage does not see the difference. | tanmatsu-duke3d: port/duke_prefix.h; tanmatsu-descent: port/dxx_prefix.h. System Shock passes `-U__INT32_TYPE__ -D__INT32_TYPE__=int` on the command line. Shadow Warrior compiles without it. |
| The same, in one file only | `uint32_t*` is `unsigned long*` and does not convert to `unsigned int*` | `-fpermissive` for that file | tanmatsu-redalert: components/vanillaconquer/CMakeLists.txt, `pk.cpp` |
| The FPU is single precision. `double` runs in software. | Duke3D's mixer and reverb work in `double` for every sample. A port for another microcontroller (pico-duke3D) measured the double mixer at 65% of the output rate, so Duke3D used float from the start. On the P4, raoulh/esp_duke measured it later: 11 ms for an 11.6 ms page at 12 or more voices, the frame rate from 20 to 2.4 fps (`audio.md`). | For those sources, or for a whole engine that checks no table of its own (`patching.md`, "A whole C++ engine in `double`"): a second prefix header that includes the libc headers first and then does `#define double float`, plus `-fsingle-precision-constant` | tanmatsu-duke3d: port/duke_audio_prefix.h |
| Misaligned 16- and 32-bit loads work in hardware. They do not trap. | A loop of misaligned 32-bit loads took about 6 cycles a step against about 4 aligned (tanmatsu-dosbox `main/jitspike.c`, 3096d67; 2026-12-12, on the badge). An emulator core that reads a guest word byte by byte pays more than that. | Turn on the core's unaligned-access switch. DOSBox's `C_UNALIGNED_MEMORY=1` made the emulation thread about 1% less busy at fixed cycles: correct, and small. | tanmatsu-dosbox: components/dosbox/CMakeLists.txt (eb16979) |
| `-Ddouble=float` on the command line | `error: both 'long' and 'float' in declaration specifiers` (libc has `long double`) | The header above, not `-D` | same |
| `sizeof(double)` written as the number 8 | Sounds on the right came out of the left speaker | Patch `+= 8` to `+= sizeof(double)`; grep the retyped sources for such numbers | tanmatsu-duke3d: CMakeLists.txt, patch of `multivoc.c` (fcb608c) |
| `double` as `float` where the engine checks its own tables | Shadow Warrior's engine builds its sine table in double precision and checks the checksum | Do not use the trick there | tanmatsu-shadowwarrior: CMakeLists.txt, comment above `engine_opts` |
| `char` is unsigned on RISC-V | The code was only ever run where `char` is signed. Tux Racer's text stood 256 units off, with signs missing, and nothing in the log said so (`symptoms/5-picture.md`) | Build the PC version once with `-funsigned-char`: what then changes depends on it. Flashback gave the same pictures and sound to the bit (annejan/tanmatsu-flashback 24fd026, NOTES.md; PC only). Use the `char` signedness that upstream's own build uses: `-fsigned-char` for x86-only code. Descent keeps upstream's `-funsigned-char`. | `-fsigned-char`: Red Alert, System Shock, Duke3D, Shadow Warrior. `-funsigned-char`: tanmatsu-descent: components/dxx/CMakeLists.txt |
| GCC 14 and later make implicit declarations and int/pointer mixes errors in C | Compile errors in code that desktop compilers still accept | `-fpermissive` for C sources only | tanmatsu-duke3d, tanmatsu-shockolate |
| C23 no longer takes the code's own `true` and `false` or its old-style declarations | Reason in the build file | `-std=gnu17` | tanmatsu-duke3d, tanmatsu-shadowwarrior |
| Variables are defined in headers | Reason in the build file | `-fcommon` | same |
| The engine reads a float as an int and counts on pointer arithmetic that wraps past buffer ends | Reason in the build file | `-fno-strict-aliasing -fwrapv-pointer -fno-aggressive-loop-optimizations` | same |
| A `-D` rename of a libc function | `'fgetc' has not been declared in '::'` in `<cstdio>` | Limit it to C: `$<$<COMPILE_LANGUAGE:C>:...>` | tanmatsu-shockolate: components/shockolate/CMakeLists.txt (4997e4c) |
| The engine throws and catches C++ exceptions | ESP-IDF builds without them by default. `-fexceptions` on the component is not enough: it compiles and links, but every `throw` is then an `abort()`, though the code has a `catch` | `CONFIG_COMPILER_CXX_EXCEPTIONS=y`. Search a C++ engine for `throw` before the first build, and test a lost life and a second level: some engines throw for normal events | tanmatsu-descent: sdkconfigs/tanmatsu; ESP-IDF v6.0.2 `components/cxx/CMakeLists.txt`, `cxx_exception_stubs.cpp`; the fault and the cure seen on the badge |
| The toolchain's libstdc++ has no atomic lock policy, so every `shared_ptr` makes a mutex | Internal RAM runs out with thousands of `shared_ptr`s, then a crash in a destructor (`symptoms/3-crash-at-load.md`) | `$<$<COMPILE_LANGUAGE:CXX>:-D_GLIBCXX_HAVE_ATOMIC_LOCK_POLICY>` for the component | tanmatsu-xcom NOTES.md, builds 1 and 2 |
| `long double` is 128-bit soft float on riscv32 (80 bits on x86) | x86emu, under BRender's asm-to-C rasterisers, keeps the x87 stack in `long double`: an `__addtf3` or `__multf3` call for every stack operation of every triangle set-up | A patched copy of the header with `double` (the code sets 53-bit precision, so the results stay the same). Check: `riscv32-esp-elf-nm application.elf \| grep tf3` shows nothing | tanmatsu-dethrace: components/dethrace/CMakeLists.txt, the `x86emu.h` patch (4b1236d); `docs/engine-speed.md`, technique 1 |
| There is no `__int128` on a 32-bit processor | The engine's exact x87 arithmetic uses it. A 32-bit PC build finds this on the first day | A small class with its operators, compared with the compiler's own type on 2,000,000 random cases | annejan/tanmatsu-dune2000 v0.1.0, `port/d2k_wide.h`, `tools/test-wide.sh` (PC only) |
| x87 code converts to fixed point with a magic number: add 1.5 x 2^E, store as double, read the low word. In `float` the sum loses those bits | The x87 stack moved to `float` for speed | Keep the trick exact: mark the slot with the magic number instead of adding it, and build the stored bits from the float at the store. Any other operation on a marked slot does the real add and counts a "slow add"; on the host a race must count 0 | tanmatsu-dethrace: components/dethrace/port/dr_x87.h (4b1236d). On the badge: set-up 21% to 15% of a race |
| The C library's headers declare what `libc.a` lacks (ESP-IDF 6.0.2, picolibc) | `glob()`, `globfree()` and `ftime()` compile and do not link, and `GLOB_ABORTED` is called `GLOB_ABEND`. `u_int8_t` and its family are unknown: `<stdlib.h>` does not bring in `<sys/types.h>` as glibc's does. `chdir()` always fails. `access()` is missing only in a link without ESP-IDF's vfs | `<sys/types.h>` in the forced header; own `glob()` and `ftime()` | annejan/tanmatsu-forsaken c742672, `components/forsaken/port/libc.c`; build only |
| `funopen()` takes newlib's callbacks, not picolibc's | ESP-IDF's `stdio.h` puts its own declaration in place of picolibc's (`CONFIG_LIBC_PICOLIBC_NEWLIB_COMPATIBILITY`, on by default): `int (*)(void*, char*, int)` to read, not `_ssize_t (*)(void*, void*, size_t)` | Write the callbacks in that form. Or use `fopencookie()`, which the same header and glibc both have: one set of callbacks for the badge and the PC | ESP-IDF v6.0.2 `components/esp_libc/platform_include/stdio.h`; read in the code |

Warnings: `-w` for upstream sources only. Upstream code is not the port's to fix, and the port's own files keep their warnings.

Optimisation: `-O2` for the component, and `CONFIG_COMPILER_OPTIMIZATION_PERF=y` for ESP-IDF. Close to the 50-page limit, use `-O2` only for the files a profile names: on OpenXcom's Engine, Globe and Map files it cost 203 KB over `-Os`, and the debug build fit its 3200K `ota_0` only at `-Os` everywhere (tanmatsu-xcom build logs 1 and 2). Its release build takes `-O2` for 32 hot files (the yaml-cpp parser, battlescape AI, line of sight, pathfinding and sprites, the surface code), about 107 KB, leaving 4% of the slot: rulesets load in 18 s instead of 22, and the playtester called it "extremely playable" (on the badge). Pick the files by measuring each one's `-O2` size cost with the release compile commands (tanmatsu-xcom `components/openxcom/CMakeLists.txt:148-150`, `fast_srcs`, eef2a8d; NOTES.md, release build R1, 6ca9ded). `-Os` for the whole engine made System Shock 92 KB smaller (1,630,960 to 1,538,768 bytes) and was reverted for speed. `-Os` on files that never run in play is the size tool that held (see "Partition table and size"). Keep an upstream per-file exception: Duke3D builds `premap.c` with `-O0`, as upstream's build does. What it is worth, from others: esp_duke moved its engine from ESP-IDF's default `-Og` to `-O2` and went from 28.5 to 35.5 fps, 65 KB smaller (raoulh/esp_duke `docs/done/T7.4-reglages-compilo.md:23-33`, 9666751). It measured `-O3` on two files at 6% more and held it back until it could check the output, then took it once a per-frame CRC of the framebuffer was the same (raoulh/esp_duke `docs/done/T7.4-reglages-compilo.md`, `docs/done/T7.6-rasterizer-optim.md`; the CRC check is in `diagnostics.md`). At `-Os`, GCC would not inline SynthEngine's `static inline` span functions, 28,000 calls a frame; `-O2` took a flat fill from 22.0 to 19.4 ms. `ceilf` and `floorf` stayed library calls even at `-O2`, 57,000 a frame; inline integer versions took it on to 13.4 ms (nullislandspace/tanmatsu-synthminer-grace `claudeplans/synthminer.md:3730-3744`, F-39). Grep the renderer's hot loops for `floor`, `ceil` and `round`.

`-O3` can make a hot loop slower: it made 49 KB of the triangle loop of Quake III's software rasteriser, three times the L1 instruction cache. `-O2` with the set-up in a separate function: 19 KB (annejan/tanmatsu-quake3 `components/softgl/CMakeLists.txt`; on the badge).

More, from others:

- **ESP-IDF builds every file with `-fno-jump-tables -fno-tree-switch-conversion`**
  (top-level `CMakeLists.txt:294-300`), so a big `switch` becomes a chain of
  compares. The Windows 95 port turns jump tables back on for its hot
  interpreter files only (winitboonkliang/windows95-esp32p4
  `esp/main/CMakeLists.txt:51-60`; gain not measured alone). Candidates in a
  game: a script interpreter (Build's CON, SCUMM), a big opcode or state
  `switch`. Not for code that runs with the cache off.
- **`-O` changes floating-point results** where GCC fuses `a*b+c` into one
  `fmadd`. Portals keeps every file its replays run at `-Os` so recordings
  play the same (annejan/tanmatsu-portals-grace `CMakeLists.txt:125-135`).
  An engine with float-based demo playback needs the same care when the
  component goes to `-O2` or `-O3`: compare a recorded demo before and after.
  The same fusing makes a host test blind: GCC's default
  `-ffp-contract=fast` makes `fmadd.s` on the P4, and x86-64 has no fused
  multiply-add without FMA flags, so a bit-exact test on the PC does not
  test the badge's arithmetic. Build every file whose results the host
  checks with `-ffp-contract=off`: 0.7% in tanmatsu-dethrace's rasterisers
  (`components/dethrace/CMakeLists.txt`, the pentprim sources and
  `dr_sqrt.c`, c8ebf07 and 851cad8; `docs/engine-speed.md`, technique 9).
- **ESP-IDF builds C++ without RTTI by default** (`CONFIG_COMPILER_CXX_RTTI`), so
  `dynamic_cast` to a derived class does not compile. Where the port only asks
  which state the game is in, a virtual `getKind()` and a `static_cast` do
  (annejan/tanmatsu-glest ffd9712, `components/glest/replace/program.h`, `app.cpp`; badge build).
  To keep an engine's `dynamic_cast`, set `CONFIG_COMPILER_CXX_RTTI=y` for the
  whole app. `-frtti` on the component alone compiles, but the app still links
  the libstdc++ built without RTTI, and the link then misses type information,
  that of the exceptions too (annejan/tanmatsu-blakestone,
  `sdkconfigs/tanmatsu`; build only).
- **newlib's `math.h` declares a function `infinity()`.** An old engine with a
  constant of that name does not compile. Rename it in a header that comes
  after the system's: `#define infinity glest_infinity` (annejan/tanmatsu-glest ffd9712,
  `components/glest/port/gp_prefix.h`; badge build).
- **Without C++ exceptions, `new (std::nothrow)` aborts instead of returning
  NULL**: libstdc++'s nothrow form calls the throwing one inside a `try`.
  esp-gbx replaces the four nothrow `operator new` overloads with `malloc`
  and `memalign` (zhing2006/esp-gbx `components/platform/src/esp/platform.cpp:181-197`).
  An engine that checks for NULL to degrade gracefully needs that, or
  exceptions on.
- **Hot code runs faster from PSRAM than from flash.** A code line of 128
  bytes that is not in the L2 cache costs 1305 cycles from flash (80 MHz)
  and 187 from PSRAM. With 334 functions (220 KB, about 95% of the time in
  the app's own code) in PSRAM, Half-Life's `c2a1` went from 13.2 to 15.1
  fps standing still, one run each (annejan/tanmatsu-halflife NOTES.md,
  builds 69 and 70). GTA 3 moved all of its engine's code and constants:
  7.0 to 8.2 fps (annejan/tanmatsu-gta, engine 3f14932b). Both on the
  badge. The method:
  - Link the functions to run from an aligned array in PSRAM, and after the
    link move their bytes to a constant array in flash (`hot/fill_image.py`):
    the launcher's bootloader does not load a segment to PSRAM.
  - Copy them in the app's first constructor, then call `esp_cache_msync()`
    twice: data cache to memory, and invalidate the instruction cache
    (`components/xash3d/port/hl_hot.c`). Put the constructor in
    `.init_array.00010` by hand. The C++ library's own constructors have
    priority 90, before `constructor(101)`, and GTA 3 died before `app_main`:
    the linker had taken an inline function that `cin`'s constructor calls
    from the engine's objects. Check the `_ZTV*` tables in flash for PSRAM
    addresses (tanmatsu-gta `main/psram_code/psram_code.c`, build 15).
  - Place the output section before `.flash.text`: with
    `--enable-non-contiguous-regions` the first match gets the input section.
  - Leave the C library's `mem*` and `str*` in flash. ESP-IDF calls them
    before the copy.
  - It costs the size of the code in PSRAM. Choose the functions from a
    profile of the badge. Add those that run in most pictures, although a
    profile shows little time for each: such code comes from flash again
    every picture (annejan/tanmatsu-eliteforce v0.1.0, `tools/calls.sh`,
    `tools/add-functions.py`: 404 more functions; not measured
    apart from the other changes of that build).
  - ESP-IDF v6.1.1's memory protection does not stop it on the badge: for chips before revision 3
    `cpu_region_protect.c` has no entry for PSRAM (without `CONFIG_SPIRAM_XIP_FROM_PSRAM`), and Aliens versus Predator
    plays that way with 1,031 KB of code (NOTES.md, not published; on the badge). For revision 3 the same file can make the
    heap in PSRAM read and write only (from the source).
- **Code that runs from PSRAM must not hold anything that `--wrap`ped
  file calls use.** ESP-IDF opens the console with `open()` before the
  first constructor, so before the copy to PSRAM: the app dies with an
  illegal instruction before `app_main`, and only the first second of the
  console shows it. Keep the file layer in flash. A second case of the
  method: Blood (Build engine), 266 functions and 273 KB in PSRAM, 30.8 to
  36.4 fps in its slowest scene, one run each and together with one yield
  a picture less (annejan/tanmatsu-blood `tools/hot_functions.py`, dcd8786, and
  NOTES.md runs 4 and 6; on the badge).
- **Do not use `CONFIG_SPIRAM_XIP_FROM_PSRAM` in an AppFS app.** It copies
  the image from one contiguous range of physical flash
  (`esp_psram/xip_impl/mmu_psram_flash_v2.c`, `s_do_load_from_flash()`), and
  AppFS spreads an app over loose 64 KB pages (read in the code by the GTA 3
  port, not tried). Espressif's Quake uses it as a whole-flash app;
  alexkid77's Quake 2 turned it off; neither measured. The BasiliskII
  emulator copied 500-710 KB of generated code to PSRAM for 4.6% more
  (amcchord/M5Tab-Macintosh `EMULATOR_PERFORMANCE.md:322`). Shrinking the L2
  cache does not give a big function room in IRAM: the link still failed
  for a 135 KB function (winitboonkliang/windows95-esp32p4 `README.md:371-375`).
- **`int32_t` is `long` here, not `int`.** Code that mixes them builds on
  the host and fails in the cross build: a type declared as both,
  `std::clamp(int32_t, 0, 255)`, a template specialised for `int32_t` and
  called with `int` (a link error). A host build "without Boost" can also
  still find Boost in `/usr/include`; grep the `.inl` files too
  (annejan/tanmatsu-gta, engine/openrw 4a12fdf4; build only).
  Worse is a template with a general version: it takes the `int` call with
  no warning. Unreal's script numbers came out as 0, with a caught exception
  in each frame: 960 ms a frame, and 278 with the `int` versions added. Put a
  `static_assert` in the general version that refuses number types
  (annejan/tanmatsu-unreal, engine `VM/ExpressionValue.h`, e8cb21c3;
  on the badge).
  A virtual method is a third case: one declared with `int` does not override
  one declared with `int32_t`, so the class stays abstract. On a PC it
  compiles (REminiscence's `file.cpp`; annejan/tanmatsu-flashback f6a9a15,
  `sources.cmake`; build only).
  `MIN(int, int32_t)` as a template finds no type: write `MIN<int>()`. With `-fpermissive` for the pointers, give
  `-fno-strict-aliasing` too, since `int` and `long` are two types. picolibc has no `__BYTE_ORDER`: define it from
  `BYTE_ORDER` in `<endian.h>` (tanmatsu-heartofdarkness 925cd25, `sources.cmake`, `port/hd_engine.h`, not published; on
  the badge).
- **`thread_local` in code that a static constructor reaches resets the
  P4 at start**: constructors run before FreeRTOS has tasks and their
  thread-local storage (annejan/tanmatsu-unreal, engine `UObject.h`,
  `TryCast()`; version 35, on the badge).
- **All thread-local data of the app is copied onto the stack of every new
  task**, also the 1 KB `ipc` tasks that are made before `app_main`.
  fheroes2 had 2896 bytes of it (`thread_local std::random_device` is 2500):
  it overwrote the heap, and the badge went back to the launcher on an
  `assert` in `esp_ipc_init` with no log line. With a `static` device, 384
  bytes, it boots. Check after the first link:
  `readelf -S app.elf | grep -E 'tdata|tbss'`, and keep it at a few hundred
  bytes (annejan/tanmatsu-homm2 `components/fheroes2/CMakeLists.txt`, the
  `engine/rand.cpp` patch, and NOTES.md, builds 1 to 4, 60f3cd6;
  on the badge).
- **The P4's vector instructions (PIE), on chip revision 1.x.**
  `esp.vmul.u16` gives 65535 when the product does not fit, where the
  manual for newer chips lets you think it wraps: mask before you multiply,
  and let a simulator try both ways (`tools/rvsim`, `RVSIM_SATURATE`).
  `std::vector` and `malloc` in PSRAM give multiples of 4, and vector code
  that tests the alignment and falls back to the plain loop does so without
  a word: log which loop runs. Cycles, with all data in the first cache:
  nearly every instruction 1; a load or `vmul` whose result the next one
  needs 2; a taken branch 3; 16 textured, lit pixels 296
  (annejan/tanmatsu-unreal `tools/ue_bench.cpp`, and `badge/SimdRow.S` on its
  branch `surrealengine`;
  on the badge).
- **Every PIE instruction, what it does and its limits:** the `tanmatsu` skill's
  `references/pie-simd.md`, with the opcodes in `pie-simd-encodings.md`.
- **PIE code is for one chip version.** The badge has revision 1.x and needs
  `_xespv2p1` in `-march`; chips from revision 3.0 need `_xespv2p2`. The same
  instruction has another encoding in each: `esp.vadd.s16 q0,q1,q2` is
  `2a84065f` and `2a87231b` (GNU assembler 2.45 of esp-15.2.0_20251204). So a
  binary, or an opcode written as a number, does not go from one to the other.
- **No hardware loop (`esp.lp.setup`) on the badge's chip.** Espressif says that
  below revision 3.0 a loop of fewer than 6 instructions, or one that ends on a
  PIE or FPU instruction, can run a wrong number of times, that the counter has
  12 bits, and that interrupts are a third problem. Its library uses `addi` and
  `bnez` there (espressif/esp-dl b6536f00). On the badge a loop that ended in an
  FPU instruction lost a round in 7 to 27 of 300 long loops with interrupts on,
  one that ended in a PIE instruction lost one the first time, and a count of
  5000 ran 904 times.
- **A load right after a vector store can read the old data.** Bytes 8 to 15 of
  a 16-byte store are old for the next two instructions: on the badge 20,000
  times out of 20,000, in internal RAM and in PSRAM (data in the cache). It hits
  normal loads and small vector loads (`vldbc.32`, `vld.h.64`), not a full
  16-byte load. Put `fence rw, rw` between them, or take the value out of the
  register with `esp.movi.32.a`.
- **A vector loop that is 6 times faster is not a faster frame.** PonyCamp's light pass in PIE gave 32.57 to 32.44 ms: `symptoms/dead-ends.md`, the PIE row.
- **PIE has no gather: it cannot load from a table for each lane.** A texture map or a palette lookup for each pixel gains nothing from it: the two hot loops of a tunnel, 42% of the heaviest scene, stayed in C (annejan/badger-repl `src/space.c`, `blocks()` and `put()`, 865731d; from the profile on the badge). Arithmetic on runs of neighbouring pixels does gain: PonyCamp's copy of a tile with a glow added took 2.0 to 2.1 ms a core in C and 1.7 ms in PIE, 8 pixels at a time, against 1.61 ms with no glow. That copy compares itself with C in 16000 random pixels at start and C draws if one differs; round each part down on its own in both, or the two are a step apart (annejan/ponycamp-demo-2027 `src/stage.c`, `stage_glow_test()`, e1e52d9; on the badge). Return to Castle Wolfenstein does so for each loop with instructions that the port had not used before: one line in the log says if the vectors are on, so a wrong guess about an instruction cannot spoil the first run (annejan/tanmatsu-rtcw v0.1.0, `sgl_vec_light_test()` in `components/softgl/vec_test.c`; both passed on the badge). Such a test says nothing about a load beside it: see the bullet on DMA below.
- **PIE pays where the pixel is arithmetic only.** Unbroken's line has distance, clamp, multiply and maximum, 8 pixels at a time, with no texel fetch. Cover above colour in one 16-bit word makes `esp.vmax.u16` a blend that needs no order. The vectors gave the C code's result in 256,000 random pixels. After them the set-up was the cost, with 1 to 3 vectors a column: `symptoms/6-slow.md`, "many short segments" (annejan/tanmatsu-unbroken 93b41ee, `src/line.c`, `FULL` and `BARE`; on the badge; the gain of the vectors was not measured apart).
- **Do not store a vector and load it again a few instructions later while a DMA copies.** Masagin carried
  a running sum from one block of eight to the next through memory (`esp.vst.128.ip`, then
  `esp.vldbc.16.ip` three instructions later), and a person saw lines across the picture that neither the
  PC nor the simulator drew: 134 of 94,128 rows wrong beside the DMA, 0 of 112,608 without it. With the sum
  kept in a register: 0 of 94,752, at the same speed. The cause inside the chip is not known; a fence was not
  tried. So test vector code under load, on both cores with the DMA running: a start-up test of a
  millisecond on one core had said "0 differ". The panel's own buffer, kept at the bad second, showed that
  the error ran to the end of a row, and so named the sum (annejan/tanmatsu-masagin ba432e5, `main/vec.h`,
  `SUM_OF_8`, `draw_test()` in `main/draw.c`, NOTES.md; on the badge).
- **PIE from C, without an assembly file.** Inline assembly works with
  GCC 15 and the default `-march` of ESP-IDF 6. The instructions take
  addresses in x8 to x15, which is constraint `"cr"`, and in x24 to x31,
  for which GCC has no constraint. q0 to q7 belong to no
  compiler, so each function is one block of assembly. RGB565 times a light
  for 8 pixels: 6 cycles a pixel, C 29. Keep a twin in C (the PC build draws
  with it) and compare the two on the badge. Do not fill that test with
  `esp_random()`: it waits 14 us for each word (annejan/tanmatsu-quake3
  `components/softgl/raster_vec.h`, `vec_test.c`, 6cef1c7; build 15, with
  unfiltered smoke: 16.2 to 17.3 fps in the demo; on the badge).
- **`__builtin_ctz` is a library call** (`__ctzsi2`) on the P4: the core has
  no instruction for it (GCC 15.2, `rv32imafc`). Work out a texture's shift
  once, not for each row (tanmatsu-gta, build 11; build only).
- **With `-D_GLIBCXX_HAVE_ATOMIC_LOCK_POLICY`, keep `std::filesystem`
  directory walks in one file built without it** (`-U`). The iterators hold
  a `__shared_ptr` made inside libstdc++ with the mutex policy
  (`bits/fs_dir.h:471,586`), whose counts sit one word further; inlined
  copies then change the wrong word. Check with `nm` that no other object
  has `_Lock_policy)1` (annejan/tanmatsu-gta `rwcore/platform/DirectoryList.cpp`;
  read from the headers). Seen on the badge since: fheroes2
  with the define crashed at its first folder listing, `Load access fault`
  in `xQueueSemaphoreTake` from `pthread_mutex_destroy` (annejan/tanmatsu-homm2
  NOTES.md, build 4, 60f3cd6).

- **`esp_pthread_set_cfg()` is stored for the calling task only** (a thread-specific key, ESP-IDF v6.0.2
  `components/pthread/pthread.c`, `esp_pthread_set_cfg()`): call it in the
  task that creates the `std::thread`, not in `app_main` (annejan/tanmatsu-homm2
  `components/fheroes2/port/fh_tanmatsu.cpp`, `gameTask()`;
  read from the source, not seen to fail on the badge).
- **`int*` passed for `int32_t*` is an error from GCC 14 on riscv32**, where
  `int32_t` is `long`. 1oom's `menu_make_enum()` calls do it:
  `-Wno-incompatible-pointer-types` for the engine's files only
  (annejan/tanmatsu-moo `components/oom/CMakeLists.txt`, 209747b).
- **An include directory in the build folder cannot go in
  `idf_component_register(PRIV_INCLUDE_DIRS)`**: it must exist at configure
  time. Add it after the register call with `file(MAKE_DIRECTORY)` and
  `target_include_directories(${COMPONENT_LIB} PRIVATE ...)` (annejan/tanmatsu-moo
  `components/oom/CMakeLists.txt`, 209747b).

## Engine statics in PSRAM

Move the engine's `.bss` and `COMMON` to PSRAM with a linker fragment. Reason: the engines keep their state in static arrays (about 750 KB in Red Alert, 3 MB in Duke3D, 5 MB in Shadow Warrior) and internal RAM cannot hold that. Without the fragment Red Alert's first link failed: `Total discarded sections size is 694175 bytes`, and the linker crashed.

```
[scheme:duke3d_extram_bss]
entries:
    bss -> extern_ram
    common -> extern_ram

[mapping:duke3d]
archive: libduke3d.a
entries:
    if ESP_ALLOW_BSS_SEG_EXTERNAL_MEMORY = y:
        * (duke3d_extram_bss)
        audio (default)
        display (default)
```

- **Bring your own scheme.** ESP-IDF's `extram_bss` scheme is defined in `components/esp_wifi/linker.lf`. A component mapping that names it only works when Wi-Fi is in the build (tanmatsu-redalert: components/vanillaconquer/linker.lf, 7c39908).
- **Register it**: `LDFRAGMENTS linker.lf` in `idf_component_register`, and `CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY=y`.
- **List the port's own files as `(default)`.** The `*` line also takes the port layer in the same archive. Descent's fragment had moved the audio task's output block to PSRAM against the comment in `audio.c`; a reader from another session found it, no symptom was seen (tanmatsu-descent: components/dxx/linker.lf, 468a499). Keep internal: the audio block, the display state, input, log and crash state. Full lists: tanmatsu-duke3d and tanmatsu-shadowwarrior, `linker.lf`.
- **`<file> (noflash_text)` moves the code only.** That scheme has one line, `text -> iram0_text`. The file's `.bss` then follows the archive's `*` line, so to PSRAM, without a message. For a file whose code and data must both be internal, write a scheme of your own with `text -> iram0_text`, `bss -> dram0_bss` and `common -> dram0_bss`. Check with `nm`: 0x4ff... is internal, 0x48... is PSRAM (annejan/tanmatsu-blakestone a0acf89, `components/bstone/linker.lf`, `bs_fast`; ESP-IDF v6.0.2 `components/esp_system/app.lf:45`; build only).
- **An entry names one source file without its ending**: `audio` is `port/audio.c`, not `port/sw_audio.c`. ldgen matches the entry as `<name>.*.o`, `<name>.o`, `<name>.*.obj` or `<name>.obj` (ESP-IDF v6.0.2 `tools/ldgen/ldgen/entity.py:194-197`), so an object that the build makes itself, such as tanmatsu-dethrace's renamed `c1_work.c.obj`, is listed as `c1_work` (`components/dethrace/linker.lf`, 4a584ac).
- **The published fragments of tanmatsu-redalert and tanmatsu-shockolate have no exceptions.** Do not copy those two.
- **A `[sections]` entry takes no wildcard inside a name**, only a trailing `+`, which matches the name and `name.*`; a symbol entry with a dot in it (GCC's `.isra.0` and `.part.0` clones) does not parse. For C++ templates and those clones, list the exact section names from `objdump -h` (ESP-IDF 6.0.2 `tools/ldgen/ldgen/fragments.py`; tanmatsu-themehospital `components/opl/linker.lf`).
- **A fragment cannot move data with start values.** Shadow Warrior moves 176,875 bytes (about 173 KiB) of initialised tables with a compiler launcher (tanmatsu-shadowwarrior: components/shadowwarrior/tools/data_image_cc.py). When the feature is not needed, leave the file out and link stubs: DOSBox Pure's DOS keyboard layouts and codepages are 103,246 bytes of tables with start values (`src/dos/dos_keyboard_layout_data.h`, `dos_codepages.h`, both included only by `dos_keyboard_layout.cpp`; libretro/dosbox-pure e39497e), and the badge has one US keyboard, so tanmatsu-dosbox filters out `dos_keyboard_layout.cpp` and its stubs keep the US layout and codepage 437 (tanmatsu-dosbox `components/dosbox/CMakeLists.txt`, `port/dbp_stubs.cpp`, 9e6af7c).

- **One start value puts a whole struct in `.data`.** Julius' `} data = {.current_climate = -1};` in `core/image.c` is 668,700 bytes of internal RAM for one field. Patch the start value out and set the field in the init function; the struct is then `.bss` and the fragment can move it (annejan/tanmatsu-julius `components/julius/patch_engine.py`, the `core/image.c` patches, 739913e).

## Linking traps

- **`WHOLE_ARCHIVE` for the component of every C++ engine, from the first build.** ESP-IDF links a component as an
  archive, and the linker takes from an archive only the files that somebody names. A file that does nothing but enter
  itself in a list, in a static constructor, is left out without a word: a loader, a table, a class or a command then
  "does not exist". Aliens versus Predator lost 22 of 119 constructors in its first badge build, with all its loaders of
  pictures; POSTAL lost 18 of 171 files, four of them with constructors, and no level started (both on the badge). A PC
  build that links the object files has them all.
  - Write `WHOLE_ARCHIVE` in `idf_component_register()`. With it POSTAL's levels play on the badge.
  - Check after each link: compare the constructors (`.init_array`) of the library with those of the program, or the
    list of `ar t` with the map file.
  - Link the PC build from an archive as well, with `--whole-archive` only when the component says `WHOLE_ARCHIVE`.
    Without it, both engines then failed on the PC as on the badge.
  - Let the engine count at its start what has entered itself, and compare with a number from the sources.

  (annejan/tanmatsu-avp v0.1.0 `tools/check-constructors.py`, `host/Makefile`, `check_loaders()` in `components/avp/port/avp_run.c`;
  annejan/tanmatsu-postal v0.1.0 `components/postal/CMakeLists.txt`, NOTES.md, "Badge run 1")
- **A float over 2^32 or below 0 cast to `uint32_t` wraps on a PC and saturates on
  the P4.** A slow sine in a demo's music moved on the PC and stood still
  on the badge. Cast to `int64_t` first (annejan/tanmatsu-decay NOTES.md, 1d6c211;
  on the badge). A float below 0 becomes 0 on the P4 and wraps on a PC, so distances and angles go wrong with no
  message. `-fsanitize=undefined` does not look for this: add `-fsanitize=float-cast-overflow` to the PC build
  (annejan/tanmatsu-postal v0.1.0, `doofus.cpp`, `dispenser.cpp`; PC only).
- **Two C++ files must not each define their own `struct Tex`.** The linker
  keeps one copy of `std::map<unsigned, Tex>` for both, and the other file
  then reads the wrong layout, with no warning. Put helper types in an
  anonymous namespace (tanmatsu-strike `scout/glshim.cpp`, `scout/soft.cpp`,
  1fd8e33, not published; PC only).
- **"`--enable-non-contiguous-regions` discards section" can mean that internal RAM is full**, and the sections it names are
  not the cause. `noflash` for a whole 6502 core did it: its one function, `m6502_run()`, is 207 KB. Look at the size of the
  object first, and move only its tables (`noflash_data`) (annejan/tanmatsu-atari8 v0.1.0, `main/linker.lf`, NOTES.md,
  "Lessons for the skill"; build only).
- **An engine's network code that nobody uses need not bring lwIP into the app.** Rename its functions for that one file
  (`lwip_socket=<x>_no_socket` and so on) and give them bodies that fail (annejan/tanmatsu-dune2000 v0.1.0,
  `components/dune2000/CMakeLists.txt`, `badge/d2k_nonet.c`; build only).
- **`CLOCK_MONOTONIC_RAW` is defined and does not work.** picolibc defines
  it, and ESP-IDF's `clock_gettime()` returns `EINVAL` for it: an engine
  that prefers it when it exists has a clock that never moves. Patch the
  engine to `CLOCK_MONOTONIC` (ESP-IDF v6.0.2
  `components/esp_libc/src/time.c`, `clock_gettime()`; annejan/tanmatsu-blood NOTES.md, d74e67e; from
  the code, no badge run).
- **`LONG_MAX was not declared`.** The toolchain's headers do not bring `<limits.h>` along as glibc's do. Include it in the
  engine's common header (annejan/tanmatsu-postal v0.1.0, `RSPiX.h`; build only).
- **Build an old engine once with `-Wreturn-local-addr -Wreturn-type`.** Both are crashes with a current GCC: it turns the
  returned address of a local array into NULL (annejan/tanmatsu-postal v0.1.0, `GetChallengeTitle()` in `game.cpp`; PC only).
- **`nanosleep()` is declared and does not exist.** `time.h` of the toolchain
  has it, so the file compiles, and only the badge's link fails (ESP-IDF 6.0.2;
  a PC build does not show it). Define it in the port with `usleep()`
  (annejan/tanmatsu-descent `components/dxx/port/dxx_tanmatsu.cpp`), or rename
  it for the one file with `-Dnanosleep=<x>_nanosleep` and wait with
  `vTaskDelay()` (annejan/tanmatsu-hocus 8fecf3f,
  `components/hocus/CMakeLists.txt`; a build fact).
- **The P4's ROM has its own miniz, and its names win.** `esp32p4.rom.ld` gives 16 miniz functions fixed addresses (`tinfl_decompress = 0x4fc000f8`, `mz_adler32`, `mz_free`, the `tdefl_*` set). A linker-script assignment overrides a bundled `miniz.c`'s own definition, so a newer miniz's `mz_inflate` calls the ROM's `tinfl` with its own state struct: Half-Life crashed in `memcpy` on its first zip read. Rename the 16 names with `-Dname=<prefix>_name` for every unit that sees `miniz.h` (+14K). DOSBox uses the ROM's `tinfl` on purpose, with no bundled miniz (annejan/tanmatsu-halflife `components/xash3d/CMakeLists.txt`, 4f9210b; build 4, on the badge).
- **A plain `add_library()` target inside an IDF component gets IDF's global defines (`ESP_PLATFORM`) and include folders**: do not add them by hand (annejan/tanmatsu-halflife `components/xash3d/CMakeLists.txt`, `xash_static_lib()`).
- **Libraries made with `ld -r` and `objcopy -G` must lose their COMDAT groups too** (`objcopy -R .group`). Otherwise the final link keeps one library's copy of an inline C++ function and drops the other's: "defined in discarded section" (the same file).
- **An engine with `-fcommon` needs `ld -d -r`.** Without `-d` its COMMON variables have no place, and ESP-IDF's link called
  1.85 MB of them "discarded" and crashed. The component with the joined object must also require the engine that it
  calls, even when the engine requires it already: otherwise the linker does not go back there (build only).
- **Link an overlay that takes the app's symbols through `--just-symbols` with `-Wl,--no-relax-gp`**, so that it reads none of the app's small data through the app's global pointer (annejan/tanmatsu-halflife `components/xash3d/overlay/link_overlay.py`).
- **Give a plugin of someone else's code names of the C library only.** `--just-symbols=<app>` offers every name of the
  app, so a call into the engine links without a word. Take the names that the module needs from `nm`, look up the archive
  of each in the app's map file, write only those of the C and C++ library, the compiler's helpers and the ROM into the
  linker script, and stop at any other. Engine and module then meet only in the tables of functions that both hand over,
  as with the original's DLLs, and both may have a `q_math` or a `Com_Printf` of their own. Elite Force's game and menus
  are two such files: 88 and 34 names, 653 and 316 KB, loaded in 111 and 25 ms; five missions and a saved game ran.
  Try it on the PC first: the app's ELF, the ROM's and the plugin at their real addresses in the simulator of
  `diagnostics.md`, "The badge's own object files", with only `malloc()` and the engine's table made by hand
  (annejan/tanmatsu-eliteforce v0.1.0, `components/modules/link_module.py`, `tools/modules/harness.c`; on the badge).
- **Take a static build's export list from `nm -D` of the host library.** Upstream's list can be incomplete: Xash3D's `filesystem/exports.txt` holds only `GetFSAPI`, and the engine then failed on `CreateInterface` (annejan/tanmatsu-halflife `tools/gen-exports.sh`, 885af27; on the badge).
- **`-D__thread=` breaks the link with the C library**: "errno: TLS definition mismatches". To take thread-local storage out of an engine, change the engine's own declarations (annejan/tanmatsu-lba2 NOTES.md, 890837b; build only).
- **With this compiler `int32_t` is `long`.** Tremor's `ogg_int32_t` must be `int` in `config_types.h`, or the decoder does not compile (annejan/tanmatsu-sc2 `components/uqm/port/config/ogg/config_types.h`; a compile error, on the PC).
- **MicroPython inside an app goes through its `ports/embed`.** Your own modules come in with `USER_C_MODULES` in the `.mk` that includes `embed.mk`: only their names are taken there, and your own build compiles their C files. `mpconfigport.h` must be in the folder where make runs. At the core feature level it also needs `MICROPY_PY_SYS_PLATFORM`, and `MICROPY_ENABLE_EXTERNAL_IMPORT` and `MICROPY_PY_IO` at 0 as long as there are no files (annejan/badger-repl `desktop/micropython_embed.mk`, `src/py/mpconfigport.h`, MicroPython 1.29.0; on the PC).
- **Sanitizers and MicroPython want opposite settings.** AddressSanitizer needs all of MicroPython built with `-DMICROPY_NLR_SETJMP=1`, or a raised error gives a false stack overflow, and `ASAN_OPTIONS=detect_stack_use_after_return=0`, or it hangs. ThreadSanitizer needs the normal jump, or it stops with "can't find longjmp buf" (annejan/badger-repl NOTES.md, 2026-12-21; on the PC).
- **MicroPython finds a module's names by a scan of its files, after it strips the comments.** A name that only C outside the scanned module files uses (`MP_QSTR_x`) must stand in real code of a scanned file. `mp_repl_continue_with_input()` wants the source without a newline at the end (annejan/badger-repl `src/py/modtime.c`, `src/repl.c`; on the badge).
- **`module.name = x` on a built-in MicroPython module goes to the module's delegation function.** Its globals are in ROM, so a store and a del come to the function of `MP_REGISTER_MODULE_DELEGATION` too: `dest[0]` is `MP_OBJ_SENTINEL` and `dest[1]` the value, or NULL for a del. A Python object that C keeps (a function, a generator) needs `MP_REGISTER_ROOT_POINTER`, or the collector frees it. There is no `RecursionError`: it is a `RuntimeError`, "maximum recursion depth exceeded" (annejan/badger-repl `src/py/modbadger.c`, `src/py/modworld.c`, `src/repl.c`, 2949688; on the PC).
- **User Python that steers a world in C on another thread.** The world only raises a flag "I want an answer" and goes on. The Python thread answers between lines and hands the answer in through the same calls as the prompt. A time limit in the VM hook (`mp_sched_keyboard_interrupt()` after 200 ms, with a flag to tell it from Ctrl-C) makes `while True: pass` harmless. Without a screen, let each picture wait for the open answers: then the tests stay the same to the byte (annejan/badger-repl `src/repl.c`, `between()`, `repl_vm_hook()`; `src/critter.c`, 2949688; on the PC).
- **A module `__getattr__` in C returns `MP_OBJ_NULL` for a name that it does not know.** It must not raise: `import` itself asks the module for `__init__` (annejan/badger-repl `src/py/modsnake.c`; on the PC).

An engine that chooses its platform by compiler macros gets none from the
ESP-IDF toolchain. uHexen2 needs `PLATFORM_UNIX=1` by hand, and
`PLATFORM_BSD=1` because lwIP's `struct sockaddr` starts with `sa_len` (a
compile-time assert in `common/net_sys.h:89` fails without it)
(annejan/tanmatsu-hexen2 `components/hexen2/CMakeLists.txt`, 9670860; a
build fact).
The toolchain defines neither `__linux__` nor `_WIN32`, and an engine's last `#else` may be old code for MSVC or none at all. Look with
`grep -rn 'defined(__linux__)'` before the first build, and add `|| defined(__riscv)` where the Linux branch is the right one.

## Replacing a libc call in an old C++ engine

All from annejan/tanmatsu-openttd a4ea5ca.

- **A macro in a forced header does not last**: `<cstdio>` has `#undef
  fopen`, and the engine may define its own. The build says nothing under
  `-w`; `nm` on the object still shows `U fopen`. Use the linker's
  `--wrap=fopen` (`components/openttd/plugin/link_plugin.py`; on the badge).
- `-Dfprintf=...` on the command line breaks `<cstdio>` (`using
  ::fprintf`). Force a second header for that one file, which includes
  `<cstdio>` first (`port/plugin/ottd_debug_prefix.h`; build only).
- **CMake removes a repeated `-include`** from `target_compile_options`
  ("cannot specify -o with -c and multiple files"). Write each as
  `"SHELL:-include path"`. A source file's `COMPILE_OPTIONS` does not take
  `SHELL:`; use its `COMPILE_FLAGS` string (build only).
- **Give a build variant its own build folder**: the change is then a link,
  not 240 compiles. A CMake `CACHE` variable keeps its old value when the
  default in the file changes; use a plain `set()` that depends on the
  option (annejan/tanmatsu-openttd 90a1792: `Makefile`; build only).
  So make a release in an empty build folder, and compare its files with the `assets` in `metadata.json`: ScummVM's old
  folder gave 25 plugins in place of 27 (tanmatsu-scummvm b172518, NOTES.md, not published; build only).
