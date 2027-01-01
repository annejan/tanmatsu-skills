# ESP32-P4 vector instructions (PIE, `esp.*`)

Every instruction that Espressif's assembler knows for the ESP32-P4's vector unit: what it does, its operands and limits, and
what differs between chip revisions. The opcode table is in `pie-simd-encodings.md`.

**Sources**, and how far to trust each:

| Mark | Meaning |
|---|---|
| **badge** | a probe app ran the instruction on a Tanmatsu and the result agreed with the pseudocode here in every state that was tried |
| **Espressif** | described by Espressif, not yet run by the probe |
| **not there** | tried on the badge: this chip revision does something else with the opcode |

The probe: chip **revision 1.0**, 360 MHz, 1 January 2027. Registers and memory: 354 instructions (the 412 names without the hardware loop, the scalar DSP
names and the two that only revision 3 has), 113632 register states, and 64000 more with other rounding modes and with misaligned addresses. A program on the PC with the pseudocode of this document had to give the same registers, memory and flags. Revision 3 was not tried.

- Names, operand order, operand limits and opcodes: read out of GNU assembler 2.45 (esp-15.2.0_20251204) by script, and tried.
- What the instructions do: ESP32-P4 Technical Reference Manual v1.0 (16 November 2026), chapter 4, told here in other words.
  **That chapter is about revision 3** (`Xespv2p2`). Where revision 1 is known to differ it is said.
- Also espressif/esp-dl, [`tools/agents/skills/esp32p4-pie-simd`](https://github.com/espressif/esp-dl/tree/11edaa0007937e5a5173cc5d16f1caf828111c52/tools/agents/skills/esp32p4-pie-simd)
  (11edaa00), MIT, Copyright (c) 2021 Espressif Systems (Shanghai) Co., Ltd.: see `ESP-DL-LICENSE`. Parts of this document are adapted from it.
  Espressif tested it on revisions 0.1 and 3.1. It leaves out names and has some wrong formulas; they are noted where they matter.

## Rules

### Which version for which chip

| Chip revision | `-march` ends in | Instruction set |
|---|---|---|
| below 3.0 (the Tanmatsu and the Konsool: 1.x) | `_xespv2p1` | 410 names |
| 3.0 and up | `_xespv2p2` (or `_xespv`, which the assembler takes as 2.2) | the same and `esp.vsl.s32`, `esp.vsl.u32` |

- **The same instruction has another opcode in each version.** `esp.vadd.s16 q0,q1,q2` is `2a84065f` in one and `2a87231b` in the
  other. Code for one is rubbish on the other, and some opcodes are another valid instruction there: the other chip need not trap. Only
  `esp.addx2`, `addx4`, `subx2`, `subx4`, `esp.sat` and the hardware loop are the same in both. Assemble per chip; never ship opcodes as numbers.
- ESP-IDF 6 chooses by `CONFIG_ESP32P4_SELECTS_REV_LESS_V3=y` (`components/soc/project_include.cmake`). GCC 14.2 (ESP-IDF 5) called
  the first version `_xesppie`; GCC 15.2 refuses that name.
- **Trap in the tools:** a C file compiled with plain `-march=..._xespv` is marked as version 2.1 in the object file, but holds 2.2
  code. `objdump` then shows `.insn 4, 0x...` or a wrong name. Use `riscv32-esp-elf-objdump-xespv2p2`, or write `_xespv2p2`.
- Revision 3 adds a last operand to many instructions: `sat` (the default) or `trunc`, and a rounding mode, `dyn` by default. Without
  them the source is the same for both chips. The column "rev 3 adds" names them.

### Registers

| Register | Bits | What it is |
|---|---|---|
| `q0` to `q7` | 128 | 16 lanes of 8 bits, 8 of 16 or 4 of 32. Lane 0 is the lowest bits and the lowest address |
| `QACC_L`, `QACC_H` | 256 each | **together 512 bits**: 16 sums of 32 bits (8-bit data) or 8 sums of 64 bits (16-bit data) |
| `XACC` | 40 | one sum over all lanes |
| `SAR` | 6 | shift amount for `vmul`, `cmul`, `vsl`, `vsr`, `fft.cmul`, `fft.ams` |
| `SAR_BYTE` | 4 | offset of an unaligned address, for `src.q`, `srcq` and `fft.ams.*.uaup` |
| `UA_STATE` | 128 | only for `fft.ams.*.uaup` |
| `FFT_BIT_WIDTH` | 4 | only for `fft.bitrev` |
| `CFG` | 32 | rounding, saturation flag, misaligned access |

- **Scalar operands of vector instructions: only x8 to x15 (`s0`, `s1`, `a0` to `a5`) and x24 to x31 (`s8` to `s11`, `t3` to `t6`).** The
  assembler refuses `t0` or `sp`. `addx*`, `subx*`, `esp.sat` and the hardware loop take all 32.
- **An instruction must not write the same q register twice** (say `qz` = `qv` of `vext`, or `qu` = `qv` of `vadd.*.ld`): illegal instruction, cause 0x1f. Seen on
  the badge with `vext`, `vldext`, `vldhbc`, `r2bf`, `fft.ams` and the widening `vmul`; for the forms with a load the manual says it. The assembler does not warn. Loading over a *source* is fine and common: the arithmetic uses the old value.

### Memory and alignment

- An access of 16 bytes wants an address that is a multiple of 16, of 8 bytes a multiple of 8, and so on. Nothing traps if it is not. What happens is
  chosen by two bits of `CFG`, and **at the start of an app loads and stores differ** (`CFG` = 1 on both cores; the manual prints 0):

  | | bit | at the start | bit = 0 | bit = 1 |
  |---|---|---|---|---|
  | loads | 1, `mis_ld` | **0** | the low address bits are cleared: data from the block below, wrong without a word | the exact address |
  | stores | 0, `mis_st` | **1** | the low address bits are cleared: the block below is overwritten | the exact address |

  So `esp.vst.128.ip` to any address works as the app starts, and `esp.vld.128.ip` from any address works after `CFG` bit 1 is set. All loads and
  stores follow this, also the small ones and those inside other instructions. It costs extra accesses.
- **Leave `mis_ld` off where `usar` and `src.q` are used**: with it on, `usar` loads from the exact address, and `src.q` then shifts again.
- For a run of unaligned data use `esp.ld.128.usar.*` and `esp.src.q*`: one load for each 16 bytes.
- `malloc` and `std::vector` in PSRAM give multiples of 4. Ask for 16: `heap_caps_aligned_alloc(16, ...)`, `alignas(16)`.
- The pointer moves by the written step, also when the access was forced down.

### Result too big: clamp or wrap

| | below revision 3 | revision 3 |
|---|---|---|
| `vadd`, `vsub`, `vsadds`, `vssubs`, `vmul`, `cmul`, `vrelu`, `vprelu`, `fft.r2bf`, sums in QACC and XACC, `srs` | **clamp** | clamp; `trunc` wraps |
| `srcmb` | last operand: 1 clamps, 0 takes the low bits | the same; left out means clamp |
| `vsl.32`, `vsld.*`, and `vsrd.*` with a negative amount | **wrap** | **clamp**; `trunc` wraps |

The shifts are the only place where the same source gives another result (esp-dl, run on both chips). Below revision 3 there is no wrapping add or multiply.
The column "below revision 3" is what the badge does. `vmul.s16.s8xs8`, `vmul.s32.s16xs16` and `vabs` do not clamp there.

### Rounding

A right shift after a multiply, and `vsr`, `vsld`, `vsrd`, `srcmb`, `srs`, round by the mode in `CFG` bits 7 to 4:

| Value | Name on revision 3 | Rounds | 2.5 | -2.5 | 1.6 | -1.6 |
|---|---|---|---|---|---|---|
| 0 | `rdn` | down (the default: same as `>>` in C) | 2 | -3 | 1 | -2 |
| 1 | `rup` | up | 3 | -2 | 2 | -1 |
| 2 | `raz` | away from zero | 3 | -3 | 2 | -2 |
| 3 | `rtz` | towards zero | 2 | -2 | 1 | -1 |
| 4 | `rhaz` | nearest, halves away from zero | 3 | -3 | 2 | -2 |
| 5 | `rhtz` | nearest, halves towards zero | 2 | -2 | 2 | -2 |
| 6 | `rne` | nearest, halves to even | 2 | -2 | 2 | -2 |
| 7 | `dyn` | in an instruction: use CFG. In CFG: round down, and set the flag if anything was lost | 2 | -3 | 1 | -2 |

On revision 3 the mode can also be the last operand: `esp.vmul.s16 q0, q1, q2, sat, rne`. **On revision 1.0 all eight modes work
through CFG**, for every shift in this document, also those inside `srcmb`, `srs`, `vrelu`, `vprelu`, `cmul` and the `fft` instructions. A left shift does not round.

### CFG

| Bit | Name | |
|---|---|---|
| 0 | `mis_st` | 1 = the chip handles misaligned stores |
| 1 | `mis_ld` | 1 = the chip handles misaligned loads |
| 2 | `vxsat` | something was clamped since CFG was last read (read only; only while bit 8 is set) |
| 3 | `rm_exc` | rounding mode 7 lost bits (read only) |
| 7:4 | `vxrm` | rounding mode |
| 8 | `vxsat_en` | switches `vxsat` on |

Bits 0, 1 and 4 to 8 (0x1f3) can be written; all others read 0. Value at the start of an app on the badge: 1, on both cores. The flags came on exactly when
the pseudocode here clamps something or drops bits. `vclamp`, `vsat` and `esp.sat` do not set `vxsat`.
**`vxsat` stays on** through instructions that clamp nothing, **and reading CFG switches it off**. So one read after a loop tells whether anything in it was clamped;
read CFG once before the loop to start clean.

**ESP-IDF does not save CFG with a task** (v6.1.1, `portasm.S`, `pie_save_regs`: it saves q0 to q7, QACC, UA_STATE, XACC, SAR, SAR_BYTE and
FFT_BIT_WIDTH). A task that changes CFG changes it for every task on that core. Set it at the start of a kernel if you need it, and put it back.

### FreeRTOS, interrupts, C

- The unit is off when a task starts. The first vector instruction traps, ESP-IDF switches it on, and **pins the task to that core** from then on.
- **Never in an interrupt handler**: ESP-IDF aborts.
- Registers are saved only when another task on the same core uses the unit.
- The compiler knows nothing of q0 to q7: it takes no `"q0"` as a clobber and keeps nothing in them between two `asm` blocks. So write
  each loop as one block. The same goes for QACC, XACC and SAR.
- The constraint `"cr"` gives x8 to x15. For x24 to x31 name the register yourself: `register int n asm("t3")`.

```c
/* d[i] = a[i] + b[i], clamped to 65535. n: multiple of 8. All pointers: multiple of 16. */
void add_u16(uint16_t *d, const uint16_t *a, const uint16_t *b, uint32_t n)
{
    uint32_t blocks = n / 8;
    if (!blocks) return;
    __asm__ volatile(
        ".option push                 \n"
        ".option norvc                \n"
        "1:                           \n"
        "esp.vld.128.ip q0, %[a], 16  \n"
        "esp.vld.128.ip q1, %[b], 16  \n"
        "addi           %[n], %[n], -1\n"   /* between the load and its use: no stall */
        "esp.vadd.u16   q2, q0, q1    \n"
        "esp.vst.128.ip q2, %[d], 16  \n"
        "bnez           %[n], 1b      \n"
        ".option pop                  \n"
        : [d] "+cr"(d), [a] "+cr"(a), [b] "+cr"(b), [n] "+r"(blocks)
        : : "memory");
}
```

### The hardware loop

**Do not use `esp.lp.*` on a chip below revision 3.** Espressif's list of faults there (espressif/esp-dl b6536f00), and what 272000 loops on the badge showed:

1. The counter has 12 bits. 4096 or more is cut without a word, and a count that becomes 0 runs once. Revision 3 has 24 bits.
   **Badge: true.** 5000 gives 904 rounds; 0, 4096 and 8192 give 1.
2. A loop of fewer than 6 instructions (24 bytes), or one that ends on a vector or FPU instruction, can run a wrong number of times. Seen by Espressif on
   revision 0.1: loops of two vector instructions stopped after 2 rounds in every other run, with interrupts off.
   **Badge: the length did not matter** (1 to 8 instructions). **The last instruction does**, see below.
3. Its state can be lost when an interrupt or a task switch comes (`SOC_CPU_HAS_HWLOOP_STATE_BUG` in ESP-IDF).
   **Badge: no loss by an interrupt alone**, with a scalar integer instruction last.

**What goes wrong on the badge: one round is missing when the last instruction traps.** FPU and vector instructions do that without your doing: when their unit is
off, the first one traps, ESP-IDF switches the unit on, and the program goes on.

| Last instruction | Rounds lost |
|---|---|
| `fadd.s`, `fmul.s`, `fmadd.s`, `fdiv.s`, `fmv.x.w`, `flw`, `fsw` | one, in 7 to 27 of 300 loops of 4000 rounds with interrupts on; never with interrupts off. ESP-IDF v6.1.1 switches the FPU off at each interrupt (`portasm.S`) |
| the same `fadd.s` and one `nop` behind it | none |
| a vector instruction (load, store, `vmul`, `vmulas`, `srcmb`) that is also the first one since the task got the core | one, the first time, in all 11 loops of that kind. The unit is off after a change of task |
| a vector instruction, with another one before it in the loop or just in front of it | none |
| scalar integer, also `lw`, `sw`, `mul`, `divu` | none |

That a trap is the cause follows from these cases and from ESP-IDF's code; the trap itself was not recorded. A change of task in the middle of a loop was not tried.

So use `addi` and `bnez`, and unroll: they cost 2 to 3 cycles a round. If you must use the hardware loop on revision 1: count below 4096, and a scalar integer
instruction or a `nop` last. On revision 3: a count of 0 must be skipped by your own branch, the last instruction must not be a branch,
and the body needs 4-byte instructions (`.option norvc`).

### Speed

Measured on the badge: revision 1.0, 360 MHz, 1 January 2027, with code and data in the cache. Nothing here says what a miss or PSRAM costs.

**Every vector instruction takes 1 cycle, also with a load or store built in**, if nothing waits. Only waiting for a result costs more.
A row of the same instruction with the same registers took 2 each for `srcmb`, `srs`, `vrelu`, `max.*.a`, `min.*.a`, `movi.*.a` and `movx.r.*`: put other
instructions between them.

Column "ready" in the tables: 1 = the next instruction can use the result at once; 2 = one cycle is lost if the next instruction needs it; any other instruction
can stand between. A number in brackets is the manual's (for revision 3) and was not measured for this form. Where both exist they agree, but for
`vsadds` (manual 2, badge 1) and XACC, where the reader matters: the number is for `esp.movx.r.xacc.l`, and `srs` after `vmulas.*.xacc` needs one cycle more.

| First | Then | Cycles lost |
|---|---|---|
| any load, `vmul`, `cmul`, `vrelu`, `vprelu`, `srcmb` | arithmetic on the result | 1 |
| `vadd`, `vsub`, `vmax`, `vcmp`, bits, shifts, `vzip`, `src.q` | anything but the index of `ldxq` | 0 |
| any load, `vmul`, `vadd` | `vst` of the result | 0: a store does not wait for its data |
| load or `vmul` | its result is the index of `ldxq.32` | 2 (`vadd`: 1) |
| `vmulas` | the next `vmulas` into the same QACC or XACC | 0 |
| `vmulas.*.qacc` | `srcmb` | 1 |
| `vmulas.*.xacc` | `srs` / `movx.r.xacc.l` | 2 / 1 |
| `movi.*.a`, `max.*.a`, `min.*.a`, `movx.r.*`, `srs` | scalar use of `rd` | 1 |
| `lw` | `movi.32.q` of the value | 1 |
| `movx.w.sar`, `movx.w.sar.bytes`, `movx.w.cfg`, `usar` | the instruction that uses it | 0 |
| `vst` | `vld` or `lw` at the same address, 0 or 1 instructions later | 2 |
| `sw` | `vld` at the same address | 2 |

| Other things | Cycles |
|---|---|
| unaligned `vld.128` or `vst.128` with the `CFG` bit on (address 5 above a multiple of 16) | 5 |
| unaligned `vadd.*.ld.incp` / `vld.l.64` / `vldbc.32`, the same way | 5 / 4 / 3 |
| `src.q.ld`, 16 bytes from any address | 1, or 2 if the next one needs the block that it loaded |
| `fence rw, rw` | 5; a `vst` and a fence together 8 |
| `fadd.s` that needs the one before | 4 |

### Advice from these numbers

- **Put the load or store into the arithmetic.** `vmulas.s16.qacc.ld.ip` is 1 cycle; `vld.128.ip` and `vmulas.s16.qacc` are 2, and 3 if the second needs what
  the first loads. The load is for the next round: it is always one step ahead of the arithmetic.
- **Put something useful between a load and its use**: the second load, or the `addi` of the loop. Then nothing is lost. There is no need to keep a store away from its data.
- **Unaligned data: `usar` and `src.q.ld`, not the `CFG` bit**: 1 to 2 cycles for 16 bytes against 5. Unaligned stores work without doing anything, and that hides their price:
  the same 5. Align the destination, and shift the sources. The `CFG` way is good for the odd block at the end.
- **Widening, multiplying and packing do not cost extra each**, so count instructions: a kernel takes about its number of instructions plus 2 to 3 for the loop. Unroll until
  that is small.
- **Take single values out of a register with `movi.32.a`** (1 cycle, 2 if used at once), not through memory (see the next part: a store, a fence and a load).
- A table lookup by `ldxq.32` waits up to 2 cycles for its index and gives one lane. Calculate all indexes first.
- Real frames gain less than the kernel does: memory is the limit more often than arithmetic.

### Pitfalls

- SAR keeps its old value. A `vmul` after someone else's shift gives small numbers.
- 8-bit multiplies and 32-bit shifts use 5 bits of SAR, 16-bit multiplies 6.
- `srcmb` and `srs` change the accumulator that they read.
- `vext`, `vldext`, `vmul.s16.s8xs8`, `vmul.s32.s16xs16` and `fft.r2bf` have **two** destinations, written first.
- `vzip`, `vunzip`, `slci`, `srci`, `slcxxp`, `srcxxp` and `src.q.qup` change a register that looks like a source.
- There is no load through a table for all lanes (no gather), no select, no float, no division, no 32-bit multiply and no horizontal add other than XACC.
- **After a 16-byte store, the upper 8 bytes read back too early are old data.** Nearly every try on the badge, in internal memory and in PSRAM:

  | Store, then a load of the same bytes | 0 or 1 instructions between | 2 or more |
  |---|---|---|
  | `vst.128` or `vadd.*.st`, then `lw`, `lhu`, `flw`, `vldbc.32`, `vld.h.64` of bytes 8 to 15 | **old data** | right |
  | the same, of bytes 0 to 7 | right | right |
  | `vst.128`, then `vld.128` | right | right |
  | `vst.l.64`, `vst.h.64`, then `lw` | right | right |
  | `sw`, `fsw`, then any vector load | right | right |

  One other store, load, `vadd` or taken branch between them does not help. The data was in the cache; two instructions may not be enough when it is not. So put
  `fence rw, rw` between them (also `fence w, r` was right), store the halves with `vst.l.64` and `vst.h.64`, or get the value with `esp.movi.32.a`.
  In one program a vector stored and loaded again three instructions later went wrong beside a busy DMA (annejan/tanmatsu-masagin ba432e5; on the badge).
  Keep such values in a register.
- Compare a new kernel with a C twin on random data, on the badge, under load.

## Notation

```
q.s8[0..15]  q.s16[0..7]  q.s32[0..3]     lanes, signed; u8, u16, u32 unsigned; x8 = s8 or u8 as the name says
acc32[0..15]    QACC as 32-bit lanes: 0..7 = QACC_L, 8..15 = QACC_H
acc64[0..7]     QACC as 64-bit lanes: 0..3 = QACC_L, 4..7 = QACC_H
M128[a]         16 bytes at a, after the alignment rule above; M8, M16, M32, M64 likewise
sat_T(v)        v clamped to the range of T          sat(v)   clamped to the width of that accumulator lane
shr(v, n)       v / 2^n, rounded by the rounding mode (by default: down)
{a, b}          joined bits, a is the high part
```

All sources are read before anything is written. Where an instruction has a `qu` and a memory part, `qu` is the register that is loaded or stored.
Names of instructions with a memory part are built from the plain one:

| Ending | At the same time |
|---|---|
| `.ld.incp`, `.ld.ip`, `.ld.xp` | `qu = M128[rs1]`, then `rs1` += 16, the immediate, or `rs2` |
| `.st.incp`, `.st.ip`, `.st.xp` | `M128[rs1] = qu` (the old `qu`), then the same |

## Loads and stores

### Plain loads

```
vld.128    qu = M128[rs1]
vld.l.64   qu[63:0]   = M64[rs1]      the other half of qu stays
vld.h.64   qu[127:64] = M64[rs1]      the other half of qu stays
then       rs1 += imm (.ip)  or  rs1 += rs2 (.xp)
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vld.128.ip qu, rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | badge |
| `esp.vld.128.xp qu, rs1, rs2` |  |  | 2 | badge |
| `esp.vld.h.64.ip qu, rs1, imm` |  | imm −1024 to 1016 step 8 | (2) | badge |
| `esp.vld.h.64.xp qu, rs1, rs2` |  |  | (2) | badge |
| `esp.vld.l.64.ip qu, rs1, imm` |  | imm −1024 to 1016 step 8 | (2) | badge |
| `esp.vld.l.64.xp qu, rs1, rs2` |  |  | (2) | badge |

### Plain stores

```
vst.128    M128[rs1] = qu
vst.l.64   M64[rs1]  = qu[63:0]
vst.h.64   M64[rs1]  = qu[127:64]
then       rs1 += imm (.ip)  or  rs1 += rs2 (.xp)
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vst.128.ip qu, rs1, imm` |  | imm −2048 to 2032 step 16 |  | badge |
| `esp.vst.128.xp qu, rs1, rs2` |  |  |  | badge |
| `esp.vst.h.64.ip qu, rs1, imm` |  | imm −1024 to 1016 step 8 |  | badge |
| `esp.vst.h.64.xp qu, rs1, rs2` |  |  |  | badge |
| `esp.vst.l.64.ip qu, rs1, imm` |  | imm −1024 to 1016 step 8 |  | badge |
| `esp.vst.l.64.xp qu, rs1, rs2` |  |  |  | badge |

### Broadcast loads

One element from memory goes to every lane. The address needs the alignment of the element only.
```
for every lane i of W bits:  qu.uW[i] = MW[rs1]          W = 8, 16, 32
then  rs1 += imm (.ip)  or  rs1 += rs2 (.xp)
```
ESP-IDF before 5.5.2 had an assembler that scaled the step of `.8.ip` by 4 and of `.16.ip` by 2
(esp-dl). With a newer one the step is in bytes. A step of 0 is the same in all.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vldbc.8.ip qu, rs1, imm` |  | imm −128 to 127 | 2 | badge |
| `esp.vldbc.8.xp qu, rs1, rs2` |  |  | 2 | badge |
| `esp.vldbc.16.ip qu, rs1, imm` |  | imm −256 to 254 step 2 | 2 | badge |
| `esp.vldbc.16.xp qu, rs1, rs2` |  |  | 2 | badge |
| `esp.vldbc.32.ip qu, rs1, imm` |  | imm −512 to 508 step 4 | 2 | badge |
| `esp.vldbc.32.xp qu, rs1, rs2` |  |  | 2 | badge |

### Loads that widen or double

All of these read **16 bytes** and fill **two** registers: the first gets the low 8 bytes, the second the high 8.
```
d = M128[rs1]
vldext.x8    qu.x16[i] = ext(d.x8[i])     qz.x16[i] = ext(d.x8[i+8])     i = 0..7
vldext.x16   qu.x32[i] = ext(d.x16[i])    qz.x32[i] = ext(d.x16[i+4])    i = 0..3
vldhbc.16    qu.u16[2i] = qu.u16[2i+1] = d.u16[i]
             qz.u16[2i] = qz.u16[2i+1] = d.u16[i+4]                      i = 0..3
then  rs1 += imm (.ip), rs2 (.xp), 16 (.incp)
```
`ext` extends the sign for `s` and with zeros for `u`.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vldext.s8.ip qu, qz, rs1, imm` |  | imm −128 to 112 step 16 | 2 | badge |
| `esp.vldext.s8.xp qu, qz, rs1, rs2` |  |  | 2 | badge |
| `esp.vldext.s16.ip qu, qz, rs1, imm` |  | imm −128 to 112 step 16 | 2 | badge |
| `esp.vldext.s16.xp qu, qz, rs1, rs2` |  |  | 2 | badge |
| `esp.vldext.u8.ip qu, qz, rs1, imm` |  | imm −128 to 112 step 16 | 2 | badge |
| `esp.vldext.u8.xp qu, qz, rs1, rs2` |  |  | 2 | badge |
| `esp.vldext.u16.ip qu, qz, rs1, imm` |  | imm −128 to 112 step 16 | 2 | badge |
| `esp.vldext.u16.xp qu, qz, rs1, rs2` |  |  | 2 | badge |
| `esp.vldhbc.16.incp qu, qz, rs1` |  |  | 2 | badge |

### One word at an address from a lane

```
a = rs1 + 4 * qw.s16[sel8]
ldxq.32   qu.u32[sel4] = M32[a]           the other lanes of qu stay
stxq.32   M32[a] = qu.u32[sel4]
```
One lane per instruction: this is not a gather. **The index is signed** (-32768 to 32767), and **`rs1` does not change**. The manual does not say that
the index is signed; esp-dl says that `rs1` becomes `a`. Both settled on the badge.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.ldxq.32 qu, qw, rs1, sel4, sel8` |  | sel4 0 to 3; sel8 0 to 7 | 2 | badge |
| `esp.stxq.32 qu, qw, rs1, sel4, sel8` |  | sel4 0 to 3; sel8 0 to 7 |  | badge |

### QACC, XACC and UA_STATE from and to memory

```
ld.qacc.l.l   QACC_L[127:0]   = M128[rs1]          ld.qacc.l.h   QACC_L[255:128] = M128[rs1]
ld.qacc.h.l   QACC_H[127:0]   = M128[rs1]          ld.qacc.h.h   QACC_H[255:128] = M128[rs1]
st.qacc.*     the same four parts, to memory
ldqa.x8       acc32[i] = ext(M128[rs1].x8[i])      i = 0..15
ldqa.x16      acc64[i] = ext(M128[rs1].x16[i])     i = 0..7
ld.xacc       XACC = low 40 bits of M64[rs1]
st.s.xacc     M64[rs1] = XACC, sign extended to 64 bits
st.u.xacc     M64[rs1] = XACC, zero extended to 64 bits
ld/st.ua.state   UA_STATE from / to M128[rs1]
then  rs1 += imm (.ip)  or  rs1 += rs2 (.xp)
```
esp-dl's text gives 20 and 40 bits for the lanes of `ldqa`. That is the older ESP32-S3; the manual gives 32 and 64.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.ld.qacc.h.h.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | badge |
| `esp.ld.qacc.h.l.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | badge |
| `esp.ld.qacc.l.h.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | badge |
| `esp.ld.qacc.l.l.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | badge |
| `esp.ld.ua.state.ip rs1, imm` |  | imm −2048 to 2032 step 16 | (2) | badge |
| `esp.ld.xacc.ip rs1, imm` |  | imm −1024 to 1016 step 8 | 1 | badge |
| `esp.ldqa.s8.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | badge |
| `esp.ldqa.s8.128.xp rs1, rs2` |  |  | 2 | badge |
| `esp.ldqa.s16.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | badge |
| `esp.ldqa.s16.128.xp rs1, rs2` |  |  | 2 | badge |
| `esp.ldqa.u8.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | badge |
| `esp.ldqa.u8.128.xp rs1, rs2` |  |  | 2 | badge |
| `esp.ldqa.u16.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | badge |
| `esp.ldqa.u16.128.xp rs1, rs2` |  |  | 2 | badge |
| `esp.st.qacc.h.h.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 |  | badge |
| `esp.st.qacc.h.l.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 |  | badge |
| `esp.st.qacc.l.h.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 |  | badge |
| `esp.st.qacc.l.l.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 |  | badge |
| `esp.st.s.xacc.ip rs1, imm` |  | imm −1024 to 1016 step 8 |  | badge |
| `esp.st.u.xacc.ip rs1, imm` |  | imm −1024 to 1016 step 8 |  | badge |
| `esp.st.ua.state.ip rs1, imm` |  | imm −2048 to 2032 step 16 |  | badge |

### Data that is not aligned

`usar` loads the aligned block that holds the address and keeps the offset in `SAR_BYTE`. `src.q` then cuts 16 bytes
out of two neighbouring blocks.
```
ld.128.usar   qu = M128[rs1 & ~15];  SAR_BYTE = rs1 & 15;  then rs1 += imm or rs2
src.q         qz = ({qy, qw} >> (8 * SAR_BYTE))[127:0]        qw = block at the lower address, qy = the next one
src.q.qup     the same, and then qw = qy
src.q.ld      qw = ({qy, qw} >> (8 * SAR_BYTE))[127:0];  qu = M128[rs1];  then rs1 += imm or rs2
srcq.128.st   M128[rs1] = ({qy, qw} >> (8 * SAR_BYTE))[127:0];  rs1 += 16
```
`esp.movx.w.sar.bytes` also sets `SAR_BYTE`, so `src.q` shifts by any number of bytes without a load.
`src.q.ld.*` has no separate destination: the result replaces `qw`.

**Only with `CFG` bit 1 (`mis_ld`) off.** With it on, `usar` loads from the exact address and still sets `SAR_BYTE`, so `src.q` shifts data
that is right already, and the result is wrong. The same holds for `fft.ams.*.uaup`.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.ld.128.usar.ip qu, rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | badge |
| `esp.ld.128.usar.xp qu, rs1, rs2` |  |  | 2 | badge |
| `esp.src.q qz, qw, qy` |  |  | 1 | badge |
| `esp.src.q.ld.ip qu, rs1, imm, qw, qy` |  | imm −2048 to 2032 step 16 | qu 2, qw 1 | badge |
| `esp.src.q.ld.xp qu, rs1, rs2, qw, qy` |  |  | qu 2, qw 1 | badge |
| `esp.src.q.qup qz, qw, qy` |  |  | 1 | badge |
| `esp.srcq.128.st.incp qw, qy, rs1` |  |  |  | badge |

## Moving data between registers

### One lane to or from a scalar register

```
movi.W.a   rd = qy.uW[sel]                 zero extended, W = 8, 16, 32
movi.W.q   qy.uW[sel] = rs1[W-1:0]         the other lanes of qy stay
```
The assembler takes 0 to 15 for the 16-bit forms. There are 8 lanes: 8 to 15 are the same as 0 to 7.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.movi.8.a qy, rd, sel16` |  | sel16 0 to 15 | 2 | badge |
| `esp.movi.8.q qy, rs1, sel16` |  | sel16 0 to 15 | 1 | badge |
| `esp.movi.16.a qy, rd, sel16` |  | sel16 0 to 15 | 2 | badge |
| `esp.movi.16.q qy, rs1, sel16` |  | sel16 0 to 15 | 1 | badge |
| `esp.movi.32.a qy, rd, sel4` |  | sel4 0 to 3 | 2 | badge |
| `esp.movi.32.q qy, rs1, sel4` |  | sel4 0 to 3 | 1 | badge |

### Special registers

```
movx.r.X   rd = X, zero extended           movx.w.X   X = low bits of rs1
```
`sar` is 6 bits, `sar.bytes` 4 (a register of its own, not SAR / 8), `fft.bit.width` 4, `xacc.l` the low 32 bits of XACC,
`xacc.h` its high 8, `cfg` see "CFG".

`perf` is a counter that Espressif's texts do not describe. On the badge `esp.movx.r.perf rd, rs1` reads 0 until something was written to it.
Write with `esp.movx.w.perf` what it has to count, and read it with `rs1` = 0 (with `rs1` = 1 to 3 it read 0):

| Written | Counts |
|---|---|
| 1 | cycles in which the vector unit is busy. It is the sum of the next two and of the cycles that an instruction waits for a result |
| 2 | short gaps: cycles with no vector instruction between two that are close together (about 3 after the last one; longer pauses do not count) |
| 3 | vector instructions. `addx*` and the FPU do not count; the `movx` instructions that read the number add 1 or 2 |
| 4 to 14 | nothing, the number stays |
| 0, 15 | nothing, and the number becomes 0 |

Found from the numbers of 13 pieces of code: 64 `vadd` gave 102, 36 and 66; 32 `vmul`, each followed by a `vadd` that needs its result, gave 133, 35
and 66. So 1 minus 2 minus 3 is the number of cycles lost by waiting: 0 and 32. Changing from one of 1 to 3 to another does not clear the number: write 0 first.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.movx.r.cfg rd` |  |  | 2 | badge |
| `esp.movx.r.fft.bit.width rd` |  |  | (2) | badge |
| `esp.movx.r.perf rd, rs1` |  |  | 2 | badge |
| `esp.movx.r.sar rd` |  |  | 2 | badge |
| `esp.movx.r.sar.bytes rd` |  |  | (2) | badge |
| `esp.movx.r.xacc.h rd` |  |  | (2) | badge |
| `esp.movx.r.xacc.l rd` |  |  | (2) | badge |
| `esp.movx.w.cfg rs1` |  |  | (1) | badge |
| `esp.movx.w.fft.bit.width rs1` |  |  | (1) | badge |
| `esp.movx.w.perf rs1` |  |  | (1) | badge |
| `esp.movx.w.sar rs1` |  |  | (1) | badge |
| `esp.movx.w.sar.bytes rs1` |  |  | (1) | badge |
| `esp.movx.w.xacc.h rs1` |  |  | (2) | badge |
| `esp.movx.w.xacc.l rs1` |  |  | (2) | badge |

### Clear

```
zero.q  qz = 0        zero.qacc  QACC_H = QACC_L = 0        zero.xacc  XACC = 0
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.zero.q qz` |  |  | 1 | badge |
| `esp.zero.qacc` |  |  | 2 | badge |
| `esp.zero.xacc` |  |  | 1 | badge |

### Vector register to QACC

```
mov.x8.qacc    acc32[i] = ext(qu.x8[i])     i = 0..15
mov.x16.qacc   acc64[i] = ext(qu.x16[i])    i = 0..7
```
The way back is `srcmb`.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.mov.s8.qacc qu` |  |  | 2 | badge |
| `esp.mov.s16.qacc qu` |  |  | 2 | badge |
| `esp.mov.u8.qacc qu` |  |  | 2 | badge |
| `esp.mov.u16.qacc qu` |  |  | 2 | badge |

### Widen

**Two destinations first, the source last.**
```
vext.x8    qz.x16[i] = ext(qw.x8[i])     qv.x16[i] = ext(qw.x8[i+8])      i = 0..7
vext.x16   qz.x32[i] = ext(qw.x16[i])    qv.x32[i] = ext(qw.x16[i+4])     i = 0..3
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vext.s8 qz, qv, qw` |  |  | 1 | badge |
| `esp.vext.s16 qz, qv, qw` |  |  | 1 | badge |
| `esp.vext.u8 qz, qv, qw` |  |  | 1 | badge |
| `esp.vext.u16 qz, qv, qw` |  |  | 1 | badge |

### Zip and unzip

All registers are read and written. N lanes of W bits in a register.
```
vzip.W  qx, qy       s = x0, y0, x1, y1, ...             qx = first N of s, qy = last N
vunzip.W  qx, qy     s = all lanes of qx, then of qy      qx = s0, s2, s4, ...   qy = s1, s3, s5, ...
vzipt.W  qx, qy, qw     s = x0, y0, w0, x1, y1, w1, ...   qx = first N, qy = middle N, qw = last N
vunzipt.W  qx, qy, qw   s = all lanes of qx, qy, qw       qx = s0, s3, ...  qy = s1, s4, ...  qw = s2, s5, ...
```
The `t` forms make and split three-part pixels (RGB888 with `.8`).

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vunzip.8 qx, qy` |  |  | 1 | badge |
| `esp.vunzip.16 qx, qy` |  |  | 1 | badge |
| `esp.vunzip.32 qx, qy` |  |  | 1 | badge |
| `esp.vunzipt.8 qx, qy, qw` |  |  | 1 | badge |
| `esp.vunzipt.16 qx, qy, qw` |  |  | 1 | badge |
| `esp.vzip.8 qx, qy` |  |  | 1 | badge |
| `esp.vzip.16 qx, qy` |  |  | 1 | badge |
| `esp.vzip.32 qx, qy` |  |  | 1 | badge |
| `esp.vzipt.8 qx, qy, qw` |  |  | 1 | badge |
| `esp.vzipt.16 qx, qy, qw` |  |  | 1 | badge |

## Arithmetic

### Add and subtract

Result clamped to the lane type on every revision; `trunc` on revision 3 wraps instead.
```
vadd.T     qv.T[i] = sat_T(qx.T[i] + qy.T[i])
vsub.T     qv.T[i] = sat_T(qx.T[i] - qy.T[i])
vsadds.T   qv.T[i] = sat_T(qx.T[i] + T(rs1))         the low 8 or 16 bits of rs1
vssubs.T   qv.T[i] = sat_T(qx.T[i] - T(rs1))
```
An unsigned subtraction stops at 0. (The manual writes only the upper limit in its formula; the badge stops at 0.) There is no 32-bit
`vsadds` or `vssubs`, though a table of the manual lists them.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vadd.s8 qv, qx, qy` | sat |  | 1 | badge |
| `esp.vadd.s8.ld.incp qu, rs1, qv, qx, qy` | sat |  | (qv 1, qu 2) | badge |
| `esp.vadd.s8.st.incp qu, rs1, qv, qx, qy` | sat |  | (1) | badge |
| `esp.vadd.s16 qv, qx, qy` | sat |  | 1 | badge |
| `esp.vadd.s16.ld.incp qu, rs1, qv, qx, qy` | sat |  | qu 2, qv 1 | badge |
| `esp.vadd.s16.st.incp qu, rs1, qv, qx, qy` | sat |  | 1 | badge |
| `esp.vadd.s32 qv, qx, qy` | sat |  | 1 | badge |
| `esp.vadd.s32.ld.incp qu, rs1, qv, qx, qy` | sat |  | (qv 1, qu 2) | badge |
| `esp.vadd.s32.st.incp qu, rs1, qv, qx, qy` | sat |  | (1) | badge |
| `esp.vadd.u8 qv, qx, qy` | sat |  | 1 | badge |
| `esp.vadd.u8.ld.incp qu, rs1, qv, qx, qy` | sat |  | (qv 1, qu 2) | badge |
| `esp.vadd.u8.st.incp qu, rs1, qv, qx, qy` | sat |  | (1) | badge |
| `esp.vadd.u16 qv, qx, qy` | sat |  | 1 | badge |
| `esp.vadd.u16.ld.incp qu, rs1, qv, qx, qy` | sat |  | (qv 1, qu 2) | badge |
| `esp.vadd.u16.st.incp qu, rs1, qv, qx, qy` | sat |  | (1) | badge |
| `esp.vadd.u32 qv, qx, qy` | sat |  | 1 | badge |
| `esp.vadd.u32.ld.incp qu, rs1, qv, qx, qy` | sat |  | (qv 1, qu 2) | badge |
| `esp.vadd.u32.st.incp qu, rs1, qv, qx, qy` | sat |  | (1) | badge |
| `esp.vsadds.s8 qv, qx, rs1` | sat |  | 1 | badge |
| `esp.vsadds.s16 qv, qx, rs1` | sat |  | 1 | badge |
| `esp.vsadds.u8 qv, qx, rs1` | sat |  | 1 | badge |
| `esp.vsadds.u16 qv, qx, rs1` | sat |  | 1 | badge |
| `esp.vssubs.s8 qv, qx, rs1` | sat |  | 1 | badge |
| `esp.vssubs.s16 qv, qx, rs1` | sat |  | 1 | badge |
| `esp.vssubs.u8 qv, qx, rs1` | sat |  | 1 | badge |
| `esp.vssubs.u16 qv, qx, rs1` | sat |  | 1 | badge |
| `esp.vsub.s8 qv, qx, qy` | sat |  | 1 | badge |
| `esp.vsub.s8.ld.incp qu, rs1, qv, qx, qy` | sat |  | (qv 1, qu 2) | badge |
| `esp.vsub.s8.st.incp qu, rs1, qv, qx, qy` | sat |  | (1) | badge |
| `esp.vsub.s16 qv, qx, qy` | sat |  | 1 | badge |
| `esp.vsub.s16.ld.incp qu, rs1, qv, qx, qy` | sat |  | (qv 1, qu 2) | badge |
| `esp.vsub.s16.st.incp qu, rs1, qv, qx, qy` | sat |  | (1) | badge |
| `esp.vsub.s32 qv, qx, qy` | sat |  | 1 | badge |
| `esp.vsub.s32.ld.incp qu, rs1, qv, qx, qy` | sat |  | (qv 1, qu 2) | badge |
| `esp.vsub.s32.st.incp qu, rs1, qv, qx, qy` | sat |  | (1) | badge |
| `esp.vsub.u8 qv, qx, qy` | sat |  | 1 | badge |
| `esp.vsub.u8.ld.incp qu, rs1, qv, qx, qy` | sat |  | (qv 1, qu 2) | badge |
| `esp.vsub.u8.st.incp qu, rs1, qv, qx, qy` | sat |  | (1) | badge |
| `esp.vsub.u16 qv, qx, qy` | sat |  | 1 | badge |
| `esp.vsub.u16.ld.incp qu, rs1, qv, qx, qy` | sat |  | (qv 1, qu 2) | badge |
| `esp.vsub.u16.st.incp qu, rs1, qv, qx, qy` | sat |  | (1) | badge |
| `esp.vsub.u32 qv, qx, qy` | sat |  | 1 | badge |
| `esp.vsub.u32.ld.incp qu, rs1, qv, qx, qy` | sat |  | (qv 1, qu 2) | badge |
| `esp.vsub.u32.st.incp qu, rs1, qv, qx, qy` | sat |  | (1) | badge |

### Absolute value

```
qv.sW[i] = |qy.sW[i]|
```
**The most negative value stays as it is**: -128 gives 0x80, -32768 gives 0x8000, -2^31 gives 0x80000000. So read the result as unsigned, or clamp
first. Espressif's texts do not say this.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vabs.8 qv, qy` |  |  | 1 | badge |
| `esp.vabs.16 qv, qy` |  |  | 1 | badge |
| `esp.vabs.32 qv, qy` |  |  | 1 | badge |

### Maximum and minimum

```
vmax.T   qz.T[i] = max(qx.T[i], qy.T[i])          vmin.T   qz.T[i] = min(qx.T[i], qy.T[i])
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vmax.s8 qz, qx, qy` |  |  | 1 | badge |
| `esp.vmax.s8.ld.incp qu, rs1, qz, qx, qy` |  |  | (qz 1, qu 2) | badge |
| `esp.vmax.s8.st.incp qu, rs1, qz, qx, qy` |  |  | (1) | badge |
| `esp.vmax.s16 qz, qx, qy` |  |  | 1 | badge |
| `esp.vmax.s16.ld.incp qu, rs1, qz, qx, qy` |  |  | (qz 1, qu 2) | badge |
| `esp.vmax.s16.st.incp qu, rs1, qz, qx, qy` |  |  | (1) | badge |
| `esp.vmax.s32 qz, qx, qy` |  |  | 1 | badge |
| `esp.vmax.s32.ld.incp qu, rs1, qz, qx, qy` |  |  | (qz 1, qu 2) | badge |
| `esp.vmax.s32.st.incp qu, rs1, qz, qx, qy` |  |  | (1) | badge |
| `esp.vmax.u8 qz, qx, qy` |  |  | 1 | badge |
| `esp.vmax.u8.ld.incp qu, rs1, qz, qx, qy` |  |  | (qz 1, qu 2) | badge |
| `esp.vmax.u8.st.incp qu, rs1, qz, qx, qy` |  |  | (1) | badge |
| `esp.vmax.u16 qz, qx, qy` |  |  | 1 | badge |
| `esp.vmax.u16.ld.incp qu, rs1, qz, qx, qy` |  |  | (qz 1, qu 2) | badge |
| `esp.vmax.u16.st.incp qu, rs1, qz, qx, qy` |  |  | (1) | badge |
| `esp.vmax.u32 qz, qx, qy` |  |  | 1 | badge |
| `esp.vmax.u32.ld.incp qu, rs1, qz, qx, qy` |  |  | (qz 1, qu 2) | badge |
| `esp.vmax.u32.st.incp qu, rs1, qz, qx, qy` |  |  | (1) | badge |
| `esp.vmin.s8 qz, qx, qy` |  |  | 1 | badge |
| `esp.vmin.s8.ld.incp qu, rs1, qz, qx, qy` |  |  | (qz 1, qu 2) | badge |
| `esp.vmin.s8.st.incp qu, rs1, qz, qx, qy` |  |  | (1) | badge |
| `esp.vmin.s16 qz, qx, qy` |  |  | 1 | badge |
| `esp.vmin.s16.ld.incp qu, rs1, qz, qx, qy` |  |  | (qz 1, qu 2) | badge |
| `esp.vmin.s16.st.incp qu, rs1, qz, qx, qy` |  |  | (1) | badge |
| `esp.vmin.s32 qz, qx, qy` |  |  | 1 | badge |
| `esp.vmin.s32.ld.incp qu, rs1, qz, qx, qy` |  |  | (qz 1, qu 2) | badge |
| `esp.vmin.s32.st.incp qu, rs1, qz, qx, qy` |  |  | (1) | badge |
| `esp.vmin.u8 qz, qx, qy` |  |  | 1 | badge |
| `esp.vmin.u8.ld.incp qu, rs1, qz, qx, qy` |  |  | (qz 1, qu 2) | badge |
| `esp.vmin.u8.st.incp qu, rs1, qz, qx, qy` |  |  | (1) | badge |
| `esp.vmin.u16 qz, qx, qy` |  |  | 1 | badge |
| `esp.vmin.u16.ld.incp qu, rs1, qz, qx, qy` |  |  | (qz 1, qu 2) | badge |
| `esp.vmin.u16.st.incp qu, rs1, qz, qx, qy` |  |  | (1) | badge |
| `esp.vmin.u32 qz, qx, qy` |  |  | 1 | badge |
| `esp.vmin.u32.ld.incp qu, rs1, qz, qx, qy` |  |  | (qz 1, qu 2) | badge |
| `esp.vmin.u32.st.incp qu, rs1, qz, qx, qy` |  |  | (1) | badge |

### Largest or smallest lane to a scalar register

```
max.T.a   rd = max of all lanes qw.T[i]           min.T.a   rd = min of all lanes qw.T[i]
```
`rd` is sign extended for `s`, zero extended for `u`. Its old value plays no part.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.max.s8.a qw, rd` |  |  | 2 | badge |
| `esp.max.s16.a qw, rd` |  |  | 2 | badge |
| `esp.max.s32.a qw, rd` |  |  | 2 | badge |
| `esp.max.u8.a qw, rd` |  |  | 2 | badge |
| `esp.max.u16.a qw, rd` |  |  | 2 | badge |
| `esp.max.u32.a qw, rd` |  |  | 2 | badge |
| `esp.min.s8.a qw, rd` |  |  | 2 | badge |
| `esp.min.s16.a qw, rd` |  |  | 2 | badge |
| `esp.min.s32.a qw, rd` |  |  | 2 | badge |
| `esp.min.u8.a qw, rd` |  |  | 2 | badge |
| `esp.min.u16.a qw, rd` |  |  | 2 | badge |
| `esp.min.u32.a qw, rd` |  |  | 2 | badge |

### Compare

```
vcmp.eq.T   qz[i] = (qx.T[i] == qy.T[i]) ? all ones : 0        vcmp.lt: <      vcmp.gt: >
```
The result is a mask for `andq`, `orq` and `notq`. There is no select instruction and no `<=` or `>=`.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vcmp.eq.s8 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.eq.s16 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.eq.s32 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.eq.u8 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.eq.u16 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.eq.u32 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.gt.s8 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.gt.s16 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.gt.s32 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.gt.u8 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.gt.u16 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.gt.u32 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.lt.s8 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.lt.s16 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.lt.s32 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.lt.u8 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.lt.u16 qz, qx, qy` |  |  | 1 | badge |
| `esp.vcmp.lt.u32 qz, qx, qy` |  |  | 1 | badge |

### Clamp

```
vclamp.s16   qz.s16[i] = clamp(qx.s16[i], -2^sel16, 2^sel16 - 1)
vsat.T       lo = min(T(rs1), T(rs2));  hi = max(T(rs1), T(rs2));  qz.T[i] = clamp(qx.T[i], lo, hi)
```
`vsat` takes its limits from two scalar registers, in either order, as the formula for
`esp.sat` says. In the manual (and in esp-dl) the formula for `vsat` has `min` and `max` swapped, which would
give a constant. The badge does what is written here.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vclamp.s16 qz, qx, sel16` |  | sel16 0 to 15 | 1 | badge |
| `esp.vsat.s8 qz, qx, rs1, rs2` |  |  | 1 | badge |
| `esp.vsat.s16 qz, qx, rs1, rs2` |  |  | 1 | badge |
| `esp.vsat.s32 qz, qx, rs1, rs2` |  |  | 1 | badge |
| `esp.vsat.u8 qz, qx, rs1, rs2` |  |  | 1 | badge |
| `esp.vsat.u16 qz, qx, rs1, rs2` |  |  | 1 | badge |
| `esp.vsat.u32 qz, qx, rs1, rs2` |  |  | 1 | badge |

### Bits

```
andq  qz = qx & qy      orq  qz = qx | qy      xorq  qz = qx ^ qy      notq  qz = ~qx
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.andq qz, qx, qy` |  |  | 1 | badge |
| `esp.notq qz, qx` |  |  | 1 | badge |
| `esp.orq qz, qx, qy` |  |  | 1 | badge |
| `esp.xorq qz, qx, qy` |  |  | 1 | badge |

## Shifts

### Four 32-bit lanes by SAR

```
n = SAR & 31
vsr.s32   qu.s32[i] = shr(qy.s32[i], n)            arithmetic, rounded
vsr.u32   qu.u32[i] = shr(qy.u32[i], n)            zeros come in, rounded
vsl.32    qu.u32[i] = trunc32(qy.u32[i] << n)      below revision 3
vsl.u32   qu.u32[i] = sat_u32(qy.u32[i] << n)      revision 3 only; trunc wraps
vsl.s32   qu.s32[i] = sat_s32(qy.s32[i] << n)      revision 3 only; trunc wraps
```
On revision 3 the name `esp.vsl.32` still assembles, but as `esp.vsl.u32` with saturation. For the old result write
`esp.vsl.u32 q0, q1, trunc`. **Only the low 5 bits of SAR count**: 33 shifts by 1, and 32 does nothing. The manual's chapter on SAR says so, its
text on the instructions says 6 bits; the badge uses 5 (not tried on revision 3).

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vsl.32 qu, qy` |  |  | 1 | badge |
| `esp.vsl.s32 qu, qy` | sat |  | (1) | Espressif |
| `esp.vsl.u32 qu, qy` | sat |  | (1) | Espressif |
| `esp.vsr.s32 qu, qy` | rounding |  | 1 | badge |
| `esp.vsr.u32 qu, qy` | rounding |  | 1 | badge |

### Every lane by its own amount

The amount is a signed field in the same lane of `qw`: 4 bits for `.8`, 5 for `.16`, 6 for `.32`. SAR is not used.
```
n = signed field at the bottom of qw.sW[i]
vsld.W   n >= 0:  qu[i] = qy.sW[i] << n         n < 0:  qu[i] = shr(qy.sW[i], -n)
vsrd.W   n >= 0:  qu[i] = shr(qy.sW[i], n)      n < 0:  qu[i] = qy.sW[i] << -n
```
A left shift that does not fit **wraps below revision 3 and is clamped (signed) on revision 3**, unless it ends in
`trunc`. With the smallest field value (-8, -16, -32) the lane is shifted out.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vsld.8 qu, qy, qw` | sat, rounding |  | 1 | badge |
| `esp.vsld.16 qu, qy, qw` | sat, rounding |  | 1 | badge |
| `esp.vsld.32 qu, qy, qw` | sat, rounding |  | 1 | badge |
| `esp.vsrd.8 qu, qy, qw` | sat, rounding |  | 1 | badge |
| `esp.vsrd.16 qu, qy, qw` | sat, rounding |  | 1 | badge |
| `esp.vsrd.32 qu, qy, qw` | sat, rounding |  | 1 | badge |

### 32 bytes by whole bytes

The two registers are one value of 256 bits, `qy` the high half and `qw` the low half, and **both are written**.
```
slci.2q     {qy, qw} = {qy, qw} << (8 * (sel16 + 1))
srci.2q     {qy, qw} = {qy, qw} >> (8 * (sel16 + 1))
slcxxp.2q   left, with (rs1 & 15) for sel16
srcxxp.2q   right, with (rs1 & 15) for sel16
```
Zeros come in. 1 to 16 bytes: a shift by 0 does not exist. For the `xxp` forms the manual also writes `rs1 += rs2`. **On the badge `rs1` does not
change**, and `rs2` has no effect.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.slci.2q qy, qw, sel16` |  | sel16 0 to 15 | 1 | badge |
| `esp.slcxxp.2q qy, qw, rs1, rs2` |  |  | 1 | badge |
| `esp.srci.2q qy, qw, sel16` |  | sel16 0 to 15 | 1 | badge |
| `esp.srcxxp.2q qy, qw, rs1, rs2` |  |  | 1 | badge |

## Multiply

### Multiply with a result of double width

**Two destinations first, then the two sources.** The result goes to the registers, not to QACC.
```
s16.s8xs8     qz.s16[i] = shr(qx.s8[i] * qy.s8[i], SAR & 31)     qv.s16[i] = same for lane i+8     i = 0..7
s32.s16xs16   qz.s32[i] = shr(qx.s16[i] * qy.s16[i], SAR)        qv.s32[i] = same for lane i+4     i = 0..3
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vmul.s16.s8xs8 qz, qv, qx, qy` | rounding |  | 2 | badge |
| `esp.vmul.s32.s16xs16 qz, qv, qx, qy` | rounding |  | 2 | badge |

### Multiply

```
qz.T[i] = sat_T(shr(qx.T[i] * qy.T[i], n))          n = SAR & 31 for 8 bits, SAR (0..63) for 16 bits
```
Set SAR first: `esp.movx.w.sar`. SAR = 0 gives the plain product, clamped. Clamping is the default on every
revision; `trunc` on revision 3 keeps the low bits. To keep low bits on an older chip, mask the inputs.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vmul.s8 qz, qx, qy` | sat, rounding |  | 2 | badge |
| `esp.vmul.s8.ld.incp qu, rs1, qz, qx, qy` | sat, rounding |  | (2) | badge |
| `esp.vmul.s8.st.incp qu, rs1, qz, qx, qy` | sat, rounding |  | (2) | badge |
| `esp.vmul.s16 qz, qx, qy` | sat, rounding |  | 2 | badge |
| `esp.vmul.s16.ld.incp qu, rs1, qz, qx, qy` | sat, rounding |  | 2 | badge |
| `esp.vmul.s16.st.incp qu, rs1, qz, qx, qy` | sat, rounding |  | 2 | badge |
| `esp.vmul.u8 qz, qx, qy` | sat, rounding |  | 2 | badge |
| `esp.vmul.u8.ld.incp qu, rs1, qz, qx, qy` | sat, rounding |  | (2) | badge |
| `esp.vmul.u8.st.incp qu, rs1, qz, qx, qy` | sat, rounding |  | (2) | badge |
| `esp.vmul.u16 qz, qx, qy` | sat, rounding |  | 2 | badge |
| `esp.vmul.u16.ld.incp qu, rs1, qz, qx, qy` | sat, rounding |  | (2) | badge |
| `esp.vmul.u16.st.incp qu, rs1, qz, qx, qy` | sat, rounding |  | (2) | badge |

### Complex multiply

Lanes in pairs: the even lane (low half) is the real part, the odd lane the imaginary part. (The manual's text says the
opposite; its formulas and the badge say this.) One half of the register is worked on; the other half of `qz` keeps its old value.
```
sel4 bit 0: 0 = low 8 bytes, 1 = high 8 bytes          sel4 bit 1: 0 = x * y, 1 = conj(x) * y
bit 1 = 0:   re = x.re*y.re - x.im*y.im     im = x.re*y.im + x.im*y.re
bit 1 = 1:   re = x.re*y.re + x.im*y.im     im = x.re*y.im - x.im*y.re
qz.re = sat_T(shr(re, n))      qz.im = sat_T(shr(im, n))      n = SAR & 31 for 8 bits, SAR for 16 bits
```
Two pairs for 16 bits, four for 8 bits. In the `u` forms a negative difference becomes 0 (and sets the "clamped" flag, see "CFG").

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.cmul.s8 qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | badge |
| `esp.cmul.s8.ld.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | (2) | badge |
| `esp.cmul.s8.st.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | (2) | badge |
| `esp.cmul.s16 qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | badge |
| `esp.cmul.s16.ld.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | badge |
| `esp.cmul.s16.st.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | badge |
| `esp.cmul.u8 qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | badge |
| `esp.cmul.u8.ld.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | (2) | badge |
| `esp.cmul.u8.st.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | (2) | badge |
| `esp.cmul.u16 qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | badge |
| `esp.cmul.u16.ld.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | (2) | badge |
| `esp.cmul.u16.st.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | (2) | badge |

### Scale only what is not positive

```
vrelu.T    qy.T[i] = qy.T[i] > 0 ? qy.T[i] : sat_T(shr(qy.T[i] * T(rs2), rs1))           in place
vprelu.T   qz.T[i] = qy.T[i] > 0 ? qy.T[i] : sat_T(shr(qy.T[i] * qx.T[i], rs1))
```
The shift is `rs1 & 31` for 8 bits and `rs1 & 63` for 16. For a plain ReLU give `rs2` = 0, or use `vmax` with zeros.
**`vprelu qz, qy, qx, rs1`: the data is the second operand, the factors are the third.** The manual has these two the other way round; the
badge agreed with the line above in every state. `vrelu qy, rs2, rs1` has the factor before the shift.
esp-dl's text has another formula for `vrelu`; the manual's is the right one.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vprelu.s8 qz, qy, qx, rs1` | sat, rounding |  | 2 | badge |
| `esp.vprelu.s16 qz, qy, qx, rs1` | sat, rounding |  | 2 | badge |
| `esp.vrelu.s8 qy, rs2, rs1` | sat, rounding |  | 2 | badge |
| `esp.vrelu.s16 qy, rs2, rs1` | sat, rounding |  | 2 | badge |

## Multiply and add up

### Lane by lane into QACC

```
x8     acc32[i] = sat(acc32[i] + qx.x8[i] * qy.x8[i])        i = 0..15
x16    acc64[i] = sat(acc64[i] + qx.x16[i] * qy.x16[i])      i = 0..7
ldbc.incp:  then qu = one element of 8 or 16 bits from rs1 in every lane;  rs1 += 1 (x8) or 2 (x16)
```
**All** lanes count, 16 for 8 bits and 8 for 16 bits. The limit of `u16` is 2^64 - 1 (the manual says 2^63 - 1 in one place).

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vmulas.s8.qacc qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.s8.qacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | badge |
| `esp.vmulas.s8.qacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.s8.qacc.ldbc.incp qu, rs1, qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.s8.qacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | badge |
| `esp.vmulas.s8.qacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.s16.qacc qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.s16.qacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | badge |
| `esp.vmulas.s16.qacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.s16.qacc.ldbc.incp qu, rs1, qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.s16.qacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | badge |
| `esp.vmulas.s16.qacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.u8.qacc qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.u8.qacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | (2) | badge |
| `esp.vmulas.u8.qacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | (2) | badge |
| `esp.vmulas.u8.qacc.ldbc.incp qu, rs1, qx, qy` | sat |  | (2) | badge |
| `esp.vmulas.u8.qacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | (2) | badge |
| `esp.vmulas.u8.qacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | (2) | badge |
| `esp.vmulas.u16.qacc qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.u16.qacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | (2) | badge |
| `esp.vmulas.u16.qacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | (2) | badge |
| `esp.vmulas.u16.qacc.ldbc.incp qu, rs1, qx, qy` | sat |  | (2) | badge |
| `esp.vmulas.u16.qacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | (2) | badge |
| `esp.vmulas.u16.qacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | (2) | badge |

### All lanes into XACC (dot product)

```
XACC = sat40(XACC + sum over all lanes of qx.T[i] * qy.T[i])
```
40 bits, signed for `s` and unsigned for `u`.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vmulas.s8.xacc qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.s8.xacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | badge |
| `esp.vmulas.s8.xacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.s8.xacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | badge |
| `esp.vmulas.s8.xacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.s16.xacc qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.s16.xacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | badge |
| `esp.vmulas.s16.xacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.s16.xacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | badge |
| `esp.vmulas.s16.xacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.u8.xacc qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.u8.xacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | (qu 2, XACC 3) | badge |
| `esp.vmulas.u8.xacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | (qu 2, XACC 3) | badge |
| `esp.vmulas.u8.xacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | (3) | badge |
| `esp.vmulas.u8.xacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | (3) | badge |
| `esp.vmulas.u16.xacc qx, qy` | sat |  | 2 | badge |
| `esp.vmulas.u16.xacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | (qu 2, XACC 3) | badge |
| `esp.vmulas.u16.xacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | (qu 2, XACC 3) | badge |
| `esp.vmulas.u16.xacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | (3) | badge |
| `esp.vmulas.u16.xacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | (3) | badge |

### Vector times one lane into QACC

```
k = qy.T[sel16]
x8   acc32[i] = sat(acc32[i] + qx.x8[i] * k)  i = 0..15        x16  acc64[i] = sat(acc64[i] + qx.x16[i] * k)  i = 0..7
```
For 16 bits `sel16` 8 to 15 are the same as 0 to 7.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vsmulas.s8.qacc qx, qy, sel16` | sat | sel16 0 to 15 | 2 | badge |
| `esp.vsmulas.s8.qacc.ld.incp qu, rs1, qx, qy, sel16` | sat | sel16 0 to 15 | (2) | badge |
| `esp.vsmulas.s16.qacc qx, qy, sel16` | sat | sel16 0 to 15 | 2 | badge |
| `esp.vsmulas.s16.qacc.ld.incp qu, rs1, qx, qy, sel16` | sat | sel16 0 to 15 | 2 | badge |
| `esp.vsmulas.u8.qacc qx, qy, sel16` | sat | sel16 0 to 15 | 2 | badge |
| `esp.vsmulas.u8.qacc.ld.incp qu, rs1, qx, qy, sel16` | sat | sel16 0 to 15 | (2) | badge |
| `esp.vsmulas.u16.qacc qx, qy, sel16` | sat | sel16 0 to 15 | 2 | badge |
| `esp.vsmulas.u16.qacc.ld.incp qu, rs1, qx, qy, sel16` | sat | sel16 0 to 15 | (2) | badge |

### Complex multiply into QACC

`.l` takes the low 8 bytes and adds to QACC_L, `.h` takes the high 8 bytes and adds to QACC_H. 16 bits: 2 pairs, lanes of
64 bits. 8 bits: 4 pairs, lanes of 32 bits. Even lane = real part.
```
acc[2k]   = sat(acc[2k]   + x.re*y.re - x.im*y.im)
acc[2k+1] = sat(acc[2k+1] + x.im*y.re + x.re*y.im)
```
A normal complex product for every pair. In the manual the last sign is `+` for the first 16-bit pair and `-` for all others: a misprint, the badge
has `+` everywhere.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vcmulas.s8.qacc.h qx, qy` | sat |  | (2) | badge |
| `esp.vcmulas.s8.qacc.h.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | (2) | badge |
| `esp.vcmulas.s8.qacc.h.ld.xp qu, rs1, rs2, qx, qy` | sat |  | (2) | badge |
| `esp.vcmulas.s8.qacc.l qx, qy` | sat |  | (2) | badge |
| `esp.vcmulas.s8.qacc.l.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | (2) | badge |
| `esp.vcmulas.s8.qacc.l.ld.xp qu, rs1, rs2, qx, qy` | sat |  | (2) | badge |
| `esp.vcmulas.s16.qacc.h qx, qy` | sat |  | 2 | badge |
| `esp.vcmulas.s16.qacc.h.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | badge |
| `esp.vcmulas.s16.qacc.h.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | badge |
| `esp.vcmulas.s16.qacc.l qx, qy` | sat |  | 2 | badge |
| `esp.vcmulas.s16.qacc.l.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | badge |
| `esp.vcmulas.s16.qacc.l.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | badge |

### QACC to a vector register

```
n = rs1 (& 31 for 8 bits, & 63 for 16)          .qacc
n = qw.uW[i], at most 31 or 63                  .q.qacc: an amount for every lane
x8    acc32[i] = shr(acc32[i], n);   qu.x8[i]  = sat_x8(acc32[i])  or  low 8 bits        i = 0..15
x16   acc64[i] = shr(acc64[i], n);   qu.x16[i] = sat_x16(acc64[i]) or  low 16 bits       i = 0..7
```
**QACC itself is shifted too.** Read it twice with the same amount and the second result is shifted twice.
The last operand chooses: 1 = clamp, 0 = low bits. Below revision 3 it must be there; `esp.srcmb.s16.qacc q0, a0, 1`
assembles for both. The amount comes from `rs1`, not from SAR. For the `u` forms the manual takes the low bits *before* the shift; the badge takes
them after it, like all others.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.srcmb.s8.q.qacc qu, qw, sat` | rounding | sat 0 to 1 | 2 | badge |
| `esp.srcmb.s8.qacc qu, rs1, sat` | rounding | sat 0 to 1 | 2 | badge |
| `esp.srcmb.s16.q.qacc qu, qw, sat` | rounding | sat 0 to 1 | 2 | badge |
| `esp.srcmb.s16.qacc qu, rs1, sat` | rounding | sat 0 to 1 | 2 | badge |
| `esp.srcmb.u8.q.qacc qu, qw, sat` | rounding | sat 0 to 1 | 2 | badge |
| `esp.srcmb.u8.qacc qu, rs1, sat` | rounding | sat 0 to 1 | 2 | badge |
| `esp.srcmb.u16.q.qacc qu, qw, sat` | rounding | sat 0 to 1 | 2 | badge |
| `esp.srcmb.u16.qacc qu, rs1, sat` | rounding | sat 0 to 1 | 2 | badge |

### XACC to a scalar register

```
XACC = shr(XACC, rs1 & 63)
srs.s   rd = sat_s32(XACC)          srs.u   rd = sat_u32(XACC)
```
XACC itself is shifted too. To read it unchanged use `esp.movx.r.xacc.l` and `.h`.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.srs.s.xacc rd, rs1` | sat, rounding |  | rd 2, XACC 1 | badge |
| `esp.srs.u.xacc rd, rs1` | sat, rounding |  | rd 2, XACC 1 | badge |

## FFT

### Radix-2 butterfly

```
r2bf.s16 qz, qv, qx, qy, sel2
  sel2 = 0:  a = { qy.u64[0], qx.u64[0] }                     b = { qy.u64[1], qx.u64[1] }        {high, low}
  sel2 = 1:  a = { qy.u32[2], qy.u32[0], qx.u32[2], qx.u32[0] }   b = { qy.u32[3], qy.u32[1], qx.u32[3], qx.u32[1] }
  qz.s16[i] = a.s16[i]   + b.s16[i]        qz.s16[i+4] = a.s16[i]   - b.s16[i]         i = 0..3
  qv.s16[i] = a.s16[i+4] + b.s16[i+4]      qv.s16[i+4] = a.s16[i+4] - b.s16[i+4]
r2bf.s16.st.incp qz, qx, qy, rs1, sel4
  qz.s16[i] = qx.s16[i] - qy.s16[i]        M128[rs1].s16[i] = (qx.s16[i] + qy.s16[i]) >> sel4     i = 0..7
  rs1 += 16
```
Results are clamped. The shift by `sel4` rounds by the mode in CFG.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.fft.r2bf.s16 qz, qv, qx, qy, sel2` | sat | sel2 0 to 1 | 1 | badge |
| `esp.fft.r2bf.s16.st.incp qz, qx, qy, rs1, sel4` | sat | sel4 0 to 3 | 1 | badge |

### Complex multiply of one pair

One pair of 16-bit lanes: pair p = lanes 2p and 2p+1. `*.re` is the even lane.
```
p = sel8 >> 1
sel8 even:  re = y.re*x.re + y.im*x.im     im = y.im*x.re - y.re*x.im        y * conj(x)
sel8 odd:   re = y.re*x.re - y.im*x.im     im = y.im*x.re + y.re*x.im        y * x
r = { sat_s16(shr(im, SAR)), sat_s16(shr(re, SAR)) }
ld.xp   sel8 = 0..5:  qz.u32[p] = r;  qu = M128[rs1];  rs1 += rs2
st.xp   sel8 = 6, 7:  (p = 3)  words from high to low:
        upd4 = 0:   M128[rs1] = { r, qu.u32[2], qu.u32[1], qu.u32[0] }
        upd4 = 1:   M128[rs1] = { r, qu.u32[2], h(qy.u32[1]), h(qy.u32[0]) }
        upd4 = 2:   M128[rs1] = { r, h(qy.u32[1]), qu.u32[2], h(qy.u32[0]) }
        h(w) = both 16-bit halves of w: shr(half, sel4);  rs1 += rs2
```
**The assembler takes more than the chip does.** `ld.xp` with `sel8` 6 or 7, and `st.xp` with `sel8` 0 to 5 or with `upd4` = 3, stop the program with
an illegal instruction (cause 0x1f).

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.fft.cmul.s16.ld.xp qu, rs1, rs2, qz, qy, qx, sel8` | sat | sel8 0 to 7 | 2 | badge |
| `esp.fft.cmul.s16.st.xp qy, qx, qu, rs1, rs2, sel8, upd4, sel4` | sat | sel8 0 to 7; upd4 0 to 3; sel4 0 to 3 |  | badge |

### Add, multiply, subtract (real FFT)

Each form works on one pair p of 16-bit lanes: p = 0 for `ld.incp.uaup`, 1 for `ld.incp`, 2 for `ld.r32.decp`, 3 for
`st.incp`. Sub-words below are of that pair; re = even lane.
```
s = x.re + w.re     d = x.im - w.im     u = x.re - w.re     v = x.im + w.im
sel2 = 0:  m = shr(u*y.re - v*y.im, SAR)     n = shr(u*y.im + v*y.re, SAR)
sel2 = 1:  m = shr(v*y.im + u*y.re, SAR)     n = shr(v*y.re - u*y.im, SAR)
qz.pair = { sat_s16(d + n), sat_s16(s + m) }          {im, re}
qv.pair = { sat_s16(n - d), sat_s16(s - m) }
ld.incp        qu = M128[rs1];  rs1 += 16
ld.incp.uaup   t = M128[rs1];  qu = ({t, UA_STATE} >> (8 * SAR_BYTE))[127:0];  UA_STATE = t;  rs1 += 16
ld.r32.decp    qu = the four words of M128[rs1] in reverse order;  rs1 -= 16
st.incp        the sums go to rs2 and the differences to qz:  qz.pair = { n - d, s - m }
               sel2 = 1:  M128[rs1] = { qu.u32[2], qu.u32[1], qu.u32[0], old rs2 }
               sel2 = 0:  the same with shr(lane, 1) for every 16-bit lane
               rs2 = { d + n, s + m };  rs1 += 16
```
The manual has clear misprints here (for `r32.decp` the first two lines read `qy` where the others read `qw`; for
`st.incp` a `qv` that is no operand, and the store address `rs2`). The lines above are what the badge does.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.fft.ams.s16.ld.incp qu, rs1, qz, qv, qx, qw, qy, sel2` | sat | sel2 0 to 1 | 2 | badge |
| `esp.fft.ams.s16.ld.incp.uaup qu, rs1, qz, qv, qx, qw, qy, sel2` | sat | sel2 0 to 1 | 2 | badge |
| `esp.fft.ams.s16.ld.r32.decp qu, rs1, qz, qv, qx, qw, qy, sel2` | sat | sel2 0 to 1 | 2 | badge |
| `esp.fft.ams.s16.st.incp qu, qz, rs2, rs1, qx, qw, qy, sel2` | sat | sel2 0 to 1 | qz 2, rs2 3 | badge |

### Store with the words reversed

```
M128[rs1].u32[3-k] = qu.u32[k] with shr(half, sel2) for both signed 16-bit halves;   k = 0..3
rs1 -= 16
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.fft.vst.r32.decp qu, rs1, sel2` |  | sel2 0 to 1 |  | badge |

### Bit-reversed index

```
b = number of bits, 3..10, written as it is: esp.movx.w.fft.bit.width
t = (rs1 + i) mod 2^b;   qv.u16[i] = max(t, reverse of the b bits of t)      i = 0..7
```
It gives the **larger** of the index and its reverse, for swapping pairs once. Three things in the manual do not hold on the badge: **`rs1` does
not change** (the manual adds 8: add it yourself); for b = 3 lanes 6 and 7 are not 0 but follow the formula; and the value 3 means 3 bits (one chapter says that
0 to 7 stand for 3 to 10). With any other value (0 to 2, 11 to 15) the result is 0 in all lanes.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.fft.bitrev qv, rs1` |  |  | 1 | badge |

## Scalar helpers

### Add or subtract with a shift

Any of the 32 scalar registers.
```
addx2  rd = rs1 + (rs2 << 1)      addx4  rd = rs1 + (rs2 << 2)
subx2  rd = rs1 - (rs2 << 1)      subx4  rd = rs1 - (rs2 << 2)
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.addx2 rd, rs1, rs2` |  |  | 1 | badge |
| `esp.addx4 rd, rs1, rs2` |  |  | 1 | badge |
| `esp.subx2 rd, rs1, rs2` |  |  | 1 | badge |
| `esp.subx4 rd, rs1, rs2` |  |  | 1 | badge |

### Clamp a scalar

`rsd` is source and destination. Any of the 32 scalar registers.
```
lo = min(rs0, rs1);  hi = max(rs0, rs1);  rsd = clamp(rsd, lo, hi)          signed, 32 bits
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.sat rsd, rs0, rs1` |  |  | (1) | badge |

## Hardware loop

### Xesploop

Not a vector instruction and its own extension (`_xesploop`), but it is used with them. **Do not use it on a chip below
revision 3**: see "The hardware loop" in the rules.
```
n = loop 0 or 1 (0 is the inner one)
setup   n, rs1, end      start = next instruction;  END = end;  COUNT = rs1          end at most 8188 bytes ahead
setupi  n, count, end    the same with count 0..4095                               end at most 1020 bytes ahead
starti  n, label         START = label          endi  n, label     END = label
count   n, rs1           COUNT = rs1            counti  n, count   COUNT = count
```
`end` is the label **on the last instruction** of the body, not after it. The assembler turns it into the distance
from the loop instruction itself. Any of the 32 scalar registers can hold the count.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.lp.count n, rs1` |  |  |  | badge |
| `esp.lp.counti n, count` |  |  |  | badge |
| `esp.lp.endi n, label` |  |  |  | badge |
| `esp.lp.setup n, rs1, end` |  |  |  | badge |
| `esp.lp.setupi n, count, end` |  |  |  | badge |
| `esp.lp.starti n, label` |  |  |  | badge |

## Assembler names that are not for this chip

### Xespdsp

These 50 scalar DSP instructions are in the same assembler under the extension `_xespdsp`. ESP-IDF v6.1.1 does not switch that
extension on for the ESP32-P4 (`SOC_CPU_HAS_DSP` is set for the ESP32-H4 and not for the P4) and the P4 manual does
not name them. **Their opcodes overlap those of vector instructions**: 31 of the 50 in version 2.1 and all 50 in version 2.2
(from the match and mask values).

All 50 were run on the badge, and none of them does what its name says:

| Names | On revision 1.0 |
|---|---|
| all scalar loads and stores (`lb` to `fsw`), `muls16ix2`, `muls16x2`, `muls32i` | the chip runs an `esp.fft.ams.s16.ld.*`: it loads 16 bytes, changes up to three q registers and `t3` or `a2`. Checked against the pseudocode of that instruction. Some operands trap (cause 0x1f) |
| `macs*`, `msus*` (but `msus32`), `movw.xacc`, `abs` | with some operands other registers change (q registers, QACC or a scalar); with others they trap |
| `muls32`, `shl`, `shr`, `min`, `max`, `clzs`, `movr.xacc` | trap: illegal instruction (0x1f) or a load from a wild address (5) |
| `msus32` | **the chip hangs** until the watchdog resets it, with no message from the program |

So never add `_xespdsp` to `-march` for this chip: the assembler does not warn. Operand order is from the assembler. Do not confuse `esp.max` and
`esp.min` (scalar, here) with `esp.max.*.a` and `esp.vmax.*`.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.abs rd, rs2` |  |  |  | not there |
| `esp.clzs rd, rs1` |  |  |  | not there |
| `esp.flw.ip fd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | not there |
| `esp.flw.xp fd, rs1, rs2` |  |  |  | not there |
| `esp.fsw.ip fs, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | not there |
| `esp.fsw.xp fs, rs1, rd` |  |  |  | not there |
| `esp.lb.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | not there |
| `esp.lb.xp rd, rs1, rs2` |  |  |  | not there |
| `esp.lbu.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | not there |
| `esp.lbu.xp rd, rs1, rs2` |  |  |  | not there |
| `esp.lh.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | not there |
| `esp.lh.xp rd, rs1, rs2` |  |  |  | not there |
| `esp.lhu.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | not there |
| `esp.lhu.xp rd, rs1, rs2` |  |  |  | not there |
| `esp.lw.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | not there |
| `esp.lw.xp rd, rs1, rs2` |  |  |  | not there |
| `esp.macs16ix2 rs1, rs2, shift` |  | shift 0 to 32 |  | not there |
| `esp.macs16x1.ld rd, rs1, rs2, rs3` |  |  |  | not there |
| `esp.macs16x2 rs1, rs2` |  |  |  | not there |
| `esp.macs16x2.ld rd, rs1, rs2, rs3` |  |  |  | not there |
| `esp.macs16x2.st rs1, rs2, rd, rs3` |  |  |  | not there |
| `esp.macs32 rs1, rs2` |  |  |  | not there |
| `esp.macs32.ld rd, rs1, rs2, rs3` |  |  |  | not there |
| `esp.macs32.st rs1, rs2, rd, rs3` |  |  |  | not there |
| `esp.macs32i rs1, rs2, shift` |  | shift 0 to 32 |  | not there |
| `esp.max rd, rs1, rs2` |  |  |  | not there |
| `esp.min rd, rs1, rs2` |  |  |  | not there |
| `esp.movr.xacc rd, rs1` |  |  |  | not there |
| `esp.movw.xacc rs1, rs2` |  |  |  | not there |
| `esp.msus16ix2 rs1, rs2, shift` |  | shift 0 to 32 |  | not there |
| `esp.msus16x1.ld rd, rs1, rs2, rs3` |  |  |  | not there |
| `esp.msus16x2 rs1, rs2` |  |  |  | not there |
| `esp.msus16x2.ld rd, rs1, rs2, rs3` |  |  |  | not there |
| `esp.msus16x2.st rs1, rs2, rd, rs3` |  |  |  | not there |
| `esp.msus32 rs1, rs2` |  |  |  | not there |
| `esp.msus32.ld rd, rs1, rs2, rs3` |  |  |  | not there |
| `esp.msus32.st rs1, rs2, rd, rs3` |  |  |  | not there |
| `esp.msus32i rs1, rs2, shift` |  | shift 0 to 32 |  | not there |
| `esp.muls16ix2 rd, rs3, rs1, rs2, shift` |  | shift 0 to 32 |  | not there |
| `esp.muls16x2 rd, rs3, rs1, rs2` |  |  |  | not there |
| `esp.muls32 rd, rs1, rs2` |  |  |  | not there |
| `esp.muls32i rd, rs1, rs2, shift` |  | shift 0 to 32 |  | not there |
| `esp.sb.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | not there |
| `esp.sb.xp rd, rs1, rs2` |  |  |  | not there |
| `esp.sh.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | not there |
| `esp.sh.xp rd, rs1, rs2` |  |  |  | not there |
| `esp.shl rd, rs1, rs2` |  |  |  | not there |
| `esp.shr rd, rs1, rs2` |  |  |  | not there |
| `esp.sw.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | not there |
| `esp.sw.xp rd, rs1, rs2` |  |  |  | not there |

## Corrections to the older community list

[nullislandspace/tanmatsu-simd-tests](https://github.com/nullislandspace/tanmatsu-simd-tests) `PIE_REFERENCE.md` was made by
trying instructions on a Tanmatsu, before Espressif had published anything. It was the only list for a long time, and most of it holds. These
points do not. "Assembler": shown by the operands that the assembler takes. "Badge": the probe agreed with what is in the third column, in every state.

| Subject | In the list | What holds | Shown by |
|---|---|---|---|
| Documentation | none from Espressif | the manual has had a full chapter since v1.0, and esp-dl has a text | |
| QACC | 256 bits, 8 lanes | 512 bits: 16 lanes of 32, or 8 of 64 | badge; ESP-IDF saves 64 bytes |
| Alignment | every address a multiple of 16 | a multiple of the size that is read or written, and with the CFG bits any address | badge |
| Scalar registers | x8 to x15 only | also x24 to x31 (`"cr"` in GCC is what gives only x8 to x15) | assembler |
| `vldext.*` | 8 bytes, one register filled | 16 bytes, both registers filled | badge |
| `vldhbc.16.incp` | two values from 4 bytes, second register unclear | 16 bytes, each value doubled, over two registers; the address moves by 16 | badge |
| `ldqa.x16`, `mov.x16.qacc` | 32-bit lanes | 64-bit lanes | badge |
| `ldxq.32` | unclear | loads one word at `rs1` + 4 * signed lane, into one lane | badge |
| `st.s.xacc`, `st.u.xacc` | 5 bytes | 8 bytes, sign or zero extended | badge |
| `srcq.128.st.incp` | first operand a destination | two sources and an address; nothing but memory and the address changes | assembler, badge |
| Wrapping | none exists | left shifts wrap below revision 3; revision 3 has `trunc` | badge, assembler |
| scalar `esp.sat` | unclear | clamps the *first* operand between the other two; it must be set before | badge |
| `vmul.*` | plain product | product shifted right by SAR, then clamped; plain only if SAR is 0. There is no fixed shift of 4 | badge |
| `vmul.s16.s8xs8`, `vmul.s32.s16xs16` | clears a source, products go to QACC | the first two operands are the destinations; QACC is not used | badge |
| `vmulas.x8.qacc` | only even lanes | all 16 lanes, each with its own sum | badge |
| `srcmb.*.qacc` | shift from SAR, always low bits | shift from `rs1`; the last operand chooses clamp or low bits; QACC is shifted too | badge |
| `srcmb.x8.qacc` | results in even bytes only | 16 results | badge |
| `srcmb.*.q.qacc` | unclear | an own shift amount for each lane | badge |
| `cmul.*` | always the first 2 pairs, no shift | the last operand chooses the half and the conjugate; shift by SAR; 4 pairs for 8 bits | badge |
| `vsld.*`, `vsrd.*` | slide over two registers by SAR | each lane shifted by the signed amount in the same lane of the last register | badge |
| `srci.2q`, `slci.2q` and the `xxp` forms | one register changes; the second is ignored or only feeds in | one 256-bit shift; both registers are written | badge |
| `src.q` | its offset can only come from a `usar` load | `esp.movx.w.sar.bytes` sets it too, so any byte shift between registers works | badge |
| SAR in bytes | SAR * 8 or SAR / 8 | `SAR_BYTE` is a register of its own with 4 bits | badge; ESP-IDF saves both |
| `vext.*` | result in the third register | results in the first two, source third | assembler order, badge |
| `vzipt.*`, `vunzipt.*` | result in one register | all three are read and written | badge |
| `vrelu.*` | threshold and maximum | factor and shift for the lanes that are not positive | badge |
| `max.*.a`, `min.*.a` | `rd` takes part | `rd` is only written | badge |
| `fft.bitrev` | the reversed index | the larger of index and reversed index | badge |
| `fft.r2bf.s16` | halves the sum, second result 0 | no halving in the formula; two full results | badge |
| `lp.setup`, `lp.setupi` | last operand = size of the body | the label of the last instruction (stored as distance from the loop instruction) | assembler |

One point where the list was right and the manual is not: `vprelu` takes the data second and the slope third.

## Where the manual is wrong for revision 1.0

Settled by the probe. The pseudocode above has the right form. The manual describes revision 3, and nobody has tried these there as far as is known.

| Instruction | Manual v1.0 | Badge |
|---|---|---|
| `vprelu.*` | `qy` has the factors, `qx` the data | the other way round |
| `vcmulas.*` | minus in the imaginary part of most pairs | plus in all |
| `slcxxp.2q`, `srcxxp.2q` | `rs1 += rs2` | `rs1` stays |
| `fft.bitrev` | `rs1 += 8`; lanes 6 and 7 are 0 for 3 bits | `rs1` stays; they follow the formula |
| `vsl.*`, `vsr.*` | 6 bits of SAR in the formulas | 5 bits |
| `vmul.*8*`, `cmul.*8*` | 6 bits of SAR | 5 bits |
| `vsat.*` | `min` and `max` swapped | as `esp.sat` |
| `srcmb.u*` with 0 | low bits before the shift | after the shift |
| `vmulas.u16.qacc` | limit 2^63 - 1 in one place | 2^64 - 1 |
| `CFG` at the start | 0 | 1 |

## Open questions

- Everything in this document on revision 3: the names with `sat`, `trunc` and a rounding mode, `vsl.s32`, `vsl.u32`, and whether the corrections above hold there.
- How long a load must wait after a vector store when the data is not in the cache.
- The hardware loop when the task changes in the middle of it, on revision 1.
- Cycles with data in PSRAM.
