# ESP32-P4 vector instructions (PIE, `esp.*`)

Every instruction that Espressif's assembler knows for the ESP32-P4's vector unit: what it does, its operands and limits, and
what differs between chip revisions. The opcode table is in `pie-simd-encodings.md`.

**Sources**, and how far to trust each:

| Mark | Meaning |
|---|---|
| **badge** | a probe app ran the instruction on a Tanmatsu (chip revision 1.x) and the result agreed with the pseudocode here |
| **Espressif** | described by Espressif, not yet run by the probe |
| **unknown** | the assembler knows the name; no description found |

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
- **An instruction with a load must not write the same q register twice** (say `qu` = `qv`): the manual says that this is an illegal instruction with
  cause 0x1f. The assembler does not warn. Loading over a *source* is fine and common: the arithmetic uses the old value.

### Memory and alignment

- An access of 16 bytes needs an address that is a multiple of 16, of 8 bytes a multiple of 8, and so on. If it is not, the chip does
  **not** trap by default: it clears the low address bits and uses the block below. The result is wrong data without a word.
- With `CFG` bit 1 (`mis_ld`) the chip does misaligned loads itself, with bit 0 (`mis_st`) misaligned stores. That costs extra accesses.
  esp-dl found the value 1 (stores on, loads off) after reset on both revisions; the manual prints 0.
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
Seen on the badge before the probe: `vadd.s16/u16/s32`, `vsub.u16`, `vmul.s16` and `vmul.u16` clamp, `vsld.16` wraps (annejan/tanmatsu-unreal
branch `surrealengine`, `badge/SimdRow.S`; a trap test on revision 1.0, not published).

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

On revision 3 the mode can also be the last operand: `esp.vmul.s16 q0, q1, q2, sat, rne`. **Open for revision 1:** esp-dl reports that all modes in
CFG work on revision 0.1; an earlier test on a badge (revision 1.0) could not write bits 0x1f3 of CFG. Until the probe has run, count on rounding down.

### CFG

| Bit | Name | |
|---|---|---|
| 0 | `mis_st` | 1 = the chip handles misaligned stores |
| 1 | `mis_ld` | 1 = the chip handles misaligned loads |
| 2 | `vxsat` | something was clamped (read only; reading CFG clears it; works when bit 8 is set) |
| 3 | `rm_exc` | mode 7 lost bits (read only) |
| 7:4 | `vxrm` | rounding mode |
| 8 | `vxsat_en` | switches `vxsat` on |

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

**Do not use `esp.lp.*` on a chip below revision 3.** Espressif's list of faults there (espressif/esp-dl b6536f00; not tested by us):

1. The counter has 12 bits. 4096 or more is cut without a word, and a count that becomes 0 runs once. Revision 3 has 24 bits.
2. A loop of fewer than 6 instructions (24 bytes), or one that ends on a vector or FPU instruction, can run a wrong number of times. Seen by Espressif on
   revision 0.1: loops of two vector instructions stopped after 2 rounds in every other run, with interrupts off.
3. Its state can be lost when an interrupt or a task switch comes (`SOC_CPU_HAS_HWLOOP_STATE_BUG` in ESP-IDF).

Use `addi` and `bnez`, and unroll. On revision 3: a count of 0 must be skipped by your own branch, the last instruction must not be a branch,
and the body needs 4-byte instructions (`.option norvc`).

### Speed

Column "ready": how many cycles after its start the result can be used by the next instruction. 1 = at once; 2 = one cycle is lost if the next
instruction needs it. From the manual's timing tables (revision 3). On the badge, with all data in the first cache (annejan/tanmatsu-unreal
`tools/ue_bench.cpp`): nearly every instruction 1 cycle, a load or `vmul` whose result the next one needs 2, `vmul` followed by
`ldxq.32` 4 for both, a taken branch 3.

- Sums into QACC or XACC follow each other without loss. Reading them costs: `srcmb` after `vmulas` 2, `srs` after `vmulas.*.xacc` 3.
- An instruction with a load or store built in does both in one cycle. The chip starts one instruction a cycle.
- Real frames gain less than the kernel does: memory is the limit more often than arithmetic.

### Pitfalls

- SAR keeps its old value. A `vmul` after someone else's shift gives small numbers.
- `srcmb` and `srs` change the accumulator that they read.
- `vext`, `vldext`, `vmul.s16.s8xs8`, `vmul.s32.s16xs16` and `fft.r2bf` have **two** destinations, written first.
- `vzip`, `vunzip`, `slci`, `srci`, `slcxxp`, `srcxxp` and `src.q.qup` change a register that looks like a source.
- There is no load through a table for all lanes (no gather), no select, no float, no division, no 32-bit multiply and no horizontal add other than XACC.
- A scalar load right after a 128-bit store of the same words can read old data: put `fence rw, rw` between them (esp-dl, seen on revisions 0.1 and 3.1).
  Likewise, a vector stored and loaded again three instructions later went wrong beside a busy DMA (annejan/tanmatsu-masagin ba432e5; on the badge).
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
| `esp.vld.128.ip qu, rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | Espressif |
| `esp.vld.128.xp qu, rs1, rs2` |  |  | 2 | Espressif |
| `esp.vld.h.64.ip qu, rs1, imm` |  | imm −1024 to 1016 step 8 | 2 | Espressif |
| `esp.vld.h.64.xp qu, rs1, rs2` |  |  | 2 | Espressif |
| `esp.vld.l.64.ip qu, rs1, imm` |  | imm −1024 to 1016 step 8 | 2 | Espressif |
| `esp.vld.l.64.xp qu, rs1, rs2` |  |  | 2 | Espressif |

### Plain stores

```
vst.128    M128[rs1] = qu
vst.l.64   M64[rs1]  = qu[63:0]
vst.h.64   M64[rs1]  = qu[127:64]
then       rs1 += imm (.ip)  or  rs1 += rs2 (.xp)
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vst.128.ip qu, rs1, imm` |  | imm −2048 to 2032 step 16 |  | Espressif |
| `esp.vst.128.xp qu, rs1, rs2` |  |  |  | Espressif |
| `esp.vst.h.64.ip qu, rs1, imm` |  | imm −1024 to 1016 step 8 |  | Espressif |
| `esp.vst.h.64.xp qu, rs1, rs2` |  |  |  | Espressif |
| `esp.vst.l.64.ip qu, rs1, imm` |  | imm −1024 to 1016 step 8 |  | Espressif |
| `esp.vst.l.64.xp qu, rs1, rs2` |  |  |  | Espressif |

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
| `esp.vldbc.8.ip qu, rs1, imm` |  | imm −128 to 127 | 2 | Espressif |
| `esp.vldbc.8.xp qu, rs1, rs2` |  |  | 2 | Espressif |
| `esp.vldbc.16.ip qu, rs1, imm` |  | imm −256 to 254 step 2 | 2 | Espressif |
| `esp.vldbc.16.xp qu, rs1, rs2` |  |  | 2 | Espressif |
| `esp.vldbc.32.ip qu, rs1, imm` |  | imm −512 to 508 step 4 | 2 | Espressif |
| `esp.vldbc.32.xp qu, rs1, rs2` |  |  | 2 | Espressif |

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
| `esp.vldext.s8.ip qu, qz, rs1, imm` |  | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vldext.s8.xp qu, qz, rs1, rs2` |  |  | 2 | Espressif |
| `esp.vldext.s16.ip qu, qz, rs1, imm` |  | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vldext.s16.xp qu, qz, rs1, rs2` |  |  | 2 | Espressif |
| `esp.vldext.u8.ip qu, qz, rs1, imm` |  | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vldext.u8.xp qu, qz, rs1, rs2` |  |  | 2 | Espressif |
| `esp.vldext.u16.ip qu, qz, rs1, imm` |  | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vldext.u16.xp qu, qz, rs1, rs2` |  |  | 2 | Espressif |
| `esp.vldhbc.16.incp qu, qz, rs1` |  |  | 2 | Espressif |

### One word at an address from a lane

```
a = rs1 + 4 * qw.u16[sel8]
ldxq.32   qu.u32[sel4] = M32[a]           the other lanes of qu stay
stxq.32   M32[a] = qu.u32[sel4]
```
One lane per instruction: this is not a gather. Open points: whether the index is signed, and whether `rs1`
changes. esp-dl says that it becomes `a`; the pseudocode of the manual does not write it, but its timing table
lists `rs1` as written by `stxq.32`.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.ldxq.32 qu, qw, rs1, sel4, sel8` |  | sel4 0 to 3; sel8 0 to 7 | 2 | Espressif |
| `esp.stxq.32 qu, qw, rs1, sel4, sel8` |  | sel4 0 to 3; sel8 0 to 7 |  | Espressif |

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
| `esp.ld.qacc.h.h.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | Espressif |
| `esp.ld.qacc.h.l.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | Espressif |
| `esp.ld.qacc.l.h.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | Espressif |
| `esp.ld.qacc.l.l.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | Espressif |
| `esp.ld.ua.state.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | Espressif |
| `esp.ld.xacc.ip rs1, imm` |  | imm −1024 to 1016 step 8 | 2 | Espressif |
| `esp.ldqa.s8.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | Espressif |
| `esp.ldqa.s8.128.xp rs1, rs2` |  |  | 2 | Espressif |
| `esp.ldqa.s16.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | Espressif |
| `esp.ldqa.s16.128.xp rs1, rs2` |  |  | 2 | Espressif |
| `esp.ldqa.u8.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | Espressif |
| `esp.ldqa.u8.128.xp rs1, rs2` |  |  | 2 | Espressif |
| `esp.ldqa.u16.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 | 2 | Espressif |
| `esp.ldqa.u16.128.xp rs1, rs2` |  |  | 2 | Espressif |
| `esp.st.qacc.h.h.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 |  | Espressif |
| `esp.st.qacc.h.l.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 |  | Espressif |
| `esp.st.qacc.l.h.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 |  | Espressif |
| `esp.st.qacc.l.l.128.ip rs1, imm` |  | imm −2048 to 2032 step 16 |  | Espressif |
| `esp.st.s.xacc.ip rs1, imm` |  | imm −1024 to 1016 step 8 |  | Espressif |
| `esp.st.u.xacc.ip rs1, imm` |  | imm −1024 to 1016 step 8 |  | Espressif |
| `esp.st.ua.state.ip rs1, imm` |  | imm −2048 to 2032 step 16 |  | Espressif |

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

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.ld.128.usar.ip qu, rs1, imm` |  | imm −2048 to 2032 step 16 | qu 2, SAR_BYTE 1 | Espressif |
| `esp.ld.128.usar.xp qu, rs1, rs2` |  |  | qu 2, SAR_BYTE 1 | Espressif |
| `esp.src.q qz, qw, qy` |  |  | 1 | Espressif |
| `esp.src.q.ld.ip qu, rs1, imm, qw, qy` |  | imm −2048 to 2032 step 16 | qz 1, qu 2 | Espressif |
| `esp.src.q.ld.xp qu, rs1, rs2, qw, qy` |  |  | qz 1, qu 2 | Espressif |
| `esp.src.q.qup qz, qw, qy` |  |  | 1 | Espressif |
| `esp.srcq.128.st.incp qw, qy, rs1` |  |  |  | Espressif |

## Moving data between registers

### One lane to or from a scalar register

```
movi.W.a   rd = qy.uW[sel]                 zero extended, W = 8, 16, 32
movi.W.q   qy.uW[sel] = rs1[W-1:0]         the other lanes of qy stay
```
The assembler takes 0 to 15 for the 16-bit forms, but there are 8 lanes: use 0 to 7.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.movi.8.a qy, rd, sel16` |  | sel16 0 to 15 | 2 | Espressif |
| `esp.movi.8.q qy, rs1, sel16` |  | sel16 0 to 15 | 1 | Espressif |
| `esp.movi.16.a qy, rd, sel16` |  | sel16 0 to 15 | 2 | Espressif |
| `esp.movi.16.q qy, rs1, sel16` |  | sel16 0 to 15 | 1 | Espressif |
| `esp.movi.32.a qy, rd, sel4` |  | sel4 0 to 3 | 2 | Espressif |
| `esp.movi.32.q qy, rs1, sel4` |  | sel4 0 to 3 | 1 | Espressif |

### Special registers

```
movx.r.X   rd = X, zero extended           movx.w.X   X = low bits of rs1
```
`sar` is 6 bits, `sar.bytes` 4 (a register of its own, not SAR / 8), `fft.bit.width` 4, `xacc.l` the low 32 bits of XACC,
`xacc.h` its high 8, `cfg` see "CFG", `perf` 32 bits. What `perf` counts, and what the second operand of
`esp.movx.r.perf` does, is not in Espressif's texts.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.movx.r.cfg rd` |  |  | 2 | Espressif |
| `esp.movx.r.fft.bit.width rd` |  |  | 2 | Espressif |
| `esp.movx.r.perf rd, rs1` |  |  | 2 | unknown |
| `esp.movx.r.sar rd` |  |  | 2 | Espressif |
| `esp.movx.r.sar.bytes rd` |  |  | 2 | Espressif |
| `esp.movx.r.xacc.h rd` |  |  | 2 | Espressif |
| `esp.movx.r.xacc.l rd` |  |  | 2 | Espressif |
| `esp.movx.w.cfg rs1` |  |  | 1 | Espressif |
| `esp.movx.w.fft.bit.width rs1` |  |  | 1 | Espressif |
| `esp.movx.w.perf rs1` |  |  | 1 | unknown |
| `esp.movx.w.sar rs1` |  |  | 1 | Espressif |
| `esp.movx.w.sar.bytes rs1` |  |  | 1 | Espressif |
| `esp.movx.w.xacc.h rs1` |  |  | 2 | Espressif |
| `esp.movx.w.xacc.l rs1` |  |  | 2 | Espressif |

### Clear

```
zero.q  qz = 0        zero.qacc  QACC_H = QACC_L = 0        zero.xacc  XACC = 0
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.zero.q qz` |  |  | 1 | Espressif |
| `esp.zero.qacc` |  |  | 2 | Espressif |
| `esp.zero.xacc` |  |  | 2 | Espressif |

### Vector register to QACC

```
mov.x8.qacc    acc32[i] = ext(qu.x8[i])     i = 0..15
mov.x16.qacc   acc64[i] = ext(qu.x16[i])    i = 0..7
```
The way back is `srcmb`.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.mov.s8.qacc qu` |  |  | 2 | Espressif |
| `esp.mov.s16.qacc qu` |  |  | 2 | Espressif |
| `esp.mov.u8.qacc qu` |  |  | 2 | Espressif |
| `esp.mov.u16.qacc qu` |  |  | 2 | Espressif |

### Widen

**Two destinations first, the source last.**
```
vext.x8    qz.x16[i] = ext(qw.x8[i])     qv.x16[i] = ext(qw.x8[i+8])      i = 0..7
vext.x16   qz.x32[i] = ext(qw.x16[i])    qv.x32[i] = ext(qw.x16[i+4])     i = 0..3
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vext.s8 qz, qv, qw` |  |  | 1 | Espressif |
| `esp.vext.s16 qz, qv, qw` |  |  | 1 | Espressif |
| `esp.vext.u8 qz, qv, qw` |  |  | 1 | Espressif |
| `esp.vext.u16 qz, qv, qw` |  |  | 1 | Espressif |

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
| `esp.vunzip.8 qx, qy` |  |  | 1 | Espressif |
| `esp.vunzip.16 qx, qy` |  |  | 1 | Espressif |
| `esp.vunzip.32 qx, qy` |  |  | 1 | Espressif |
| `esp.vunzipt.8 qx, qy, qw` |  |  | 1 | Espressif |
| `esp.vunzipt.16 qx, qy, qw` |  |  | 1 | Espressif |
| `esp.vzip.8 qx, qy` |  |  | 1 | Espressif |
| `esp.vzip.16 qx, qy` |  |  | 1 | Espressif |
| `esp.vzip.32 qx, qy` |  |  | 1 | Espressif |
| `esp.vzipt.8 qx, qy, qw` |  |  | 1 | Espressif |
| `esp.vzipt.16 qx, qy, qw` |  |  | 1 | Espressif |

## Arithmetic

### Add and subtract

Result clamped to the lane type on every revision; `trunc` on revision 3 wraps instead.
```
vadd.T     qv.T[i] = sat_T(qx.T[i] + qy.T[i])
vsub.T     qv.T[i] = sat_T(qx.T[i] - qy.T[i])
vsadds.T   qv.T[i] = sat_T(qx.T[i] + T(rs1))         the low 8 or 16 bits of rs1
vssubs.T   qv.T[i] = sat_T(qx.T[i] - T(rs1))
```
An unsigned subtraction stops at 0. (The manual writes only the upper limit in its formula.) There is no 32-bit
`vsadds` or `vssubs`, though a table of the manual lists them.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vadd.s8 qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vadd.s8.ld.incp qu, rs1, qv, qx, qy` | sat |  | qv 1, qu 2 | Espressif |
| `esp.vadd.s8.st.incp qu, rs1, qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vadd.s16 qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vadd.s16.ld.incp qu, rs1, qv, qx, qy` | sat |  | qv 1, qu 2 | Espressif |
| `esp.vadd.s16.st.incp qu, rs1, qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vadd.s32 qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vadd.s32.ld.incp qu, rs1, qv, qx, qy` | sat |  | qv 1, qu 2 | Espressif |
| `esp.vadd.s32.st.incp qu, rs1, qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vadd.u8 qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vadd.u8.ld.incp qu, rs1, qv, qx, qy` | sat |  | qv 1, qu 2 | Espressif |
| `esp.vadd.u8.st.incp qu, rs1, qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vadd.u16 qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vadd.u16.ld.incp qu, rs1, qv, qx, qy` | sat |  | qv 1, qu 2 | Espressif |
| `esp.vadd.u16.st.incp qu, rs1, qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vadd.u32 qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vadd.u32.ld.incp qu, rs1, qv, qx, qy` | sat |  | qv 1, qu 2 | Espressif |
| `esp.vadd.u32.st.incp qu, rs1, qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vsadds.s8 qv, qx, rs1` | sat |  | 2 | Espressif |
| `esp.vsadds.s16 qv, qx, rs1` | sat |  | 2 | Espressif |
| `esp.vsadds.u8 qv, qx, rs1` | sat |  | 2 | Espressif |
| `esp.vsadds.u16 qv, qx, rs1` | sat |  | 2 | Espressif |
| `esp.vssubs.s8 qv, qx, rs1` | sat |  | 1 | Espressif |
| `esp.vssubs.s16 qv, qx, rs1` | sat |  | 1 | Espressif |
| `esp.vssubs.u8 qv, qx, rs1` | sat |  | 1 | Espressif |
| `esp.vssubs.u16 qv, qx, rs1` | sat |  | 1 | Espressif |
| `esp.vsub.s8 qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vsub.s8.ld.incp qu, rs1, qv, qx, qy` | sat |  | qv 1, qu 2 | Espressif |
| `esp.vsub.s8.st.incp qu, rs1, qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vsub.s16 qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vsub.s16.ld.incp qu, rs1, qv, qx, qy` | sat |  | qv 1, qu 2 | Espressif |
| `esp.vsub.s16.st.incp qu, rs1, qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vsub.s32 qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vsub.s32.ld.incp qu, rs1, qv, qx, qy` | sat |  | qv 1, qu 2 | Espressif |
| `esp.vsub.s32.st.incp qu, rs1, qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vsub.u8 qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vsub.u8.ld.incp qu, rs1, qv, qx, qy` | sat |  | qv 1, qu 2 | Espressif |
| `esp.vsub.u8.st.incp qu, rs1, qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vsub.u16 qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vsub.u16.ld.incp qu, rs1, qv, qx, qy` | sat |  | qv 1, qu 2 | Espressif |
| `esp.vsub.u16.st.incp qu, rs1, qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vsub.u32 qv, qx, qy` | sat |  | 1 | Espressif |
| `esp.vsub.u32.ld.incp qu, rs1, qv, qx, qy` | sat |  | qv 1, qu 2 | Espressif |
| `esp.vsub.u32.st.incp qu, rs1, qv, qx, qy` | sat |  | 1 | Espressif |

### Absolute value

```
qv.sW[i] = |qy.sW[i]|
```
What happens to the most negative value (-128, -32768, -2^31) is not in Espressif's texts.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vabs.8 qv, qy` |  |  | 1 | Espressif |
| `esp.vabs.16 qv, qy` |  |  | 1 | Espressif |
| `esp.vabs.32 qv, qy` |  |  | 1 | Espressif |

### Maximum and minimum

```
vmax.T   qz.T[i] = max(qx.T[i], qy.T[i])          vmin.T   qz.T[i] = min(qx.T[i], qy.T[i])
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vmax.s8 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmax.s8.ld.incp qu, rs1, qz, qx, qy` |  |  | qz 1, qu 2 | Espressif |
| `esp.vmax.s8.st.incp qu, rs1, qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmax.s16 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmax.s16.ld.incp qu, rs1, qz, qx, qy` |  |  | qz 1, qu 2 | Espressif |
| `esp.vmax.s16.st.incp qu, rs1, qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmax.s32 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmax.s32.ld.incp qu, rs1, qz, qx, qy` |  |  | qz 1, qu 2 | Espressif |
| `esp.vmax.s32.st.incp qu, rs1, qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmax.u8 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmax.u8.ld.incp qu, rs1, qz, qx, qy` |  |  | qz 1, qu 2 | Espressif |
| `esp.vmax.u8.st.incp qu, rs1, qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmax.u16 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmax.u16.ld.incp qu, rs1, qz, qx, qy` |  |  | qz 1, qu 2 | Espressif |
| `esp.vmax.u16.st.incp qu, rs1, qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmax.u32 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmax.u32.ld.incp qu, rs1, qz, qx, qy` |  |  | qz 1, qu 2 | Espressif |
| `esp.vmax.u32.st.incp qu, rs1, qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmin.s8 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmin.s8.ld.incp qu, rs1, qz, qx, qy` |  |  | qz 1, qu 2 | Espressif |
| `esp.vmin.s8.st.incp qu, rs1, qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmin.s16 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmin.s16.ld.incp qu, rs1, qz, qx, qy` |  |  | qz 1, qu 2 | Espressif |
| `esp.vmin.s16.st.incp qu, rs1, qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmin.s32 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmin.s32.ld.incp qu, rs1, qz, qx, qy` |  |  | qz 1, qu 2 | Espressif |
| `esp.vmin.s32.st.incp qu, rs1, qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmin.u8 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmin.u8.ld.incp qu, rs1, qz, qx, qy` |  |  | qz 1, qu 2 | Espressif |
| `esp.vmin.u8.st.incp qu, rs1, qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmin.u16 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmin.u16.ld.incp qu, rs1, qz, qx, qy` |  |  | qz 1, qu 2 | Espressif |
| `esp.vmin.u16.st.incp qu, rs1, qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmin.u32 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vmin.u32.ld.incp qu, rs1, qz, qx, qy` |  |  | qz 1, qu 2 | Espressif |
| `esp.vmin.u32.st.incp qu, rs1, qz, qx, qy` |  |  | 1 | Espressif |

### Largest or smallest lane to a scalar register

```
max.T.a   rd = max of all lanes qw.T[i]           min.T.a   rd = min of all lanes qw.T[i]
```
`rd` is sign extended for `s`, zero extended for `u`. Its old value plays no part.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.max.s8.a qw, rd` |  |  | 2 | Espressif |
| `esp.max.s16.a qw, rd` |  |  | 2 | Espressif |
| `esp.max.s32.a qw, rd` |  |  | 2 | Espressif |
| `esp.max.u8.a qw, rd` |  |  | 2 | Espressif |
| `esp.max.u16.a qw, rd` |  |  | 2 | Espressif |
| `esp.max.u32.a qw, rd` |  |  | 2 | Espressif |
| `esp.min.s8.a qw, rd` |  |  | 2 | Espressif |
| `esp.min.s16.a qw, rd` |  |  | 2 | Espressif |
| `esp.min.s32.a qw, rd` |  |  | 2 | Espressif |
| `esp.min.u8.a qw, rd` |  |  | 2 | Espressif |
| `esp.min.u16.a qw, rd` |  |  | 2 | Espressif |
| `esp.min.u32.a qw, rd` |  |  | 2 | Espressif |

### Compare

```
vcmp.eq.T   qz[i] = (qx.T[i] == qy.T[i]) ? all ones : 0        vcmp.lt: <      vcmp.gt: >
```
The result is a mask for `andq`, `orq` and `notq`. There is no select instruction and no `<=` or `>=`.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vcmp.eq.s8 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.eq.s16 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.eq.s32 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.eq.u8 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.eq.u16 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.eq.u32 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.gt.s8 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.gt.s16 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.gt.s32 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.gt.u8 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.gt.u16 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.gt.u32 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.lt.s8 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.lt.s16 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.lt.s32 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.lt.u8 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.lt.u16 qz, qx, qy` |  |  | 1 | Espressif |
| `esp.vcmp.lt.u32 qz, qx, qy` |  |  | 1 | Espressif |

### Clamp

```
vclamp.s16   qz.s16[i] = clamp(qx.s16[i], -2^sel16, 2^sel16 - 1)
vsat.T       lo = min(T(rs1), T(rs2));  hi = max(T(rs1), T(rs2));  qz.T[i] = clamp(qx.T[i], lo, hi)
```
`vsat` takes its limits from two scalar registers, in either order, as the formula for
`esp.sat` says. In the manual (and in esp-dl) the formula for `vsat` has `min` and `max` swapped, which would
give a constant: taken here as a slip of the pen.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vclamp.s16 qz, qx, sel16` |  | sel16 0 to 15 | 1 | Espressif |
| `esp.vsat.s8 qz, qx, rs1, rs2` |  |  | 1 | Espressif |
| `esp.vsat.s16 qz, qx, rs1, rs2` |  |  | 1 | Espressif |
| `esp.vsat.s32 qz, qx, rs1, rs2` |  |  | 1 | Espressif |
| `esp.vsat.u8 qz, qx, rs1, rs2` |  |  | 1 | Espressif |
| `esp.vsat.u16 qz, qx, rs1, rs2` |  |  | 1 | Espressif |
| `esp.vsat.u32 qz, qx, rs1, rs2` |  |  | 1 | Espressif |

### Bits

```
andq  qz = qx & qy      orq  qz = qx | qy      xorq  qz = qx ^ qy      notq  qz = ~qx
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.andq qz, qx, qy` |  |  | 1 | Espressif |
| `esp.notq qz, qx` |  |  | 1 | Espressif |
| `esp.orq qz, qx, qy` |  |  | 1 | Espressif |
| `esp.xorq qz, qx, qy` |  |  | 1 | Espressif |

## Shifts

### Four 32-bit lanes by SAR

```
vsr.s32   qu.s32[i] = shr(qy.s32[i], SAR)            arithmetic, rounded
vsr.u32   qu.u32[i] = shr(qy.u32[i], SAR)            zeros come in, rounded
vsl.32    qu.u32[i] = trunc32(qy.u32[i] << SAR)      below revision 3
vsl.u32   qu.u32[i] = sat_u32(qy.u32[i] << SAR)      revision 3 only; trunc wraps
vsl.s32   qu.s32[i] = sat_s32(qy.s32[i] << SAR)      revision 3 only; trunc wraps
```
On revision 3 the name `esp.vsl.32` still assembles, but as `esp.vsl.u32` with saturation. For the old result write
`esp.vsl.u32 q0, q1, trunc`. Espressif disagrees with itself on the amount: the chapter on SAR says the low 5 bits, the
instructions say all 6.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vsl.32 qu, qy` |  |  |  | Espressif |
| `esp.vsl.s32 qu, qy` | sat |  | 1 | Espressif |
| `esp.vsl.u32 qu, qy` | sat |  | 1 | Espressif |
| `esp.vsr.s32 qu, qy` | rounding |  | 1 | Espressif |
| `esp.vsr.u32 qu, qy` | rounding |  | 1 | Espressif |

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
| `esp.vsld.8 qu, qy, qw` | sat, rounding |  | 1 | Espressif |
| `esp.vsld.16 qu, qy, qw` | sat, rounding |  | 1 | Espressif |
| `esp.vsld.32 qu, qy, qw` | sat, rounding |  | 1 | Espressif |
| `esp.vsrd.8 qu, qy, qw` | sat, rounding |  |  | Espressif |
| `esp.vsrd.16 qu, qy, qw` | sat, rounding |  | 1 | Espressif |
| `esp.vsrd.32 qu, qy, qw` | sat, rounding |  | 1 | Espressif |

### 32 bytes by whole bytes

The two registers are one value of 256 bits, `qy` the high half and `qw` the low half, and **both are written**.
```
slci.2q     {qy, qw} = {qy, qw} << (8 * (sel16 + 1))
srci.2q     {qy, qw} = {qy, qw} >> (8 * (sel16 + 1))
slcxxp.2q   the same with (rs1 & 15) for sel16, then rs1 += rs2
srcxxp.2q   the same with (rs1 & 15) for sel16, then rs1 += rs2
```
Zeros come in. 1 to 16 bytes: a shift by 0 does not exist.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.slci.2q qy, qw, sel16` |  | sel16 0 to 15 | 1 | Espressif |
| `esp.slcxxp.2q qy, qw, rs1, rs2` |  |  | 1 | Espressif |
| `esp.srci.2q qy, qw, sel16` |  | sel16 0 to 15 | 1 | Espressif |
| `esp.srcxxp.2q qy, qw, rs1, rs2` |  |  | 1 | Espressif |

## Multiply

### Multiply with a result of double width

**Two destinations first, then the two sources.** The result goes to the registers, not to QACC.
```
s16.s8xs8     qz.s16[i] = shr(qx.s8[i] * qy.s8[i], SAR)          qv.s16[i] = same for lane i+8     i = 0..7
s32.s16xs16   qz.s32[i] = shr(qx.s16[i] * qy.s16[i], SAR)        qv.s32[i] = same for lane i+4     i = 0..3
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vmul.s16.s8xs8 qz, qv, qx, qy` | rounding |  | 2 | Espressif |
| `esp.vmul.s32.s16xs16 qz, qv, qx, qy` | rounding |  | 2 | Espressif |

### Multiply

```
qz.T[i] = sat_T(shr(qx.T[i] * qy.T[i], SAR))
```
Set SAR first: `esp.movx.w.sar`. SAR = 0 gives the plain product, clamped. Clamping is the default on every
revision; `trunc` on revision 3 keeps the low bits. To keep low bits on an older chip, mask the inputs.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vmul.s8 qz, qx, qy` | sat, rounding |  | 2 | Espressif |
| `esp.vmul.s8.ld.incp qu, rs1, qz, qx, qy` | sat, rounding |  | 2 | Espressif |
| `esp.vmul.s8.st.incp qu, rs1, qz, qx, qy` | sat, rounding |  | 2 | Espressif |
| `esp.vmul.s16 qz, qx, qy` | sat, rounding |  | 2 | Espressif |
| `esp.vmul.s16.ld.incp qu, rs1, qz, qx, qy` | sat, rounding |  | 2 | Espressif |
| `esp.vmul.s16.st.incp qu, rs1, qz, qx, qy` | sat, rounding |  | 2 | Espressif |
| `esp.vmul.u8 qz, qx, qy` | sat, rounding |  | 2 | Espressif |
| `esp.vmul.u8.ld.incp qu, rs1, qz, qx, qy` | sat, rounding |  | 2 | Espressif |
| `esp.vmul.u8.st.incp qu, rs1, qz, qx, qy` | sat, rounding |  | 2 | Espressif |
| `esp.vmul.u16 qz, qx, qy` | sat, rounding |  | 2 | Espressif |
| `esp.vmul.u16.ld.incp qu, rs1, qz, qx, qy` | sat, rounding |  | 2 | Espressif |
| `esp.vmul.u16.st.incp qu, rs1, qz, qx, qy` | sat, rounding |  | 2 | Espressif |

### Complex multiply

Lanes in pairs: the even lane (low half) is the real part, the odd lane the imaginary part. (The manual's text says the
opposite; its formulas say this.) One half of the register is worked on; what happens to the other half of `qz` is not said.
```
sel4 bit 0: 0 = low 8 bytes, 1 = high 8 bytes          sel4 bit 1: 0 = x * y, 1 = conj(x) * y
bit 1 = 0:   re = x.re*y.re - x.im*y.im     im = x.re*y.im + x.im*y.re
bit 1 = 1:   re = x.re*y.re + x.im*y.im     im = x.re*y.im - x.im*y.re
qz.re = sat_T(shr(re, SAR))    qz.im = sat_T(shr(im, SAR))
```
Two pairs for 16 bits, four for 8 bits. How the `u` forms treat a negative difference is not said.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.cmul.s8 qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | Espressif |
| `esp.cmul.s8.ld.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | Espressif |
| `esp.cmul.s8.st.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | Espressif |
| `esp.cmul.s16 qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | Espressif |
| `esp.cmul.s16.ld.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | Espressif |
| `esp.cmul.s16.st.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | Espressif |
| `esp.cmul.u8 qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | Espressif |
| `esp.cmul.u8.ld.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | Espressif |
| `esp.cmul.u8.st.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | Espressif |
| `esp.cmul.u16 qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | Espressif |
| `esp.cmul.u16.ld.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | Espressif |
| `esp.cmul.u16.st.incp qu, rs1, qz, qx, qy, sel4` | sat, rounding | sel4 0 to 3 | 2 | Espressif |

### Scale only what is not positive

```
vrelu.T    qy.T[i] = qy.T[i] > 0 ? qy.T[i] : sat_T(shr(qy.T[i] * T(rs2), rs1))           in place
vprelu.T   qz.T[i] = qx.T[i] > 0 ? qx.T[i] : sat_T(shr(qx.T[i] * qy.T[i], rs1))
```
The shift is `rs1 & 31` for 8 bits and `rs1 & 63` for 16. For a plain ReLU give `rs2` = 0, or use `vmax` with zeros.
Mind the order: `vrelu` has the factor before the shift, `vprelu` has the factors (`qy`) before the data (`qx`).
esp-dl's text has another formula for `vrelu`; this is the manual's.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vprelu.s8 qz, qy, qx, rs1` | sat, rounding |  | 2 | Espressif |
| `esp.vprelu.s16 qz, qy, qx, rs1` | sat, rounding |  | 2 | Espressif |
| `esp.vrelu.s8 qy, rs2, rs1` | sat, rounding |  | 2 | Espressif |
| `esp.vrelu.s16 qy, rs2, rs1` | sat, rounding |  | 2 | Espressif |

## Multiply and add up

### Lane by lane into QACC

```
x8     acc32[i] = sat(acc32[i] + qx.x8[i] * qy.x8[i])        i = 0..15
x16    acc64[i] = sat(acc64[i] + qx.x16[i] * qy.x16[i])      i = 0..7
ldbc.incp:  then qu = one element of 8 or 16 bits from rs1 in every lane;  rs1 += 1 (x8) or 2 (x16)
```
**All** lanes count, 16 for 8 bits and 8 for 16 bits. `u16`: the manual gives the limit as 2^63 - 1 in one place and as
2^64 - 1 in another.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vmulas.s8.qacc qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.s8.qacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vmulas.s8.qacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.s8.qacc.ldbc.incp qu, rs1, qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.s8.qacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vmulas.s8.qacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.s16.qacc qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.s16.qacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vmulas.s16.qacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.s16.qacc.ldbc.incp qu, rs1, qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.s16.qacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vmulas.s16.qacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.u8.qacc qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.u8.qacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vmulas.u8.qacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.u8.qacc.ldbc.incp qu, rs1, qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.u8.qacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vmulas.u8.qacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.u16.qacc qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.u16.qacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vmulas.u16.qacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.u16.qacc.ldbc.incp qu, rs1, qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.u16.qacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vmulas.u16.qacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | Espressif |

### All lanes into XACC (dot product)

```
XACC = sat40(XACC + sum over all lanes of qx.T[i] * qy.T[i])
```
40 bits, signed for `s` and unsigned for `u`.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vmulas.s8.xacc qx, qy` | sat |  | 3 | Espressif |
| `esp.vmulas.s8.xacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | qu 2, XACC 3 | Espressif |
| `esp.vmulas.s8.xacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | Espressif |
| `esp.vmulas.s8.xacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 3 | Espressif |
| `esp.vmulas.s8.xacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | 3 | Espressif |
| `esp.vmulas.s16.xacc qx, qy` | sat |  | 3 | Espressif |
| `esp.vmulas.s16.xacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | qu 2, XACC 3 | Espressif |
| `esp.vmulas.s16.xacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | qu 2, XACC 3 | Espressif |
| `esp.vmulas.s16.xacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 3 | Espressif |
| `esp.vmulas.s16.xacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | 3 | Espressif |
| `esp.vmulas.u8.xacc qx, qy` | sat |  | 3 | Espressif |
| `esp.vmulas.u8.xacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | qu 2, XACC 3 | Espressif |
| `esp.vmulas.u8.xacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | qu 2, XACC 3 | Espressif |
| `esp.vmulas.u8.xacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 3 | Espressif |
| `esp.vmulas.u8.xacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | 3 | Espressif |
| `esp.vmulas.u16.xacc qx, qy` | sat |  | 3 | Espressif |
| `esp.vmulas.u16.xacc.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | qu 2, XACC 3 | Espressif |
| `esp.vmulas.u16.xacc.ld.xp qu, rs1, rs2, qx, qy` | sat |  | qu 2, XACC 3 | Espressif |
| `esp.vmulas.u16.xacc.st.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 3 | Espressif |
| `esp.vmulas.u16.xacc.st.xp qu, rs1, rs2, qx, qy` | sat |  | 3 | Espressif |

### Vector times one lane into QACC

```
k = qy.T[sel16]
x8   acc32[i] = sat(acc32[i] + qx.x8[i] * k)  i = 0..15        x16  acc64[i] = sat(acc64[i] + qx.x16[i] * k)  i = 0..7
```
For 16 bits use `sel16` 0 to 7.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vsmulas.s8.qacc qx, qy, sel16` | sat | sel16 0 to 15 | 2 | Espressif |
| `esp.vsmulas.s8.qacc.ld.incp qu, rs1, qx, qy, sel16` | sat | sel16 0 to 15 | 2 | Espressif |
| `esp.vsmulas.s16.qacc qx, qy, sel16` | sat | sel16 0 to 15 | 2 | Espressif |
| `esp.vsmulas.s16.qacc.ld.incp qu, rs1, qx, qy, sel16` | sat | sel16 0 to 15 | 2 | Espressif |
| `esp.vsmulas.u8.qacc qx, qy, sel16` | sat | sel16 0 to 15 | 2 | Espressif |
| `esp.vsmulas.u8.qacc.ld.incp qu, rs1, qx, qy, sel16` | sat | sel16 0 to 15 | 2 | Espressif |
| `esp.vsmulas.u16.qacc qx, qy, sel16` | sat | sel16 0 to 15 | 2 | Espressif |
| `esp.vsmulas.u16.qacc.ld.incp qu, rs1, qx, qy, sel16` | sat | sel16 0 to 15 | 2 | Espressif |

### Complex multiply into QACC

`.l` takes the low 8 bytes and adds to QACC_L, `.h` takes the high 8 bytes and adds to QACC_H. 16 bits: 2 pairs, lanes of
64 bits. 8 bits: 4 pairs, lanes of 32 bits. Even lane = real part.
```
acc[2k]   = sat(acc[2k]   + x.re*y.re - x.im*y.im)
acc[2k+1] = sat(acc[2k+1] + x.im*y.re ? x.re*y.im)          the sign at "?" is open
```
In the manual the sign at `?` is `+` for the first 16-bit pair and `-` for all others. A complex product needs `+`.
Test before you rely on it.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.vcmulas.s8.qacc.h qx, qy` | sat |  | 2 | Espressif |
| `esp.vcmulas.s8.qacc.h.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vcmulas.s8.qacc.h.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | Espressif |
| `esp.vcmulas.s8.qacc.l qx, qy` | sat |  | 2 | Espressif |
| `esp.vcmulas.s8.qacc.l.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vcmulas.s8.qacc.l.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | Espressif |
| `esp.vcmulas.s16.qacc.h qx, qy` | sat |  | 2 | Espressif |
| `esp.vcmulas.s16.qacc.h.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vcmulas.s16.qacc.h.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | Espressif |
| `esp.vcmulas.s16.qacc.l qx, qy` | sat |  | 2 | Espressif |
| `esp.vcmulas.s16.qacc.l.ld.ip qu, rs1, imm, qx, qy` | sat | imm −128 to 112 step 16 | 2 | Espressif |
| `esp.vcmulas.s16.qacc.l.ld.xp qu, rs1, rs2, qx, qy` | sat |  | 2 | Espressif |

### QACC to a vector register

```
n = rs1 (& 31 for 8 bits, & 63 for 16)          .qacc
n = qw.uW[i], at most 31 or 63                  .q.qacc: an amount for every lane
x8    acc32[i] = shr(acc32[i], n);   qu.x8[i]  = sat_x8(acc32[i])  or  low 8 bits        i = 0..15
x16   acc64[i] = shr(acc64[i], n);   qu.x16[i] = sat_x16(acc64[i]) or  low 16 bits       i = 0..7
```
**QACC itself is shifted too.** Read it twice with the same amount and the second result is shifted twice.
The last operand chooses: 1 = clamp, 0 = low bits. Below revision 3 it must be there; `esp.srcmb.s16.qacc q0, a0, 1`
assembles for both. The amount comes from `rs1`, not from SAR.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.srcmb.s8.q.qacc qu, qw, sat` | rounding | sat 0 to 1 | 2 | Espressif |
| `esp.srcmb.s8.qacc qu, rs1, sat` | rounding | sat 0 to 1 | 2 | Espressif |
| `esp.srcmb.s16.q.qacc qu, qw, sat` | rounding | sat 0 to 1 | 2 | Espressif |
| `esp.srcmb.s16.qacc qu, rs1, sat` | rounding | sat 0 to 1 | 2 | Espressif |
| `esp.srcmb.u8.q.qacc qu, qw, sat` | rounding | sat 0 to 1 | 2 | Espressif |
| `esp.srcmb.u8.qacc qu, rs1, sat` | rounding | sat 0 to 1 | 2 | Espressif |
| `esp.srcmb.u16.q.qacc qu, qw, sat` | rounding | sat 0 to 1 | 2 | Espressif |
| `esp.srcmb.u16.qacc qu, rs1, sat` | rounding | sat 0 to 1 | 2 | Espressif |

### XACC to a scalar register

```
XACC = shr(XACC, rs1 & 63)
srs.s   rd = sat_s32(XACC)          srs.u   rd = sat_u32(XACC)
```
XACC itself is shifted too. To read it unchanged use `esp.movx.r.xacc.l` and `.h`.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.srs.s.xacc rd, rs1` | sat, rounding |  | 2 | Espressif |
| `esp.srs.u.xacc rd, rs1` | sat, rounding |  | 2 | Espressif |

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
Results are clamped (esp-dl, both revisions).

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.fft.r2bf.s16 qz, qv, qx, qy, sel2` | sat | sel2 0 to 1 | 1 | Espressif |
| `esp.fft.r2bf.s16.st.incp qz, qx, qy, rs1, sel4` | sat | sel4 0 to 3 | 1 | Espressif |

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
        h(w) = both 16-bit halves of w shifted right by sel4;  rs1 += rs2
```
Other values of `sel8` and `upd4` are not described.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.fft.cmul.s16.ld.xp qu, rs1, rs2, qz, qy, qx, sel8` | sat | sel8 0 to 7 | 2 | Espressif |
| `esp.fft.cmul.s16.st.xp qy, qx, qu, rs1, rs2, sel8, upd4, sel4` | sat | sel8 0 to 7; upd4 0 to 3; sel4 0 to 3 |  | Espressif |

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
               sel2 = 0:  the same with every 16-bit lane shifted right by 1
               rs2 = { d + n, s + m };  rs1 += 16
```
The manual has clear misprints here (for `r32.decp` the first two lines read `qy` where the others read `qw`; for
`st.incp` a `qv` that is no operand, and the store address `rs2`). The lines above are the reading that fits the sister
forms.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.fft.ams.s16.ld.incp qu, rs1, qz, qv, qx, qw, qy, sel2` | sat | sel2 0 to 1 | 2 | Espressif |
| `esp.fft.ams.s16.ld.incp.uaup qu, rs1, qz, qv, qx, qw, qy, sel2` | sat | sel2 0 to 1 | 2 | Espressif |
| `esp.fft.ams.s16.ld.r32.decp qu, rs1, qz, qv, qx, qw, qy, sel2` | sat | sel2 0 to 1 | 2 | Espressif |
| `esp.fft.ams.s16.st.incp qu, qz, rs2, rs1, qx, qw, qy, sel2` | sat | sel2 0 to 1 | 2 | Espressif |

### Store with the words reversed

```
M128[rs1].u32[3-k] = qu.u32[k] with both 16-bit halves shifted right (arithmetic) by sel2;   k = 0..3
rs1 -= 16
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.fft.vst.r32.decp qu, rs1, sel2` |  | sel2 0 to 1 |  | Espressif |

### Bit-reversed index

```
b = number of bits, 3..10, set by esp.movx.w.fft.bit.width
t = (rs1 + i) mod 2^b;   qv.u16[i] = max(t, reverse of the b bits of t)      i = 0..7
rs1 += 8
```
It gives the **larger** of the index and its reverse, for swapping pairs once. For b = 3 the manual sets lanes 6 and 7 to 0.
How b is written is open: one chapter says that the values 0 to 7 stand for 3 to 10 bits, the instruction says 3 to 10.
The older community test had "index 1 gives 4" with the value 3, which speaks for the second.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.fft.bitrev qv, rs1` |  |  | 1 | Espressif |

## Scalar helpers

### Add or subtract with a shift

Any of the 32 scalar registers.
```
addx2  rd = rs1 + (rs2 << 1)      addx4  rd = rs1 + (rs2 << 2)
subx2  rd = rs1 - (rs2 << 1)      subx4  rd = rs1 - (rs2 << 2)
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.addx2 rd, rs1, rs2` |  |  | 1 | Espressif |
| `esp.addx4 rd, rs1, rs2` |  |  | 1 | Espressif |
| `esp.subx2 rd, rs1, rs2` |  |  | 1 | Espressif |
| `esp.subx4 rd, rs1, rs2` |  |  | 1 | Espressif |

### Clamp a scalar

`rsd` is source and destination. Any of the 32 scalar registers.
```
lo = min(rs0, rs1);  hi = max(rs0, rs1);  rsd = clamp(rsd, lo, hi)          signed, 32 bits
```

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.sat rsd, rs0, rs1` |  |  | 1 | Espressif |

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
| `esp.lp.count n, rs1` |  |  |  | Espressif |
| `esp.lp.counti n, count` |  |  |  | Espressif |
| `esp.lp.endi n, label` |  |  |  | Espressif |
| `esp.lp.setup n, rs1, end` |  |  |  | Espressif |
| `esp.lp.setupi n, count, end` |  |  |  | Espressif |
| `esp.lp.starti n, label` |  |  |  | Espressif |

## Assembler names that are not for this chip

### Xespdsp

These 50 scalar DSP instructions are in the same assembler under the extension `_xespdsp`. ESP-IDF v6.1.1 does not switch that
extension on for the ESP32-P4 (`SOC_CPU_HAS_DSP` is set for the ESP32-H4 and not for the P4) and the P4 manual does
not name them. Operand order is from the assembler; what they do is not described here. Do not confuse `esp.max` and
`esp.min` (scalar, here) with `esp.max.*.a` and `esp.vmax.*`.

| Instruction | rev 3 adds | limits | ready | mark |
|---|---|---|---|---|
| `esp.abs rd, rs2` |  |  |  | unknown |
| `esp.clzs rd, rs1` |  |  |  | unknown |
| `esp.flw.ip fd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | unknown |
| `esp.flw.xp fd, rs1, rs2` |  |  |  | unknown |
| `esp.fsw.ip fs, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | unknown |
| `esp.fsw.xp fs, rs1, rd` |  |  |  | unknown |
| `esp.lb.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | unknown |
| `esp.lb.xp rd, rs1, rs2` |  |  |  | unknown |
| `esp.lbu.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | unknown |
| `esp.lbu.xp rd, rs1, rs2` |  |  |  | unknown |
| `esp.lh.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | unknown |
| `esp.lh.xp rd, rs1, rs2` |  |  |  | unknown |
| `esp.lhu.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | unknown |
| `esp.lhu.xp rd, rs1, rs2` |  |  |  | unknown |
| `esp.lw.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | unknown |
| `esp.lw.xp rd, rs1, rs2` |  |  |  | unknown |
| `esp.macs16ix2 rs1, rs2, shift` |  | shift 0 to 32 |  | unknown |
| `esp.macs16x1.ld rd, rs1, rs2, rs3` |  |  |  | unknown |
| `esp.macs16x2 rs1, rs2` |  |  |  | unknown |
| `esp.macs16x2.ld rd, rs1, rs2, rs3` |  |  |  | unknown |
| `esp.macs16x2.st rs1, rs2, rd, rs3` |  |  |  | unknown |
| `esp.macs32 rs1, rs2` |  |  |  | unknown |
| `esp.macs32.ld rd, rs1, rs2, rs3` |  |  |  | unknown |
| `esp.macs32.st rs1, rs2, rd, rs3` |  |  |  | unknown |
| `esp.macs32i rs1, rs2, shift` |  | shift 0 to 32 |  | unknown |
| `esp.max rd, rs1, rs2` |  |  |  | unknown |
| `esp.min rd, rs1, rs2` |  |  |  | unknown |
| `esp.movr.xacc rd, rs1` |  |  |  | unknown |
| `esp.movw.xacc rs1, rs2` |  |  |  | unknown |
| `esp.msus16ix2 rs1, rs2, shift` |  | shift 0 to 32 |  | unknown |
| `esp.msus16x1.ld rd, rs1, rs2, rs3` |  |  |  | unknown |
| `esp.msus16x2 rs1, rs2` |  |  |  | unknown |
| `esp.msus16x2.ld rd, rs1, rs2, rs3` |  |  |  | unknown |
| `esp.msus16x2.st rs1, rs2, rd, rs3` |  |  |  | unknown |
| `esp.msus32 rs1, rs2` |  |  |  | unknown |
| `esp.msus32.ld rd, rs1, rs2, rs3` |  |  |  | unknown |
| `esp.msus32.st rs1, rs2, rd, rs3` |  |  |  | unknown |
| `esp.msus32i rs1, rs2, shift` |  | shift 0 to 32 |  | unknown |
| `esp.muls16ix2 rd, rs3, rs1, rs2, shift` |  | shift 0 to 32 |  | unknown |
| `esp.muls16x2 rd, rs3, rs1, rs2` |  |  |  | unknown |
| `esp.muls32 rd, rs1, rs2` |  |  |  | unknown |
| `esp.muls32i rd, rs1, rs2, shift` |  | shift 0 to 32 |  | unknown |
| `esp.sb.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | unknown |
| `esp.sb.xp rd, rs1, rs2` |  |  |  | unknown |
| `esp.sh.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | unknown |
| `esp.sh.xp rd, rs1, rs2` |  |  |  | unknown |
| `esp.shl rd, rs1, rs2` |  |  |  | unknown |
| `esp.shr rd, rs1, rs2` |  |  |  | unknown |
| `esp.sw.ip rd, rs1, imm, scale` |  | imm −16 to 15; scale 0 to 3 |  | unknown |
| `esp.sw.xp rd, rs1, rs2` |  |  |  | unknown |

## Corrections to the older community list

[nullislandspace/tanmatsu-simd-tests](https://github.com/nullislandspace/tanmatsu-simd-tests) `PIE_REFERENCE.md` was made by
trying instructions on a Tanmatsu, before Espressif had published anything. It was the only list for a long time, and most of it holds. These
points do not. "Assembler": shown by the operands that the assembler takes. "Manual": Espressif's text says otherwise; the probe is to settle it.

| Subject | In the list | What holds | Shown by |
|---|---|---|---|
| Documentation | none from Espressif | the manual has had a full chapter since v1.0, and esp-dl has a text | |
| QACC | 256 bits, 8 lanes | 512 bits: 16 lanes of 32, or 8 of 64 | manual; ESP-IDF saves 64 bytes |
| Alignment | every address a multiple of 16 | a multiple of the size that is read or written; broadcast loads need 1, 2 or 4 | manual |
| Scalar registers | x8 to x15 only | also x24 to x31 (`"cr"` in GCC is what gives only x8 to x15) | assembler |
| `vldext.*` | 8 bytes, one register filled | 16 bytes, both registers filled | manual |
| `vldhbc.16.incp` | two values from 4 bytes, second register unclear | 16 bytes, each value doubled, over two registers; the address moves by 16 | manual |
| `ldqa.x16`, `mov.x16.qacc` | 32-bit lanes | 64-bit lanes | manual |
| `ldxq.32` | unclear | loads one word at `rs1` + 4 * lane, into one lane | manual |
| `st.s.xacc`, `st.u.xacc` | 5 bytes | 8 bytes, sign or zero extended | manual |
| `srcq.128.st.incp` | first operand a destination | two sources and an address; nothing but memory and the address changes | assembler, manual |
| Wrapping | none exists | left shifts wrap below revision 3; revision 3 has `trunc` | badge, assembler |
| scalar `esp.sat` | unclear | clamps the *first* operand between the other two; it must be set before | manual |
| `vmul.*` | plain product | product shifted right by SAR, then clamped; plain only if SAR is 0. There is no fixed shift of 4 | manual |
| `vmul.s16.s8xs8`, `vmul.s32.s16xs16` | clears a source, products go to QACC | the first two operands are the destinations; QACC is not used | manual |
| `vmulas.x8.qacc` | only even lanes | all 16 lanes, each with its own sum | manual |
| `srcmb.*.qacc` | shift from SAR, always low bits | shift from `rs1`; the last operand chooses clamp or low bits; QACC is shifted too | manual |
| `srcmb.x8.qacc` | results in even bytes only | 16 results | manual |
| `srcmb.*.q.qacc` | unclear | an own shift amount for each lane | manual |
| `cmul.*` | always the first 2 pairs, no shift | the last operand chooses the half and the conjugate; shift by SAR; 4 pairs for 8 bits | manual |
| `vsld.*`, `vsrd.*` | slide over two registers by SAR | each lane shifted by the signed amount in the same lane of the last register | manual, and `vsld.16` in use |
| `srci.2q`, `slci.2q` and the `xxp` forms | one register changes; the second is ignored or only feeds in | one 256-bit shift; both registers are written; `xxp` also adds `rs2` to `rs1` | manual |
| `src.q` | its offset can only come from a `usar` load | `esp.movx.w.sar.bytes` sets it too, so any byte shift between registers works | manual |
| SAR in bytes | SAR * 8 or SAR / 8 | `SAR_BYTE` is a register of its own with 4 bits | manual; ESP-IDF saves both |
| `vext.*` | result in the third register | results in the first two, source third | assembler order, manual |
| `vzipt.*`, `vunzipt.*` | result in one register | all three are read and written | manual |
| `vrelu.*` | threshold and maximum | factor and shift for the lanes that are not positive | manual |
| `vprelu.*` | data second, slope third | slope second, data third | manual |
| `max.*.a`, `min.*.a` | `rd` takes part | `rd` is only written | manual |
| `fft.bitrev` | the reversed index | the larger of index and reversed index | manual |
| `fft.r2bf.s16` | halves the sum, second result 0 | no halving in the formula; two full results | manual |
| `lp.setup`, `lp.setupi` | last operand = size of the body | the label of the last instruction (stored as distance from the loop instruction) | assembler |

## Open questions

- `vcmulas.*`: sign of the imaginary part. `cmul.u*`: negative differences. `vabs`: the most negative value.
- SAR of 32 to 63 with `vsr` and `vsl`. Rounding modes and CFG bits on revision 1. Value of CFG after reset.
- Does `ldxq.32` or `stxq.32` change `rs1`, and is the index signed?
- `fft.bitrev`: how the width is written. `perf`: what it counts.
- `vmulas.u16.qacc`: limit 2^63 - 1 or 2^64 - 1. `srcmb.u*` with 0: the manual's formula takes the low bits *before* the shift, all others after it.
- `esp.lp.*` on revision 1: not tried.
