# How fast is the processor of each Olympus generation?

Date: 2026-12-29. Desk work on firmware files. No camera was used and nothing was built.

Labels: **V** = read in the instructions or bytes at the given address; **I** = inferred; **X** = reported by another
project; **U** = unknown. Addresses are run-time addresses in the main block of the named body. **Clock 0** is the
firmware's name for the system clock. Later bodies call it `CLKSYS`. A **PLL** is a circuit that multiplies the
24 MHz crystal.

## 1. Answer

The question: "how much faster is the newest Olympus CPU than the one in my E-PM2, if all of them are Panasonic MN103?"

1. The clock is about 3.6 times faster: 576 MHz on TruePic X (OM-1, OM-1 II, OM-3) and 162 MHz on the E-PM2.
2. TruePic X has four MN103 cores and the E-PM2 has two. All cores together have 7.1 times the clock cycles. That is an
   upper bound, for work that keeps every core busy.
3. The two constants (162 and 576) are **V**. That the core runs at clock 0 is **I**, with strong evidence (section 4).
4. The work per clock cycle is **U**. The instruction set is the same. The data cache is 4 KiB on VI and 8 KiB later (I).
5. Image work runs mostly in separate hardware (I), and VIII and later add an ARM processor. This ratio does not describe them.

## 2. The generations

Each row holds for all bodies in it. `scripts/clocks.py` prints the address for each body.

| Generation | Bodies checked | MN103 cores | Clock 0 | Per core, against VI | All cores, against VI |
|---|---|---|---|---|---|
| VI | E-PL5 E100, E-PM2 E101, E-P5 E108, E-PL6 E112 | 2 (V) | 162 MHz (V constant) | 1 | 1 |
| VII | E-M1 E109, E-M10 E113, E-PL7 E115, E-M5 II E118, PEN-F E122 | 3 (V) | 192 MHz (V constant) | 1.19 | 1.8 |
| VIII | E-M1 II E125, E-M1X E134, E-M5 III E137, E-P7 E142 | 3 (V) | 288 MHz (I) | 1.78 | 2.7 |
| IX | E-M1 III E139, OM-5 E144, TG-7 E145 | 3 (V) | 288 MHz (I) | 1.78 | 2.7 |
| X | OM-1 E143, OM-1 II E146, OM-3 E147 | 4 (V) | 576 MHz (V constant), with a 288 MHz mode | 3.56 | 7.1 |

The E-M1X carries a second firmware block (kind 0x111) for a second chip of the same type (X). The table counts one chip.

### TruePic VI

| Fact | Evidence | Label |
|---|---|---|
| 2 cores | One start address, 0x98D00140, is written at 0x7E4213BE (E100, E101, E112) and 0x7E10133A (E108). Names `BOOT_CPU0` and `BOOT_CPU1` | V |
| 162 MHz | The reset code writes 161 to the timer prescaler 0x98900028: 0x7E4262F3 (E100, E101, E112), 0x7E10637C (E108) | V |
| Delay loop | 1,800 passes at 108 MHz, 2,200 at 132 MHz, otherwise 2,700: E101 0x7E46B053 | V |
| Data cache 4 KiB | The write-back routine reads 2 × 2 KiB: E101 0x7E45DABA | V code, I size |

### TruePic VII

| Fact | Evidence | Label |
|---|---|---|
| 3 cores | Start addresses 0x98D00140 and 0x98D00144: E109 0x6DAF1392 and 0x6DAF13D0, E113 0x7D9913C5 and 0x7D9913F1, E115 0x7D971394 and 0x7D9713C0, E118 0x60021386 and 0x600213B2, E122 0x6002136B and 0x60021397 | V |
| 192 MHz | Prescaler 191: E109 0x6DAF6459, E113 0x7D996BCC, E115 0x7D973DD3, E118 0x600240B0, E122 0x600240B7 | V |
| Delay loop | One more step, 3,200 passes above 162 MHz: E109 0x6DB4F4D4 | V |
| Data cache 8 KiB | 2 × 4 KiB: E109 0x6DB3A1ED | V code, I size |

### TruePic VIII

| Fact | Evidence | Label |
|---|---|---|
| 3 cores | The same two start addresses: E125 0x60021341 and 0x6002136A, E134 0x60021330 and 0x60021359, E137 0x60021327 and 0x60021350, E142 0x6002031A and 0x60020343 | V |
| 288 MHz | The main block does not write the prescaler. The delay loop has 9,600 passes "otherwise", which is 288 at the same scale: E125 0x60076BF0, E134 0x60079E41, E137 0x60071C2C, E142 0x60070D24. The clock monitor asks for exactly 288,000,000: E125 0x60077ECB, E134 0x6007B08A, E137 0x60072E75, E142 0x60071F61. A message says `PLLC != 576MHz`, and clock 0 is PLL C / 2 | V code, I rate |
| Also a Cortex-A9 | Clock names `CLKCA9U_ARMCLK` and others in E125 | V names |

### TruePic IX

| Fact | Evidence | Label |
|---|---|---|
| 3 cores | E139, E144 and E145: 0x6002131A and 0x60021343 | V |
| 288 MHz | The clock driver of VIII. Delay loop: E139 0x600780AD, E144 0x600753BF, E145 0x6007742F. Monitor: E139 0x600792F6, E144 0x600765FC, E145 0x60078678 | V code, I rate |
| The same chip type as VIII | The E-M5 III, E-M1 III and OM-5 report `panasonic,dc13` ([nsud-dev][nsud-soc]) | X |

### TruePic X

| Fact | Evidence | Label |
|---|---|---|
| 4 cores | Three start addresses, up to 0x98D00148: E143 and E146 0x600212AF, 0x600212E9, 0x6002131A; E147 0x6002129E, 0x600212D8, 0x60021309 | V |
| 576 MHz | Prescaler 575 at 0x98900100: E143 0x60024F65, E146 0x60024F66, E147 0x60024F4F | V |
| A 288 MHz mode | Delay loop 960 passes at 288 MHz, otherwise 1,920: E143 0x600825BB, E146 0x6008406B, E147 0x6007F1E4. Which camera state uses it: U | V |

## 3. The E-PM2 clock tree

The function `clk_rate` (0x7E46AB96, jump table 0x7E4C8848) takes a clock number and returns its rate in Hz (V).

- **PLL output** (0x7E46ADC4): N × 24 MHz. N is bits 16 to 22. Bit 8 doubles it. Bits 12 to 13 divide it by 2 or 3.
- **Divider** (0x7E46ADA6): (register + 1) × 2. Registers 0x98800028 and 0x98800040 use (register & 15) + 2.
- PLL 0 is register 0x988000F4. PLL 1 is 0x988000F8 through the divider 0x9880003C. PLL 2 is 0x988000FC.

The image clock (clock 3) checks this formula. Function 0x7E46B053 sets PLL 1 for nine modes. The formula gives 27, 54,
48, 96, 74.25, 32, 39 and 13.5 MHz. 13.5, 27, 54 and 74.25 MHz are the standard video rates.

| Clock | Source | Used by, where found |
|---|---|---|
| 0 | Switch 0x98800050: 0 = 24 MHz, 1 = 32,768 Hz, otherwise PLL 0 / 2 | Timer prescaler, delay loops |
| 1 | PLL 0 | No caller found in the kernel and driver range |
| 2 | Clock 0 / divider 0x9880000C | Shutter timing unit 0x7E510835, 0x7E466AD1 |
| 3 | Switch 0x98800060 (PLL 0, PLL 1, PLL 2 / 2) / divider 0x98800010 | Image clock |
| 4 | Switch 0x98800074 (the same three) / divider 0x98800040 | |
| 5 | PLL 2 / divider 0x98800028 | |
| 6 | 24 MHz | |
| 7 | PLL 2 / 4 / divider 0x98800020 | Block 0x98C00000 (0x7E45ABEA) |
| 8, 10 | PLL 2 / 4 | 10: serial port rate 0x7E46962A |
| 9 | PLL 2 / 4, through divider 0x98800024 if 0x98800078 is not 0 | |
| 11 | PLL 2 / 4, through divider 0x9880002C if 0x98800090 is 0 | |
| 12, 13, 14 | 0 when off (0x98800098, 0x98800088), else PLL 2 / 4, through divider 0x98800030 if 0x98800094 is 0 | |
| 15, 16, 19, 20 | Always 0 | |
| 17 | Clock 0 | |
| 18 | Clock 0 if 0x988000B8 is 0, else PLL 2 / 4 | |
| 21 | PLL 0 / 8 | |
| 22 | 24 MHz / divider 0x98800008, or 32,768 Hz / divider 0x98800004 if 0x9880004C is 0 | |

**Who sets what (V).** The main block sets PLL 1, clock 3 and several switches. The wake-up code (file offset 0xD2A44B)
sets divider 0x9880000C to 25 and switch 0x98800050 to 2, and turns the PLLs on. No code in the main block writes N of
PLL 0 or PLL 2. The boot loader must set them (I). The update file does not hold the boot loader's values.

**PLL 0 is 324 MHz (I).** Clock 0 is PLL 0 / 2, so 162 MHz needs 324 MHz. Only one register setting gives it: N = 27,
doubled, divided by 2. This is the source of the old doubt "162 or 324 MHz".

Clock 2 is then 162 / 52 = 3.115 MHz (I).

## 4. Does the core run at clock 0?

Clock 0 is 162 MHz:

- The prescaler constant is 161, and 0x7E46B74D computes `clk_rate(0) / 1000000 - 1` for the same register (V).
- The timer behind it counts microseconds on the camera. A 1 s interval read 1.011 s and 1.029 s
  (`experiments/2026-11-15-log/evaluation-1.md`, "Timer unit"). So clock 0 is within about 3 % of 162 MHz (I: that note
  infers the interval setting).

The core runs at clock 0 (I):

- **Standby code.** It sets the switch of clock 0 to 32 kHz, then turns off all three PLLs, and continues to run. So the
  core does not take its clock from PLL 0 directly. This was read in E101 (file offset 0xD2A44B), E109 (0x10C2103),
  E125 (0x144F708) and E143 (0x1A7051E). `clocks.py` finds the start of the same sequence in all 19 bodies.
- **Delay loops.** Their pass counts follow clock 0 exactly in every body. At three cycles per pass they last round times
  such as 50 µs. A core at twice clock 0 would give 25 µs, so this proves the proportion and not the factor.
- **Clock names.** The later drivers name a clock for the ARM processor and none for the MN103 cores.
- **Plausibility.** A factor of 2 would put TruePic X at 1,152 MHz.

If a hidden factor exists and is the same in every body, the ratios in section 1 do not change.

## 5. Work per clock

- **Instruction set.** The `am33-2` disassembler reads all 19 bodies. Newer instruction forms are almost absent, so later
  code does not use a wider instruction set (I).
- **Cycles.** The Panasonic manual gives one cycle for `add`, `cmp`, `nop` and a taken loop branch
  ([manual][mn103s], printed pages 47, 58, 82, 97). Whether these cores are the ones in the manual: U.
- **Measured on cameras by others (X).**

| Body | Result | At clock 0 |
|---|---|---|
| E-M10 (VII) | 73.9 `nop` per µs, 13.5 ns each ([cmdada, notes/system.md][em10]) | 2.6 cycles each at 192 MHz |
| E-M5 III (VIII) | 4.6 to 4.9 ns for a simple instruction. Uncached code is 25 times slower ([nsud-dev, doom.md][nsud-doom]) | 1.3 to 1.4 cycles each at 288 MHz |

The two tests used different loops, so they do not compare the generations. Both rates are below one instruction per
cycle, so neither contradicts the table. The nsud-dev page reads its result as "about 200 MHz". That assumes one cycle per
instruction. The firmware's own constants say 288 MHz.

## 6. What is unknown

- The core clock as a measurement, on any body.
- Cycles per instruction, memory delay and instruction cache size, for each generation.
- The boot loader's values for PLL 0 and PLL 2, and the prescaler on VIII and IX.
- When TruePic X runs at 288 MHz.
- How much of a real task the extra cores take.

## 7. The smallest test program for the E-PM2

Not built. One routine on CPU 0, started once by hand, that writes its results to the Debug Log.

1. Read the switch 0x98800050 and the PLL registers 0x988000F4, 0x988000F8 and 0x988000FC. Expected: 2, and N = 27 with
   the doubler and divider bits set in 0x988000F4. This alone settles PLL 0.
2. Mask interrupts. Read the microsecond timer 0x98900074, which counts down. Run one loop. Read the timer again. Restore
   interrupts. Keep each run below 1 ms, so that no system tick is lost. Repeat 20 times and keep the shortest time.
3. Loops, from cached memory, each aligned to 16 bytes and with no memory access:
   - A: 40,000 passes of `add -1,d0; cmp 0,d0; lgt` after `setlb`.
   - B, C, D: loop A plus 4, 8 and 16 more `add 1,d1`. Each `add` needs the result of the one before. Use 20,000,
     12,000 and 7,000 passes. If a run passes 1 ms, halve its passes.
4. Run loop A again through the uncached alias (address + 0x40000000), with 1,000 passes.

The time of one extra `add` is the slope of the time per pass between B, C and D. The timer steps by
1 µs, so one run is exact to about 0.3 %.

| One `add` takes | Meaning |
|---|---|
| 6.2 ns | 162 MHz at one cycle. Loop A then takes about 741 µs |
| 3.1 ns | The core runs at 324 MHz, twice clock 0. Loop A takes about 370 µs |
| 12.3 ns or more | More than one cycle per instruction. The clock is still open, because 162 MHz at 2 cycles equals 324 MHz at 4 |

The uncached run gives the cost of an instruction fetch from memory. It says nothing about the core clock.
The same routine on another body gives the real ratio, cycles per instruction included.

## 8. Method and dead ends

The firmware files match the digests in `emulator/om-emu/BLOBS.sha256`. `REPO` is this repository. `WORK` is a git-ignored
folder with the files in `WORK/firmware/`.

```sh
uv run python -I scripts/unpack.py REPO WORK
scripts/disasm.sh /path/to/mn10300-elf-objdump WORK
uv run python -I scripts/clocks.py WORK
uv run python -I scripts/clocks.py --epm2 WORK
uv run python -I scripts/delays.py WORK/dis/E101.s
```

The disassembly covers the first 0x140000 bytes of each main block: the kernel and the drivers.

- **Debug text `99MHz / 96MHz / 48MHz / 33KHz`** (E101 file offset 0x7AB106). It stands beside serial rates such as 9600
  and 115k. It looks like a test menu for a serial port and not a list of CPU speeds (I).
- **Serial port.** Its rate comes from PLL 2, so it says nothing about the core.
- **SD driver.** It does not call `clk_rate`. No use of a CPU cycle counter was found.
- **Focus peaking logs of the E-PM2.** Uncached reads take most of the time, so they fit 162 and 324 MHz.
- **Boot loader blocks of VIII, IX and X** (kind 0x10E). No PLL register address was found in them as a plain 32-bit
  value. They were not decoded.
- **Linux on a related Panasonic chip.** Its timers count a [100 MHz bus clock][linux-clock]. So on this
  family a timer clock need not equal the core clock, and section 4 needs its own evidence.

[nsud-soc]: https://github.com/nsud-dev/olympus-firmware-notes/blob/83b6cbd2cf87ffc13c9bdb90e6d8e6d3ae599645/docs/hardware/soc-overview.md
[nsud-doom]: https://github.com/nsud-dev/olympus-firmware-notes/blob/83b6cbd2cf87ffc13c9bdb90e6d8e6d3ae599645/docs/features/doom.md
[em10]: https://github.com/cmdada/em10-fw/blob/aa70f141ffa6a30c9336984df6225f1c7f7dbe77/notes/system.md
[mn103s]: https://bitsavers.mirrorservice.org/components/panasonic/panaXseries/13250-040E_MN1030_MN103S_Series_Instruction_Manual.pdf
[linux-clock]: https://raw.githubusercontent.com/torvalds/linux/v4.15/arch/mn10300/unit-asb2364/include/unit/clock.h
