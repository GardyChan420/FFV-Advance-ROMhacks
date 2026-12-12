# usage: level255.py <in.gba (popup rom)> <out.gba>
# Level cap 99 -> 255, new EXP curve g(L)=floor(f(L)/44), HP/MP growth columns extended to L255, battle Level coefficient clamp 99->255.
import sys, struct
sys.dont_write_bytecode = True
IN, OUT = sys.argv[1], sys.argv[2]
rom = bytearray(open(IN, 'rb').read())
VT = 0x145A28            # vanilla table (8 bytes/entry: u32 exp, u16 hpbase, u16 mpbase)
NT = 0x70B800            # new table, 256 entries
assert set(rom[NT:NT+2048]) == {0xFF}
def e(n): return (41*n**3 + 1000*n)//100
f = [0]*256
for n in range(1, 256): f[n] = f[n-1] + e(n)
van = [(struct.unpack_from('<HH', rom, VT+8*i+4)) for i in range(99)]
assert all(struct.unpack_from('<I', rom, VT+8*i)[0] == sum(e(n) for n in range(1, i+1)) for i in range(99))
SLOPE = (50, 3)   # vanilla slope of the HP/MP growth columns at the top end (levels 60-98)
assert van[98][0]-van[97][0] == 50 and van[98][1]-van[97][1] == 3
def interp(col, i):    # vanilla values up to index 98, then the same linear slope up to 255 (no stretching)
    return van[i][col] if i <= 98 else van[98][col] + (i-98)*SLOPE[col]
for i in range(256):
    g = f[i]//44
    assert g < 10_000_000
    struct.pack_into('<IHH', rom, NT+8*i, g, interp(0, i), interp(1, i))
assert f[255]//44 < 10_000_000 and f[254]//44 > 900_000
# repoint the 4 literal-pool refs
for lit in (0x55758, 0xE2C54, 0xE2ECC, 0xFEA04):
    assert rom[lit:lit+4] == struct.pack('<I', 0x08000000+VT)
    rom[lit:lit+4] = struct.pack('<I', 0x08000000+NT)
# level cap compares
def P(a, old, new):
    assert rom[a:a+len(old)] == bytes(old), hex(a)
    rom[a:a+len(new)] = bytes(new)
P(0x5572C, [0x62, 0x2F], [0xFE, 0x2F])   # cmp r7,#0x62 -> #0xFE (skip if level>254)
P(0xE2B0C, [0x63, 0x28], [0xFF, 0x28])   # cmp r0,#0x63 -> #0xFF
P(0xE2B5E, [0x63, 0x28], [0xFF, 0x28])
# step 4: the battle 'Level' coefficient (level + bonus, ctx+0x11083) was clamped to 99; clamp at 255 instead
P(0xF049C, [0x63, 0x28], [0xFF, 0x28])   # cmp r0,#0x63 -> #0xFF
P(0xF04A0, [0x63, 0x21], [0xFF, 0x21])   # movs r1,#0x63 -> #0xFF
# ---- 3-digit level display: wrappers around the DrawNumber routines; value>99 and digits==2 -> digits=3, x-=6
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
def wrapper(W, target, dig_off):
    code, _ = Ks(KS_ARCH_ARM, KS_MODE_THUMB).asm("""
  cmp  r2,#0x63
  bls  go
  push {r4}
  ldr  r4,[sp,#%d]
  cmp  r4,#2
  bne  pp
  movs r4,#3
  str  r4,[sp,#%d]
  subs r3,#6
pp:
  pop  {r4}
go:
  push {r4}
  ldr  r4,=0x%08X
  mov  ip,r4
  pop  {r4}
  bx   ip
.ltorg
""" % (dig_off+4, dig_off+4, 0x08000000+target), 0x08000000 + W)
    code = bytes(code); assert len(code) < 0x40 and set(rom[W:W+0x40]) == {0xFF}
    rom[W:W+len(code)] = code
    return 0x08000000 + W + 1
W1 = wrapper(0x70B7C0, 0x0D1499, 0xC)   # digits at caller [sp,#0xc]
W2 = wrapper(0x70B780, 0x0D3E41, 0x8)   # string-number variant: digits at caller [sp,#8]
for lit, w, old in ((0x39160, W1, '99140d08'), (0x45594, W1, '99140d08'), (0x48E3C, W1, '99140d08'),
                    (0x4CD1C, W1, '99140d08'), (0xD0928, W2, '413e0d08')):
    assert rom[lit:lit+4] == bytes.fromhex(old), hex(lit)
    rom[lit:lit+4] = struct.pack('<I', w)
open(OUT, 'wb').write(rom)
print('wrote', OUT, 'g(1..8)=', [f[i]//44 for i in range(1, 9)], 'g(255)=', f[255]//44)
