# Sound and music

This file covers the sound path of a port: the I2S output task, how each
engine's mixer was fed, OPL3 music through libADLMIDI, CD music from Ogg or
MP3 files, and what to ask the playtester to listen for. Read it before you
write the first line of audio code, and again when the human reports that
something sounds wrong. The base facts about the codec (BSP handle, the
disable/enable bracket around a rate change, wire format, volume mapping,
headphone jack) are in the `tanmatsu` skill, `references/conventions.md`,
section Audio. They are not repeated here.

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

No port played MIDI without OPL (wavetable or SoundFont): nothing to copy.

## The output task

All six ports use the same `audio.c` and `audio.h`. Only the task name, the
stack size and the start volume differ, plus `AUDIO_SAMPLE_RATE` in
`audio.h`: 48000 in tanmatsu-shockolate (see "Keep the codec at 44100 Hz
unless the engine has one fixed rate"), 44100 in the others. Copy it from tanmatsu-duke3d:
`components/duke3d/port/audio.c`. The API is `audio_start(fill)`,
`audio_stop()`, `audio_set_volume(percent)` and `audio_get_volume()`. The
callback is `void fill(int16_t* samples, int frames)`, interleaved stereo.

- **One task pulls, the codec is the clock.** The task runs on core 1 at
  priority 10. It asks the fill callback for 512 stereo frames and blocks in
  `i2s_channel_write()` with a 100 ms timeout. There is no ring buffer and no
  timer. The game runs on core 0.
- **Use 512 frames, not the 256 of the base skill's examples.** That is
  11.6 ms at 44100 Hz: short enough for low latency, long enough that the
  mixer's per-call cost does not matter. Keep the count even: the music
  player doubles each synthesizer frame. conventions.md takes 256 frames
  from the launcher, strudel and tadoom. All six game ports use 512,
  because the mixers and the OPL3 synthesizer cost a fixed amount per call.
- **Bracket the rate even at 44100 Hz**, in case the BSP default moves.
  `audio_start()` then sets the volume and turns the amplifier on.
- **Recover from a disabled channel.** On `ESP_ERR_INVALID_STATE` the task
  enables the channel and the amplifier again. It then calls `vTaskDelay(1)`,
  not `pdMS_TO_TICKS(2)`: that is 0 ticks at the 100 Hz tick rate, so the
  task would spin.
- **Start at volume 100.** Five ports do. The first sound test of Red Alert
  got "audio works, it's not very loud" from the human. The fix was hardware
  volume at 100 and a gain of 2 with clamping in the mixer, because the
  game's default levels were set for PC speakers (tanmatsu-redalert:
  `minial.cpp`, `Mix()`, 12be5f5). The volume keys step by 5.
- **No port handles the headphone jack.** None of the six reacts to
  `BSP_INPUT_ACTION_TYPE_AUDIO_JACK`. The speaker amplifier stays on with
  headphones in, and the volume does not change for them. Add the jack
  handler from conventions.md, section Audio, or say in the README that
  the speaker stays on. If you add it, also change the recovery path:
  it turns the amplifier on again (tanmatsu-duke3d: `audio.c`,
  `audio_task_entry()`, 9bae467).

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

- **Keep the codec at 44100 Hz unless the engine has one fixed rate.**
  Shockolate hard-codes 48000 Hz in its sound and music code, so that port
  sets the codec to 48000 Hz and converts nothing. The others convert in
  the shim.
- **Halve the engine's mix rate when its samples are 22 kHz or less.** Duke
  Nukem 3D and Shadow Warrior mix at 22050 Hz and the shim doubles each
  frame. That halves the mixer's work (tanmatsu-duke3d:
  `components/duke3d/CMakeLists.txt`, the `MixRate` patch of `config.c`).
- **Never let a "sound finished" callback run game code on the audio
  task.** The engine calls it from inside the mixer. In Tomb Raider it
  would start the next music track: a whole-file SD read under the mixer
  lock. Park the value and handle it on the game task. Lara uses one atomic
  slot (tanmatsu-lara: `main/openlara_tanmatsu.cpp`, `sound_finished()`).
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
  had not reported it (fcb608c). Do this for the sound sources only, never
  for the whole engine: Shadow Warrior's engine checks the checksum of a
  sine table that it makes in double precision, so that port did not use
  the trick at all.
- **For an OpenAL engine, build upstream's backend unchanged on
  `minial.cpp`** and check which calls it uses. The file has 64 buffers, 16
  sources and 8 queued buffers for each source, with the data in PSRAM.

## OPL3 music: components/adlmidi

`components/adlmidi` builds upstream libADLMIDI (a submodule at 117a2d7,
unmodified) as an ESP-IDF component. Copy it from tanmatsu-descent,
tanmatsu-duke3d or tanmatsu-shadowwarrior: the three copies are the same.
The copy in the public tanmatsu-shockolate is older: it has no
`adlmidi_pcm_rate.c`, `adlmidi_alloc.cpp` or `adlmidi_internal_new.h` (the newer one was not yet published when this was
written). The API is upstream's `adlmidi.h`. Set the options before
`project()` in the top-level `CMakeLists.txt`:

| Build property | Effect |
|---|---|
| `ADLMIDI_BANKS "62"` | Embeds only these banks, by libADLMIDI's numbers from its `banks.ini`. `adl_setBank()` keeps taking those numbers. Needs a C++ compiler for the host |
| `ADLMIDI_SEQUENCER OFF` | No file player, only the real-time API. For a game with its own sequencer |
| `ADLMIDI_XMI OFF` | The file player reads MIDI, MUS and HMI/HMP, not XMI |
| `ADLMIDI_IRAM OFF` | Turns off the IRAM and internal RAM placement below |

libADLMIDI bank numbers: Descent, banks 2, 3, 4 and 5 (one for each song
type, see `bank_for()`); Duke Nukem 3D, bank 62; Shadow Warrior, bank 63;
System Shock, banks 0 and 45.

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

## Music from files on the card

- **Check the licence of a bundled decoder before the first build.**
  OpenLara bundles an MP3 decoder named minimp3 that is LGPL-2.1 (derived
  from FFmpeg). The port removed it to stay permissive, and MP3 was off for
  a day. dr_mp3 v0.7.4 (public domain or MIT-0, one header) replaced it
  (tanmatsu-lara: 926b97a). stb_vorbis is MIT or public domain.
- **Never read the SD card on the audio task.** The game task reads the
  whole file into PSRAM. The audio task decodes a small piece for each
  block (`drmp3_init_memory()`, `stb_vorbis_open_memory()`). Build dr_mp3
  with `DR_MP3_NO_STDIO`.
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

## Measure a suspect library on the PC first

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

## What to ask the human to listen for

The producer cannot hear the speaker. Ask for each item by name: "it
works" does not say which of them the human listened to.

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
