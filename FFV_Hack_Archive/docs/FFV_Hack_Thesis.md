# Final Fantasy V Advance (USA): Reverse-Engineering Notes and ROM-Hack Thesis

*Address book, hack catalogue and bottleneck log for the "FFV Romhack" project*

| | |
|---|---|
| Target | *Final Fantasy V Advance* (USA), GBA, game code `BZ5E`, header title `FF5ADVANCE` |
| Vanilla ROM | 8,388,608 bytes (8 MiB), MD5 `9ed82843cc54876362be56faccb15d75` (**not included in this repository**) |
| Document date | 2026-12-13 |
| Companion files | `README.md`, `README_PROJECT_NOTES.md` (raw lab notebook), `reference/`, `tools/`, `patches/`, `lua/`, `emulator_harness/` |

---

## Table of contents

- [0. Abstract, scope and how to read this document](#0-abstract-scope-and-how-to-read-this-document)
- [Part 1. FFV Address Book](#part-1-ffv-address-book)
  - [1.1 Conventions and hardware facts](#11-conventions-and-hardware-facts)
  - [1.2 ROM map](#12-rom-map)
  - [1.3 ROM data tables](#13-rom-data-tables)
  - [1.4 The text system](#14-the-text-system)
  - [1.5 RAM map](#15-ram-map)
  - [1.6 Code map (functions and hook points)](#16-code-map-functions-and-hook-points)
  - [1.7 The battle damage pipeline end to end](#17-the-battle-damage-pipeline-end-to-end)
  - [1.8 Consumers of the derived battle coefficients](#18-consumers-of-the-derived-battle-coefficients)
  - [1.9 Game formulas established](#19-game-formulas-established)
- [Part 2. ROM hacks: what was done, where, and how](#part-2-rom-hacks-what-was-done-where-and-how)
  - [2.1 Lineage](#21-lineage)
  - [2.2 Code-injection cookbook](#22-code-injection-cookbook)
  - [2.3 Hack catalogue](#23-hack-catalogue)
  - [2.4 Lua test helpers](#24-lua-test-helpers)
  - [2.5 Reproducibility](#25-reproducibility)
- [Part 3. Bottlenecks overcome](#part-3-bottlenecks-overcome)
- [Part 4. Open items and future work](#part-4-open-items-and-future-work)
- [Appendix A. Tooling and test inventory](#appendix-a-tooling-and-test-inventory)
- [Appendix B. Emulator harness reference](#appendix-b-emulator-harness-reference)
- [Appendix C. Complete changed-byte regions per ROM](#appendix-c-complete-changed-byte-regions-per-rom)
- [Appendix D. Checksums and repository hygiene](#appendix-d-checksums-and-repository-hygiene)

---

## 0. Abstract, scope and how to read this document

This project modifies *Final Fantasy V Advance* at machine-code level. Over several working sessions the game was changed so that:

1. every job's mastered stat bonuses **stack** (all jobs, up to 255);
2. STR/AGI/STA/MAG are **displayed with three digits** in the status and equip screens;
3. physical damage can exceed 9,999, up to **99,999**, is applied to HP in full and shown by a **five-digit damage popup**;
4. the **level cap is 255** with a new EXP curve and three-digit level display;
5. the battle-damage **coefficients (STR, AGI, STA, MAG, Level) are uncapped** from 99 to 255, together with all the storage and overflow problems that this exposes. This was done twice, as two independent branches: **1A** (on the 3-digit-display ROM, damage still capped at 9,999) and **1B** (on the 5-digit-popup ROM).

The document has three purposes, matching Parts 1 to 3:

* **Part 1 (Address Book)** records what was learned about the game's machine code, data and memory.
* **Part 2 (ROM hacks)** is a transparent record of every patch: its purpose, every address changed, and the injection technique used.
* **Part 3 (Bottlenecks)** records the obstacles that were met and the way each was overcome, so that they need not be rediscovered.

### Evidence levels

Every non-trivial claim carries a tag:

| Tag | Meaning |
|---|---|
| **[V]** | Verified dynamically: emulator run, differential test (Unicorn) or a byte-for-byte rebuild. |
| **[D]** | Derived from disassembly (Capstone/Keystone round trip) but not separately exercised. |
| **[I]** | Inferred from behaviour or naming; plausible but not proven. |
| **[S]** | Taken from a secondary (web) source. |

### Provenance and honesty notes

* The first four hacks (stat stacking, 3-digit display, wide damage, five-digit popup) were produced in earlier working sessions. This document reconstructs their rationale from the archive's tool sources, the lab notebook and the test scripts. As a check, **all six shipped ROMs were rebuilt from the vanilla ROM with the shipped tools and match byte for byte** (see [2.5](#25-reproducibility)).
* `reference/damage_formula.txt` is a pasted AI-search summary that cites web pages (**[S]**). Its Barehanded formula was afterwards confirmed against the disassembly of `0xE43E0` and against in-game numbers **[V]**. Treat the other parts of that file as background reading, not as verified fact.
* The battle context base `0x0200F98C` was observed in the emulator with the working save. It is used throughout as a fixed value **[V]** for that save; whether the game moves it in other situations is not known.
* Names of memory fields (for example "level-difference helper") are descriptive labels invented by the author of this document. The game's real symbol names are unknown.
* Nothing here was tested on real hardware. All dynamic tests used a custom mGBA 0.10.5 harness (Appendix B).

### Notation

* **File offset** = position in the `.gba` file. **GBA address** = `0x08000000 + file offset`. Both forms appear; a bare `0xE6B64` is a file offset, `0x080E6B65` is the Thumb call address of the same function (odd = Thumb).
* `ctx` = the battle context at `0x0200F98C`. `P` = a party character struct (stride `0x64`). `B[i]` = a battle character struct (stride `0x94`).
* Thumb is the only instruction set used by the patched code. Instruction mnemonics follow ARM syntax as printed by Capstone.

---

# Part 1. FFV Address Book

## 1.1 Conventions and hardware facts

| Fact | Value | Evidence |
|---|---|---|
| ROM size | 0x800000 (8 MiB) | [V] |
| Free space (vanilla) | **0x70AE60 to 0x7FFFFF is all 0xFF** (about 1.2 MiB). All new code and data live there. | [V] last non-0xFF byte is 0x70AE5F |
| Code | Thumb. Function pointers carry bit 0 set. | [V] |
| `BL` reach | A Thumb `BL` pair reaches ±4 MiB. Free space is 6 to 7 MiB from most battle code, so patches cannot `BL` into it (see B01 in Part 3). | [D] |
| Integer divide | BIOS `SWI 6` (`svc #6`): `r0 = r0 / r1`, `r1 = r0 % r1`. Used by the wide-damage HP stub. | [V] in emulator and Unicorn (hooked) |
| `ldrb/strb` immediate | Thumb byte load/store immediates reach only offset 0x1F. Fields beyond that are reached through `adds rN,#imm` or register offsets, which matters when searching for accesses (B09). | [D] |
| Call-through thunks | `0x08101FB0`, `0x08101FB4`, `0x08101FB8`, `0x08101FC4`: `bl` to these calls a function pointer held in a register (for example `r3`) with `r0 = ctx` and `r1`, `r2` as arguments. Example: `bl 0x8101fb8` with `r3 = 0x080F027D, r1 = 0, r2 = n` returns a random number in `[0, n]`. | [D] calling convention inferred from ~10 call sites; the random-number role is [V] via Barehanded damage spread |
| Other helpers | `DrawNumber` `0x080D1499` (obj, font, value, x, ..., digits); string-number variant `0x080D3E41`; text-window call `0x080D3064` (`r1` = text ID); popup digit conversion `0x08079565`; `CpuFastSet` thunk `0x08101DD5`. | [D] |

## 1.2 ROM map

| File offset | Contents | Notes |
|---|---|---|
| `0x0000A0` | Header: title `FF5ADVANCE`, game code `BZ5E` | |
| `0x039160`, `0x045594`, `0x048E3C`, `0x04CD1C`, `0x0D0928` | Literal pool entries pointing at `DrawNumber` (`0x080D1499`) or its string variant (`0x080D3E41`) in five menu/status drawing functions | Hijacked by the Level 255 hack to widen the level display |
| `0x03F560 to ~0x03F9A0` | Equip screen drawing (current column function `~0x3F560`, "after" preview column function `0x3F76C`) | Digit counts and x positions patched for 3-digit stats |
| `0x04D000 to ~0x04D120` | Status screen drawing | Same |
| `0x055xxx` | Status screen level / "For next level" code | Level cap compare at `0x5572C`; EXP-table literal at `0x55758` |
| `0x077270` | Popup digit routine (masks the slot entry with `0x3FFF`, calls `0x08079565` for 4 digits) | Epilogue at `0x772F0` hooked by the popup hack |
| `0x0775B4` | "Miss/other" popup tile routine | Re-implemented by the popup hack |
| `0x0871D8` | Popup sprite renderer | Re-implemented by the popup hack |
| `0x0D0xxx to 0x0D3Exx` | `DrawNumber` family and text-window call | |
| `0x0E11xx to 0x0F4Exx` | **Battle engine** (damage, ATB timing, status, derived coefficients) | The core of Part 1 |
| `0x0FBF38` | Ability menu list builder (learned bits at `P+0x622`, data table `0x149E7C`) | |
| `0x0FEA04` | Literal pointing at the EXP table (level-up code) | Repointed by Level 255 |
| `0x0FEB5C to 0x0FEC52` | Stat accumulation function (job/command stat floors) | Tail replaced by the stacking hook |
| `0x101FB0 to 0x101FC8`, `0x101DD4` | Call-through thunks, `CpuFastSet` thunk | |
| `0x145A28` | **EXP / level table**, 99 entries of 8 bytes | |
| `0x145981` | Byte table indexed by `ctx+0xF44B` (hit "column" for the history array) | [D] |
| `0x149E7C` | **Ability data table**, 256 entries of 8 bytes | |
| `0x14B1FC` | Mastery requirement per job (byte `REQ[k]` = job level needed) | |
| `0x155E10` / `0x155FAC` | Stat-floor tables per command ID (with / without bit 7) | |
| `0x155F98` | Per-character stat difference table (4 bytes per character, index `charId & 7`) | |
| `0x15616C` | Job command defaults | |
| `0x156E00` | **Job stat table**, 4 bytes per row (STR AGI STA MAG), row = job ID + 1 (so `0x156E04` is job 0) | |
| `0x36DD58` | **Text pack** (offset table at `0x36DD64`, strings relative to `0x36DD54`) | See 1.4 |
| `0x371598` | Job name pointer table (26 entries) | |
| `0x3ABC62` | Job name strings (Knight at `0x3ABC62`) | |
| `0x3B0812` | Ability name strings (Fire at `0x3B0812`) | |
| `0x70AE60 to 0x7FFFFF` | **Free space in vanilla** | Use map in 2.3 |

## 1.3 ROM data tables

### EXP / level table at `0x145A28`

* 8 bytes per entry for levels `L = 0..98`: `u32 EXP`, `u16 HP growth base`, `u16 MP growth base` **[V]**.
* The `u32` follows exactly `f(L) = sum_{n=1..L} floor((41·n³ + 1000·n) / 100)` for all 99 entries (zero mismatches, `tools/exp_curve.py`) **[V]**. Known values: `f(98) = 9,696,668`, `f(99) = 10,095,480`, `f(254) = 430,326,909`, `f(255) = 437,127,822`. The two full tables are in `reference/table_f_vanilla_exp.csv` and `reference/table_g_new_exp.csv`.
* The HP/MP columns grow with a constant slope at the top end: +50 HP and +3 MP per level between levels 60 and 98 **[V]** (asserted by `level255.py`).
* Four code literals point at this table: `0x55758`, `0xE2C54`, `0xE2ECC`, `0xFEA04` **[V]**.

### Job stat table `0x156E00` and the stacking inputs

* Row = job ID + 1; four bytes `STR AGI STA MAG`. The stacking hack reads rows through the base `0x08156E04` indexed by job ID **[D]**, clamping job IDs above 25 to row 24 (Freelancer) **[D]**.
* Mastery requirement `REQ[k]` at `0x0814B1FC + k` **[D]**.
* Character stat difference at `0x08155F98 + (charId & 7) * 4` **[D]**.
* Command stat floors: `0x08155FAC` (command ID without bit 7) and `0x08155E10` (with bit 7). Command ID `0x90 & 0x7F = 0x10` is Barehanded, with floor `[50, 0, 0, 0]` **[D]**. The word at `0xFEBDC` (`0x08155E10`) is a **live literal** used by this logic; see B02.

### Ability data table `0x149E7C`

* 256 entries × 8 bytes. Ability ID → entry address = `0x149E7C + 8·ID` **[V]** (MP costs verified: ID `0x12` Cure = 4, `0x18` Cura = 9, `0x1E` Curaga = 27).
* Entries `0xF0, 0xF1, 0xFD, 0xFE, 0xFF` are all zero bytes, and 20 more entries have zero effect bytes **[D]**.
* Full dump with names and raw bytes: `reference/ability_table.txt`.

## 1.4 The text system

* One text pack at `0x36DD58`. A `u32` offset table starts at `0x36DD64`; string `n` is the byte range `[entry(n), entry(n+1))` relative to `0x36DD54`. Entry address = `0x36DD64 + 4·n` **[V]**.
* Strings are single bytes in a **custom charset**, terminated by `0x0D`; `0x00` is a space; `c3 92 xx` is a control sequence (icon/number) **[V]**.
* Known mapping: `e=01 t=02 a=03 o=04 n=05 s=06 r=07 i=08 h=09 l=0A '.'=0B d=0C u=0E m=0F g=10 y=11 c=12 w=13 f=14 p=15 b=17 k=19 '=1A v=1C z=34`; capitals `T=1D I=1E S=1F C=20 G=21 W=22 F=24 L=25 B=27 P=28 M=29 K=2A H=2B A=2C D=2D E=2E R=2F x=30 O=31 N=33`. Partly known: `26 '-'(likely), 3C J, 38 V, 41 Z/Q`. Unknown: `16 18 23 32 35-3F 41+` (partly) **[V]/[I]**.
* **Ability name text ID = `0x11E3 + ability ID`**, IDs `0x00..0xFF`, i.e. text IDs `0x11E3` (Fire) to `0x12E2` (Third Rank). No blank names inside this block **[V]**. Blank strings (just `0x0D`) exist at `0x11D3, 0x11DB, 0x12E3-0x12EA, 0x13FA, 0x140A, 0x142B-0x142E, 0x1466-0x146A, 0x1490-0x1491` **[V]**.
* **Job name text ID = `0xE0D + job ID`** (0 Knight … `0x18` Mime, `0x19` Freelancer). Job descriptions are text IDs `0xE00-0xE0C` **[V]**. Full list: `reference/job_names.txt`.
* The whole text-ID table for `0x11A0-0x1500` is in `reference/text_ids_11a0_1500.txt`; the decoder is `tools/ffv_text.py`.
* How the mapping was found: a breakpoint at `0x080D3064` (the window text call, `r1` = text ID) while opening menus gave the text ID for each on-screen string; the pack was then decoded and the charset solved from those pairs (B10).

## 1.5 RAM map

### Game state and the party array

| Address | Meaning | Evidence |
|---|---|---|
| `[0x02000FD4]` | Game-state pointer `gs` | [V] |
| `base = [gs + 0x4360]` | Start of the party array, **stride 0x64** | [V] |

Party character struct `P = base + 0x64·slot`:

| Offset | Meaning |
|---|---|
| `+0x00` | character ID (low 3 bits used by the diff table) |
| `+0x01` | job ID (`0x19` = Freelancer) |
| `+0x02` | level |
| `+0x04` | EXP (`u32`) |
| `+0x08`, `+0x0A` | HP now / max (`u16`) |
| `+0x0C`, `+0x0E` | MP now / max (`u16`) |
| `+0x2E .. +0x31` | **base** STR, AGI, STA, MAG (written by the stacking hook) |
| `+0x32 .. +0x35` | **effective** STR, AGI, STA, MAG |
| `+0x36`, `+0x37` | Defense, Attack (Attack counts equipment only) |
| `+0x622` | learned-ability bit set (ability menu builder) |
| job level words | `u16` at `base + 0x4C4 + slot·0x34 + k·2`; the **top nibble is the job level** |

All **[V]** from RAM dumps, the Lua helper and the stacking hook, except `+0x622` **[D]**. Base stats are recomputed only on a job change or a level-up, so a loaded save keeps stale stats until then (B07).

### Battle context `ctx = 0x0200F98C` (all offsets from `ctx`)

| Offset | Meaning | Evidence |
|---|---|---|
| `+0x1EA8` | pointer to the current actor/target battle struct (`0xE16C4` writes `ctx+0xF470+idx·0x94` into it) | [D] |
| `+0xF428`, `+0x10F38` | byte index and a table of pointers (Barehanded reads attack data `[ptr+0xB]` through them) | [D] |
| `+0xF44B` | hit column index (`0x08145981[ctx+0xF44B]` selects the history column) | [D] |
| `+0xF44C` | pointer to the target battle struct (used by the level helper `0xE3A64`) | [D] |
| `+0xF455` | "level difference" result byte, 1..99 (written by `0xE3A64`, also by the `0x5CD62` site) | [D] |
| `+0xF458` | **A**, attack (`u16`) | [V] |
| `+0xF45A` | **M**, multiplier (`u16`) | [V] |
| `+0xF45C` | **D**, defense (`u16`) | [V] |
| `+0xF45F` | level-modifier byte (stored by the `0x5Bxxx/0x5Cxxx` family, read by `0xE3A64`) | [D] |
| `+0xF460` | multiplier byte read by the `LVL × b + 1000` routine at `0xEC828` | [D] |
| `+0xF470 + i·0x94` | **battle character structs** (party and enemies) | [V] |
| `+0x10248 + 11·i` | per-character wait/ATB reload byte (11 bytes per slot; byte 0 is the ATB wait) | [V] |
| `+0x101BA`, `+0x101C4`, `+0x1023E`, `+0x102C2` | other per-slot wait/flag arrays set by `0xE17D8` and `0xE16C4` | [I] roles partly unknown |
| `+0x10F36` | history row index byte | [D] |
| `+0x11028 ..` | **damage slots**, `u16` each: 14-bit value (mask `0x3FFF`) plus flags `0x8000`/`0x4000`; `0xFFFF` = unset; initialised at `0xE86C4` | [V] |
| `+0x1102C` | second slot (copy of `+0x11028` made at `0xE5992`) | [D] |
| `+0x1107F` | derived STR | [V] |
| `+0x11080` | derived AGI | [V] |
| `+0x11081` | derived STA | [V] |
| `+0x11082` | derived MAG | [V] |
| `+0x11083` | derived Level (level + bonus) | [V] |
| `+0xFEDE` | damage history, 24 bytes per row (`+2·column` per hit) | [D] |
| `+0x13F0B + slot·4 + 4` | popup per-slot state | [D] |
| `+0x1B016` | popup digit tiles (4 entries, `0xFF` = blank, tile = digit + 2) | [V] |
| `+0x1B020`, `+0x1B028` | popup state; `[+0x1B028]` is the current history entry address | [D] |

### Battle character struct `B[i]` (stride `0x94`)

| Offset | Meaning | Evidence |
|---|---|---|
| `+0x02` | level | [V] |
| `+0x08` | HP (`u16`); the HP-apply code subtracts from here | [D] |
| `+0x26`, `+0x87` | status bytes; **bit `0x08` halves the wait (minimum 1), bit `0x04` doubles it (cap 255)** (probably Haste and Slow) | [D], [I] for the names |
| `+0x2D` | a byte whose `>>3` is added to the wait base (0 in every tested state) | [D] |
| `+0x32 .. +0x35` | STR, AGI, STA, MAG used by the battle | [V] |
| `+0x89 .. +0x8D` | bonus bytes: STR, AGI, STA, MAG, **Level**; items raise them with an increment-and-cap routine near `0xE13F2 .. 0xE1416`; observed range 0..100 | [V]/[D] |

### Stat-recompute context (used by the stacking hook)

A different object from the battle context: `[r4] = slot index`, `[r4+4] = P`, and `r4 + 0x2A1` is a 4-byte accumulator holding the stat maxima built so far **[D]**.

### Free EWRAM used by the hacks

`0x0202AF00 to 0x0202B300`: confirmed unused (only zeroed by a clear loop in a full battle test) **[V]**. Layout in use:

| Address | Use |
|---|---|
| `0x0202AF00` | `W`, the wide (u32) damage |
| `0x0202AF04` | valid flag |
| `0x0202AF08` | round-robin counter for the table below |
| `0x0202AF20` | table of 16 × `{history entry address, running total applied}` (0x80 bytes) |
| `0x0202AFC0` | `FIFTH[12]`: ten-thousands-digit tile (`digit + 2`) or 0 for each popup slot |

## 1.6 Code map (functions and hook points)

File offsets; add `0x08000000` (and 1 for Thumb) for the call address.

| Address | Role | Evidence |
|---|---|---|
| `0xFEB5C` | Vanilla stat accumulation function: runs the command stat floors, then (at `0xFEBC6`) the job-based part | [D] |
| `0xFEBC6 .. 0xFEBD3` | **Stacking hook stub** (written by `build.py`): `adds r0,r4,#0; ldr r3,[pc,#8]; bl 0x8101fb8; pop {r4-r7}; pop {r0}; bx r0` | [V] |
| `0xFEBD4` | literal = `0x0870AE81` (hook, Thumb) | [V] |
| `0xFEBDC` | **live literal `0x08155E10`; must never be overwritten** | [V] (B02) |
| `0x70AE80` | stacking hook body (200 bytes) | [V] |
| `0x0E13F2 .. 0x0E1416` | increment-and-cap code for the bonus bytes `B[+0x89..+0x8D]` (observed range 0..100) | [D] |
| `0x0E12AA` | HP regeneration (STA-based product `>>4` into a 16-bit HP) | [D] |
| `0x0E16C4` | **ATB wait recompute**: builds the derived coefficients (calls `0xF0409`), then `wait = 0x78 + (B[+0x2D]>>3) − derivedAGI`, floor 1, stored at `ctx+0x10248+11·i` | [V] |
| `0x0E16F8 .. 0x0E1706` | the AGI subtraction itself (hooked by 1A/1B) | [V] |
| `0x0E17D8`, `0x0E1884` | initial wait set-up / callback | [I] |
| `0x0E3A1C` | wait adjust: bit `0x08` of status bytes `+0x26/+0x87` halves (min 1), bit `0x04` doubles (cap 255) | [D] |
| `0x0E3A64` | **level-difference helper** (derived Level + `F45F` against target level + bonus → `F455` in 1..99) | [V] |
| `0x0E43E0` | **Barehanded attack setup**: `A = B0xB + 2·Level + rand(0, Level>>2)`, `M = (STR·Level >> 8) + 2`, written to `F458` / `F45A` | [V] |
| `0x0E4528, 0x0E465A, 0x0E4848, 0x0E4EAE` | other attack formulas that multiply derived AGI (and Level) into halfwords | [D] |
| `0x0E58C4` (store `0xE5992`) | copies damage slot `0x11028` into `0x1102C` | [D] |
| `0x0E5A0C` | `(x&0x7F)·2 + Level>>2`, clamped at 255 (signed) | [D] |
| `0x0E6B64` | **physical damage**: `(A − D) · M`, stored in slot `0x11028` (store at `0xE6BD0`); tail `0xE6BA6` | [V] |
| `0x0E6BBC` | literal pool of that function (`0xF45A`), preserved by hacks | [V] |
| `0x0E7502` | `Level >> 3` term | [D] |
| `0x0E86C4` | damage slot initialisation | [D] |
| `0x0E8A4E` | multi-hit accumulation clamp (9999) | [D] |
| `0x0E8ACE` | history copy | [D] |
| `0x0E8B82 .. 0x0E8B8F` | **HP apply** (`HP = max(0, HP − dmg)` at `B+8`); hook point of wide damage | [V] |
| `0x0EC828` | `Level · b[F460] + 1000` into a halfword | [D] |
| `0x0F0408` | **derived coefficient builder**: writes `ctx+0x1107F .. 0x11083` | [V] |
| `0x0F4E04` | `Level + 0x50 − x`, floor 1, cap 99 (a chance roll) | [D] |
| `0x05BFEE, 0x05C086, 0x05C124, 0x05C1D2, 0x05CD62` | ability setups storing `Level − (targetLevel + bonus − 0x32)` in a byte | [D] |
| `0x092782, 0x093516` | `rand(0, Level)` used to pick a bracket | [D] |
| `0x0FBF38` | ability menu list builder | [D] |

## 1.7 The battle damage pipeline end to end

```
 stats + bonus (B[+0x32..+0x35], B[+0x89..+0x8D])
        │
        ▼  0xF0408 builder: derived coefficients, ctx+0x1107F..0x11083  (vanilla: min(99,(s+b)&0xFF))
        │
        ├──▶ 0xE16C4 / 0xE16F8  ATB wait = 0x78 + (B[+0x2D]>>3) − derivedAGI  (floor 1)
        │
        ▼  attack setup, for example 0xE43E0 (Barehanded):
        │      A → ctx+0xF458 (2·Level + 3-ish + rand),  M → ctx+0xF45A ((STR·Level>>8) + 2)
        ▼
 0xE6B64  (A − D) · M                         (vanilla: truncated to 16 bits at 0xE6BA6, then min(9999))
        ▼
 slot ctx+0x11028  (14-bit payload + flags)   ──▶ 0xE5992 copy to +0x1102C
        ▼
 history 0xFEDE (0xE8ACE copy, 0xE8A4E multi-hit clamp 9999)
        ▼
 HP apply 0xE8B82:  B[+8] = max(0, B[+8] − damage)
        ▼
 popup 0x77270: tiles → ctx+0x1B016,  renderer 0x871D8 draws 4 digit sprites
```

The wide-damage hack adds a **side channel** (`W` at `0x0202AF00`) next to this pipeline because the slot's 14-bit payload can never hold more than 16,383 (B04).

## 1.8 Consumers of the derived battle coefficients

The five derived bytes `ctx+0x1107F..0x11083` are the only battle-side view of STR/AGI/STA/MAG/Level used in formulas. After uncapping them (maximum 255) **every reader in the ROM** was audited. Literals `0x1107F..0x11083` occur 61 times in the ROM; sites outside `0xE12AA .. 0xE4EAE` had been missed in the first pass and were found by scanning the whole ROM.

| Site | What it does with the value | Overflow / wrap risk at 255 | Outcome |
|---|---|---|---|
| `0xF0408` | builder (5 copies of the pattern) | caps at 99 and 8-bit mask | **changed** (1A, 1B) |
| `0xE12AA` | regen: STA product `>>4` added to 16-bit HP | none | ok |
| `0xE16F8` | ATB wait (derived AGI) | `120 − AGI` floors at 1 for AGI ≥ ~120 | **changed**, see 2.3.6 |
| `0xE1A46` | `0x78 − MAG/2` | signed compare | ok |
| `0xE1AA6` | `0x6E − MAG`, clamp ≥ `0x1E` | clamped | ok |
| `0xE1B4E` | `STA + 0x14`, clamp `0xFF` | clamped | ok |
| `0xE3A64` | `(Level + b[F45F]) & 0xFF` vs `(tgtLevel + bonus) & 0xFF`; difference stored as a byte **before** the 99 clamp | wraps once the sum exceeds 255 | **changed** (1A, 1B) |
| `0xE43E0` | Barehanded: `(STR·Level)<<16>>24`-style product | `255·255 = 65,025 < 65,536` | ok |
| `0xE4528, 0xE465A, 0xE4848, 0xE4EAE` | `AGI·Level >> 7`-type products into halfwords (≤ ~508 + small) | none | ok |
| `0xE5A0C` | `(x&0x7F)·2 + Level>>2`, cap 255 signed | clamped | ok |
| `0xE6B64` | product `(A − D) · M` truncated to 16 bits before the 9999 clamp | wraps for products > 65,535 | **changed in 1A only**; already 32-bit in 1B |
| `0xE7502` | `Level >> 3` | none | ok |
| `0xEC828` | `Level · b[F460] + 1000` into a halfword | wraps only for a multiplier ≥ 253 | ok (negligible) |
| `0xF4E04` | `Level + 0x50 − x`, floor 1, cap 99 | clamped | ok |
| `0x092782, 0x093516` | `rand(0, Level)` bracket picker | top bracket saturates | ok |
| `0x05BFEE, 0x05C086, 0x05C1D2, 0x05CD62` | `Level − (tgtLevel + bonus − 50)` stored in a **byte** | max 248 with the level cap at 99 (safe); **wraps once the level gap exceeds 205 (Level 255 branch)** | **not fixed, deferred** (B14) |
| `0x05C124` | same pattern, result discarded | none | ok |

## 1.9 Game formulas established

* **Stat stacking (this hack's rule, not vanilla)**: `S[j,a] = V[j,a] + Σ_{k ≠ j, mastered} max(0, V[k,a] − 24)`, saturating at 255, then the per-character difference is added (and saturated). "Mastered" = job level ≥ `REQ[k]`. `V` is the job stat table row.
* **Barehanded damage** (vanilla, per hand): `A = Attack0 + 2·Level + rand(0, Level>>2)`, `M = ((Level · min(STR, 99)) >> 8) + 2`, `damage = min(9999, max(0, A − D) · M)`; two hands, each rolled independently **[V]**. `Attack0` is the byte at `[ptr+0xB]` (the routine adds it to `2·Level + rand`); it is 3 for an empty hand **[I]**. The Strength cap of 99 comes from the derived-coefficient builder, not from the damage routine **[V]**. After 1A/1B the cap is 255.
* **Physical damage generally**: `(A − D) · M`, with a 16-bit truncation then a 9,999 clamp in vanilla **[V]**.
* **ATB wait**: `W = max(1, 0x78 + (B[+0x2D]>>3) − AGI)`, halved by status bit `0x08` (min 1), doubled by bit `0x04` (cap 255) **[D]**. The party starts battle with `W = 120 − AGI` (33 to 35 for AGI 85 to 87) and enemies at about 111 **[V]**.
* **EXP table**: see 1.3. **New curve** `g(L) = floor(f(L) / 44)`, `g(254) = 9,780,157`, `g(255) = 9,934,723` (design window: `g(255) < 10,000,000` and `g(254) > 900,000`; `k = 1/44` was chosen by the user) **[V]**.
* **Unarmed (no Barehanded)** `A = 3 + rand(0, Level/4)`, `M = 2` **[S]**.

---

# Part 2. ROM hacks: what was done, where, and how

## 2.1 Lineage

```mermaid
graph TD
  V["Vanilla FFV Advance (USA)<br/>md5 9ed82843…"] --> S["Job Mastery Stacking<br/>(superseded)"]
  S --> S3["Stacking 3 Digit<br/>(superseded, NOP-fill bug)"]
  V --> A["3 Digit Fixed<br/>stacking + 3-digit stats"]
  A --> W["Wide Damage Preview<br/>damage up to 99,999 applied to HP"]
  W --> P["5 Digit Damage Popup<br/>five-digit popup"]
  P --> L["Level 255<br/>cap 255 + new EXP curve"]
  A -->|"uncap coefficients"| B1A["1A Uncapped Coefficients"]
  P -->|"uncap coefficients"| B1B["1B Uncapped Coefficients"]
```

| ROM (`roms/`, not committed) | Parent | Patch (`patches/`, cumulative vs vanilla) | Tool chain step |
|---|---|---|---|
| FFV Advance Job Mastery Stacking 3 Digit Fixed | vanilla | `…3 Digit Fixed.ips` (507 bytes) | `build.py` → `disp.py` |
| FFV Advance Job Mastery Stacking Wide Damage Preview | 3 Digit Fixed | `…Wide Damage Preview.ips` (687 bytes) | + `dmg.py` |
| FFV Advance 5 Digit Damage Popup | Wide Damage Preview | `…5 Digit Damage Popup.ips` (1,572 bytes) | + `popup.py` |
| FFV Advance Level 255 | 5 Digit Damage Popup | `…Level 255.ips` (3,807 bytes) | + `level255.py` |
| FFV Advance **1A** Uncapped Coefficients | 3 Digit Fixed | `…1A Uncapped Coefficients.ips` (667 bytes) | `uncap1a.py` on 3DF |
| FFV Advance **1B** Uncapped Coefficients | 5 Digit Damage Popup | `…1B Uncapped Coefficients.ips` (1,736 bytes) | `uncap1a.py` on Popup |

Notes:

* Every IPS patch is **cumulative against the vanilla ROM** and is produced by `tools/mkips.py <vanilla> <patched> <out.ips>`.
* 1A and 1B are **sibling branches**, not a chain. Level 255 was built before the branching, on the Popup ROM; it has **not** been merged into 1B (see B14 and Part 4).
* `patches/superseded/` holds two older IPS files ("Job Mastery Stacking" and "Job Mastery Stacking 3 Digit") that predate the fix in B02. Whether the very first version already contained the NOP-fill bug was not recorded.

## 2.2 Code-injection cookbook

Everything in this project injects new machine code in the same way. The recipe below is the distilled method, with encodings taken from the tools.

### Step 1: find free space

Use the 0xFF area from `0x70AE60` onward. The hacks occupy:

| Range | Contents |
|---|---|
| `0x70AE80 .. 0x70AF48` | stacking hook (200 bytes) |
| `0x70B000 .. 0x70B078` | wide damage: calc stub `0x70B000` (56 bytes) and HP stub `0x70B038` (64 bytes) |
| `0x70B100 .. 0x70B43C` | five-digit popup code (828 bytes) |
| `0x70B780 .. 0x70B7A4`, `0x70B7C0 .. 0x70B7E4` | three-digit level wrappers (Level 255) |
| `0x70B800 .. 0x70C000` | new EXP table, 256 × 8 bytes (Level 255) |
| `0x70C100 .. 0x70C11C` | AGI wait stub (1A, 1B) |

Always assert before writing that the target bytes are all `0xFF` (every tool does).

### Step 2: assemble at the final address

Code is assembled with Keystone in Thumb mode **at the address it will run from** (`0x08000000 + file offset`), so that `ldr`-literals and branches resolve. Keystone does not support GNU numeric local labels (`1:`/`1f`), so `build.py` converts them to named labels before assembling.

### Step 3: reach the code (four hook techniques)

A Thumb `BL` reaches only ±4 MiB and the free space is 6 to 7 MiB away from the battle code, so a hook cannot `BL` into it. The following four techniques were used.

**(a) In-place trampoline with an embedded literal.** Overwrite the start of the code being replaced with

```
ldr  rN, [pc, #imm]      ; encoding 0x4800 | (N << 8) | (imm / 4)
bx   rN                  ; encoding 0x4700 | (N << 3)
```

and put the 32-bit target address (with bit 0 set) in a 4-aligned slot inside the overwritten region. `pc` for the `ldr` is `(instruction address + 4) & ~3`. Fill the rest of the replaced bytes with Thumb NOP `mov r8, r8` (`C0 46`). Used by wide damage at `0xE6BA6` (`ldr r1,[pc,#8]` = `0x4902`, `bx r1` = `0x4708`, literal at `0xE6BB0`) and at `0xE8B82` (`ldr r0,[pc,#4]` = `0x4801`, `bx r0` = `0x4700`, literal at `0xE8B88`).

**(b) Literal hijack.** When the original code already loads a function pointer or address from a literal pool, change only the literal. Used for the HP stub revision (`0xE8B88`), the miss-tile routine (`0x775DC`), the five level-display callers (`0x39160, 0x45594, 0x48E3C, 0x4CD1C, 0xD0928`) and the four EXP-table references.

**(c) Call-through thunk.** To run a hook with the same convention as the surrounding code, keep a `bl 0x8101fb8` (call function pointer in `r3`) and change the literal that supplies `r3`. Used by the stacking hook: stub at `0xFEBC6`, literal at `0xFEBD4`.

**(d) Reuse of a now-dead literal.** In 1A/1B the AGI subtraction at `0xE16F8` is `ldr r3,[pc,#0x54]` (it loaded the offset `0x11080`). The offset literal at `0xE1750` is no longer needed, so it is overwritten with the stub address and the next instruction (`adds r1,r5,r3`) becomes `bx r3`. No bytes had to be moved.

### Step 4: honour the register contract

* Save and restore every register the original code expects to survive. At the popup digit epilogue `r4` is the constant `0xFF`, `r5 = ctx+0x1B020`, `r6 = ctx+0x13F0B+slot·4+4` and `r7` must be preserved.
* Return by loading `address | 1` into a free register and `bx`. For the wide-damage calc stub the return target is `0x080E6BD3`; for the HP stub `0x080E8BA7`; for the AGI stub `0x080E1707`.
* A stub may use any register the original code does not read after the hook. This was checked per hook by reading the instructions that follow the return point.

### Step 5: protect live literals

Never NOP-fill a range without checking its literal pool. `xref.py <rom> <literal file offset>` finds every `ldr` that reads a literal. `build.py` asserts that the live literal at `0xFEBDC` still holds `0x08155E10` before and after the NOP fill.

### Step 6: test, then package

1. A **Unicorn differential test** runs the old and new code on random inputs against a Python model (`test*.py`).
2. An **emulator run** with the harness (Appendix B) covers the real battle/menu path, with screenshots and RAM dumps.
3. `mkips.py` writes the cumulative IPS; the IPS is applied back to vanilla and compared byte for byte with the ROM.

## 2.3 Hack catalogue

### 2.3.1 Job-mastery stat stacking (all jobs)

**Purpose.** In vanilla, a character's stats are the current job's row plus a stat floor from the equipped commands. The hack makes the bonuses of every *mastered* job stack, for all jobs, saturating at 255.

**Rule.** `S[j,a] = V[j,a] + Σ_{k ≠ j, mastered} max(0, V[k,a] − 24)`, saturate at 255, then add the character difference and saturate again. The constant 24 is subtracted from each mastered job's row value (the Freelancer and Mime rows are all 24, as the hook's own comment notes).

**Vanilla function.** `0xFEB5C` runs the command stat floors into the accumulator at `r4+0x2A1` (tables `0x08155FAC` / `0x08155E10`), then at `0xFEBC6` handles the job-row part.

**Changes.**

| Address | Change |
|---|---|
| `0xFEBC6 .. 0xFEBD3` (14 bytes) | stub: `adds r0,r4,#0; ldr r3,[pc,#8]; bl 0x8101fb8; pop {r4-r7}; pop {r0}; bx r0` |
| `0xFEBD4 .. 0xFEBD7` | literal `0x0870AE81` (hook address, Thumb) |
| `0xFEBD8 .. 0xFEC51` | the dead remainder of the old tail is filled with NOPs **except the live literal at `0xFEBDC` (`0x08155E10`)** |
| `0x70AE80 .. 0x70AF47` | hook body (200 bytes), see below |

**Hook body** (`tools/build.py`, `CAP = 255`):

1. `acc = max(acc, V_j)` for the current job `j` (job IDs above 25 are treated as the Freelancer row 24).
2. The job-level words of the character are found at `P + 0x4C4 − (slot & 3)·0x30`. The job level is the top nibble.
3. For every job `k ≠ j` whose level is at least `REQ[k]` (table `0x0814B1FC`), add `max(0, V[k][a] − 24)` to `acc[a]`, saturating at 255.
4. Add the character difference (`0x08155F98 + (charId & 7)·4`), saturate, and write the result to the accumulator and to `P+0x2E .. P+0x31`.
5. Restore the registers and return through the stub's `pop`s.

**Tests.** `tools/test.py <vanilla> <patched>`: Unicorn, hook vs. Python formula, **400/400** random cases (re-run on 2026-12-13) **[V]**.

**Limits.** Stats are only recomputed on a job change or level-up (B07).

### 2.3.2 Three-digit STR/AGI/STA/MAG display

**Purpose.** A stat of 100 to 255 must be drawn in the status and equip screens, which allocated two digits.

**Technique.** In-place edits of the digit-count argument and x positions (`tools/disp.py`, 22 asserted patches):

| Screen | Addresses | Change |
|---|---|---|
| Status (`~0x4D000`) | `0x4D068` | `movs r5,#2` → `movs r5,#3` (digits for the four stats) |
| | `0x4D076, 0x4D0A6, 0x4D0D2, 0x4D0FC` | x `0x62` → `0x5C` (right edge stays aligned with Attack) |
| | `0x4D114` (4 bytes) | a redundant zero-extend `lsls/lsrs` becomes `movs r5,#2; nop`, restoring the count 2 for the next number |
| Equip, current column (`~0x3F560`) | `0x3F5A6` (4 bytes) | zero-extend `lsls/lsrs` → `movs r7,#3; nop` |
| | `0x3F5BC, 0x3F5E8, 0x3F612, 0x3F63C` | argument store `str r4,[sp,#12]` → `str r7,[sp,#12]` |
| | `0x3F5C0, 0x3F5EC, 0x3F616, 0x3F640` | x `0xBE` → `0xB8` |
| Equip, "after" preview (`0x3F76C`) | `0x3F89E, 0x3F8EA, 0x3F936, 0x3F980` | `mov rN,sb` → `movs rN,#3` |
| | `0x3F8A8, 0x3F8F4, 0x3F940, 0x3F98A` | x `0xDE` → `0xD8` |

**Combined ROM.** Applying `build.py` then `disp.py` gives **"3 Digit Fixed"** (md5 `8ff020761ddb5d48d2003318e01aec2b`), the base of branch 1A. It differs from vanilla in 21 regions (Appendix C).

**Verified.** The display was confirmed in earlier sessions; no screenshot is archived with the notes **[I]**. The 1A/1B work relies on stats above 99 being shown.

### 2.3.3 Wide damage (up to 99,999) → "Wide Damage Preview"

**Problem.** Vanilla truncates `(A − D)·M` to 16 bits and clamps at 9,999 into a 14-bit slot (B03, B04). To apply more than 9,999 to HP without rewriting every consumer of the slot, a **side channel** carries the full value.

**Changes.**

| Address | Change |
|---|---|
| `0xE6BA6 .. 0xE6BD1` (44 bytes) | tail of the damage routine replaced: trampoline (`ldr r1,[pc,#8]; bx r1`), literal `0x0870B001` at `0xE6BB0`, rest NOP. The literal pool at `0xE6BBC` (`0x0000F45A`) is preserved and asserted |
| `0xE8B82 .. 0xE8B8F` (14 bytes) | HP-apply hook (`ldr r0,[pc,#4]; bx r0`, literal `0x0870B039` at `0xE8B88`) |
| `0x70B000` (56 bytes) | **calc stub**: `W = min(product, 99999)`; store `W` at `0x0202AF00`, set the valid flag at `+4`; `slot = min(W, 9999)` into `ctx+0x11028` (via `r2` = ctx); jump back to `0x080E6BD3` |
| `0x70B038` (64 bytes) | **HP stub**: if the valid flag is set, clear it; if the slot value `r4 ≤ 9999` and `W > 9999`, `r4 = W · r4 / 9999` (BIOS `SWI 6`); then `HP = max(0, HP − r4)` and jump to `0x080E8BA7` |

**Why the proportional scaling.** The slot value can still be reduced after the calculation by other modifiers (for example halving). Scaling `W` by `slot / 9999` keeps those modifiers working on the wide value.

**Verified.** Normal hits unchanged (414 / 405). A poked `M = 2200` produced `W = 99,999` and HP fell by the full amount, no crash **[V]**. The popup ROM's HP stub equals the wide-damage HP stub in 1000/1000 random tests (`tools/test_hp_stub.py`, re-run on 2026-12-13) **[V]**.

### 2.3.4 Five-digit damage popup → "5 Digit Damage Popup"

**Problem.** The popup draws four digit sprites. Numbers above 9,999 need a fifth.

**Design** (`tools/popup.py`, code at `0x70B100 .. 0x70B43C`):

1. **Record.** The HP stub (v2) writes, for each hit, `{history entry address, amount actually applied}` into a 16-entry round-robin table at `0x0202AF20`. The key is the history entry address, `ctx+0xFEDE + row·24 + 2·column`.
2. **Rewrite digits.** The popup digit routine `0x77270` has its epilogue (`0x772F0`) redirected. The stub looks up the entry matching `[ctx+0x1B028]`; if the total exceeds 9,999 it rewrites the four digit tiles from the full value and stores the ten-thousands tile in `FIFTH[slot]`.
3. **Miss/other tiles.** The routine at `0x775B4` is re-implemented at `0x70B224` so that it also clears `FIFTH[slot]` (otherwise a stale fifth digit would remain on a miss).
4. **Render.** The sprite renderer `0x871D8` is re-implemented at `0x70B24C`: identical for the four digit sprites, plus a fifth sprite 8 px to the left of the first digit in OAM entry `116 + slot`. It clears OAM entries 8-55 **and 116-127** each frame (vanilla clears 8-55). The bounce phase of the fifth sprite is `min(frame, 36) + 12`, capped at 46 (the y table is zero from index 34 to 46; index 47 and above is unrelated data).

**Hooks.**

| Address | Change |
|---|---|
| `0xE8B88` (2 bytes) | HP-stub literal now points at the v2 stub |
| `0x772F0 .. 0x772FB` (12 bytes) | digit routine epilogue → jump stub |
| `0x775B4` (4 bytes), `0x775DC` (4 bytes) | miss routine entry `ldr r3,[pc,#..]; bx r3` and its literal now holding the new routine's address |
| `0x871D8 .. 0x871E3` (12 bytes) | renderer entry `ldr r1,[pc,#4]; bx r1; nop; nop` plus literal |
| `0x70B100 .. 0x70B43B` | new code |

**Verified [V].** 5-digit popups: `M = 500 → 57,600`, `M = 800 → 92,160`, `M = 1500 / 2200 → 99,999`, with the bounce animation. A 40-frame normal battle (414-damage popups) was byte-identical in screenshots and OAM dumps to the previous ROM. Differential tests: new renderer equals the vanilla renderer in 400/400 random states with the fifth digit off; fifth-sprite OAM entries correct 400/400; new miss routine equals vanilla 200/200 (`tools/test_popup_renderer.py`, re-run on 2026-12-13).

**Limits.** Only hits that went through the HP stub get a five-digit popup. Multi-hit totals still use the vanilla 9,999 per-history clamp. Spells, items and healing are unchanged. OAM entries 116-127 were free in every state sampled, but summons and large spell animations were **not** tested.

### 2.3.5 Level 255 and the new EXP curve → "Level 255"

**Purpose.** Raise the level cap from 99 to 255 with a sustainable EXP curve and show three-digit levels. Built on the Popup ROM (`tools/level255.py`).

**EXP math.** `f(L) = Σ_{n=1..L} floor((41n³ + 1000n)/100)` reproduces the vanilla table exactly. New table `g(L) = floor(f(L) / 44)`, so `g(255) = 9,934,723` (below 10 million) while the curve keeps its shape (`g(20) = 458`, `g(50) = 15,437`, `g(99) = 229,442`; levels 1 and 2 cost 0 EXP and the level-up loop handles several levels at once). HP/MP growth columns keep the vanilla values up to index 98 and continue with the same +50 HP / +3 MP slope.

**Changes.**

| Address | Change |
|---|---|
| `0x70B800 .. 0x70BFFF` (2,048 bytes) | new table: 256 entries × (u32 EXP, u16 HP base, u16 MP base) |
| `0x55758, 0xE2C54, 0xE2ECC, 0xFEA04` (3 bytes each) | literal repointed from `0x08145A28` to `0x0870B800` |
| `0x5572C` | `cmp r7,#0x62` → `cmp r7,#0xFE` (status screen: skip the "for next level" computation above level 254) |
| `0xE2B0C`, `0xE2B5E` | battle level-up loop caps `cmp r0,#0x63` → `#0xFF` |
| `0xF049C`, `0xF04A0` | the derived **Level** coefficient clamp `0x63` → `0xFF` (so damage uses Level up to 255) |
| `0x70B7C0 (36 bytes)` | wrapper for `DrawNumber` (`0x0D1499`): if `value > 99` and digits `== 2`, use 3 digits and `x −= 6` |
| `0x70B780 (36 bytes)` | the same wrapper for the string-number variant (`0x0D3E41`) |
| `0x39160, 0x45594, 0x48E3C, 0x4CD1C` → wrapper `0x70B7C1`; `0xD0928` → wrapper `0x70B781` | the five literal pools that call the drawing routine |

**Verified [V].** Status screen "for next level": Lv50 with 10,000 EXP → 5,437; Lv254 with 9,371,648 → 408,509. Battle level-up chain: all four characters Lv20 → Lv53 at 18,157 EXP, as the formula predicts. "LV254" shows in the main menu and in the status screen. At Lv255 a Barehanded hit with Strength 222 deals 53,500 to 56,500 (Lv99: 8,040 to 8,240).

**Not checked.** Battle-result and job-change screens that may draw the level with two digits, shop/equipment level requirements, enemy levels.

### 2.3.6 Branch 1A: uncapped coefficients on "3 Digit Fixed"

**Purpose.** Let STR, AGI, STA, MAG and Level count in full (up to 255) in all damage-related formulas, then resolve every storage/overflow problem that creates. Damage itself stays capped at 9,999 because 1A has no wide-damage code.

**Step 1: coefficient builder `0xF0408`.** The routine has five copies of

```
ldrb stat ; ldrb bonus ; adds
lsls r0,r0,#24 ; lsrs r0,r0,#24     ; 8-bit mask
cmp  r0,#0x63 ; bls ; movs r1,#0x63 ; strb → ctx+0x1107F..0x11083
```

so each derived value was `min(99, (stat + bonus) & 0xFF)`. The change per copy:

| Offsets (copies 1 to 5) | Change |
|---|---|
| mask: `0xF041A, 0xF043A, 0xF045A, 0xF047A, 0xF0496` | `lsls/lsrs` → two NOPs (an 8-bit wrap would turn 255 + bonus into a tiny number) |
| compare: `0xF0420, 0xF0440, 0xF0460, 0xF0480, 0xF049C` | `cmp r0,#0x63` → `cmp r0,#0xFF` |
| clamp: `0xF0424, 0xF0444, 0xF0464, 0xF0484, 0xF04A0` | `movs r1,#0x63` → `movs r1,#0xFF` |

Bonus bytes (`B[+0x89..+0x8D]`) are 0 to 100 and never negative, so the mask only ever served as a wrap hazard.

**Step 1b: storage fix at `0xE6BA6`** (3 Digit Fixed only). `(A − D)·M` was truncated to 16 bits (`lsls r0,#16; lsrs r1,r0,#16`) before the 9,999 clamp, so any product above 65,535 wrapped to a small number. Replaced by `adds r1,r0,#0; nop` so that the 32-bit product reaches the clamp. In 1B the routine already feeds a 32-bit product to the wide-damage stub, so this patch is skipped there (the script detects which ROM it was given).

**Step 2: things that only break when the stats really reach 255** (found by a second whole-ROM audit; see B12 and B13).

1. **ATB wait** at `0xE16F8` (the only reader of derived AGI besides damage). Vanilla `W = max(1, base − AGI)` with `base = 0x78 + (B[+0x2D] >> 3)` floors at 1 for AGI ≥ ~120, so 135 points of Agility would do nothing and wait 1 may have been a hazard. **Chosen rule (by the user): `W = base − min(119, AGI)`**, i.e. identical to vanilla up to AGI 99 and the vanilla "brutal" minimum from AGI 119 on (W = 1 when `base = 120`; `base − 119` otherwise). A smooth curve that kept improving above 99 was implemented and tested first, then replaced at the user's request.
   * Stub at `0x70C100` (28 bytes):

     ```
     ldr  r1,[pc,#0x10]     ; = 0x11080 (AGI offset, literal in the stub)
     adds r1,r5,r1          ; r5 = ctx
     ldrb r1,[r1]           ; derived AGI
     cmp  r1,#0x77
     bls  ok
     movs r1,#0x77          ; min(119, AGI)
   ok:
     subs r1,r0,r1          ; r0 = base from the caller
     ldr  r3,[pc,#8]        ; = 0x080E1707
     bx   r3                ; back to `mov r0,sp ; strb r1,[r0]` at 0xE1706
     ```
   * Entry: `0xE1750` (old AGI-offset literal) becomes `0x0870C101`; `0xE16FA` `adds r1,r5,r3` (`E9 18`) becomes `bx r3` (`18 47`). The `ldr r3,[pc,#0x54]` at `0xE16F8` is unchanged.
2. **Level-difference helper `0xE3A64`.** Both sums were masked to 8 bits and the difference was stored as a byte before the 99 clamp. Now the full values are compared and the clamp happens before the store:

   | Address | From | To |
   |---|---|---|
   | `0xE3A76` / `0xE3A78` | `lsls r0,#24` / `lsrs r3,r0,#24` | `adds r3,r0,#0` / nop |
   | `0xE3A8A` / `0xE3A8C` | `lsls` / `lsrs` | nop / nop |
   | `0xE3AB2` | `strb r0,[r1]` | `cmp r0,#0x63` |
   | `0xE3AB4` | `lsls r0,#24` | `bls 0xE3ABE` |
   | `0xE3AB6` | `lsrs r0,#24` | `movs r0,#0x63` |
   | `0xE3AB8 / 0xE3ABA / 0xE3ABC` | `cmp / bls / movs` | nop, nop, nop (the `strb` at `0xE3ABE` stays) |

3. **Sites audited and left alone**: see 1.8. **Sites not fixed**: the four `Level − (tgtLevel + bonus − 50)` byte stores, safe at level cap 99 (maximum 248), unsafe with Level 255 (B14).

**Tests.**

| Test | Result |
|---|---|
| `tools/test_uncap1a.py` (Unicorn) | stat function: old = `min(99,(s+b)&255)`, new = `min(255,s+b)`, identical whenever `s+b ≤ 99` (3000 random cases, 2998 above 99). Damage tail: new = `min(9999,(A−D)·max(M,1))` for 3000 cases; the old ROM wrapped in 181 of them |
| `tools/test_uncap1a_step2.py` (Unicorn) | ATB stub = `base − min(119, AGI)` for base 120..151 × AGI 0..255, equal to vanilla for AGI ≤ 99; level helper = `1 if s<t else min(99, s−t)` over 4000 cases (old differed in 1266, all from 8-bit wraps) |
| Emulator, 1A | first Barehanded hit 405 → 855 as derived STR went 0x63 → 0xDD; with STR poked to 255 the slot clamps at 9999 where the old ROM did 405 |
| Emulator, AGI | injecting AGI 99 / 180 / 255 into the stub gives party waits 21 / 4 / 2 (smooth curve, earlier build) and 21 / 1 / 1 (final rule); battle runs normally (the in-game run of the final rule used AGI 255 and gave wait 1) |

**Regions changed** (3 Digit Fixed → 1A): `0xE16FA`, `0xE1750`, `0xE3A76`, `0xE3A8A`, `0xE3AB2`, `0xE6BA6`, the five `0xF04xx` blocks, `0x70C100`. Appendix C has the exact lengths.

### 2.3.7 Branch 1B: uncapped coefficients on "5 Digit Damage Popup"

The same script (`tools/uncap1a.py`) applied to the Popup ROM. The difference from 1A: **the `0xE6BA6` patch is not applied** because the wide-damage calc stub already receives the full 32-bit product (and clamps it at 99,999), so there is no 16-bit truncation. Everything else (coefficient builder, AGI stub, `0xE3A64`) is identical, and `0x70C100` is free in this ROM (popup code ends at `0x70B43C`).

**Verified [V].**

* Unicorn: `test_uncap1a_step2.py` passes on the Popup ROM; the stat function passes in `test_uncap1a.py`.
* Emulator, Lv99 and STR 255 written into the battle structs: Barehanded hit **8,600 → 21,500** (`(215 − D) · 40` before, `· 100` after: the multiplier `M = (STR·Level >> 8) + 2` is 40 for STR 99 and 100 for STR 255). The five-digit popups showed `20200`, `22000`, `22300` and party HP was unaffected.

**Not merged.** Level 255 and 1B are separate ROMs. Merging them needs the four byte-saturation sites of B14.

## 2.4 Lua test helpers

Scripts for mGBA 0.10+ (`Tools > Scripting`), for testing only:

* `lua/FFV Master All Jobs.lua`: masters every job; also on L+R+Select.
* `lua/FFV Meme Mode Lv255 All Jobs.lua`: Level 255 (`EXP = 9,934,723`), HP/MP 9,999, all 24 jobs mastered for the four party slots. It applies itself when a real party is loaded (a plausibility check ignores the title screen). **L+R+Select** applies again; **L+R+Start** toggles a stat lock (STR/AGI/STA/MAG forced to 255, re-applied every 15 frames). Change job once afterwards so the stacking routine recomputes (B07).
* Layout used by the scripts: `gs = [0x02000FD4]`, `base = [gs + 0x4360]`, slot stride `0x64`, job-level word `base + 0x4C4 + slot·0x34 + k·2` (top nibble = level), mastery requirement byte at ROM `0x0814B1FC + k`.
* `tools/test_lua_mock.py <script.lua> <vanilla.gba> <ram dump> <out>` runs a script under Lua 5.4 (`lupa`) against a mock emulator seeded from a real RAM dump; the writes were replayed in the emulator: all four showed 9,999 HP, a normal hit did 8,800 (was 414), and the struct read back level 99, EXP 9,999,999, HP 9,999 (the earlier Lv99 version) **[V]**.

## 2.5 Reproducibility

Run on 2026-12-13. Command chain (needs `pip install keystone-engine capstone unicorn`):

```
python3 tools/build.py   vanilla.gba a.gba      # stacking hook
python3 tools/disp.py    a.gba b.gba            # 3 Digit Fixed
python3 tools/dmg.py     b.gba c.gba            # Wide Damage Preview
python3 tools/popup.py   c.gba d.gba            # 5 Digit Damage Popup
python3 tools/level255.py d.gba e.gba           # Level 255
python3 tools/uncap1a.py b.gba f1a.gba          # 1A
python3 tools/uncap1a.py d.gba f1b.gba          # 1B
```

| Output | Matches shipped ROM |
|---|---|
| `b.gba` | **yes**, byte for byte |
| `c.gba` | **yes** |
| `d.gba` | **yes** |
| `e.gba` | **yes** |
| `f1a.gba` | **yes** |
| `f1b.gba` | **yes** |

Each of the six IPS files was applied back to the vanilla ROM and **reproduces its ROM exactly** (re-checked on 2026-12-13).

---

# Part 3. Bottlenecks overcome

Each entry gives the symptom, the root cause, the resolution and the evidence. The IDs are referred to from Parts 1 and 2.

## Code injection and tooling

### B01. New code cannot be reached by a `BL`

* **Symptom.** A hook placed in the battle engine (0xE0000 to 0xF4FFF) or the menu code (0x4xxxx, 0x5xxxx) must call code in the free area at 0x70AE60 or above.
* **Cause.** Thumb `BL` reaches ±4 MiB; the distance is 6 to 7 MiB.
* **Resolution.** Four non-`BL` entry techniques (2.2): in-place `ldr/bx` trampoline with an embedded literal, literal hijack, call-through thunk (`bl 0x8101FB8` with the target in `r3`), and reuse of a dead literal. Each hook returns by loading `address | 1` and `bx`.
* **Evidence.** Every patch in 2.3 uses one of them **[V]**.
* **Consequence.** Sites that cannot hold even an `ldr/bx` pair plus a literal (the four byte-store sites near `0x5C000`) are the ones that remain unfixed (B14).

### B02. A NOP fill destroyed a live literal and broke Barehanded

* **Symptom.** In the "3 Digit" ROM (the version before "3 Digit Fixed"; whether the first stacking ROM was affected too was not recorded), Barehanded (the Monk's unarmed ability) misbehaved.
* **Cause.** When the stacking hook replaced the tail of the stat function at `0xFEBC6`, the dead remainder up to `0xFEC51` was filled with NOPs. The word at **`0xFEBDC` is not dead**: it is the literal `0x08155E10`, the stat-floor table for command IDs with bit 7 set, and Barehanded (`0x90 & 0x7F = 0x10`) takes its floor `[50,0,0,0]` from it **[D]**; the corrected ROM behaves normally **[V]**.
* **Resolution.** `build.py` skips `0xFEBDC..0xFEBDF` in the NOP fill and asserts the value before and after. The fixed result is the **"3 Digit Fixed"** ROM.
* **Lesson.** Before filling any range, find literals (`xref.py`), and make the patch tool assert instead of trust. The patches in `patches/superseded/` are the pre-fix versions.

### B03. Damage is truncated to 16 bits before the 9,999 clamp

* **Symptom.** A product above 65,535 produced a small damage number (it wrapped), so raising M made damage go down.
* **Cause.** `0xE6BA6`: `lsls r0,#16; lsrs r1,r0,#16` before `cmp r1,#0x270F`.
* **Resolution.** In the wide-damage hack the whole tail is replaced by a 32-bit path (2.3.3); in 1A the two shifts are replaced by `adds r1,r0,#0; nop` (2.3.6).
* **Evidence.** 181 of 3000 random cases wrapped in the old ROM; new = `min(9999, (A−D)·max(M,1))` in all 3000 **[V]**.

### B04. The damage slot cannot hold more than 16,383

* **Symptom.** Even without the 16-bit truncation the slot (`ctx+0x11028`) cannot carry a value above 9,999.
* **Cause.** Each slot is `u16` = 14-bit payload (mask `0x3FFF`) + flags `0x8000`/`0x4000`. Other code interprets the flags, so widening the slot would affect every consumer.
* **Resolution.** A **side channel**: the calc stub saves the full value `W` (u32, clamped at 99,999) at `0x0202AF00` with a valid flag and still writes `min(W, 9999)` to the slot, so the old consumers keep working. The HP stub then applies `W · slot / 9999` (BIOS `SWI 6`), which keeps later modifiers (for example halving) effective.
* **Evidence.** Normal hits unchanged; `M = 2200` gives `W = 99,999` and a full HP reduction **[V]**.

### B05. A fifth popup digit has no sprite and no tile

* **Symptom.** Damage popups can show 4 digits only.
* **Resolution.** Add a fifth sprite in OAM entry `116 + slot`, drawn 8 px left of the first digit, by re-implementing the renderer `0x871D8` at `0x70B24C`; give it its own tile state `FIFTH[12]` at `0x0202AFC0`. OAM entries 116-127 were found unused in every sampled battle, and the renderer clears them every frame like the vanilla clear of entries 8-55. The vertical bounce table is zero from index 34 to 46 and unrelated data from 47, so the fifth sprite's phase is `min(frame,36)+12`, capped at 46.
* **Evidence.** 400/400 renderer equivalence for four digits; 400/400 fifth-sprite entries; screenshots with 57,600, 92,160 and 99,999 **[V]**. **Untested**: summons and big spell animations (Part 4).

### B06. Linking a popup to the amount that was applied

* **Symptom.** The digit routine knows only the history entry, not the wide amount; several popups can be alive at once.
* **Resolution.** The HP stub records `{history entry address, amount applied}` in a 16-entry associative table keyed by the history entry address (`ctx+0xFEDE + row·24 + 2·column`); the digit-routine hook finds and consumes the matching entry. The table is round-robin (counter at `0x0202AF08`).
* **Limit.** A second hit on the same target in the same action still follows the vanilla 9,999 history clamp (`0xE8A4E`).

### B07. Stale stats in saves, and pokes that get overwritten

* **Symptom A.** Mastering jobs through the Lua helper or loading an old save does not change the displayed stats.
* **Cause.** Base stats are recomputed only on a job change or level-up.
* **Resolution.** The Lua helper tells the user to change job once; the stat lock re-applies 255 every 15 frames.
* **Symptom B (testing).** In the emulator, poking `P+0x32/+0x2E` stat bytes had no effect on the first 1A test.
* **Cause.** The stacking hook recomputes the stats, so a poke is overwritten (the effective STR was 222 in that save).
* **Resolution.** Verify through Unicorn instead, and for in-game checks write the battle structs `B[i]+0x32` and `B[i]+2` directly after the battle starts (the derived-coefficient builder reads them live).

### B08. Hook register contract in the popup digit routine

* **Hazard.** The hook point `0x772F0` is the epilogue of a loop-heavy routine, so the stub inherits unusual register state.
* **Facts.** At that epilogue `r4` is the constant `0xFF` (reused by a loop), `r5 = ctx+0x1B020`, `r6 = ctx+0x13F0B + slot·4 + 4` and `r7` must survive.
* **Resolution.** The stub preserves `r7`, relies on the constant `r4`, and returns through the original `pop` sequence (replicated in the 12 hook bytes).

## Reverse engineering

### B09. Finding every reader of a stat that the instruction set hides

* **Symptom.** A scan for `ldrb rN,[rM,#0x33]` (Agility in the battle struct) found nothing, and a Capstone linear sweep of a code range stopped at the first data bytes.
* **Cause.** Thumb `ldrb`/`strb` immediates reach only offset `0x1F`; offsets such as `0x33` are formed by an `adds rN,#0x33` or by a register offset. Linear sweep cannot step over literal pools.
* **Resolution.** (1) Scan **halfwords** one by one for the encodings (`adds rN,#imm` is `0x3000 | N<<8 | imm`) instead of relying on a sweep; (2) scan the whole ROM for **literal words** `0x1107F .. 0x11083` and resolve each to the `ldr` that loads it (`tools/literal_users.py`: for each literal, look back up to 1 KiB for a `ldr rN,[pc,#imm]` whose target equals the literal and disassemble the code that follows; `tools/scan_ldrb.py` lists byte loads/stores by immediate offset).
* **Evidence.** 61 literal sites in the ROM; a number of them lay outside the range audited at first (`0x5C0xx`, `0x927A8`, `0x93538`, `0xE3AA0`, `0xE5A48`, `0xE7538`, `0xEC848`, `0xF4E24`), and the one at `0xE3A64` needed a fix **[V]**.
* **Lesson.** A "complete audit" must be driven by the data (all references to the literal), not by a code range chosen in advance.

### B10. The text is not ASCII

* **Symptom.** Searching for ability or job names as strings (ASCII, or differences between letters) found nothing.
* **Cause.** A custom single-byte charset (`e = 01`, `t = 02`, …) in one text pack with an offset table.
* **Resolution.** A breakpoint at the window text call `0x080D3064` (`r1` = text ID) while opening menus gave (text ID, on-screen string) pairs; the pack and offset table were decoded and the charset solved from them; IDs map linearly (`0x11E3 + ability ID`, `0xE0D + job ID`). Result: `tools/ffv_text.py`, `reference/*.txt`.
* **Evidence.** MP costs of Cure, Cura and Curaga matched their IDs (4, 9, 27) **[V]**.

### B11. Level 255: EXP table, caps and a hard-coded two-digit level

* **Symptom.** A new EXP table had to be reachable by four places, three caps stopped levels at 99, and level numbers above 99 were drawn with two digits.
* **Cause.** The vanilla table is read through four literal-pool pointers (`0x55758, 0xE2C54, 0xE2ECC, 0xFEA04`); the cap checks are separate compares (`0x5572C`, `0xE2B0C`, `0xE2B5E`); the drawing callers pass a digit count on the stack to `DrawNumber`.
* **Resolution.** Relocate the table to `0x70B800` (256 entries) and repoint the four literals; change the three compares to 255; insert two **wrappers** (`0x70B780`, `0x70B7C0`) that rewrite the digit count (2 → 3) and the x position (−6) when the value is above 99, and install them by changing the five literal pools that name `DrawNumber`.
* **Evidence.** Zero mismatches of `f(L)` against the 99 vanilla entries; level-up chain Lv20 → Lv53 at 18,157 EXP; "LV254" in menu and status **[V]**.

### B12. The "99 cap" of the coefficients is entangled with an 8-bit wrap

* **Symptom.** Uncapping Strength by changing only the `0x63` constants would let `stat + bonus` wrap at 256 (for example 255 + 3 → 2).
* **Cause.** Each of the five copies in `0xF0408` masks the sum to 8 bits before clamping to 99. The mask is harmless with a cap of 99 (sum ≤ 199 in practice) and harmful with a cap of 255.
* **Resolution.** Remove the mask (two NOPs) **and** raise the clamp (compare and `movs` constants) in each copy.
* **Evidence.** Unicorn: new == `min(255, s+b)` and old == `min(99,(s+b)&255)`, identical for `s+b ≤ 99` **[V]**.

### B13. Things that only break once the value really reaches 255

* **Agility and the ATB wait.** Vanilla `W = max(1, 0x78 + … − AGI)` floors at 1 near AGI 120, so higher Agility was meaningless. Two designs were built and tested (a smooth curve that keeps improving, and the user's chosen rule `W = base − min(119, AGI)`); the latter was kept. In-game tests showed that `W = 1` does not hang or glitch the battle (party gauges stay full and turns still resolve) **[V]**.
* **The level-difference helper `0xE3A64`.** 8-bit masked sums plus a byte store before a clamp. Fixed in place with no stub (2.3.6).
* **Audited with no change needed.** See 1.8.
* **Method.** For each reader: model the arithmetic, find where intermediate results are narrowed (`lsls/lsrs #0x18`, `strb`, `strh`, `muls`), and check them against the new maximum.

### B14. Four sites cannot be reached and are deferred

* **Symptom.** `0x5BFEE, 0x5C086, 0x5C1D2, 0x5CD62` store `Level − (tgtLevel + bonus − 50)` in a single byte. With Level 255 this wraps once the level gap exceeds 205 (for example 255 − 10 + 50 = 295 stores as 39), which would invert the meaning of a level-based effect.
* **Why it is not fixed now.** (1) With the level cap at 99 (branches 1A/1B) the maximum is 248, so no wrap occurs. (2) The sites are ~6.4 MiB from free space and have no room for an `ldr/bx` plus a literal.
* **Plan.** When Level 255 is merged into 1B: replace the `subs r1,r1,r0 ; mov r0,r8` pair by a trampoline whose literal sits in a hijacked pool entry, with a stub that saturates the byte at 255 for positive overflow and leaves vanilla wrap-around for negative values.

## Test infrastructure

### B15. Emulator harness quirks

* **Screenshots** are written as binary PPM (`P6`) even when the file is named `.png`; read them with `Image.open(open(f,'rb'), formats=["PPM"])`.
* **Breakpoints.** `bp X` reports `pc − 2` for the address `X` it was given (pipeline offset); `pk` compares against the **printed** value, so a poke at a breakpoint set at `X` is written `pk <X−2> reg value`.
* **Boot.** `emulator_harness/pre.txt` boots and loads `saves/emu_start_state_save2.sav` to the world map; `scripts/bt15.txt` and `bt17.txt` walk to a battle (`bt15` triggers it with key presses from line 16).
* **Unicorn.** Mapping EWRAM a second time fails with `UC_ERR_MAP`; the test harness maps it once. BIOS `SWI 6` must be emulated with an interrupt hook.
* **mGBA build.** Needs mGBA 0.10.5 source and `libmgba.a` (see Appendix B).

### B16. Patch-file pitfalls

* **IPS EOF collision.** An IPS record at offset `0x454F46` would read as the end marker "EOF"; `mkips.py` asserts against it.
* **Merging.** `mkips.py` merges changed bytes less than or equal to 8 apart into one record, so IPS record counts differ from the region tables in Appendix C.
* **Keystone.** GNU numeric local labels are unsupported; `build.py` converts them to named labels.
* **Silent no-op edits.** One early wrapper edit in `level255.py` did not apply because a Python conditional-expression string replace evaluated to the old text. The fix was a normal edit plus the rule now used everywhere: every patch helper `P()` asserts the old bytes before writing, and the tools assert free space is `0xFF`.

---

# Part 4. Open items and future work

| # | Item | Notes |
|---|---|---|
| 1 | Wide multi-hit totals | History accumulation clamp at `0xE8A4E` and a parallel wide array. A second hit after the first reaches 9,999 currently does 0. |
| 2 | Wide damage for spells, items and healing | They use their own clamps near `0xE5432`, `0xE6564`, `0xE71C4`, `0xE8A54`. Note that 39 sites load a 9,999 literal (HP/MP caps and others), so constants must not be patched blindly. |
| 3 | Merge Level 255 into branch 1B | Needs the four byte-saturation sites of B14. |
| 4 | Popup OAM budget | OAM entries 116-127 untested in summons and large spell animations. |
| 5 | Other screens that draw levels in two digits | Battle results, job-change screens, shops and equipment requirements, enemy levels. |
| 6 | Ability-ID → text mapping for non-white-magic menu lists | Only white-magic lists were verified. |
| 7 | Barehanded Strength design | The floor `[50,0,0,0]` for Barehanded and whether it should stack with Monk mastery is an open design decision. |
| 8 | Stat growth caps | The 99 cap on stat growth (level-up, items) and the 255 saturation of the stacking hook were deliberately not changed. |
| 9 | Unknown fields and names | The roles of `ctx+0x101BA / 0x101C4 / 0x1023E / 0x102C2`, and the real names of the status bits `0x08` / `0x04` of `B[+0x26/+0x87]` (probably Haste/Slow, not confirmed). |
| 10 | Real hardware | Nothing has been run on a real GBA or another emulator than mGBA 0.10.5. |

---

# Appendix A. Tooling and test inventory

Needs `pip install keystone-engine capstone unicorn` (plus `lupa` for the Lua mock and `Pillow` for screenshots). No tool has a hard-coded path: every ROM is a command-line argument.

| Tool (`tools/`) | Purpose | Usage |
|---|---|---|
| `build.py` | stacking hook + stub + protected NOP fill | `build.py <vanilla> <out>` |
| `disp.py` | 3-digit stat display patches | `disp.py <in> <out>` |
| `dmg.py` | wide damage (calc stub, HP stub, two hooks) | `dmg.py <3 Digit Fixed> <out>` |
| `popup.py` | five-digit popup (HP stub v2, digit hook, miss tiles, renderer) | `popup.py <Wide Damage Preview> <out>` |
| `level255.py` | Level 255, new EXP table, caps, 3-digit level wrappers | `level255.py <Popup> <out>` |
| `uncap1a.py` | coefficient uncap, AGI wait stub, level-helper fix; auto-detects 1A or 1B base | `uncap1a.py <3DF or Popup> <out>` |
| `exp_curve.py` | EXP formula `f`, `g = floor(f/44)`, optional check against the ROM table | `exp_curve.py [vanilla]` |
| `mkips.py` | cumulative IPS writer (merges changes ≤ 8 bytes apart) | `mkips.py <base> <patched> <out.ips>` |
| `diff_regions.py` | list changed-byte regions between two ROMs | `diff_regions.py <parent> <child>` |
| `dis.py`, `tdis.py` | Thumb disassemblers (literal resolution) | `dis.py <rom> <start hex> <end hex>` |
| `xref.py` | find `ldr`s that read a literal at a given file offset | `xref.py <rom> <literal offset hex>...` |
| `literal_users.py` | find the `ldr` that loads each literal and disassemble what follows | `literal_users.py <rom> <literal offset hex>...` |
| `scan_ldrb.py` | list Thumb `ldrb/strb` by immediate offset in a range | `scan_ldrb.py <rom> <start> <end> <imm,imm>` |
| `scan.py`, `scan2.py` | early pattern scanners (damage-formula hunting) | `scan.py <rom>` |
| `ffv_text.py` | decode the text pack | `ffv_text.py <rom> [first last]` |
| `replay.py`, `replay2.py`, `replay3.py` | replay game code in Unicorn from an emulator RAM dump | need `emu/dump.txt` produced by the harness `dump` command (not archived) |

| Test (`tools/`) | What it proves | Result when last run |
|---|---|---|
| `test.py <vanilla> <3DF>` | stacking hook equals the formula | 400/400 (2026-12-13) |
| `test_hp_stub.py <Wide> <Popup>` | popup HP stub equals the wide-damage HP stub | 1000/1000 (2026-12-13) |
| `test_popup_renderer.py <Wide> <Popup>` | new renderer = vanilla for four digits; miss tiles; fifth-sprite OAM entries | 400/400, 200/200, 400/400 (2026-12-13) |
| `test_lua_mock.py` | Lua helpers run against a mock emulator seeded with a real RAM dump | earlier sessions |
| `test_uncap1a.py <old> <new>` | derived-coefficient function and damage tail | PASS on 1A and 1B (2026-12-12) |
| `test_uncap1a_step2.py <old> <new>` | AGI wait stub and level helper | PASS on 1A and 1B (2026-12-12) |

Method used by every `test_*` script: load the ROM into Unicorn (ARM Thumb), map EWRAM and (where needed) the stack, hook `SWI 6`, run the real ROM bytes of the routine on random inputs, and compare with a Python model. The old and new ROMs are run side by side so that "identical wherever vanilla was correct" is tested, not assumed.

---

# Appendix B. Emulator harness reference

`emulator_harness/run.c` and `run2.c` are a small custom front end for **mGBA 0.10.5** (`run2.c` adds `pk`). Build against the mGBA source:

```
cmake -DBUILD_QT=OFF -DBUILD_SDL=OFF -DBUILD_STATIC=ON ...
gcc run2.c libmgba.a -lpng -lz -lm -lpthread -ldl -o run2
```

Usage: `./run2 <rom.gba> <save.sav | -> <script.txt>`. Output goes to `out.txt` in the current directory. A script is one command per line; **all numbers are hexadecimal, frame counts included** (`run 20` is 32 frames, `run 300` is 768).

| Command | Meaning |
|---|---|
| `run N` | run N frames |
| `key MASK N` | hold the key mask for N frames (A = 1, B = 2, Select = 4, Start = 8, Right = 0x10, Left = 0x20, Up = 0x40, Down = 0x80, R = 0x100, L = 0x200) |
| `shot file.ppm` | save the screen (binary PPM, whatever the name) |
| `dump ADDR N` | log `N` bytes at `ADDR` as `DUMP addr: xx xx ...` |
| `r32 ADDR` | log one 32-bit word |
| `w8 ADDR V`, `w32 ADDR V` | write memory |
| `bp ADDR` | hardware breakpoint; each hit logs `BP pc=… lr=… r0..` and continues. The logged `pc` is 2 less than `ADDR` |
| `pk PC REG V` | at a breakpoint whose logged pc equals `PC`, set register `REG` to `V` before execution continues |
| `watch ADDR [type]` | watchpoint (read by default); each hit logs `WP R/W pc=… lr=… addr=…` |
| `rw ADDR LEN`, `rwoff` | log every read of the range with `pc` and `lr` |
| `ww ADDR LEN` | log every write of the range |
| `vlog V` | log reads of one byte value in EWRAM/IWRAM |

Boot and battle scripts:

* `pre.txt`: boots, loads the save and reaches the world map.
* `scripts/bt15.txt`, `bt17.txt`, `t1.txt`: walk to an encounter and fight; battle tests prepend `pre.txt`, then poke and dump.
* `saves/emu_start_state_save2.sav` is the emulator start save used by all in-game tests.

Typical recipes:

* **Trace who reads a field**: `rw 0201FBD4 44` before a battle, look at the logged `pc`.
* **Inject a value into a formula**: `bp <addr>` + `pk <addr-2> <reg> <value>` (used to feed AGI 99/180/255 into the wait stub).
* **Check a hit's damage**: dump `0x0202AF00` (the wide `W`) and `ctx+0x11028`.

---

# Appendix C. Complete changed-byte regions per ROM

Generated by `tools/diff_regions.py` (regions closer than 9 bytes are merged). Offsets are file offsets.


### Vanilla → Job Mastery Stacking 3 Digit Fixed

21 regions, 381 bytes changed.

| Start | End | Bytes | What |
|---|---|---|---|
| `0x03F5A6` | `0x03F5AA` | 4 | equip current column: digit count 3 |
| `0x03F5BD` | `0x03F5C1` | 4 | equip: digit-count arg and x (merged) |
| `0x03F5E9` | `0x03F5ED` | 4 | equip: digit-count arg and x (merged) |
| `0x03F613` | `0x03F617` | 4 | equip: digit-count arg and x (merged) |
| `0x03F63D` | `0x03F641` | 4 | equip: digit-count arg and x (merged) |
| `0x03F89E` | `0x03F8A0` | 2 | equip preview: digits 3 |
| `0x03F8A8` | `0x03F8A9` | 1 | equip preview: x |
| `0x03F8EA` | `0x03F8EC` | 2 | equip preview: digits 3 |
| `0x03F8F4` | `0x03F8F5` | 1 | equip preview: x |
| `0x03F936` | `0x03F938` | 2 | equip preview: digits 3 |
| `0x03F940` | `0x03F941` | 1 | equip preview: x |
| `0x03F980` | `0x03F982` | 2 | equip preview: digits 3 |
| `0x03F98A` | `0x03F98B` | 1 | equip preview: x |
| `0x04D068` | `0x04D069` | 1 | status: digits 3 |
| `0x04D076` | `0x04D077` | 1 | status: x |
| `0x04D0A6` | `0x04D0A7` | 1 | status: x |
| `0x04D0D2` | `0x04D0D3` | 1 | status: x |
| `0x04D0FC` | `0x04D0FD` | 1 | status: x |
| `0x04D114` | `0x04D118` | 4 | status: restore digit count 2 |
| `0x0FEBC6` | `0x0FEC52` | 140 | stacking stub, literal 0xFEBD4, NOP fill (live literal 0xFEBDC kept) |
| `0x70AE80` | `0x70AF48` | 200 | stacking hook body |

### 3 Digit Fixed → Wide Damage Preview

3 regions, 178 bytes changed.

| Start | End | Bytes | What |
|---|---|---|---|
| `0x0E6BA6` | `0x0E6BD2` | 44 | damage tail trampoline (literal 0xE6BB0) |
| `0x0E8B82` | `0x0E8B90` | 14 | HP apply hook (literal 0xE8B88) |
| `0x70B000` | `0x70B078` | 120 | calc stub + HP stub |

### Wide Damage Preview → 5 Digit Damage Popup

6 regions, 862 bytes changed.

| Start | End | Bytes | What |
|---|---|---|---|
| `0x0772F0` | `0x0772FC` | 12 | popup digit epilogue jump |
| `0x0775B4` | `0x0775B8` | 4 | miss routine entry |
| `0x0775DC` | `0x0775E0` | 4 | miss routine literal |
| `0x0871D8` | `0x0871E4` | 12 | popup renderer entry + literal |
| `0x0E8B88` | `0x0E8B8A` | 2 | HP stub literal (v2) |
| `0x70B100` | `0x70B43C` | 828 | popup code (HP stub v2, digit hook, miss tiles, renderer) |

### 5 Digit Damage Popup → Level 255

16 regions, 2155 bytes changed.

| Start | End | Bytes | What |
|---|---|---|---|
| `0x039160` | `0x039163` | 3 | level display literal → wrapper |
| `0x045594` | `0x045597` | 3 | level display literal → wrapper |
| `0x048E3C` | `0x048E3F` | 3 | level display literal → wrapper |
| `0x04CD1C` | `0x04CD1F` | 3 | level display literal → wrapper |
| `0x05572C` | `0x05572D` | 1 | level cap compare |
| `0x055758` | `0x05575B` | 3 | EXP table literal |
| `0x0D0928` | `0x0D092B` | 3 | string-number literal → wrapper |
| `0x0E2B0C` | `0x0E2B0D` | 1 | battle level-up cap |
| `0x0E2B5E` | `0x0E2B5F` | 1 | battle level-up cap |
| `0x0E2C54` | `0x0E2C57` | 3 | EXP table literal |
| `0x0E2ECC` | `0x0E2ECF` | 3 | EXP table literal |
| `0x0F049C` | `0x0F04A1` | 5 | Level coefficient clamp (cmp, movs) |
| `0x0FEA04` | `0x0FEA07` | 3 | EXP table literal |
| `0x70B780` | `0x70B7A4` | 36 | string-number wrapper |
| `0x70B7C0` | `0x70B7E4` | 36 | DrawNumber wrapper |
| `0x70B800` | `0x70C000` | 2048 | new EXP table (256 × 8) |

### 3 Digit Fixed → 1A Uncapped Coefficients

12 regions, 113 bytes changed.

| Start | End | Bytes | What |
|---|---|---|---|
| `0x0E16FA` | `0x0E16FC` | 2 | AGI wait: adds → bx r3 |
| `0x0E1750` | `0x0E1754` | 4 | AGI wait: literal → stub 0x0870C101 |
| `0x0E3A76` | `0x0E3A7A` | 4 | level helper: mask removed |
| `0x0E3A8A` | `0x0E3A8E` | 4 | level helper: mask removed |
| `0x0E3AB2` | `0x0E3ABE` | 12 | level helper: clamp before store |
| `0x0E6BA6` | `0x0E6BAA` | 4 | 16-bit truncation removed (`lsls/lsrs` → `adds; nop`) |
| `0x0F041A` | `0x0F0425` | 11 | builder copy 1: mask, cmp, movs |
| `0x0F043A` | `0x0F0445` | 11 | builder copy 2 |
| `0x0F045A` | `0x0F0465` | 11 | builder copy 3 |
| `0x0F047A` | `0x0F0485` | 11 | builder copy 4 |
| `0x0F0496` | `0x0F04A1` | 11 | builder copy 5 (Level) |
| `0x70C100` | `0x70C11C` | 28 | AGI wait stub |

### 5 Digit Damage Popup → 1B Uncapped Coefficients

11 regions, 109 bytes changed.

| Start | End | Bytes | What |
|---|---|---|---|
| `0x0E16FA` | `0x0E16FC` | 2 | AGI wait: adds → bx r3 |
| `0x0E1750` | `0x0E1754` | 4 | AGI wait: literal → stub 0x0870C101 |
| `0x0E3A76` | `0x0E3A7A` | 4 | level helper: mask removed |
| `0x0E3A8A` | `0x0E3A8E` | 4 | level helper: mask removed |
| `0x0E3AB2` | `0x0E3ABE` | 12 | level helper: clamp before store |
| `0x0F041A` | `0x0F0425` | 11 | builder copy 1: mask, cmp, movs |
| `0x0F043A` | `0x0F0445` | 11 | builder copy 2 |
| `0x0F045A` | `0x0F0465` | 11 | builder copy 3 |
| `0x0F047A` | `0x0F0485` | 11 | builder copy 4 |
| `0x0F0496` | `0x0F04A1` | 11 | builder copy 5 (Level) |
| `0x70C100` | `0x70C11C` | 28 | AGI wait stub |
---

# Appendix D. Checksums and repository hygiene

## D.1 Checksums

| File | MD5 | Bytes |
|---|---|---|
| *Vanilla* Final_Fantasy_V_Advance_USA.gba | `9ed82843cc54876362be56faccb15d75` | 8388608 |
| FFV Advance 1A Uncapped Coefficients.gba | `394dd96b4f06f2fc9b260fa47eaf28a0` | 8388608 |
| FFV Advance 1B Uncapped Coefficients.gba | `7f51a72ca46d093e75c377047e6ca6bf` | 8388608 |
| FFV Advance 5 Digit Damage Popup.gba | `6faa9720cfe78c6ce09aea5cacc8aef6` | 8388608 |
| FFV Advance Job Mastery Stacking 3 Digit Fixed.gba | `8ff020761ddb5d48d2003318e01aec2b` | 8388608 |
| FFV Advance Job Mastery Stacking Wide Damage Preview.gba | `5f912e2cd9b2740978f82d99d1ab132f` | 8388608 |
| FFV Advance Level 255.gba | `578adfbb4729b43c518fe3e4d29120aa` | 8388608 |

| Patch | Bytes |
|---|---|
| `patches/FFV Advance 1A Uncapped Coefficients.ips` | 667 |
| `patches/FFV Advance 1B Uncapped Coefficients.ips` | 1736 |
| `patches/FFV Advance 5 Digit Damage Popup.ips` | 1572 |
| `patches/FFV Advance Job Mastery Stacking 3 Digit Fixed.ips` | 507 |
| `patches/FFV Advance Job Mastery Stacking Wide Damage Preview.ips` | 687 |
| `patches/FFV Advance Level 255.ips` | 3807 |
| `patches/superseded/FFV Advance Job Mastery Stacking 3 Digit.ips` | 506 |
| `patches/superseded/FFV Advance Job Mastery Stacking.ips` | 358 |

## D.2 What to commit to GitHub

* **Do commit**: `docs/`, `README.md`, `README_PROJECT_NOTES.md`, `tools/`, `patches/*.ips`, `lua/`, `reference/`, `emulator_harness/` (source only).
* **Do not commit**: `roms/*.gba` and `saves/*.sav`. The ROMs are copyrighted game data (vanilla and patched alike) and the saves are derived from it. The repository ships a `.gitignore` that excludes them. IPS patches contain only the changed bytes and the new code, so users can rebuild every ROM from their own legal dump: verify it against the vanilla MD5 in D.1, then either apply an IPS file or run the chain in 2.5.
* `reference/` contains text strings dumped from the game (ability and job names, text IDs). If you want a repository with no game text at all, remove that folder; the decoder `tools/ffv_text.py` regenerates it from the ROM.
* `reference/damage_formula.txt` is a pasted AI search summary with web links; keep it only with its caveat (see section 0).

## D.3 Naming and version notes

* Branch names: **1A** = on "3 Digit Fixed", **1B** = on "5 Digit Damage Popup". "Level 255" sits on the Popup ROM and has not been merged with 1B.
* File names avoid special characters other than spaces, dots and hyphens.
