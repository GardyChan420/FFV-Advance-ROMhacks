# Unicorn differential test of the uncapped stat-coefficient function (0xF0408) and the damage tail (0xE6B64).
# usage: test_uncap1a.py <old.gba> <new.gba>
import sys, random, struct
sys.dont_write_bytecode = True
from unicorn import *
from unicorn.arm_const import *
def load(path):
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    rom = open(path, 'rb').read()
    mu.mem_map(0x08000000, 0x800000); mu.mem_write(0x08000000, rom)
    mu.mem_map(0x02000000, 0x40000); mu.mem_map(0x03000000, 0x8000)
    return mu
def run(mu, addr, regs):
    for r, v in regs.items(): mu.reg_write(r, v)
    mu.reg_write(UC_ARM_REG_SP, 0x03007000); mu.reg_write(UC_ARM_REG_LR, 0x03000001)
    mu.mem_write(0x03000000, b'\xfe\xe7')
    mu.emu_start(0x08000000 + addr | 1, 0x03000000, count=2000)
old, new = load(sys.argv[1]), load(sys.argv[2])
CTX, ACT = 0x0200F98C, 0x02030000
random.seed(1); bad = 0; diff_hi = 0
for n in range(3000):
    stats = [random.randint(0, 255) for _ in range(4)]; bon = [random.randint(0, 100) for _ in range(5)]; lv = random.randint(1, 99)
    res = []
    for mu in (old, new):
        mu.mem_write(ACT + 0x32, bytes(stats)); mu.mem_write(ACT + 0x89, bytes(bon)); mu.mem_write(ACT + 2, bytes([lv]))
        mu.mem_write(CTX + 0x1107F, bytes(5))
        run(mu, 0xF0408, {UC_ARM_REG_R0: CTX, UC_ARM_REG_R1: ACT})
        res.append(bytes(mu.mem_read(CTX + 0x1107F, 5)))
    exp_old = [min(99, (s + b) & 255) for s, b in zip(stats + [lv], bon)]
    exp_new = [min(255, s + b) for s, b in zip(stats + [lv], bon)]
    assert list(res[0]) == exp_old, (n, res[0].hex(), exp_old)
    assert list(res[1]) == exp_new, (n, res[1].hex(), exp_new)
    if all(s + b <= 99 for s, b in zip(stats + [lv], bon)): assert res[0] == res[1]
    else: diff_hi += 1
print('stat function: old == model(min(99,(s+b)&255)), new == model(min(255,s+b)), identical when s+b<=99 (%d cases above 99)' % diff_hi)
# damage tail: (A-D)*M with storage in ctx+0x11028
for n in range(3000):
    A = random.randint(0, 3000); D = random.randint(0, 3000); M = random.randint(0, 600)
    out = []
    for mu in (old, new):
        mu.mem_write(CTX + 0xF458, struct.pack('<H', A)); mu.mem_write(CTX + 0xF45C, struct.pack('<H', D)); mu.mem_write(CTX + 0xF45A, struct.pack('<H', M))
        mu.mem_write(CTX + 0x11028, b'\xaa\xaa')
        run(mu, 0xE6B64, {UC_ARM_REG_R0: CTX})
        out.append(struct.unpack('<H', mu.mem_read(CTX + 0x11028, 2))[0])
    d = 0 if A <= D else (A - D) * (M or 1)
    assert out[1] == min(9999, d), (A, D, M, out)
    if d > 65535 and out[0] != out[1]: bad += 1
    elif d <= 65535: assert out[0] == out[1]
print('damage tail: new == min(9999,(A-D)*max(M,1)); old differed (wrapped) in %d cases with product > 65535' % bad)
