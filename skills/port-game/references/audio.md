# Sound and music

This file covers the sound path of a port: the I2S output task, how each
engine's mixer was fed, OPL3 music through libADLMIDI, CD music from Ogg or
MP3 files, and what to ask the playtester to listen for. Read it before you
write the first line of audio code, and again when the human reports that
something sounds wrong. The base facts about the codec (BSP handle, the
disable/enable bracket around a rate change, wire format, volume mapping,
headphone jack) are in the `tanmatsu` skill, `references/conventions/audio.md`. They are not repeated here.

## Decision table

| The game's music is | Use | Copy from |
|---|---|---|
| MIDI, MUS or HMI/HMP songs written for a Sound Blaster (OPL FM) | `components/adlmidi` with the game's instrument bank, and a file player on top | tanmatsu-duke3d: `components/duke3d/port/music_tanmatsu.cpp` (engine-neutral C API) |
| The same, with a different bank for each song | The same, plus a bank lookup | tanmatsu-descent: `components/dxx/port/music_tanmatsu.cpp`, `bank_for()` |
| Notes from the engine's own sequencer (XMI) | libADLMIDI's real-time API (`adl_rt_*`, `adl_generate`), built with `ADLMIDI_SEQUENCER OFF` | tanmatsu-shockolate: top-level `CMakeLists.txt`; upstream `MusicDevice.c` is unchanged. Take the component from tanmatsu-descent |
| CD audio tracks | Ogg Vorbis files on the card, decoded with stb_vorbis | tanmatsu-shadowwarrior: `components/shadowwarrior/port/sw_cd.c` |
| MP3 files, as a store release ships them | dr_mp3 | tanmatsu-lara: `components/openlara/src/sound.h`, `struct MP3` |
| The engine's own streams through OpenAL | A small OpenAL with a software mixer | tanmatsu-redalert: `components/vanillaconquer/port/minial.cpp` |
| The engine's own streams through SDL_mixer or SDL_AudioStream | Those calls on one software mixer | tanmatsu-shockolate: `components/shockolate/port/sdl_audio.c` |
| MOD, XM, S3M or IT modules | libxmp-lite: libxmp 4.7.4 as a submodule, built with only those four loaders; `xmp_play_buffer()` in the fill callback | tanmatsu-supaplex: `components/libxmp/CMakeLists.txt`, `components/opensupaplex/port/sp_audio.c`, `fill()` |

None of the six ports played MIDI without OPL (wavetable or SoundFont). Others tried:

- **A SoundFont was too much.** TaDOOM played Doom's music with
  TinySoundFont and a 6 MB `gm.sf2` (TimGM6mb; added in 13d7157, removed
  in b8b10d9), then replaced it with an OPL2 emulator fed by the WAD's own
  GENMIDI bank, because the SoundFont "saturated the PSRAM bus on
  ESP32-P4" (nullislandspace/tanmatsu-tadoom
  `main/opl_player.c:1-9`, b8b10d9; the author's comment, no measurement).
- **Pre-rendering takes the synthesizer off the badge.** The Heroes of Jin Yong port renders
  the game's XMI songs on the PC with libADLMIDI's DOSBox OPL3, to 22050 Hz
  stereo WAV, and keeps the first 45 s of each (Octo-o-o-o/m5stack_tab5_jinyong
  `scripts/render_bgm.sh:5-19`). The game streams them in 8 KB reads.
  Mind the licence: the rendered files are derived from the game's data and
  stay on the player's card, like the rest of it.
- **Other chips.** trackmatsu plays MOD, XM and IT through libxmp, and VGM
  through libvgm built with one emulator core per chip (Gens YM2612,
  Maxim SN76496, MAME OPL2 and OPL3) (HeathenUK/trackmatsu
  `components/libvgm_wrapper/CMakeLists.txt:150-210`; 4263f25), with the
  chips' `.bss` in PSRAM (HeathenUK/trackmatsu
  `components/libvgm_wrapper/linker.lf`). No CPU figures.

## The output task

All six ports use the same `audio.c` and `audio.h`. Only the task name, the
stack size and the start volume differ, plus `AUDIO_SAMPLE_RATE` in
`audio.h`: 48000 in tanmatsu-shockolate (see "Keep the codec at 44100 Hz
unless the engine has one fixed rate"), 44100 in the others. Copy it from tanmatsu-duke3d:
`components/duke3d/port/audio.c`. The API is `audio_start(fill)`,
`audio_stop()`, `audio_set_volume(percent)` and `audio_get_volume()`. The
callback is `void fill(int16_t* samples, int frames)`, interleaved stereo.

**Rename the file if upstream has an `audio.h`.** OpenSupaplex has
`src/audio.h`. A port header of the same name on the quote include path
hides it, or the other way round. Supaplex renamed its copy to
`audio_out.c` and `audio_out.h`, with `audio_out_start()` and
`audio_out_stop()` (tanmatsu-supaplex: `components/opensupaplex/port/`).
Check upstream's file names for `display.h`, `input.h` and the others too.

- **One task pulls, the codec is the clock.** The task runs on core 1 at
  priority 10. It asks the fill callback for 512 stereo frames and blocks in
  `i2s_channel_write()` with a 100 ms timeout. There is no ring buffer and no
  timer. The game runs on core 0.
- **That timeout is in milliseconds: pass `100`, not `pdMS_TO_TICKS(100)`.**
  The argument is `uint32_t timeout_ms` and the driver calls `pdMS_TO_TICKS`
  itself (`esp_driver_i2s/i2s_common.c`, `i2s_channel_write`, ESP-IDF
  6.0.2). `pdMS_TO_TICKS(100)` is 10 at the 100 Hz tick: a wait of one tick,
  0 to 10 ms. The BSP's DMA buffer is 240 frames
  (`I2S_CHANNEL_DEFAULT_CONFIG`): it frees every 5.4 ms at 44100 Hz and
  every 10.9 ms at 22050 Hz. At 22050 Hz every block timed out: OpenDUNE
  logged 1700 `ESP_ERR_TIMEOUT` in 42 s, one for each block, and none after
  it passed milliseconds (tanmatsu-OpenDUNE, 734ec18, on the badge,
  2026-12-14; what the speaker did was not measured). Red Alert and Duke
  Nukem 3D (`port/audio.c:45`) pass `pdMS_TO_TICKS(100)` at 44100 Hz and
  drop the block when a timeout comes with nothing written; nobody has
  counted how often. `tpk_audio` of the port kit passes `100` from
  ae58c7b (not run on the badge yet). The first wait in the function is on a
  semaphore, and when that one times out the error is
  `ESP_ERR_INVALID_STATE`, "The channel is not enabled".
- **Use 512 frames, not the 256 of the base skill's examples.** That is
  11.6 ms at 44100 Hz: short enough for low latency, long enough that the
  mixer's per-call cost does not matter. Keep the count even: the music
  player doubles each synthesizer frame. `conventions/audio.md` in the `tanmatsu` skill takes 256 frames
  from the launcher, strudel and tadoom. All six game ports use 512,
  because the mixers and the OPL3 synthesizer cost a fixed amount per call.
- **Bracket the rate even at 44100 Hz**, in case the BSP default moves.
  `audio_start()` then sets the volume and turns the amplifier on.
- **Recover from a disabled channel.** On `ESP_ERR_INVALID_STATE` the task
  enables the channel and the amplifier again. It then calls `vTaskDelay(1)`,
  not `pdMS_TO_TICKS(2)`: that is 0 ticks at the 100 Hz tick rate, so the
  task would spin.
- **Start at the launcher's volume** (the owner's rule since 2026-12-31, for
  new ports and for updates): `tpk_audio_set_volume(tpk_audio_launcher_volume())`
  before `tpk_audio_start()`, from port kit 0.4.0. It gives the speaker's or
  the headphones' value for what is plugged in, 0 is silence, and without a
  value it is 100, what the launcher itself plays at. Make the first call in
  `app_main()` after `nvs_flash_init()` and `bsp_device_initialize()`, not in
  a task with its stack in PSRAM (`storage-memory.md`, "must not read or write
  flash"). On the badge it took the launcher's 70; headphones and 0 are tested
  on the PC only (annejan/tanmatsu-port-kit 46bb6d8, `tpk_audio_launcher.c`).
  Without the kit: NVS, namespace `system`, `speaker.volume` and `hp.volume`,
  a `uint8_t` of 0 to 100 (annejan/nurd-and-new-2026 `main/main.c`, 7c5f96a
  and 5eca211; on the badge).
- **A volume that the player set in the game wins**, and only that one is
  saved. A game that saves its volume unasked freezes the launcher's volume of
  that day (tanmatsu-port-kit README.md, "The volume at the start").
- **Make the game itself loud enough**, because the start volume is no longer
  yours. The first sound test of Red Alert got "audio works, it's not very
  loud" from the human: the game's default levels were set for PC speakers,
  and a gain of 2 with clamping in the mixer fixed it (tanmatsu-redalert:
  `minial.cpp`, `Mix()`, 12be5f5). The volume keys step by 5. The scale is
  linear in decibels, so 60 is about 36 dB below 100 and hardly heard: a
  microphone read -49 dBFS at 60 and -33 at 100, with the room in the first
  figure (annejan/tanmatsu-tuxracer 01cff1b, NOTES.md; on the badge).
- **None of the six ports handles the headphone jack.** None reacts to
  `BSP_INPUT_ACTION_TYPE_AUDIO_JACK`. The speaker amplifier stays on with
  headphones in, and the volume does not change for them. Add the jack
  handler from the `tanmatsu` skill, `conventions/audio.md`, or say in the README that
  the speaker stays on. If you add it, also change the recovery path:
  it turns the amplifier on again (tanmatsu-duke3d: `audio.c`,
  `audio_task_entry()`, 9bae467). trackmatsu has a copy under CC0: it reads
  the jack once at start with `bsp_input_read_action(BSP_INPUT_ACTION_TYPE_AUDIO_JACK, ...)`,
  sets the amplifier to the opposite, and switches it on each event
  (HeathenUK/trackmatsu `main/audio.c:93-102,399-416`,
  `main/ui/ui_input_handler.c:62-67`; 4263f25).
- **Start and stop on silence.** trackmatsu preloads zeros with
  `i2s_channel_preload_data()` before it enables the channel, and writes
  zeros before it disables it, so old DMA buffers do not play again
  (`main/audio.c:344-365`; 867e7d1).
- **Stop the sound before a restart to the launcher**, then wait for the
  last picture. A restart while I2S plays a block can leave the badge on a
  light-blue screen (`display.md`; tanmatsu-supaplex: `sp_tanmatsu_quit()`,
  efae91c).
- **If the mixer's mean cost comes near the block's length, use a bigger
  block.** ScummVM on the Tab5 used 2048 bytes, the six ports' block (512
  stereo frames, 11.6 ms). It went to 4096 bytes because "Queen regularly
  needs 12-17 ms on the P4 while also driving the DSI panel"
  (fiedoruk/tab5adv
  `site/releases/v0.3.0-rc3/source/tab5adv.patch:41676-41684`).
  trackmatsu's MOD player went from 512 to 1024 and then 4096 frames,
  against crackle while the UI scrolled (ac46006, bc56352). On the BSP
  channel, the DMA queue (1440 frames, about 33 ms: `tanmatsu` skill, `conventions/audio.md`) can
  cover one slow call, but not a mixer that is slower than real time on
  average.

### Keep the block in internal RAM, and check the map

The block is a static array of 2048 bytes. Its comment says "In internal
RAM". That is false when the engine's `linker.lf` sends the `.bss` of the
whole archive to PSRAM: `audio.c` is in that archive. A reader agent found
it in the map file, not by ear.

1. Add `audio (default)` to the mapping in the engine's `linker.lf`. List
   every port file whose statics are used all the time. A name stands for
   one source file without its ending (tanmatsu-shadowwarrior:
   `components/shadowwarrior/linker.lf`; tanmatsu-descent: 468a499).
2. Check after a build:
   `grep '\.bss\.block ' build/tanmatsu/application.map`. An address
   `0x4ff.....` is internal RAM. An address `0x48......` is PSRAM.

The block is in PSRAM in tanmatsu-shockolate and tanmatsu-redalert: do not
copy their `linker.lf` as it is. The cost is not measured: both ports play
sound. One session reported underruns with the block in PSRAM (seen once,
not confirmed). The fix is one line, so apply it. `DRAM_ATTR` on a static
of your own also keeps it internal (tanmatsu-shockolate: `sdl_audio.c`,
`acc` and `side`).

### Size the stack for what the fill callback calls

| Runs on the audio task | Stack | Port |
|---|---|---|
| A small mixer only | 4096 | tanmatsu-redalert |
| libADLMIDI, or stb_vorbis in a fixed arena | 12288 | descent, duke3d, shockolate, shadowwarrior |
| The engine's mixer with stb_vorbis and dr_mp3 | 16384 | tanmatsu-lara |

A static review of Lara's code, before the first hardware run, found the
stack at 6144 bytes with Vorbis set-up and `printf` on that task. It became
16384. Shadow Warrior's debug log showed 8.8 KB of the 12 KB free with an
Ogg track playing (one run). Log `uxTaskGetStackHighWaterMark()`.

**libxmp needs more than 16 KB of stack to load a module.** `set_md5sum()` in its
`load.c` (4.7.4) reads through a 16 KB buffer on the stack. On a task with 16 KB that
is a stack protection fault at the first load, and a PC run does not show it. Compile
a copy with a smaller `BUFLEN`, stop the configure when the text is not found, and
build libraries with `-Werror=frame-larger-than=4096` (annejan/tanmatsu-pinball 5bae131,
`components/libxmp/sources.cmake`; on the badge).

## Feeding the mixer

Every port ends as a pull mixer: the audio task calls one fill function.
An engine that pushes (OpenAL buffer queues, `SDL_AudioStreamPut`) gets a
shim that stores what was pushed, and the fill function reads from it.

| Port | The engine talks to | Shim | Engine mixes at | To the codec rate |
|---|---|---|---|---|
| tanmatsu-lara | its own `Sound::fill()` | none: called from the fill callback | 44100 Hz | no conversion |
| tanmatsu-redalert | OpenAL (push) | `port/minial.cpp`, `shim/al.h`, `shim/alc.h` | each buffer's own rate | per source, linear, 16.16 fixed point |
| tanmatsu-shockolate | SDL2 audio and SDL_mixer | `port/sdl_audio.c`, `mixer_fill()` | 48000 Hz, fixed in upstream | the codec runs at 48000 Hz |
| tanmatsu-descent | an SDL 1.2 audio callback | `port/sdl12_audio.c` | 11025 Hz, unsigned 8 bit | linear interpolation |
| tanmatsu-duke3d | MultiVoc on SDL 1.2 | `port/dsl_tanmatsu.c`, `port/sdl12_audio.c` | 22050 Hz, patched from 44100 | each frame doubled, linear |
| tanmatsu-shadowwarrior | jfaudiolib MultiVoc | `port/sw_audio.c`, under the name of the SDL driver | 22050 Hz, patched from 44100 | each frame doubled, linear |
| tanmatsu-keen | SDL2 `Mix_*` (Commander Genius) | `port/sdl2_mixer.c` | 22050 Hz mono, reported by `Mix_QuerySpec()` whatever the engine asked | each frame doubled to stereo, linear |

- **Keep the codec at 44100 Hz unless the engine has one fixed rate.**
  Shockolate hard-codes 48000 Hz in its sound and music code, so that port
  sets the codec to 48000 Hz and converts nothing. The others convert in
  the shim.
- **Halve the engine's mix rate when its samples are 22 kHz or less.** Duke
  Nukem 3D and Shadow Warrior mix at 22050 Hz and the shim doubles each
  frame. That halves the mixer's work (tanmatsu-duke3d:
  `components/duke3d/CMakeLists.txt`, the `MixRate` patch of `config.c`).
  An engine that renders its sounds to PCM at load, in the mix format, also
  needs a quarter of the memory at 22050 Hz mono: Commander Genius renders
  every AdLib effect at the rate and channels of the audio spec, more than
  13 MB of PSRAM for Keen 5 at 44100 Hz stereo
  (`GsKit/base/audio/CAudioResources.cpp:58-66`). An own `Mix_*` that
  reports 22050 Hz mono from `Mix_QuerySpec()` makes the engine adopt it,
  with no patch (tanmatsu-keen `components/commandergenius/port/sdl2_mixer.c:7-19`,
  `widen()`, 9364174; NOTES.md build 3; on the badge).
- **To move a mixer to the other core without a race, split it.** The game's
  thread moves every sound on, as before, and notes the pieces (pointer, start,
  length, volumes); the other core only adds them up. Copy the pieces of streams,
  and finish before samples are freed. What the game asks ("is it still playing")
  then depends on no timing: Descent 3's state and sound were equal by hash
  (annejan/tanmatsu-descent3 5be7e6b, `patches/0045-*`, `d3_mix.cpp`; PC only.
  It also ran on the badge, where the sound went to no speaker).
- **Never let a "sound finished" callback run game code on the audio
  task.** The engine calls it from inside the mixer. In Tomb Raider it
  would start the next music track: a whole-file SD read under the mixer
  lock. Park the value and handle it on the game task. Lara uses one atomic
  slot (tanmatsu-lara: `main/openlara_tanmatsu.cpp`, `sound_finished()`).
  esp_duke saw the visible form of this: Duke3D's `TestCallBack`
  (`components/chocolate_duke3D/Game/src/sounds.c:605`) reads `sprite[]`
  and writes `hittype[]` from the mixer, and with the audio pump on the
  other core sprites and walls flickered. It pinned the pump to the game
  core at a higher priority; the author notes that this only makes the
  race harmless (raoulh/esp_duke
  `docs/done/T5.2-esp-dsl.md:30,34`, 57b5cd1). TaDOOM's mixer only clears a
  channel's pointer and leaves the unlock of the sound lump to the game
  thread, because PrBoom's zone allocator is not thread-safe
  (nullislandspace/tanmatsu-tadoom `main/i_sound_tanmatsu.c:87-112`,
  236d776).
  Shadow Warrior wraps `FX_SetCallBack` and uses a ring of 512
  (tanmatsu-shadowwarrior: `sw_audio.c`, `sound_done()`). Duke3D takes the
  audio lock around the game's counters (fcb608c).
- **A pushed stream must survive a stall.** Red Alert streams speech
  through two OpenAL buffers and takes `AL_STOPPED` as the end. An SD read
  stalled the game loop, the source ran dry, and the human heard a sentence
  cut off in the middle. A streamed source now plays up to 0.5 s of silence
  before it stops (tanmatsu-redalert: `minial.cpp`, `STARVE_FRAMES`,
  43da492).
- **Replace `double` in the mixer, and then look for its size written as a
  number.** The P4's FPU is single precision. Duke3D builds the mixer
  sources with a prefix header that includes the C library headers first
  and then has `#define double float`, plus `-fsingle-precision-constant`
  (tanmatsu-duke3d: `port/duke_audio_prefix.h`). The mixer stepped to the
  right channel with `+= 8`, so the right channel of every sound went into
  the left. A code review found it after the first hardware run; the human
  had not reported it (fcb608c). Do not do this to an engine that checks
  its own tables: Shadow Warrior's checks the checksum of a sine table that
  it makes in double precision, so that port did not use the trick at all.
  Where nothing is checked, a whole engine can go to `float`
  (`scaffold/patching.md`, "A whole C++ engine in `double`"). What `double`
  costs was measured on the P4 by esp_duke:
  with 12 or more voices, one 11.6 ms page of Duke3D's mixer took 11 ms,
  and the frame rate fell from 20 to 2.4 fps. A float rewrite of the mixer
  took 1.2 ms a page, 13 to 15 times faster, with an error under 0.1 LSB
  (raoulh/esp_duke `docs/done/T5.2-esp-dsl.md:31`; a rewrite, not the
  `#define`).
- **For an OpenAL engine, build upstream's backend unchanged on
  `minial.cpp`** and check which calls it uses. The file has 64 buffers, 16
  sources and 8 queued buffers for each source, with the data in PSRAM.
- **Mix at the rate the engine resamples to, and double in the driver.**
  Quake II resamples every sound to the mixing rate when it loads it
  (`client/snd_mem.c`, `ResampleSfx`): at 44100 Hz the sounds take twice
  the memory and the mixer twice the work. tanmatsu-quake2 mixes at
  22050 Hz and doubles the frames for the codec
  (annejan/tanmatsu-quake2 `components/quake2/port/q2_snd.c`; from the
  code).
- **The part of a Quake-family mixer that can go to another core is the
  part after the channels**: room effect, gain and the copy to the ring. The
  channel loop needs the sounds, the entities and the game's state.
  Half-Life splits `S_PaintChannels` there, with a second set of mixing
  buffers (16 KB more PSRAM). The task takes no lock; the engine waits for
  it before the room's settings change and before the sound is cleared or
  shut down. The gain is small: 1.7% standing still, less than the spread
  while turning (annejan/tanmatsu-halflife patch 0060, `hl_sound.c`;
  build 76, on the badge).
- **Effects made by code, for a film that is a function of time only.**
  For each picture queue what starts in [last picture + lookahead, this
  picture + lookahead) with its exact delay, mix with integer sums, and
  reset nothing but on a jump. Make the effects in chunks of their own
  size, not in the caller's blocks: a short block let the bangs' slow
  points run on past its end, and 882-frame blocks gave bangs 0.7% fast
  with a step each 20 ms. Then an offline render at a fixed picture rate
  is the same to the bit twice and from any start. Two traps, found by
  numbers and not by ear: an envelope that decays by multiplying goes
  into denormal floats and costs 10 times more (set it to 0 below a
  floor), and `fmaxf`, `fminf` and `lrintf` without `-ffast-math` are
  calls into libm (`symptoms/6-slow.md` has the `fminf` row). The whole
  effects mixer: 2.11% of a core over 300 s, the worst second 7.1%, 0
  underruns (annejan/nurd-and-new-2026 `src/sfx.c`, v3.0.1; the traps
  with callgrind on the PC, the cost on the badge).
- **Work out the slow parts of a voice at a slower rate.** PonyCamp's
  animals are a sawtooth through two formants with a moving pitch,
  vibrato and a flutter. The pitch for every sample cost 42 ms of work
  for a second of sound, every 32 samples 34 ms; the fire's crackle alone
  4.6 ms. The free flight stayed at 49.7 fps with 0 dropped
  (annejan/ponycamp-demo-2027 `src/sfx.c`, a0b5822, v0.2.40; on the
  badge).

## OPL3 music: components/adlmidi

`components/adlmidi` builds upstream libADLMIDI (a submodule at 117a2d7,
unmodified) as an ESP-IDF component. Copy it from tanmatsu-descent,
tanmatsu-duke3d or tanmatsu-shadowwarrior: the three copies are the same.
tanmatsu-shockolate has the same files since 63c074e; its first copy
(89cff77) had no `adlmidi_pcm_rate.c`, `adlmidi_alloc.cpp` or
`adlmidi_internal_new.h`. The API is upstream's `adlmidi.h`. Set the options before
`project()` in the top-level `CMakeLists.txt`:

| Build property | Effect |
|---|---|
| `ADLMIDI_BANKS "62"` | Embeds only these banks, by libADLMIDI's numbers from its `banks.ini`. `adl_setBank()` keeps taking those numbers. Needs a C++ compiler for the host. Bank 0 alone does not work, because `"0"` is false for the `if(adlmidi_banks ...)` in the component: take `"0;2"` |
| `ADLMIDI_SEQUENCER OFF` | No file player, only the real-time API. For a game with its own sequencer |
| `ADLMIDI_XMI OFF` | The file player reads MIDI, MUS and HMI/HMP, not XMI |
| `ADLMIDI_IRAM OFF` | Turns off the IRAM and internal RAM placement below |

libADLMIDI bank numbers: Descent, banks 2, 3, 4 and 5 (one for each song
type, see `bank_for()`); Duke Nukem 3D, bank 62; Shadow Warrior, bank 63;
System Shock, banks 0 and 45.

- **The game's own instrument bank can go in without a file.** Fill a WOPL bank in memory, write it with
  `WOPL_SaveBankToMem()` and give it to `adl_openBankData()`. HMI's `INST.BNK` and `DRUM.BNK` ("ADLIB-" at byte 2) need
  `WOPL_VM_HMI`; the timbre library of AIL (`SAMPLE.AD`, `SAMPLE.OPL`; its form is below, under ymfm) needs `WOPL_VM_AIL`. WOPL has the carrier
  first. With `ADLMIDI_SEQUENCER OFF` and `adl_rt_*` the engine's own sequencer plays the songs. An engine that emulates one
  sound card may hold the original's sequencer: send its messages to the FM chip and write no player (a 1990s
  flying game; HMI's bank on the badge, AIL's on the PC).
- **Do not make the synthesizer while you hold the sound lock.** Its tables took half a second on the badge, and the audio
  task stood still for as long. Make it first, and take the lock for the pointer.
- **Only the DOSBox OPL3 emulator is built.** The component's build file
  gives the reason: close to the real chip at a fraction of the CPU time of
  Nuked OPL3. `adl_switchEmulator()` for another core returns -1 and the
  player keeps DOSBox, so an engine that asks for Nuked needs no patch.
- **`adl_setRunAtPcmRate()` is lost when the chips exist already.** Upstream
  passes the setting only to chips it creates after the call. Called after
  `adl_setNumChips()`, it does nothing: the chip runs at its own 49716 Hz
  and is resampled. The component wraps the function and makes the chips
  again, so any order works (tanmatsu-descent:
  `components/adlmidi/adlmidi_pcm_rate.c`, 3ec8053). Without the component,
  call it before `adl_setNumChips()`.
- **Synthesize at half the codec rate.** `adl_init(22050)`, PCM rate on,
  one chip, and double each frame with linear interpolation. In Descent the
  synthesizer went from 52-78% of core 1 to 22-35%. That is wall-clock time
  around the synthesizer call in the audio task, logged every 10 s in the
  debug build (tanmatsu-descent: `music_tanmatsu.cpp`,
  `music_tanmatsu_mix()`, 3ec8053). Descent's playtester found the sound
  OK. Duke3D's debug logs showed 7 to 21% of core 1 with these settings
  (three runs).
- **Keep the synthesizer off the game core.** esp_duke measured it: with
  the OPL synthesizer rendered by the audio pump on the game core, music
  cost 11% of the frame rate at 640x480 and 31% at 320x200. On a worker on
  the other core, feeding a lock-free ring of 5 pages (58 ms; 3 pages gave
  underruns), it costs 1% and 8% (raoulh/esp_duke `docs/board.md:24,205`,
  `docs/done/T14.5-music-off-game-core.md:66-67`; e242682).
- **Chip state in internal RAM, sample code in IRAM.** The chip state is
  read for every sample. The component sends `operator new` of the two
  files that create chips to internal RAM, with PSRAM as the fallback
  (`adlmidi_alloc.cpp`). Its `linker.lf` puts the emulator and the player's
  per-sample code in IRAM.
- **The library throws `std::bad_alloc`.** The component sets
  `-fexceptions` for its own C++ files, so the app can leave them off.
- **Running the chip at the PCM rate changes the top end a little.** The
  human called System Shock's music "a bit pitchy". A PC render of the same
  song both ways showed the same pitch (the peaks agree to 0.1 Hz) and
  more power above 12 kHz: 0.36% against 0.23% at 12-16 kHz, 0.19% against
  0.09% at 16-20 kHz. The human asked for performance and good overall
  looks and sound, not the best audio, so the port kept the lower load.

The file player is `music_tanmatsu.h` in tanmatsu-duke3d:
`music_tanmatsu_play(data, size, loop)` copies the MIDI file, and
`music_tanmatsu_mix(out, frames)` adds the music to the block on the audio
task. Also `_stop`, `_pause`, `_playing` and `_set_volume` (0 to 255). A
mutex guards the player. Change `bank` and the release macro. Shadow
Warrior's MIDI path (shareware data) was not tested.

### Without libADLMIDI: ymfm and the game's own bank

A Miles Sound System game ships its AdLib timbres as a Global Timbre
Library (`SOUND/SAMPLE.AD` in Theme Hospital). ymfm (BSD-3-Clause) as the
chip and a small MIDI player on that bank give the music with no GPL
synth. The file: an index of 6-byte entries {patch, bank, 32-bit offset},
then for each timbre a 16-bit length (14), a transpose byte, the
modulator's registers 0x20 0x40 0x60 0x80 0xE0, the 0xC0 byte, and the
carrier's 0x20 0x40 0x60 0x80 0xE0 (annejan/tanmatsu-themehospital
`components/opl/opl_midi.c`, fb9ec27; music on the badge
in builds 2 and 3).

ymfm's YMF262 at its own 49716 Hz took 62-63% of a P4 core in a benchmark
and 78-79% of core 1 in the game. "Its code in IRAM changed nothing", the
notes say, but that test proves nothing: the linker fragment names
`opl_registers_base<4>`, the YMF278B, and ymfm's YMF262 (7c14828) is
`opl_registers_base<3>`. The linker does not warn about a name that matches
nothing, and `nm` on the port's built ELF shows `clock()` in flash (0x4008c0ae). tanmatsu-OpenDUNE has
the same list. After each fragment look for the functions at 0x4ff...
with `nm`; a name can also end in `.isra.0` or `.part.0`. A right list is in
annejan/tanmatsu-abuse b98888a, `components/opl/linker.lf` (read in the
built files, the gain is not measured on the badge). Run the chip on half the
clock and correct the registers on the way in: double each frequency
number and add 1 to each attack, decay and release rate (the OPL doubles
a rate per step). That left 37-38% in the game. On the host A4 stays
440 Hz and the loudness envelope correlates 0.973 with the full-rate
render; the tremolo and vibrato LFOs and the noise run at half speed
(`components/opl/opl_chip.cpp`, 024557b; NOTES.md, builds 2 and 3; on the
badge). tanmatsu-OpenDUNE took the component for Dune II's music
(17a2134). Log the music's own peak before the mix: there the chip's
samples peaked at a few hundred to 3772 of 32767, next to voice samples
at full scale, and the port added a gain (8e68e48; from the log, not yet
judged by ear).
A music peak that sits at exactly full scale times the volume setting is
the chip clipping inside itself, not the mixer: ymfm clamps its output to
16 bits. Theme Hospital leaves 6 dB of headroom on every voice's total
level and adds the gain back after the chip (tanmatsu-themehospital
`components/opl/opl_midi.c`, `HEADROOM`; a peak of 16384 in the log, on the
badge).

### Chocolate and Crispy Doom's own OPL player

- **`opl/opl.c` lists its emulated driver only `#ifndef
  DISABLE_SDL2MIXER`**: without SDL_mixer the OPL music finds no driver.
  With upstream unchanged: a `config.h` for `opl.c` alone (`-iquote` for
  that source file) that `#undef`s it, and the port's driver under the
  name `opl_sdl_driver` (annejan/tanmatsu-doom
  `components/crispy/port/opl/config.h`, 913ae29; not on
  the badge yet).
- **It writes each song to a file and reads it back.**
  `I_OPL_RegisterSong` writes to `M_TempFile()` (`$TMPDIR`, else `/tmp`)
  and loads it with `MIDI_LoadFile()`: set `TMPDIR` to a folder on the
  card. It holds `OPL_Lock()` for that write and read, so the audio task
  must only try the lock and play on (`port/opl_tanmatsu.c`,
  `advance_time()`; from the code).
- **Start the audio task before `I_InitSound()`.** `OPL_Detect()` waits in
  `OPL_Delay()` for the driver's emulated timer, and only the audio output
  moves that time (`main/main.c`, a70b1b3; from the code).
- **DOSBox's OPL3 emulator cost a fifth of Nuked OPL3's on the PC**: 142
  against 702 ms for 60 s of D_E1M1 at 44100 Hz, and 73 ms at 22050 Hz.
  Nuked resamples from 49716 Hz inside (`opl3.c`, `rateratio`); it was not
  timed at the lower rate (tanmatsu-doom `tools/opltime`, NOTES.md
  "Sound"; host only). A simulation for rv32 of NBlood's `opl3.cpp` gives
  335 million instructions a second for Nuked against 27 to 41 for
  DOSBox's: Nuked cannot run in real time next to a game on the P4
  (annejan/tanmatsu-blood NOTES.md, d74e67e; a simulation, no badge run).

## Music from files on the card

- **Check the licence of a bundled decoder before the first build.**
  OpenLara bundles an MP3 decoder named minimp3 that is LGPL-2.1 (derived
  from FFmpeg). The port removed it to stay permissive, and MP3 was off for
  a day. dr_mp3 v0.7.4 (public domain or MIT-0, one header) replaced it
  (tanmatsu-lara: 926b97a). stb_vorbis is MIT or public domain.
- **Never read the SD card on the audio task, and never under the mixer
  lock.** The Jin Yong port read and decoded a 3.97 MB WAV while it held
  the mixer's mutex: the game froze about 1 s at each scene change and the
  audio task starved. A low-priority loader task now reads outside the
  lock, and the newest request wins (Octo-o-o-o/m5stack_tab5_jinyong
  `docs/HANDHELD_PORT_PLAYBOOK.md:379-384`). The game task reads the
  whole file into PSRAM. The audio task decodes a small piece for each
  block (`drmp3_init_memory()`, `stb_vorbis_open_memory()`). Build dr_mp3
  with `DR_MP3_NO_STDIO`.
- **A loader task below the game gets no time in a menu that never waits.** Carmageddon's loader (priority 1 to 3) shares core 0
  with the game (5). In a race the game waits for the other core, and the loader keeps up. A menu picture takes 20 ms of the game
  core, and the picture limiter waited out its rest with `taskYIELD()`, which gives way to equal priorities only. So 0.3.1 was
  silent in the menus: its track had not loaded after 45 s. The repair: the audio task, which always runs, raises the
  loader above the game when the ring stays under a quarter for 0.1 s, or a track loads for more than 3 s; the loader
  lowers itself at half full. Raising it only after the ring had run dry gave music in pieces. Empty blocks in a run of three
  minutes: 5283 before, 1 after, and the race was no slower (annejan/tanmatsu-dethrace 5258a32, `hurry_loader()` in
  `components/dethrace/port/dr_cd.c`; on the badge). Count the empty blocks in the heartbeat line, and read that count in the
  menus too: here "a few at each track start" in the notes had hidden it.
- **A hole in the music when a room loads can be the archive's lock.** The Neverhood's loader keeps it while
  it reads and unpacks, and the mixer reads the music from the same archive under the same lock: one block took
  297 ms on the badge, with 93 ms of sound ready. Give the streams a second open file and a lock of their own.
  The same place then took 113 ms, the only gap left in 144 s, and the average block went from 2.7 to 0.8 ms.
  Count the files: up to seven archives opened twice are 14 of the mount's 24 (tanmatsu-scummvm a697b89,
  `components/scummvm/CMakeLists.txt`, the patches of `engines/neverhood/blbarchive.cpp`; the free
  demo, on the badge).
- **An engine that feeds its music from the game's thread goes silent at each
  load.** Call its own sound update from the places that a load passes (each
  sprite, sound, row of tiles), with a time limit, and log the longest time
  without it. Measure that on the badge: Jazz Jackrabbit 2 had no gap on the PC
  with a slow card, but on the badge one level load went 424 ms without an
  update and the episode list 1,230 ms, with a buffer of 280 (annejan/tanmatsu-jazz2
  cea8875, e82de38, NOTES.md).
  Often the long step is one library call, not the card: count the instructions
  between two updates, and let the log name the place (`__FILE__:__LINE__`) of the
  longest, not only its length. The 1,230 ms were first blamed on the level.
  Here libxmp's inflate and an MD5 sum of the module were most of it. `--wrap` cuts such
  calls in pieces without a change to the library: the longest step went from 55
  to 5.8 million instructions (49734ae, `components/libxmp/keep_sound.c`; PC
  only).
  A clock that counts instructions does not see a wait for the card. On the
  badge the longest stop was then 276 to 345 ms, always the same line: a file of
  300 KB read in one piece. In pieces of 16 KB: 84 to 127 ms, and 167 at the
  episode list (d1055ce, NOTES.md, "The badge, slot 5"; on the badge).
  Count the gaps too, not only the longest stop: 7 were left from the menu into a
  level. One piece of music at each look cannot fill a queue of three when the
  looks are rare. The queue has eight pieces now (b85321f; the gain is not
  measured).
- **Give stb_vorbis one fixed arena.** Shadow Warrior uses 256 KB in PSRAM,
  kept from track to track. The game's 22050 Hz stereo tracks needed 148 KB
  (tanmatsu-shadowwarrior: `sw_cd.c`, `ARENA_SIZE`).
- **Compile `stb_vorbis.c` as its own source file** and include it
  elsewhere with `STB_VORBIS_HEADER_ONLY`. Otherwise the link fails.
- **Recognise MP3 by the frame header too.** One store release has MP3
  files without an ID3 tag (tanmatsu-lara: `sound.h`, 926b97a).
- **A track change stalls the game task.** Shadow Warrior measured 136 ms
  for one change (read and decoder set-up). The game asks for a track in
  the middle of a level, so the port stops the game clock for that time
  (tanmatsu-shadowwarrior: `sw_audio.c`, `SDLDrv_CD_Play()`). The decoding
  itself took 5-12% of core 1 and the mixer 1-4% (debug log, one run).
- **Take the file names from the engine's lookup code**, not from the
  folder you copied. Lara's first upload had the wrong names for the
  CD-numbered tracks; it was caught while writing the README.
- **An engine that decodes a whole file into memory needs a streamer.**
  OpenRW decoded GTA 3's `audio/City.wav` whole: 204 MB on the host. The PC
  data is IMA ADPCM WAV, MP3 and raw PCM: an ADPCM decoder of about 55
  lines and lieff/minimp3 (CC0; not the LGPL decoder of that name above)
  took FFmpeg's place, and the files stream from the card as shipped
  (annejan/tanmatsu-gta `engine/openrw/rwengine/src/audio/SoftAudio.cpp`,
  11c7ccfd; host only). Count audio memory apart from the
  engine's when you judge a candidate.
  Take minimp3 from lieff's own repository and compare its output with
  ffmpeg's. The copy in Genesis Plus GX has a changed loop over the short blocks
  (`subblock_gain[i&3]`, an array of three) and was 1234 to 2935 rms away from
  ffmpeg on three files, against 0.1 for the original. The undefined-behaviour
  checker of the PC build found it (tanmatsu-recurse e491f31, NOTES.md, not
  published; PC only).
- **Short sounds and loops can stay on the card too, with a small cache.** One
  place in Return to Castle Wolfenstein's `village2` asks for up to 9 MB of
  looping sounds. All sounds are in one file as 4-bit ADPCM at 22050 Hz, and the
  mixer asks for a chunk; a cache of 100 lines of 8 KB (0.74 s each) reads what
  is not there. 62 s of walking took 60 reads, 442 KB, with at most 5 reads in
  one picture, and nearly the same with 400 KB of cache (annejan/tanmatsu-rtcw v0.1.0,
  `S_SoundChunk()` in `client/snd_mem.c` of `patches/engine.patch`, NOTES.md,
  "Sound"; `tools/sounds.sh`, which counted, is not published; counted on the PC; the cache ran on the badge, its reads
  there were not counted apart).
- **An id Tech 3 engine mixes the same 0.15 s again in each picture: keep the decoder's state, and mix with vectors.**
  The ADPCM decoder of Return to Castle Wolfenstein began at the last mark each time, 508 samples too early on average.
  Now it goes on where the last picture stopped, and the decoded samples stay in a ring. The mixer takes eight mono
  samples to stereo in 23 instructions (`esp.vmul.s32.s16xs16` once for each side, `esp.vzip.32`, `esp.vadd.s32`), equal
  to C to the last bit when the volume is even. Together the sound took 25 to 50% less time: 9.0 to 5.5 ms a picture with
  five soldiers in a fight (annejan/tanmatsu-rtcw v0.1.0, `S_AdpcmRead()` and `S_PaintSamplesP()` in `patches/engine.patch`,
  NOTES.md; on the badge).
- **Look for voice files that the engine reads whole.** ScummVM's Toonstruck engine keeps the voice
  file of the game and the one of the scene in memory, 7 MB and up to 12 MB. Log the heap for each scene
  first. Then leave the pack open as a file and read a line when it starts, as that engine does with its
  sound effects already: the peak on the PC went from 38.8 to 22.0 MB. On the badge 8.3 MB was free at the
  lowest (tanmatsu-scummvm 49518f6, `components/scummvm/CMakeLists.txt`, the patches of
  `engines/toon/audio.cpp`; the run with f44cd3a).
- **libxmp plays a tracker song straight from the game's package file.**
  `xmp_load_module_from_callbacks()` takes read, seek and tell over the
  open file, so no copy of the song sits in memory: a song needs its own
  size plus 2.5 MB free, where loading from memory needed twice its size
  plus 1.5 MB, and Unreal's big levels had no music
  (annejan/tanmatsu-unreal, engine `badge/Audio.cpp`, version 40; on the
  badge).
- **dr_mp3 stands in for an engine's mpg123** in about 95 lines: positions
  in PCM frames (`drmp3_seek_to_pcm_frame`), `drmp3_init` with read and
  seek callbacks over the engine's file system, and its allocator on the
  engine's pool (annejan/tanmatsu-halflife
  `components/xash3d/port/hl_codecs.c`, b23d49d; decoding on the PC only).
- **libacm (Interplay's ACM music) keeps 256 KB for each open stream** in a
  table that is only `index * step`. Multiply instead: 47 streams of Descent 3
  came out identical. Indexes beyond the block's range occur (5 samples
  in one damaged stream): give those silence. Its 64 KB read buffer can be 4 KB
  (annejan/tanmatsu-descent3 1de3c16, `patches/0028-*` and `0035-*`; PC only).

### Several music files at once, beside a painter on the same core

RollerCoaster Tycoon 2 plays up to six Vorbis files from the card with
effects, while core 1 also paints (annejan/tanmatsu-rct 6b517b8; on the badge, by the log: nobody
has heard it):

- **The reader task sits below the painters and rises only when a ring runs
  short.** Above them, setting up one Vorbis decoder held a picture for
  0.2 s. Below them, the music ran dry 6,983 times in 28 minutes. With
  `vTaskPrioritySet()` from the codec's callback when a playing file has
  less than a third of its ring: none after the first 12 s of a 3 minute run
  (`fill` in `port/app/rct_audio.c`).
- **Count the files that can be open at once.** A copied `max_files` of 8
  gave "no free file descriptors" only with four rides in sight; now 20
  (`MAX_FILES` in `main/main.c`).
- **Fill the files that play first, then do one slow step.** With one reader
  task, an open or a seek on the card blocks it while the other rings run
  empty: 1,265 empty blocks in 4.5 minutes of scrolling, with 21 files moved
  to another place. To open or move a file only when all playing files are
  full was not enough: one opening took 0.9 to 2.9 s, some seventy small reads
  all over the file, and a ring holds 0.74 s, so 76 blocks stayed empty after
  a park came up. A second task of the same low priority that opens, moves and
  loads effects brought that to 0, over 24 minutes of park time too. A WAV
  file opened in 37 ms (`rct_mix_feed_slow` in `port/app/rct_mixer.c`,
  09f90f9; NOTES.md, runs m1 and n1).
- **Read the sound log for requests, not only for what plays.** "56 files
  asked for in 2 s, 52 refused" was a loop in the engine, not a lack of
  places. OpenRCT2 starts a ride's music 10,000 bytes early, and near the
  file's start that `size_t` wraps to a place past its end. The port gave
  that place back until the file was open, so the engine took the tune for
  finished and chose another at every update. A stream that is not open yet
  must report a position that the engine can live with (annejan/tanmatsu-rct b487ac4,
  `components/openrct2/patch_engine.py`, RideAudio.cpp; on the
  badge 6 files asked for in a whole run after the fix, none refused).
- **Keep the mixer in the app when the engine is a plugin**: the engine
  holds a number as its channel and calls a dozen C functions. The plugin
  grew by 32 bytes, the app by 49 KB.
- stb_vorbis makes its tables with `sin` and `cos` in double, which is
  software on the P4: `#define sin(x) sinf((float)(x))`, and `cos` the same,
  before the implementation (its gain was not timed apart).
- `sinf()` and `expf()` for each sample cost the picture too. CEH's busiest scene stood still for half a second. With what falls
  slowly worked out once for 16 samples, and the sine from a table, it went from 11 to 41 pictures a second
  (annejan/tanmatsu-ceh 53fd322, `src/sound.c`, NOTES.md; on the badge).

An emulator's sound ring runs dry while a ROM loads (45 to 120 times) and
during a save state (23 times in 380 ms), never in play. Write silence to
the ring during a load, and save the state from a copy in a task of its own.
With both, a state save during music gave 1 empty block in Vectorman and none
in Comix Zone, and a load none (annejan/tanmatsu-picodrive NOTES.md, "Badge
runs"; on the badge).

**A mixer on the game's thread needs a turn at every card read inside a picture**:
after each texture, and between pieces of 64 KB of a long sample. Put the call where the
data is read, not where it is drawn. In Descent 3 two scripted flights, 17 and 62 s, then
had no gap. Four came in the first 10 s after a level's start. What still made gaps were reads
without the call, such as lightmaps read by moving lights (annejan/tanmatsu-descent3 551e816,
patch 0054, `d3_mix_more()`; on the badge). With the call there too, 60 s of level 9 with a slowed card had none, against
gaps of 147 and 45 ms before (72bfd10, patch 0057; PC only).

## Who keeps time: when the game and the codec disagree

**A count of samples "made" against "taken" must start afresh when the queue is empty.** An engine that makes one sample
too many in about every hundredth frame shifts the count, and a pace that waits by it goes wrong only after a long time.
Let a PC test run for more than 2^32 clocks of the machine (annejan/tanmatsu-atari5200 v0.1.0, `machine_sound()` in
`main/machine.c`, `host/test_sound.c`; PC only).

A PC game runs on its own timer and the codec pulls what the mixer makes,
so the six ports need no more. An engine that makes sound per frame, as
emulators and some console-style engines do, has two clocks: the game's
frame rate and the codec's sample rate. Four ways from P4 projects:

| Way | Cost | Source |
|---|---|---|
| Block the game until the codec has taken one frame of sound | the codec paces the game; with one frame queued any slow frame underruns (60 to 56 fps and crackle) | Irak4t0n/HowBoyMatsu `main/main.c:479-517`, `DEVLOG.md:608-616` |
| A ring with a target fill: drop or repeat at most 3 samples a frame, with a 128-sample dead band | a host test held a 0.5% clock error for 10 simulated minutes without underruns. On the board, the self-test measured 31,999 Hz against 32,000 with no underruns, and the games played at the right pitch. Start the audio before the game, or the first burst of frames overfills the ring | adafruit/Adafruit_Retro_Metro `extras/DEVNOTES.md:588-607,755,1078-1079` |
| A timer is the master; each frame period stretches by up to 0.5% with the queue's fill, and the audio stretches (up to 6% slower, lower pitch) rather than leave gaps when the game falls behind | catch-up capped at 12 frames | midworld/gpsp-esp32 `main/gpsp_frontend.c:135-142,1863-1895`, `components/gpsp_devices/audio_es8311.c:50-55` |
| The game pushes one frame of sound into a stream buffer of 6 frames; the blocking send paces the game, and a task on core 1 drains it into I2S, padding a short read with silence | the codec is the frame clock; TIC-80 holds 60 fps this way | annejan/TIC-80 `src/system/tanmatsu/audio.c:41-83,126-175` (8c19b30) |

For a port, the ring is the one to copy: it keeps the codec as the clock
and hides a small rate difference.

**On the badge the difference is not small, and it changes from boot to
boot.** The SNES emulator asked for 32000 Hz and measured 31900 to 34100 Hz
over its boots (31979, 31970 and 34080 on the first three). Its first build did not measure and ran at 64 fps
instead of 60.1: the codec took about 34130 Hz. The cause is not known
(the codec's clock or PLL set-up is a guess). Retro_Metro's 31,999 Hz above
is one board on one boot. The fix: for 1 s after the audio starts, count
the stereo frames the fill callback hands over against the time, then mix
and pace at the measured rate, and log it ("codec took N Hz") in the
heartbeat. After the fix: 60.0 to 60.4 fps (tanmatsu-snes
`components/snes/port/snes_port.c:730`, `measure_codec_rate()`, called at
`:828`, 803052a; on the badge, builds 1 to 4).

**A core that takes only some rates cannot mix at the measured one.**
DOSBox Pure's mixer `rate` accepts only the values in its list (44100,
48000, 32000, 22050, 16000, 11025, 8000, 49716: `src/dosbox.cpp:536,721-722`);
any other value falls back to the default, 44100
(`src/misc/setup.cpp:309-316`, libretro/dosbox-pure e39497e).
tanmatsu-dosbox mixes at 32000 and converts each batch to the measured
codec rate by linear interpolation in the frontend (tanmatsu-dosbox
`components/dosbox/port/dbp_audio.cpp`, 9e6af7c).

**A straight line between two samples costs treble.** From 22050 to 44152 Hz it made 5 to 8 kHz 2.9 dB and 8 to 10 kHz
4.7 dB too soft, with a mirror image above 11 kHz only 9 dB below the treble. Eight samples with a windowed sinc in 128
positions bring that to 0.7 and 3.0 dB, and the image to 25 dB below (measured on the PC). The table takes 2 KB. On the badge the
whole last step took at most 1.5 ms of a block of 11.6 ms. Keep that step (rings, rate, sum, limit) in a file without the
badge in it: the PC then writes what the codec gets, and counts what clips
(annejan/tanmatsu-dune2000 v0.1.0, `port/d2k_sum.cpp`, `tools/test-sum.sh`, NOTES.md).

**To only measure, count what the DMA sends.** Register `on_sent` and
`on_send_q_ovf` in an `i2s_event_callbacks_t` with
`i2s_channel_register_event_callback()`, allowed only while the channel is
disabled (between `i2s_channel_disable()` and `i2s_channel_enable()`). Sum
`event->size` in the ISR and log bytes / 4 per second: 4 bytes are one
stereo frame. The audio path does not change (badgeteam/tanmatsu-c64
`main/src/sid/i2s.cpp:80-95`, 8283cd1). On one boot, asked for 22050 Hz,
the codec took 22031 to 22056 Hz with 0 or 1 send queue overflows per 10 s
(on the badge; `NOTES.md`, accb8ea). One boot does not settle whether
22050 Hz drifts from boot to boot as 32000 Hz did.
Log the overflows in every port: a mixer's own "stream is empty" does not say that
the speaker ran dry (annejan/tanmatsu-lba2 2f1f811, `components/lba2/port/lp_tanmatsu.c`).
On the badge it logged 0 in 160 s, while the mixer counted 2 gaps
(NOTES.md, 05673a8).

**An audio-paced emulator needs room between its two thresholds.** The
SNES ring holds 4096 stereo frames. Above HIGH the emulator waits; below
LOW the next frame runs but is not drawn, with at least every 4th frame
drawn. With LOW 600 and HIGH 1600, a Mario Kart race (17.2 ms frames) had
41 to 46 underruns per 5 s; with 1100 and 2200, 0 to 9 (`snes_port.c:184-186`,
`emu_task()`; on the badge). Thresholds alone still failed in Star Fox,
whose drawn frames cost 38 ms: decide to draw from the measured cost of a
frame (`choosing.md`, "An emulator instead of a PC game", bullet "Skip
drawing by cost, not by the ring alone").

**id-style engines mix ahead into a ring and ask where the "DMA" is.**
Quake's `SNDDMA_GetDMAPos` returns the read position; the port's audio task
copies one chunk at a time to the codec and advances it. Espressif's Quake
uses a 16 KB ring and 2 KB chunks at 44100 Hz (2 KB is 512 stereo frames,
the six ports' block); Quake 2 a 32 KB ring at 22050 Hz
(espressif/esp32-quake `main/audio.c:32-107`; alexkid77/ESP32_QUAKE2
`main/audio.c`). Espressif's Quake also plays the CD tracks of the GOG
release straight from its cue/bin image: parse the `.cue`, take each
track's offset as frames x 2352 bytes, and stream the raw 44.1 kHz PCM
through a 75 KB PSRAM ring filled by a task on core 1 (`main/cd_cue.c`). No
decoder, no conversion of the human's files.
When the mixer comes too late, such a ring plays old sound again. Count how far the engine has mixed
(`SNDDMA_Submit()`) and how far the task has played, play silence beyond that, and log both (annejan/tanmatsu-rtcw v0.1.0,
`fill()` in `components/engine/port/ef_snd.c`; the counters on the badge, a late block not seen there yet).
**The I2S driver does the same when nobody feeds it.** The BSP's channel has the default `auto_clear_after_cb = false`, so its
six buffers, 65 ms at 22050 Hz, go out again and again (read in the code of the driver and the BSP; nobody has listened to it).
A sound task that waits for the mixer's lock while a level loads gets there: 1.29 s between two blocks in Heart of Darkness, on
the badge. Wait 10 ms at most for the lock, then send a ramp down to zero and silence, and ramp up again after it: with that the
same script had no gap above 33 ms, also on the badge. Log the longest gap between two blocks: more than the buffers hold is a repeat
(tanmatsu-heartofdarkness 925cd25, `fill()` in `port/hd_tanmatsu.c`, `port/hd_sound.c`, not published).
GOG's DOS games name the image `.gog` and the cue sheet `.inst` or `.ins`
(`GAME.GOG` and `GAME.INS` in Alone in the Dark, with its music and voices;
annejan/tanmatsu-aitd v0.1.0, README.md); a track
starts at `((minute * 60 + second) * 75 + frame) * 2352` bytes (annejan/tanmatsu-rr 1e1ad88:
`tools/cdtracks.py`; PC only).

**An engine that makes a fixed slice of sound per frame stutters after a
slow frame, however deep the buffer.** A SCUMM engine mixing exactly 1/60 s
per frame drained the output ring on every 30-100 ms redraw or 270 ms room
load, and nothing refilled it: underruns in 35 of 72 one-second windows. The
fix was an entry point that mixes more sound without advancing the game,
called after each frame to top the ring up to its target, at most one
frame's worth at a time (adafruit/Adafruit_Arcade_Machines
`extras/DEVNOTES.md:9196-9209`; an RP2350 board, but the engine's problem is
the same anywhere).

**Let a cutscene with its own sound file follow the sound.** GTA 3 added up
frame times that were limited to 0.1 s, so at 5 fps a scene took twice as
long as its sound and the second half was silent. The scene's time now comes
from the music's position, and its scenery loads before the music starts
(annejan/tanmatsu-gta, engine `RWGame::tickWorld()`, 3bbea723; build
14, on the badge; the human: "sound is going all the way now, great").
The same for a film: a picture is due when the sound that came with it is heard. Look how much sound the file brings with
its first picture, for that is the reserve for a slow read: 333 ms in Return to Castle Wolfenstein's, where the longest read
on the badge took 88.7 ms and the sound came too late once in 172 s. A test without ears: write down what is
played, find each second of it in the film's own sound and each shown picture among the film's, and subtract. There
the picture was at most 72 ms behind, on the PC (annejan/tanmatsu-rtcw v0.2.0, `CIN_RunCinematic()` in
`patches/engine.patch`, NOTES.md, "The film").
Count the samples as the sound task hands them over, and use `esp_timer` between two blocks: in 30 s of Heart of Darkness' films
no picture was late (tanmatsu-heartofdarkness 925cd25, `hd_film_wait()`, not published; on the badge, not yet with a long film).
At the end of a film let the ring play out, unless the player skips: a reserve of 80 ms and a picture decoded ahead cut the
last word (annejan/tanmatsu-dune2000 v0.1.0, `port/d2k_film.cpp`; PC only).

**Mix at the game's own rate, and keep a small mixer in internal RAM.**
Unreal's sounds are 22050 and 11025 Hz; mixing at 44100 Hz cost twice the
time. A mixer for 7 voices took 10% of core 1, far more than its
instructions: its code ran from PSRAM, and the drawing on that core pushed
it out of the cache. With 22050 Hz output and `IRAM_ATTR` on the mixer
(about 1 KB), sound went from 20% to 13% of core 1. libxmp's mixer at
`-O2` instead of `-Os` gained nothing. Time the music and the effects apart
in the heartbeat (annejan/tanmatsu-unreal `sdkconfigs/tanmatsu`, bd4b21d;
engine `badge/Audio.cpp`; versions 42 to 44, on the badge; the human: "both
sounded great").

**Start I2S once and gate only the amplifier.** tab5-pc started the channel
for each sound; the starts took DMA-capable internal RAM, failed with Wi-Fi
up ("i2s_alloc_dma_desc ... failed") and gave noise (yejun/tab5-pc
`firmware/tab5_386/audio.h:7-12`). **Lock synth registers written on one
core and rendered on the other**: tab5-pc saw the OPL state corrupted
without a lock (yejun/tab5-pc `docs/NOTES.md:17-19`), and
windows95-esp32p4 uses a spinlock for the same reason
(winitboonkliang/windows95-esp32p4 `adlib.c:85-96`).

**Do not resample to hide a slow emulation; make it faster.** The Amiga
emulator at 93 to 98% speed in an A1200 demo left the speaker short of
samples, and three ways to pace the speaker by the emulation were heard by
the human and dropped: by the ring's level (a fast tape wobble: every
fourth frame is longer, so the level swings every 80 ms), by the frame's
measured time (a slow wobble, and still gaps), and from frame start to
frame start less the waits ("tiny glitches and slowdown, rough"). What
stayed is a fade out and in at a gap, with the pitch untouched
(annejan/tanmatsu-amiga `components/port/gapfade.c`, 8e15a76, in 0.16.3; on
the badge). The gaps went when the
emulation got faster: see `choosing.md`, "A JIT on the P4".
The Atari ST has a milder form of the first way. Its sound slows only when the ring is under the low mark, where pictures are left
out already, by a quarter at most and in small steps, so a normal swing of the level changes nothing. In a model on
the PC a machine 6% too slow for 5 s gave 86 gaps, and none with it. On the badge it was needed once in a run of 175 s,
at 95% while a demo loaded, and nobody judged that by ear (annejan/tanmatsu-atarist v0.1.0, `frame/soundpace.h`,
`test_soundpace.c`, NOTES.md).

**Count a fade-in only on frames that came from the ring.** After a load the ring is empty. A fade that
counts every frame the audio task asks for rises on silence, and the first real sound comes at full level: a
step (annejan/tanmatsu-snes 4dd4f54, `components/snes/port/soundring.c`, `hosttest/parttest.c`;
the fault shown on the PC, not by ear on the badge).

**One task owns the channel.** BlinkenSisters had the music task and the
game task both write to I2S; they chopped each other up, and effects blocked
the game for up to 200 ms. One mixer task with up to eight voices fixed it
(nullislandspace/tanmatsu-blinkensisters b91de2b). The six ports already
work this way.

## Measure a suspect library on the PC first

A synthesizer that costs too much live can make its song ahead: First
Light's took 10.9% of a core at 44100 Hz, so a task renders the 152 s at
22050 Hz into PSRAM (13.4 MB) while the film's first part leaves the cores
free, and the samples are doubled on play: 0 gaps, 0.0% of a core while it
plays (annejan/tanmatsu-first-light `main/main.c`, `song_task`, and NOTES.md, 03:50;
4f57bbc; on the badge). The room it takes is gone for
every later request: see `storage-memory.md`, the peak of PSRAM.

A badge test costs the human an upload and a play session. A PC test costs
seconds. Descent made three synthesizer changes on the badge and measured
no gain. Then it did this:

1. Write a small program: open a MIDI file, call `adl_play()` in blocks for
   60 s of music, print the wall-clock time. Take the rate and each setting
   from the command line. Build it from the same library sources with the
   same defines.
2. Run every combination. With the port's call order: 1785, 1775, 1770 and
   1771 ms for 44100 and 22050 Hz, PCM rate on and off. The time did not
   depend on the rate, so the setting was not applied.
3. Read the library where the setting is stored. Fix the order. Run again:
   1771 ms at the chip's own rate, 1565 ms at 44100 Hz, 787 ms at 22050 Hz.
   Only then build for the badge.

Use the same method for "it sounds wrong": render to a raw file both ways,
compare the spectra, and write two WAV files that the human can play.

For "the sound runs away from the film", compare the mixed output with the
source track by cross-correlation at several times. A shift that grows is a
decoder that drops samples: ScummVM's MS IMA ADPCM stream, fed one AVI chunk
at a time, gave one sample too few for each block and was 84 ms early after
170 s. With the port's own decoder the shift is the same from 10 to 180 s
(annejan/tanmatsu-grim 40e5a07, `scout/film.inc.cpp`, NOTES.md "Round 7 on the PC";
PC only).

## What to ask the human to listen for

The producer cannot hear the speaker. Ask for each item by name: "it
works" does not say which of them the human listened to.
Figures do not replace this: "ran dry 0" says that sound came in time, not that it was right
(`diagnostics.md`, "Check a new decoder against FFmpeg").

| Ask | The bad answer points at |
|---|---|
| Is there sound in the menu, in the game and in the videos? | A source that never reaches the fill function |
| Does speech play to the end of the sentence? | A pushed stream that ran dry in a stall |
| Is the music at the right speed and pitch? | A rate set without the bracket, or a mixer rate that differs from the shim's |
| Any stutter or crackle, most of all while a level loads? | SD reads or a lock on the audio task, a buffer in PSRAM, load on core 1 |
| Is it loud enough at volume 100? | Game default levels: add gain with clamping in the mixer |
| With headphones: do left and right differ as they should? | A channel offset in the mixer |
| Does the game freeze for a moment when the music changes? | Track read on the game task |

Say in each report what no one checked. The Duke3D session wrote that the
right-channel fix was not checked by ear.

## The LP core can make the music

The P4's third core (the LP core, `ulp_lp_core`) can play a whole song while
both HP cores draw: a sequencer, eight kinds of voices, filters and an echo
at 22050 Hz stereo take 29% of it on average and 43% in the busiest block,
with 0 gaps in three films of 130 s. The HP side only doubles the sample
rate and feeds I2S (annejan/tanmatsu-night-shift `lp/band.c`, `main/band_hp.c`, 2589f35;
on the badge, heard by a microphone only).

- `CONFIG_RTC_FAST_CLK_SRC_XTAL=y` gives the LP core 40.00 MHz with the
  launcher's bootloader.
- Its code took about 1.6 cycles for an instruction (integer synthesis,
  code and data in the LP RAM, the echo in HP RAM): multiply a simulated
  instruction count by that.
- A restart of the HP cores does not stop the LP core: after a crash it ran
  on into the next start. Let its program halt itself when nobody takes its
  data (3 s there), and call `ulp_lp_core_stop()` on the way out.
- `CONFIG_ULP_COPROC_RESERVE_MEM=24576` works beside `tpk_crashlog`'s
  records, which are RTC no-init data in the same LP RAM: a crash record
  survived with the LP core running.
- Build: `ulp` and also `esp_driver_uart` in the main component's
  `REQUIRES`, or the build stops with "BUG: component_requirements.py".
- Test the LP binary on the PC first, see diagnostics.md, "An LP core
  program without a badge": it then ran on the badge the first time.

## Is a recording the game or the room?

A laptop's microphone can prove that a tune plays, not how it sounds.
Compare the recording's spectrum with the PC build's rendering at every
offset: the level alone misleads (3 dB over an older baseline was the room).

- Syndicate: the log spectrum in 40 bands against the host build's
  `sound.wav`. Use 30 s; a recording of 5 or 10 s matched a silent part
  (annejan/tanmatsu-syndicate NOTES.md; on the badge).
- Night Shift: the spectrogram from 450 to 3000 Hz, each band against its
  own mean of 3 s: r 0.32 to 0.46 against 0.08 for the empty room, and
  pitch and tempo read from the same match (annejan/tanmatsu-night-shift NOTES.md, 2589f35; on the badge).
- Volume: at 60 the microphone heard nothing or was at the edge; 85 and 100
  worked.

**In a room with voices the level says nothing.** Read the mixer's output block
and the volume over JTAG three times: does it change, is it loud? Then match the
recording with the game's own tune between 450 and 4000 Hz. At volume 60 the
laptop's microphone did not hear the speaker, at 90 it did (annejan/tanmatsu-glest NOTES.md, 4fef48b; on the
badge).

**Sound against picture, proven without a person.** A test build logs once a second
`SYNC <show second> s on the panel in <us> us`. The PC records the microphone and the console
on one clock, and the search of `find-sound.py` (skill `tanmatsu`) gives the music's place in each
window of 20 s. Over Masagin's whole show the music was 2 to 10 ms ahead of the picture, growing evenly
by 16 millionths. That is the difference of two crystals, and it does not show which one drifts
(annejan/tanmatsu-masagin 6640403, `main/main.c`, NOTES.md; on the badge).

## Module music: what it costs, and a check without ears

- Cannon Fodder 2's DOS music is DSMI "AMF" version 14 (`AMF\x0e`),
  4-channel modules converted from MOD. A player for the 13 commands in use
  is 400 lines and costs 27 to 34 ms of mixing a second at 44100 Hz; the
  format is described in OpenMPT's `soundlib/Load_amf.cpp`
  (annejan/tanmatsu-fodder `port/of_amf.cpp`, 86c1146; on the badge).
- libxmp (MIT) plays Impulse Tracker files: a tune of 18 channels cost 19.5 M
  PC instructions a second at 22,050 Hz, 27.0 M at 32,000 Hz
  (annejan/tanmatsu-tuxracer eb77ec4, `scout/xmpcost.c`, `SCOUT.md`; PC only).
- The engine's Paula mixer for the Amiga music (from ScummVM) costs 112 to
  181 ms a second at 44100 Hz, four to six times the AMF player (same
  build's log; on the badge).
- A module player can be checked without ears: render the same file with
  `ffmpeg -i x.AMF -f s16le` (ffmpeg with libopenmpt) and compare the level
  per 0.1 s and the strongest frequency per 0.5 s. The waveforms themselves
  do not correlate: a 0.7% pitch difference is enough. Compare left and
  right apart: a narrower stereo width looked like a 43 times louder
  channel (annejan/tanmatsu-fodder `host/amf2raw.cpp`, 86c1146; PC only).
- Against a player with the same pitch the waveforms do correlate. Compare
  the song position at each tick, and the samples with interpolation off in
  both: Pinball Fantasies' new player then had 0.9995 or more against its
  model. That found a rule too: a note without a sample number must start a
  sample again that has played out (annejan/tanmatsu-pinball 3b72009,
  `components/pinball/engine/pb_music.c`, `SCOUT.md`; PC only).

## MIDI music on an emulated OPL3 (libADLMIDI)

Hexen II's 16 MIDI songs play through libADLMIDI (DOSBox OPL3 core, one
chip at 22050 Hz doubled to 44100, one embedded bank: 58, "Fat Man 2op,
Win9x") for 9 to 15% of core 1 and 140 KB of internal RAM, with no change
in frame rate (the game is on core 0); no files on the card. The engine
side is small: uHexen2's `bgmusic.c` takes a MIDI driver with open, close,
pause, resume and volume; the driver hands the file to `adl_openData()` and
the audio task calls `adl_play()`. The component around libADLMIDI came
from tanmatsu-descent2 (tanmatsu-hexen2 `components/hexen2/port/h2_midi.c`,
`components/adlmidi`, c754cea, 32703f1, not published; on the badge, heard
by microphone only).

The game's own `default.cfg` in `pak0.pak` also sets `bgmvolume 0`: the
test card had a `config.cfg` from the music test, so music played there,
and a new player's card would have been silent. Read the game's default
configuration before you call a feature on; the port now starts the volume
at 1 on a card without `config.cfg` (annejan/tanmatsu-hexen2 bbfba3a; not run with an
empty folder).
uHexen2's default music type is "cd", saved in `config.cfg`: a MIDI driver
alone plays nothing. The port sets "midi" once when it reads "cd"; "none"
from the menu stays (`h2_tanmatsu.c`; on the badge).

## Which OPL emulator

Millions of PC instructions; PC only. At 4.0 ms a million, 250 M a second is
a whole core.

| Game | Accurate emulator | DOSBox's DBOPL at 22050 Hz |
|---|---|---|
| Wing Commander 1, a second of sound | ymfm 226 to 332 (median of two missions' range) | 37 and 58 |
| X-Wing, 33 ms, all sound | nuked-opl3-fast 5.66 | 0.61 |
| TIE Fighter (OPL3), 33 ms, all sound | 10.0 | 1.67 |
| Strike Commander, a second | Nuked OPL3 at 44,100 Hz 341 | not tried |

- DBOPL goes behind ymfm's small class (`write`, `generate`, `reset`,
  `sample_rate`) in 20 lines, with upstream unchanged (annejan/tanmatsu-wc1 3f7fb99,
  `scout/dbopl-shim/ymfm_opl.h`).
- The DBOPL copy in tanmatsu-rr writes two values a sample from
  `GenerateBlock2` in OPL2 mode too, and needs `DBOPL::InitTables()` first.
  A mono-sized buffer overwrites the chip (same source).
- **DBOPL's `Chip::Setup()` stops the P4 for about half a second.** It looks for
  the chip's 62 attack rates by trying, in 20.1 million rounds of a loop. An
  engine that starts the chip for each AdLib effect stands still at each one:
  Blake Stone's floor statistics took 28.5 s. Take all rounds that only add to
  the counter in one step: 10,215 rounds and the same 62 rates (counted on the
  PC). The statistics then took 5.9 s, and the longest start of their 44 effects
  was 1.6 ms. Or start the chip once and keep it (annejan/tanmatsu-blakestone 20d11f4,
  `components/bstone/patches.cmake`, the patch of
  `dosbox/dbopl.cpp`; on the badge; the half second is worked out from the
  statistics).
- An OPL2 driver on an OPL3 emulator: do not write register 0x105. In OPL3
  mode a voice is silent until its register 0xC0 has the left or right bit,
  and an OPL2 driver never sets them. The effects play on, so it is easy to
  miss (annejan/tanmatsu-xwing 90d645a, `pc/opl3_dbopl.cpp`).
- `opl.c` has one `#define fltype double`. With `float` the level differs by
  at most 0.11 dB; the samples drift in phase, so compare levels (annejan/tanmatsu-tyrian a549f3d).
  That define is not enough: a comparison with a plain constant
  (`amp > 0.00000001`) stays `double`. `-fsingle-precision-constant` for that
  one file took the mixer from 570 to at most 252 ms a second. Look for
  `__muldf3` and the other `df` calls in the disassembly (annejan/tanmatsu-tyrian
  ea7dae1, `components/tyrian/CMakeLists.txt`; on the badge).
  The same emulator is called `adlibemu.c` in other ports, and `/16.0` in
  `operator_output()` is `double` too, for each operator and sample. Write
  `16.0f`, make tables of the `pow()` results in `adlib_init()` (up to 12 calls
  for each new note before) and inline the operator functions. Over 61 million
  samples on the PC the sound stayed the same bit for bit. All of it together
  took Duke Nukem II's sound, in the same demo, from a median of 484 and at most
  717 ms a second to 166 and 225. tanmatsu-titus still has the old lines
  (annejan/tanmatsu-duke2 d5476a6, `components/duke2/opl2/adlibemu.c`; on
  the badge).
- **An OPL emulator that works out every operator again for each sample can be 4
  times faster with the same samples.** Between two steps of the envelopes only
  the phase changes. So render such a run of samples in one small loop, voice by
  voice, and ask for all samples up to the song's next tick in one call. In the
  same script on the badge Lattice's AdLib music and effects went from 299 to 470 ms
  of a core a second to 89 to 116, and the longest block of 11.6 ms from 8.2 to
  2.6 ms; on the PC the gain was only 2.4 times. 24 million samples with random
  settings are equal to the old emulator's. Look at the most expensive sound
  option too, not only at the default: the Sound Blaster Pro is two chips, and
  took 131 to 169 ms with the new code (annejan/tanmatsu-hocus 8cb61df,
  `components/hocus/port/hp_opl.c`, `add_music()` in `hp_sound.c`,
  `host/test_opl.c`; MIT; on the badge).
- Four OPL emulators on Flashback's music, PC instructions for a second of
  the title at 44,100 Hz, the emulator alone: Nuked OPL3 340 million, emu8950
  1.2.5 (MIT) 99 million, ymfm (BSD-3-Clause) 71 million, DOSBox's `opl.c` in
  `float` (LGPL) 25 million. Over 921 s of film music ymfm had the level and
  the treble of Nuked OPL3; `opl.c` had 2 dB more above 6 kHz, and emu8950
  was 5.9 dB softer. Where no GPL or LGPL code may be in the app, take ymfm.
  An engine that has `#include "opl3.c"` takes another emulator without a
  patch: a file of that name with Nuked's type and the three functions that
  the engine calls (annejan/tanmatsu-flashback 61ed968, `shim/opl3.c`,
  `port/fb_opl.cpp`, NOTES.md; PC only). On the badge ymfm and the
  music take 151 to 275 ms of core 1 a second, from flash; nobody has listened
  yet (24fd026, NOTES.md, "Measurements on the badge").
- **MIDI for a GPL-2.0-only engine**: libADLMIDI's core is GPL-3.0-or-later
  and cannot go in. DBOPL (GPL-2.0-or-later), Freedoom's GENMIDI bank
  (BSD-3-Clause) and a MIDI player of one's own (450 lines) can (annejan/tanmatsu-openttd f529889,
  `port/app/ottd_midi.c`).
- **A GENMIDI bank counts its notes an octave below MIDI.** A player that
  makes the frequency from the MIDI note must add 12 to it, and to the fixed
  notes of the drums, or all music is an octave low. Test it: render note 69
  through all 128 programs and take the pitch by Fourier. Before, 42 stood at 440 Hz and 59 at 220 Hz;
  after, 92 at 440 Hz (annejan/tanmatsu-openttd 52f78f5, `ottd_midi.c`,
  `voice_pitch()`: 0.1.0 plays an octave low, 0.1.1 has the fix;
  annejan/tanmatsu-abuse 377b476, `load_bank()`; PC only).
  On the badge play one held note, not a song: the long spectrum of a song did
  not tell the two players apart even on the PC. Note 69 on the recorder
  (General MIDI 74) was at 440.0 Hz in a recording of 0.1.1. An octave low it
  is 220 Hz with 660 Hz; where a small speaker drops the 220, the 660 without
  a 440 still tells (annejan/tanmatsu-openttd 5fa8a4f, NOTES.md, run 11; the
  low case on the PC only).
- Many equal effects in one tick clip any mixer: 18 in Abuse. Play one voice,
  as loud as the loudest of them (annejan/tanmatsu-abuse b98888a,
  `sound_effect::play()`; PC only).
  Where many loud effects are different ones, make the whole mix softer and do
  not cut it off: Rise of the Triad's last films play eight explosions at once
  at full volume. A limiter finds the peak of each block of 256 frames, lowers
  the gain at once so that the peak fits in 16 bits, and brings it back by 1/32
  of the difference a block, in about half a second. It costs one more pass over
  the block (annejan/tanmatsu-rott 763091e, `limit()` in
  `components/rott/port/tr_mixer.c`; the films on the PC only).

## Sound that nobody hears

- A tone is found where a level is not: the room was -58 dBFS with and
  without the badge's sound, but a 1 kHz tone, 1 s on and 1 s off, was the
  strongest frequency in exactly the "on" seconds of `badge_listen` (annejan/tanmatsu-openttd f529889,
  `ottd_host_test_tone`; on the badge).
- "The microphone hears nothing" can be right. The badge's speaker gives
  little below 500 Hz, and the start of Prehistorik 2's first level is almost
  all below it: at the level of the room, while the effects read -23 to -26
  dBFS. Compare with the PC's sound file at the same second, split at 500 Hz,
  before you look for a fault (annejan/tanmatsu-prehistorik2 ae839d2,
  NOTES.md, "Measured on the badge"; on the badge).
- Silence can be the composer's. Read the times of the notes from the song's file before you look for a fault in the player: one
  menu's song has pauses of nine seconds.
- Log the loudest sample that goes to the codec. It splits "no sound" in two
  in one run: 17,000 to 32,768 there and silence at the microphone means
  that the mixer is not the fault (annejan/tanmatsu-rr 1b546d8, `rn_audio_take_peak`; on the badge).
- Music can hide that speech and effects are silent. Check them by how long
  a line plays, not by "the mixer is busy". In Grim Fandango each one ended
  after 26 bytes: the remaster's WAV files have a LIST chunk before `data`,
  and the engine read its length. On the badge the owner heard music only;
  the fix, a walk over the chunks, is tested on the PC (annejan/tanmatsu-grim
  3331975, `scout/apply-cuts11.py`).
- A voice in the mix can be proved without ears. Correlate each entry of the voice
  archive with the recorded output: the right one gave 0.985, wrong ones under
  0.35. Search the whole archive, not a guessed range (annejan/tanmatsu-lba2 890837b,
  `tests/voice-check.py`; PC only).
