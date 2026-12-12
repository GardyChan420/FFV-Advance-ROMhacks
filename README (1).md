# FFV Advance (USA) ROM hacking project

Machine-code level modifications of *Final Fantasy V Advance* (USA, `BZ5E`): stat stacking for every mastered job, three-digit stats, damage up to 99,999 with a five-digit popup, Level 255 with a new EXP curve, and uncapped (255) battle coefficients.

**The full write-up is [`docs/FFV_Hack_Thesis.md`](docs/FFV_Hack_Thesis.md):**

1. **Address Book**: ROM map, data tables, text system, RAM map, code map, damage pipeline, formulas.
2. **ROM hacks**: every patch with its changed addresses and the code-injection technique used; reproducibility.
3. **Bottlenecks overcome**: what went wrong, why, and how each obstacle was fixed.
4. Open items; tool, test and harness reference; per-ROM changed-byte tables; checksums.

`README_PROJECT_NOTES.md` is the raw lab notebook the thesis was distilled from.

## You need your own ROM

No game data is distributed here. Use a dump of *Final Fantasy V Advance (USA)* with MD5 `9ed82843cc54876362be56faccb15d75` (8,388,608 bytes).

## Patches (`patches/`, IPS, apply to the vanilla ROM)

| Patch | What it adds |
|---|---|
| `FFV Advance Job Mastery Stacking 3 Digit Fixed.ips` | stat stacking for all mastered jobs; 3-digit STR/AGI/STA/MAG display (base of **1A**) |
| `FFV Advance Job Mastery Stacking Wide Damage Preview.ips` | physical damage up to 99,999 applied to HP |
| `FFV Advance 5 Digit Damage Popup.ips` | five-digit damage popup (base of **1B**) |
| `FFV Advance Level 255.ips` | level cap 255, new EXP curve, 3-digit levels (built on the popup ROM) |
| `FFV Advance 1A Uncapped Coefficients.ips` | STR/AGI/STA/MAG/Level count up to 255 in damage; damage still capped at 9,999 |
| `FFV Advance 1B Uncapped Coefficients.ips` | the same on the popup ROM, so uncapped hits show up to 99,999 |

All patches are cumulative against the vanilla ROM. Agility rule in 1A/1B: `ATB wait = base − min(119, AGI)`.

## Rebuild from source

```
pip install keystone-engine capstone unicorn
python3 tools/build.py   vanilla.gba a.gba
python3 tools/disp.py    a.gba b.gba        # = 3 Digit Fixed
python3 tools/dmg.py     b.gba c.gba        # = Wide Damage Preview
python3 tools/popup.py   c.gba d.gba        # = 5 Digit Damage Popup
python3 tools/level255.py d.gba e.gba       # = Level 255
python3 tools/uncap1a.py b.gba f1a.gba      # = 1A
python3 tools/uncap1a.py d.gba f1b.gba      # = 1B
```

All six outputs were verified byte-for-byte against the shipped ROMs.

## Layout

| Folder | Contents |
|---|---|
| `docs/` | the thesis |
| `tools/` | patch builders, disassembly and scan helpers, Unicorn tests |
| `patches/` | IPS patches (`superseded/` holds old versions) |
| `reference/` | ability, job and text tables, EXP tables (f and g), formula notes |
| `lua/` | mGBA test helpers (mastery / level / stat lock) |
| `emulator_harness/` | source of the custom mGBA 0.10.5 harness and battle scripts |

`roms/` and `saves/` exist locally but are excluded by `.gitignore`.
