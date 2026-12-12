# Branches 1A and 1B (same script, auto-detects the base ROM): uncap the battle damage-formula coefficients (STR/AGI/STA/MAG and Level+bonus) from 99 to 255.
# usage: uncap1a.py <3 Digit Fixed.gba | 5 Digit Damage Popup.gba> <out.gba>
import sys
sys.dont_write_bytecode = True
rom = bytearray(open(sys.argv[1], 'rb').read())
def P(a, old, new):
    if old is not None: assert rom[a:a+len(old)] == bytes(old), (hex(a), rom[a:a+len(old)].hex())
    rom[a:a+len(new)] = bytes(new)
NOP = [0xC0, 0x46]
# function 0xF0408 builds ctx+0x1107F..0x11083 = min(99, (stat + bonus) & 0xFF); 5 copies of the same pattern
for mask, cmpa, movsa in ((0xF041A, 0xF0420, 0xF0424), (0xF043A, 0xF0440, 0xF0444), (0xF045A, 0xF0460, 0xF0464),
                          (0xF047A, 0xF0480, 0xF0484), (0xF0496, 0xF049C, 0xF04A0)):
    P(mask, [0x00, 0x06, 0x00, 0x0E], NOP + NOP)      # lsls r0,#24 ; lsrs r0,#24  (8-bit wrap) -> nop nop
    P(cmpa, [0x63, 0x28], [0xFF, 0x28])               # cmp r0,#0x63 -> #0xFF
    P(movsa, [0x63, 0x21], [0xFF, 0x21])              # movs r1,#0x63 -> #0xFF
# storage fix: (A-D)*M was truncated to 16 bits before the 9999 clamp (0xE6BA6) -> wraps once the product > 65535
if bytes(rom[0xE6BA6:0xE6BAA]) == bytes([0x00, 0x04, 0x01, 0x0C]):      # 1A (3 Digit Fixed): vanilla tail
    P(0xE6BA6, [0x00, 0x04, 0x01, 0x0C], [0x01, 0x1C, 0xC0, 0x46])   # lsls/lsrs r1 -> adds r1,r0,#0 ; nop
    print('1A: 16-bit truncation at 0xE6BA6 removed')
else:                                                                  # 1B (5 Digit Damage Popup): tail already a trampoline to the 32-bit wide-damage stub (clamp 99999)
    assert bytes(rom[0xE6BA6:0xE6BAA]) == bytes([0x02, 0x49, 0x08, 0x47]), rom[0xE6BA6:0xE6BAA].hex()
    print('1B: wide-damage stub already handles the 32-bit product; 0xE6BA6 left alone')

# ---- step 2: make 255 Agility / Level behave ----------------------------------------------------------------
# (a) ATB wait time: vanilla W = max(1, base - AGI), base = 0x78 + (struct[+0x2D]>>3).  New: W = base - min(119, AGI)
#     (identical to vanilla for AGI <= 99; AGI 119..255 all give the vanilla "brutal" minimum, W = 1 when base = 120).
#     Entered through the (now unused) AGI-offset literal at 0xE1750:  ldr r3,[pc,#0x54] ; bx r3
import keystone
STUB = 0x70C100
def asm(code, addr):
    ks = keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_THUMB)
    return bytes(ks.asm(code, addr)[0])
body = """
 ldr r1,[pc,#{L1}]
 adds r1,r5,r1
 ldrb r1,[r1]
 cmp r1,#0x77
 bls ok
 movs r1,#0x77
ok:
 subs r1,r0,r1
 ldr r3,[pc,#{L2}]
 bx r3
"""
n0 = len(asm(body.format(L1=0, L2=0), 0x08000000 + STUB))
lit = (n0 + 3) & ~3
def off(instr_addr, lit_addr): return lit_addr - ((instr_addr + 4) & ~3)
# instruction addresses: first ldr at 0, 'ldr r3' position found by assembling prefix
a_ldr1 = 0
a_ldr3 = 14          # seven 16-bit instructions precede the second ldr
code = asm(body.format(L1=off(a_ldr1, lit), L2=off(a_ldr3, lit + 4)), 0x08000000 + STUB)
assert len(code) == n0
blob = code + bytes(lit - len(code)) + (0x11080).to_bytes(4, 'little') + (0x080E1707).to_bytes(4, 'little')
assert all(b == 0xFF for b in rom[STUB:STUB + len(blob)])
rom[STUB:STUB + len(blob)] = blob
P(0xE16FA, [0xE9, 0x18], [0x18, 0x47])                                   # adds r1,r5,r3 -> bx r3
P(0xE1750, [0x80, 0x10, 0x01, 0x00], (0x0800000 | 0x70C101 | 0x08000000 & 0).to_bytes(4, 'little') if False else (0x0870C101).to_bytes(4, 'little'))
# (b) 0xE3A64 level-difference helper: (LVL + b[F45F]) and (tgtLvl + bonus) were masked to 8 bits, and the difference
#     was stored as a byte before the 99 clamp.  Use the full values and clamp before storing.
P(0xE3A76, [0x00, 0x06], [0x03, 0x1C])     # lsls r0,#24      -> adds r3,r0,#0
P(0xE3A78, [0x03, 0x0E], NOP)              # lsrs r3,r0,#24   -> nop
P(0xE3A8A, [0x00, 0x06], NOP)              # lsls r0,#24      -> nop
P(0xE3A8C, [0x00, 0x0E], NOP)              # lsrs r0,#24      -> nop
P(0xE3AB2, [0x08, 0x70], [0x63, 0x28])     # strb r0,[r1]     -> cmp r0,#0x63
P(0xE3AB4, [0x00, 0x06], [0x03, 0xD9])     # lsls             -> bls 0xE3ABE
P(0xE3AB6, [0x00, 0x0E], [0x63, 0x20])     # lsrs             -> movs r0,#0x63
P(0xE3AB8, [0x63, 0x28], NOP)              # cmp r0,#0x63     -> nop
P(0xE3ABA, None, NOP)                      # old bls          -> nop
P(0xE3ABC, [0x63, 0x20], NOP)              # movs r0,#0x63    -> nop   (0xE3ABE strb r0,[r1] stays)
open(sys.argv[2], 'wb').write(rom)
print('ok')
