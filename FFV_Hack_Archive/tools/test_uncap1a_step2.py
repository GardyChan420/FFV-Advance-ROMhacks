# test for uncap1a step 2: ATB wait stub (0x70C100) and level-difference helper (0xE3A64)
# usage: test_uncap1a_step2.py <old(3 Digit Fixed).gba> <new.gba>
import sys, random
sys.dont_write_bytecode = True
from unicorn import *
from unicorn.arm_const import *
old = open(sys.argv[1], 'rb').read(); new = open(sys.argv[2], 'rb').read()
def mk(rom):
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.mem_map(0x08000000, 0x800000); mu.mem_write(0x08000000, rom)
    mu.mem_map(0x02000000, 0x40000); mu.mem_map(0x03000000, 0x8000)
    def intr(uc, intno, ud):
        r0 = uc.reg_read(UC_ARM_REG_R0); r1 = uc.reg_read(UC_ARM_REG_R1)
        sw = (int.from_bytes(uc.mem_read(uc.reg_read(UC_ARM_REG_PC) - 2, 2), 'little')) & 0xFF
        assert sw == 6, sw
        uc.reg_write(UC_ARM_REG_R0, (r0 // r1) & 0xFFFFFFFF); uc.reg_write(UC_ARM_REG_R1, r0 % r1)
    mu.hook_add(UC_HOOK_INTR, intr)
    return mu
ctx = 0x0200F98C
# ---- ATB stub: run from 0x70C100 until it reaches 0x080E1707 (the return point) ----
mu = mk(new)
def wait(base, agi):
    mu.mem_write(ctx + 0x11080, bytes([agi]))
    mu.reg_write(UC_ARM_REG_R0, base); mu.reg_write(UC_ARM_REG_R5, ctx); mu.reg_write(UC_ARM_REG_R1, 0xDEAD)
    mu.reg_write(UC_ARM_REG_R3, 0x0870C101)
    mu.emu_start(0x0870C100 | 1, 0x080E1706, count=200)
    return mu.reg_read(UC_ARM_REG_R1)
bad = 0
for base in range(0x78, 0x78 + 32):
    for agi in range(256):
        w = wait(base, agi); model = base - min(119, agi)
        if w != model or w < 1: bad += 1; print('mismatch', base, agi, w, model)
        if agi <= 99 and w != max(1, base - agi): bad += 1; print('vanilla mismatch', base, agi, w)
print('ATB stub: W == base - min(119,AGI) for base 120..151 x AGI 0..255 (== vanilla for AGI<=99) ->', 'PASS' if not bad else 'FAIL %d' % bad)
print('  base 120: W at AGI 0/50/99/119/120/255 =', [wait(120, a) for a in (0, 50, 99, 119, 120, 255)])
# ---- level helper 0xE3A64: r0=ctx ; reads b[F45F], LVL(0x11083), ptr [F44C]->(+2 level, +0x8D bonus) ; writes b[F455] ----
def run_lv(rom_mu, f45f, lvl, tl, tb):
    m = rom_mu
    m.mem_write(ctx + 0xF45F, bytes([f45f])); m.mem_write(ctx + 0x11083, bytes([lvl]))
    st = 0x02030000 - 0x10000 + 0x100            # inside EWRAM
    m.mem_write(ctx + 0xF44C, st.to_bytes(4, 'little'))
    m.mem_write(st + 2, bytes([tl])); m.mem_write(st + 0x8D, bytes([tb]))
    m.mem_write(ctx + 0xF455, b'\x00')
    m.reg_write(UC_ARM_REG_R0, ctx); m.reg_write(UC_ARM_REG_LR, 0x08000001 + 0x700000)
    m.reg_write(UC_ARM_REG_SP, 0x03007000)
    m.emu_start(0x080E3A64 | 1, 0x08700000, count=300)
    return m.mem_read(ctx + 0xF455, 1)[0]
mo = mk(old); mn = mk(new)
def model(f, l, tl, tb):
    s = l + f; t = tl + tb
    return 1 if s < t else min(99, s - t)
random.seed(5); diff = bad2 = 0; n = 4000
for _ in range(n):
    f = random.randint(0, 255); l = random.randint(0, 255); tl = random.randint(0, 200); tb = random.randint(0, 100)
    if random.random() < .5: f = random.randint(0, 150); l = random.randint(0, 199); tl = random.randint(1, 99); tb = 0
    a = run_lv(mo, f, l, tl, tb); b = run_lv(mn, f, l, tl, tb)
    if b != model(f, l, tl, tb): bad2 += 1; print('new != model', f, l, tl, tb, b, model(f, l, tl, tb))
    if a != b: diff += 1
    if (l + f) <= 255 and (tl + tb) <= 255 and (l + f - tl - tb) <= 255 and a != b: bad2 += 1; print('regression', f, l, tl, tb, a, b)
print('level helper: new == model(1 if s<t else min(99,s-t)); old differed from new in %d/%d cases (all from 8-bit wraps); %s' % (diff, n, 'PASS' if not bad2 else 'FAIL %d' % bad2))
