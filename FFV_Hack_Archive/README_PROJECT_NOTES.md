# FFV Advance (USA) ROM hack: project notes

> **Status note (2026-12-13):** this file is the raw lab notebook. The organised write-up is `docs/FFV_Hack_Thesis.md`. The newest ROMs are the 1A and 1B branches (see the end of this file); "Use ... 5 Digit Damage Popup.ips for everything" below is out of date.

Base ROM: Final_Fantasy_V_Advance_USA.gba (supply your own, not included). All offsets are file offsets; GBA address = 0x08000000 + offset.

## Patch status

| Feature | Status | Patch |
|---|---|---|
| Job-mastery stat stacking, all jobs | Done | in every patch below |
| 3-digit STR/AGI/STA/MAG display (status, equip current, equip preview) | Done | in "3 Digit Fixed" and later |
| Fix: literal at 0xFEBDC clobbered by NOP fill (broke Barehanded) | Fixed | "3 Digit Fixed" |
| Wide physical damage (up to 99,999, applied to HP) | Preview | "Wide Damage Preview" |
| 5-digit damage popup (single hit, physical, up to 99,999) | Done, tested in emulator | "5 Digit Damage Popup" |
| Wide multi-hit totals, spells, items, healing | NOT DONE | |

Use `patches/FFV Advance 5 Digit Damage Popup.ips` for everything so far. Apply to the original ROM. The IPS is cumulative against the vanilla ROM. `superseded/` holds old versions.

## Formula implemented
S[j,a] = V[j,a] + sum over mastered k != j of max(0, V[k,a] - 24), saturating at 255, then the character diff is added.
Mastered means job level >= REQ[k].

## Key data locations
- Job stat table 0x156E00 (row = job id + 1). Character diff table 0x155F98.
- Stat-floor tables for command ids: 0x08155FAC (no bit 7) and 0x08155E10 (bit 7). 0x90 & 0x7F = 0x10 = Barehanded = [50,0,0,0].
- Job command defaults 0x0815616C. Mastery REQ table 0x0814B1FC.
- Character struct stride 0x64 at base = [[0x02000FD4] + 0x4360]. Job-level halfwords at base+0x4C4+slot*0x34+k*2 (level in the top nibble).
- Base stats P+0x2E..0x31. Effective stats P+0x32..0x35 (STR/AGI/STA/MAG). Defense P+0x36. Attack P+0x37.
- Stat hook at 0x70AE80 with stub at 0xFEBC6; its literals sit at 0xFEBD4 and 0xFEBDC. **Never NOP-fill 0xFEBD8-0xFEC51: 0xFEBDC holds a live literal (0x08155E10).**
- Base stats are only recomputed on job change or level-up. A save keeps stale stats until the character changes job.
- DrawNumber at 0x080D1499 (obj, font, value, x, [sp]..., flag, digit count).
- Free ROM for new code: 0x70B000 to the end (0xFF fill). The wide-damage stubs are at 0x70B000 (calc) and 0x70B038 (HP apply).
- Free RAM block: 0x0202AF00 to 0x0202B300 (only zero-filled by a clear loop in a full battle test). Layout: +0 W (u32 wide damage), +4 valid flag.

## Battle damage findings (vanilla)
- Status-screen Attack counts equipment only. The unarmed level*2+3 bonus is applied in the battle calculation, not on the status screen. See reference/damage_formula.txt.
- Unarmed formula: A = 3 + Level*2 + rand(0, Level*2/8). M = floor(Level*min(STR,99)/256) + 2. So Strength above 99 adds nothing to unarmed damage.
- Battle ctx base 0x0200F98C (slots seen at ctx+0x11028..0x11038, history at ctx+0xFEDE, target ptr at ctx+0x1EA8).
- Slots are 16-bit: 14-bit value (mask 0x3FFF) plus flags 0x8000/0x4000. 0xFFFF means "unset". Init is at 0xE86C4.
- Physical damage: 0xE6B64 computes (A-D)*M, with A at ctx+0xF458, D at ctx+0xF45C, M at ctx+0xF45A. It was truncated to 16 bits and clamped at 9999, stored in slot 0x11028 (store at 0xE6BD0). The tail at 0xE6BA6 is now a trampoline.
- 0xE58C4 copies slot 0x11028 into slot 0x1102C (store at 0xE5992).
- HP apply at 0xE8B82..0xE8B8F (HP at target+8, halfword). Now trampolined to a stub that subtracts the wide amount and then jumps to 0xE8BA7.
- A literal pool for the 0xE6B64 function sits at 0xE6BBC (0xF45A). Preserve it when patching.
- History copy at 0xE8ACE. Multi-hit accumulation clamp at 0xE8A4E.
- Popup: 0x77270 masks the entry with 0x3FFF and calls 0x08079565 to produce 4 digits. Digit tiles go to ctx+0x1B016 (4 entries, 0xFF = blank, tile = digit+2). Sprite groups are 4 per popup, strided by lsls #2. The popup path is the main remaining work.
- 39 sites load a 9999 literal (HP/MP caps and others), so do not blindly patch constants.

## Verified results
- Normal hits unchanged (414 / 405).
- Poked M=2200 gave W=99,999 and HP reduced by the full amount. No crash.
- 5-digit popup: M=500 -> 57600, M=800 -> 92160, M=1500/2200 -> 99999, all shown correctly with the bounce animation (emulator screenshots).
- Normal battle (414 popups), 40 frames: screenshots and OAM dumps byte-identical to the previous ROM.
- Differential tests (Unicorn): new renderer == vanilla renderer in 400/400 random popup states (fifth digit off); fifth-sprite OAM entries correct 400/400; new "miss" tile routine == vanilla 200/200; new HP stub == old HP stub 1000/1000.

## Next steps
1. (done) 5-digit popup, see "5-digit popup design".
2. Wide history accumulation (0xE8A4E) and a parallel wide array for multi-hit totals.
3. Extend wide damage to spells, items and healing, which use their own clamps at about 0xE5432, 0xE6564, 0xE71C4 and 0xE8A54.
4. Decide whether Barehanded's STR floor should stack with Monk mastery (open design question).

## Tools
No tool has hardcoded paths any more; every ROM is a command-line argument. Needs `pip install keystone-engine capstone unicorn`.
- Rebuild chain from the vanilla ROM (verified byte-identical to the shipped ROMs):
  `python3 tools/build.py vanilla.gba a.gba` (stacking hook; protects the live literal at 0xFEBDC),
  `python3 tools/disp.py a.gba b.gba` (3-digit display; result == "3 Digit Fixed"),
  `python3 tools/dmg.py b.gba c.gba` (wide damage; result == "Wide Damage Preview").
- `tdis.py <rom> <start> <end>` Thumb disassembler with literal resolution. `xref.py <rom> <literal FILE OFFSET>...` finds ldr references to a literal. `scan.py <rom>` and `scan2.py <rom>` are pattern scanners.
- `test.py <vanilla.gba> <patched.gba>` checks the stat hook against the formula with Unicorn (400/400 expected). `replay*.py <rom> [dump.txt]` need an emulator memory dump (`emu/dump.txt`, not in this archive; produce it with the harness `dump` command).
- `emulator_harness/run.c` (and `run2.c`, which adds a register-poke `pk addr reg val`) is a custom mGBA 0.10.5 harness. Build against the mGBA source and `libmgba.a`, with -lpng -lm -lz -lpthread -ldl. Usage: `./run2 rom.gba save.sav script.txt`. Commands include bp, ww, rw, key, run, dump, shot, pk. Output goes to out.txt. `pre.txt` boots and loads the save to the world map. BP prints pc-2 for a bp set at X (the pc shown is 2 less than the address you set).
- `lua/FFV Master All Jobs.lua` masters every job for testing (also on L+R+Select).

## 5-digit popup design (tools/popup.py)
Applied on top of the Wide Damage Preview ROM. New code lives at 0x70B100-0x70B43C (free 0xFF space).
- RAM (free EWRAM block): 0x0202AF00 W + valid flag (+8 round-robin counter); 0x0202AF20 table of 16 x {history entry address, running total applied}; 0x0202AFC0 FIFTH[12] = ten-thousands tile (digit+2) or 0.
- HP-apply stub (0xE8B82 hook, literal at 0xE8B88): scales W by slot/9999 as before, then records the amount actually applied in the table, keyed by the history entry address (ctx+0xFEDE + row*24 + 2*column; row = byte ctx+0x10F36, column = byte 0x08145981[ctx+0xF44B]).
- Digit routine 0x77270: its epilogue (0x772F0) jumps to a stub. NOTE at that point r4 is the constant 0xFF (loop reuse), r5 = ctx+0x1B020, r6 = ctx+0x13F0B+slot*4+4. The stub finds the table entry whose address equals [ctx+0x1B028] (the current history entry), consumes it, and if the total is > 9999 rewrites the four digit tiles from the full value and stores the ten-thousands tile in FIFTH[slot].
- "Miss/other" tile routine 0x775B4 is re-implemented at 0x70B224 so it also clears FIFTH[slot] (its old literal at 0x775DC now holds the jump target).
- Popup renderer 0x871D8 is re-implemented at 0x70B24C: identical to vanilla for the 4 digit sprites, plus a fifth sprite drawn 8 px left of the first digit in OAM entry 116+slot (entries 116-127 were unused in every battle state we sampled). It clears entries 8-55 and 116-127 every frame (CpuFastSet via thunk 0x08101DD5) as vanilla does for 8-55. The fifth sprite's bounce phase index is min(frame,36)+12, capped at 46 (the y table is all zero from index 34 to 46; index 47+ is other data).
- Limits: only the popup of a hit that went through the HP stub; multi-hit totals still follow the vanilla 9999 cap per history entry (a second hit on the same target in one action does 0 once the first reaches 9999). Spells, items, healing unchanged. The OAM entries 116-127 assumption has only been checked in ordinary attack battles; test summons and big spell animations.
- Tests: tools/test_popup_renderer.py <wide_preview.gba> <new.gba> (renderer + miss tiles + fifth sprite), tools/test_hp_stub.py <wide_preview.gba> <new.gba>. Build the emulator harness against mGBA 0.10.5 (cmake -DBUILD_QT=OFF -DBUILD_SDL=OFF -DBUILD_STATIC=ON ...; gcc run2.c libmgba.a -lpng -lz -lm -lpthread -ldl).
- Build chain: build.py -> disp.py -> dmg.py -> popup.py. tools/mkips.py makes the cumulative IPS.

## Lua test helpers (lua/)
- `FFV Master All Jobs.lua`: original mastery-only helper.
- `FFV Meme Mode Lv99 All Jobs.lua`: Lv99, exp 9,999,999, HP/MP 9999, all 24 jobs mastered for the 4 party slots. Auto-applies once a real party is loaded (plausibility check, so the title screen is ignored). L+R+Select applies again, L+R+Start toggles a stat lock (STR/AGI/STA/MAG = 255). Change job once afterwards so the hack's stat routine recomputes bonuses.
- Character struct (stride 0x64 at [[0x02000FD4]+0x4360]): +1 job id, +2 level, +4 exp (u32), +8/+0xA HP now/max, +0xC/+0xE MP now/max (u16), +0x2E..31 base stats, +0x32..35 effective stats.
- Verified: tools/test_lua_mock.py <script.lua> <vanilla.gba> <ram dump> <out> runs the script under Lua 5.4 (lupa) against a mock emu seeded from a real RAM dump; the resulting writes were replayed in the emulator: battle showed 9999 HP for all four, a normal hit did 8800 (was 414), and the struct read back level 99 / exp 9,999,999 / HP 9999.

## Level 255 / new EXP curve (tools/level255.py, applied on top of the 5-digit popup ROM)
- Vanilla EXP table at ROM 0x145A28, 8 bytes per level: u32 EXP to level up from level L, u16 HP growth base, u16 MP growth base. Valid L=0..98. T[L] = f(L) = sum_{n=1..L} floor((41*n^3+1000*n)/100) (verified 0 mismatches). f(255)=437,127,822.
- New curve g(L)=floor(f(L)/44): g(254)=9,780,157, g(255)=9,934,723 (<10M), g(1)=g(2)=0 (levels 1-2 are free; the level-up loop handles several levels in one battle). g(20)=458, g(50)=15,437, g(99)=229,442.
- New table (256 entries, same 8-byte layout) at 0x70B800; the 4 literal refs (0x55758, 0xE2C54, 0xE2ECC, 0xFEA04) repointed. HP/MP columns: vanilla up to 98, then the same slope (+50 HP, +3 MP per level) to 255. HP max = base*(1+VIT/32), still capped at 9999 / MP 999 by the level-up code.
- Caps: 0x5572C (status screen, skip if level>254), 0xE2B0C/0xE2B5E (battle level-up loop) now 255.
- Battle Level coefficient (level + bonus byte +0x8D, stored at ctx+0x11083, used by every damage formula) was clamped to 99 at 0xF049C/0xF04A0; now 255. Lv255 barehanded Strength 222: 53,500-56,500 per hit (Lv99: 8,040-8,240).
- 3-digit level display: wrappers at 0x70B780 (string variant 0xD3E41) and 0x70B7C0 (0xD1499) are put in the literal pools of the 5 menu/status drawing functions (0x39160, 0x45594, 0x48E3C, 0x4CD1C, 0xD0928); if value>99 and digits==2 they use 3 digits and x-6.
- Tested: status screen "For next level" (Lv50 @10,000 EXP -> 5,437; Lv254 -> 408,509), real battle level-up chain (all four Lv20 -> Lv53 at 18,157 EXP, matches formula), LV254 in main menu and status.
- Not done / not checked: battle-result and other screens that may draw level with 2 digits (e.g. job-change screens), shops/equip level requirements, enemy-side levels. 

## Text / ability names (tools/ffv_text.py, reference/ability_names_11e3_12e2.txt)
- One TEXT pack at ROM 0x36DD58. u32 offset table starts at 0x36DD64: string n = bytes [entry(n), entry(n+1)) relative to 0x36DD54. Entry address = 0x36DD64 + 4*n.
- Encoding: single bytes, 0x00 = space, 0x0D = end of string. e=01 t=02 a=03 o=04 n=05 s=06 r=07 i=08 h=09 l=0A '.'=0B d=0C u=0E m=0F g=10 y=11 c=12 w=13 f=14 p=15 b=17 k=19 '=1A v=1C z=34; capitals T=1D I=1E S=1F C=20 G=21 W=22 F=24 L=25 B=27 P=28 M=29 K=2A H=2B A=2C D=2D E=2E R=2F x=30 O=31 N=33. Codes 0x16/0x18/0x23/0x26/0x32/0x35-0x3F, 0x41+ partly unknown (0x26 looks like '-', 0x3C J, 0x38 V, 0x41 Z/Q...). c3 92 xx = control sequence (icon/number).
- Spell/ability/summon/song/blue/dance names are text IDs 0x11E3 (Fire) .. 0x12E2 (Third Rank); no blank names inside that block; blank strings (just 0x0D) at 0x11D3, 0x11DB, 0x12E3-0x12EA, 0x13FA, 0x140A, 0x142B-0x142E, 0x1466-0x146A, 0x1490-0x1491.
- Ability menu list builder: 0xFBF38 (learned bits at party struct +0x622, data table 0x149E7C). Window text call: 0x080D3064 (r1 = text ID).
- Ability ID -> name: text ID = 0x11E3 + ability ID (IDs 0x00-0xFF = the ability data table 0x149E7C order; verified by MP costs, e.g. 0x12 Cure=4, 0x18 Cura=9, 0x1E Curaga=27). Full list: reference/ability_table.txt.
- Job ID -> name: text ID = 0xE0D + job ID (0 Knight ... 0x18 Mime, 0x19 Freelancer). Full list: reference/job_names.txt. Job descriptions are text IDs 0xE00-0xE0C.

## Branches 1A / 1B
- 1A = "Job Mastery Stacking 3 Digit Fixed" ROM (no wide damage / popup). 1B = "5 Digit Damage Popup" ROM.
- 1A step 1 (tools/uncap1a.py, tests: tools/test_uncap1a.py): uncap the battle damage coefficients. Function 0xF0408 builds ctx+0x1107F..0x11083 (STR, AGI, STA, MAG, Level) = min(99, (stat+bonus)&0xFF). Now = min(255, stat+bonus): the 8-bit mask is removed (otherwise STR 255 + bonus wrapped) and the 5 clamps are 0xFF. Bonus bytes (+0x89..0x8D) are 0..100 (item boosts, cap at 0xE1416), never negative, so the mask was only ever a wrap hazard.
- Storage issue fixed: (A-D)*M at 0xE6B64 was truncated to 16 bits (0xE6BA6) before the 9999 clamp, so products > 65535 wrapped to small damage. Now the 32-bit product is compared directly (adds r1,r0,#0). Unicorn test: new == min(9999,(A-D)*max(M,1)) for 3000 random cases; old wrapped in 181.
- Audited every consumer of the derived bytes (28 sites, 0xE12AA-0xE4EAE): all multiply by <=255 and shift (>>7/>>8/>>4) into halfwords, or subtract and clamp - no other overflow. Barehanded: (STR*Lv)<<16>>24 is safe up to 255*255=65025 (<65536).
- Damage stays capped at 9999 in 1A (no wide-damage code). Cap at 99 on stat *growth* (level-up/item caps, stacking hack stat cap) was not touched.
- 1A step 2 (same script, tests: tools/test_uncap1a_step2.py) - things that only break once the stats really reach 255:
  * ATB wait (0xE16F8, the only consumer of derived AGI besides damage): vanilla W = max(1, 0x78 + (struct[+0x2D]>>3) - AGI). Now W = base - min(119, AGI): identical to vanilla for AGI <= 99, and AGI 119..255 all give the vanilla "brutal" minimum (W = 1 when base = 120; base-119 otherwise). Chosen by the user over a smooth curve that keeps improving past 99. Stub at 0x70C100, entered via the former AGI-offset literal 0xE1750 (`ldr r3,[pc,#0x54]; bx r3`), returns to 0xE1707. In-game with AGI forced to 255: party wait reloads to 1 and the battle runs normally.
  * 0xE3A64 (level-difference helper used by level-based abilities): (LVL + b[F45F]) and (target level + bonus) were masked to 8 bits and the difference stored as a byte before the 99 clamp; now full values, clamp first. Differential test vs model, 4000 cases.
  * Audited and fine as is: 0xE5A0C (LVL/4 + x, clamped 255, signed), 0xE7502 (LVL>>3), 0xF4E04 (LVL+0x50-x, floor 1 / cap 99), 0xEC828 (LVL*b[F460]+1000 into a halfword: only wraps for a multiplier >= 253), 0x92782/0x93516 (random bracket of LVL), 5c0xx/5cd4a sites.
  * NOT fixed, deferred to the Level-255 merge: the four sites 0x5BFEE, 0x5C086, 0x5C1D2, 0x5CD62 store LVL-(targetLevel+bonus-0x32) in a byte. With the 99 level cap (this branch) the maximum is 248, no wrap; with Level 255 it wraps once LVL-targetLevel > 205. They are 6.4 MB from free space (bl reach 4 MB), so they need a literal veneer when that branch is merged.
- 1B = same patch (tools/uncap1a.py auto-detects the base ROM) applied to "5 Digit Damage Popup": roms/FFV Advance 1B Uncapped Coefficients.gba. Differences from 1A: the 0xE6BA6 16-bit truncation is NOT patched because the popup ROM already routes the full 32-bit product through the wide-damage stub (clamp 99999, slot clamp 9999), so no storage fix is needed there; ATB stub 0x70C100 and the 0xE3A64 fix are identical (0x70C100+ is free in that ROM; popup code ends at 0x70B43C). Tests: test_uncap1a_step2.py PASS on the popup ROM; test_uncap1a.py stat function PASS. In-game (Lv99, STR 255 written into the battle structs): old 1B 8,600 per Barehanded hit (STR capped at 99, M=40), new 21,500 (M=100); popups show 5 digits (20200/22000/22300), HP stub fine. Level 255 (tools/level255.py) was built on the popup ROM; merging it with 1B still needs the four 0x5Bxxx/0x5Cxxx byte-saturation sites (see above).
