# 5-digit damage popup (up to 99,999) on top of the Wide Damage Preview ROM.
# usage: popup.py <wide_preview.gba> <out.gba>
#
# Design
#  * HP-apply stub (0xE8B82 hook) records, for every damage application, the amount actually applied
#    in a per-target table WT[n] = {history entry address, running total}.  n = popup index.
#  * Popup digit routine 0x77270: its epilogue (0x772F0) is hooked.  If the popup's history entry matches
#    WT[n].addr and the total is > 9999, the four digit tiles are rewritten from the full value and the
#    ten-thousands tile goes to FIFTH[n] (0 = none).
#  * The "miss/other" popup path (0x775B4) is re-implemented so it also clears FIFTH[n].
#  * The popup renderer (0x871D8) is re-implemented: identical to vanilla for the 4 digit sprites, plus a
#    fifth sprite (to the left of the first digit) in OAM entries 116..127 (entry 116+n).
import struct, sys
from keystone import *

SRC, OUT = sys.argv[1], sys.argv[2]
rom = bytearray(open(SRC, 'rb').read())
orig = bytes(rom)
ks = Ks(KS_ARCH_ARM, KS_MODE_THUMB)

X     = 0x0202AF00      # wide damage block (+0 W, +4 valid)
WT    = 0x0202AF20      # 16 x {u32 hist addr, u32 total}  (0x80 bytes), associative, round-robin (counter at X+8)
FIFTH = 0x0202AFC0      # 12 bytes, ten-thousands tile (digit+2) or 0
BASE  = 0x70B100        # new code (free 0xFF space)
assert all(b == 0xFF for b in orig[BASE:BASE + 0x400]), 'code area not free'

def asm(src, addr):
    enc, _ = ks.asm(src, 0x08000000 + addr)
    return bytes(enc)

def P(off, old, new):
    assert orig[off:off + len(old)] == bytes(old), (hex(off), orig[off:off + len(old)].hex(), bytes(old).hex())
    rom[off:off + len(new)] = bytes(new)

cur = BASE
def place(src):
    global cur
    cur = (cur + 3) & ~3
    code = asm(src, cur)
    rom[cur:cur + len(code)] = code
    addr = cur
    cur += len(code)
    return addr

# ---------------------------------------------------------------- HP apply stub (v2)
hp2 = place(f"""
  push {{r3,r4,r5,r6,r7}}
  ldrh r5,[r2]              @ slot value (already clamped to 9999)
  ldr  r1,=9999
  cmp  r5,r1
  bhi  apply                @ flagged/odd value: vanilla behaviour
  ldr  r0,=0x{X:x}
  ldr  r6,[r0,#4]           @ wide valid flag
  cmp  r6,#0
  beq  book
  movs r6,#0
  str  r6,[r0,#4]
  ldr  r0,[r0]              @ W
  cmp  r0,r1
  bls  book
  muls r0,r5,r0             @ amount = W * slot / 9999  (keeps later modifiers)
  swi  #6
  adds r5,r0,#0
book:
  ldr  r1,=0xf44b
  ldrb r1,[r4,r1]           @ target slot
  ldr  r0,=0x08145981
  ldrb r7,[r0,r1]           @ popup/history column n
  lsls r6,r7,#1
  ldr  r1,=0x10f36
  ldrb r1,[r4,r1]           @ history row
  lsls r0,r1,#1
  adds r0,r0,r1
  lsls r0,r0,#3             @ row*24
  adds r0,r0,r6
  ldr  r1,=0xfede
  adds r1,r4,r1
  adds r0,r0,r1             @ r0 = address of this hit's history entry
  ldr  r6,=0x{WT:x}
  movs r7,#16
fl:
  ldr  r1,[r6]
  cmp  r1,r0
  beq  same
  adds r6,#8
  subs r7,#1
  bne  fl
  ldr  r6,=0x{X:x}          @ not found: allocate round-robin
  ldr  r1,[r6,#8]
  adds r2,r1,#1
  movs r7,#15
  ands r2,r7
  str  r2,[r6,#8]
  lsls r1,r1,#3
  ldr  r6,=0x{WT:x}
  adds r6,r6,r1
  str  r0,[r6]
  movs r1,#0
  str  r1,[r6,#4]
same:
  ldr  r1,[r6,#4]
  adds r1,r1,r5
  ldr  r0,=99999
  cmp  r1,r0
  bls  keep
  adds r1,r0,#0
keep:
  str  r1,[r6,#4]
apply:
  ldr  r3,[sp]              @ target pointer
  ldrh r1,[r3,#8]
  subs r1,r1,r5
  bge  store
  movs r1,#0
store:
  strh r1,[r3,#8]
  pop  {{r3,r4,r5,r6,r7}}
  ldr  r0,=0x080e8ba7
  bx   r0
.ltorg
""")

# ---------------------------------------------------------------- popup digit epilogue hook
# at 0x772F0: r4 = 0xFF (loop constant), r5 = ctx+0x1B020, r6 = ctx+0x13F0B + slot*4 + 4.  r7 must be preserved.
dig = place(f"""
  subs r1,r6,r5             @ r6 = ctx+0x13F0B+slot*4+4, r5 = ctx+0x1B020  (r4 is the constant 0xFF here!)
  ldr  r2,=0x7111           @ 0x1B020 - 0x13F0B - 4
  adds r1,r1,r2             @ slot*4
  lsrs r2,r1,#2             @ n
  ldr  r3,=0x{FIFTH:x}
  adds r2,r3,r2             @ &FIFTH[n]
  movs r0,#0
  strb r0,[r2]
  subs r4,r6,#4             @ &tiles[slot*4]
  ldr  r0,[r5,#8]           @ ctx+0x1B028 = current history entry pointer
  ldr  r3,=0x{WT:x}
  movs r6,#16
sl:
  ldr  r1,[r3]
  cmp  r1,r0
  beq  hit
  adds r3,#8
  subs r6,#1
  bne  sl
  b    done
hit:
  ldr  r5,[r3,#4]           @ total applied to this entry
  movs r0,#0
  str  r0,[r3]              @ consume: the entry is used up once its popup exists (no stale totals in later battles)
  ldr  r0,=9999
  cmp  r5,r0
  bls  done
  ldr  r0,=99999
  cmp  r5,r0
  bls  lim
  adds r5,r0,#0
lim:
  movs r6,#3
lp:
  adds r0,r5,#0
  movs r1,#10
  swi  #6
  adds r5,r0,#0
  adds r1,#2
  strb r1,[r4,r6]
  subs r6,#1
  bge  lp
  adds r5,#2                @ ten-thousands digit (1..9) -> tile
  strb r5,[r2]
done:
  pop  {{r3}}
  mov  r8,r3
  pop  {{r4,r5,r6}}
  pop  {{r0}}
  bx   r0
.ltorg
""")

# ---------------------------------------------------------------- "miss/other" popup tiles (replaces 0x775B4)
miss = place(f"""
  lsls r1,r1,#2
  ldr  r3,=0x13f0b
  adds r0,r0,r3
  adds r0,r0,r1
  movs r2,#0xff
  strb r2,[r0]
  strb r2,[r0,#1]
  movs r2,#0
  strb r2,[r0,#2]
  movs r2,#1
  strb r2,[r0,#3]
  lsrs r1,r1,#2
  ldr  r3,=0x{FIFTH:x}
  movs r2,#0
  strb r2,[r3,r1]
  bx   lr
.ltorg
""")

# ---------------------------------------------------------------- popup renderer (replaces 0x871D8)
render = place(f"""
  push {{r4,r5,r6,r7,lr}}
  sub  sp,#32
  adds r7,r0,#0
  ldr  r1,=0xea12
  ldrb r0,[r7,r1]
  cmp  r0,#0
  bne  go
  b    out
go:
  ldr  r1,=0x9cc
  ldr  r0,[r7,r1]
  str  r0,[sp,#28]          @ OAM shadow base
  movs r0,#0x80
  lsls r0,r0,#2
  str  r0,[sp]              @ fill value 0x200 (disabled entry)
  bl   clear
  movs r0,#8
  str  r0,[sp,#8]           @ next OAM entry
  movs r0,#0
  str  r0,[sp,#12]          @ n
nloop:
  ldr  r0,[sp,#12]
  ldr  r1,=0x13ef3
  adds r1,r7,r1
  ldrb r6,[r1,r0]
  cmp  r6,#0
  bne  active
  b    nnext
active:
  ldr  r1,=0x13eff
  adds r1,r7,r1
  ldrb r1,[r1,r0]
  lsls r1,r1,#8
  orrs r6,r1                @ r6 = act | flag<<8
  ldr  r2,=0x13f0b
  adds r2,r7,r2
  lsls r3,r0,#2
  adds r2,r2,r3
  str  r2,[sp,#24]          @ &tiles[n*4]
  lsls r1,r0,#1             @ 2n
  ldr  r2,=0x13f3c
  adds r2,r7,r2
  ldrsh r3,[r2,r1]
  str  r3,[sp,#16]          @ x
  ldr  r2,=0x13f54
  adds r2,r7,r2
  ldrb r3,[r2,r1]
  str  r3,[sp,#20]          @ y base
  ldr  r1,=0x13f6c
  adds r1,r7,r1
  ldrb r4,[r1,r0]           @ animation frame
  cmp  r4,#0x24
  ble  fok
  movs r4,#0x24
fok:
  movs r5,#0
jloop:
  adds r0,r5,#0
  movs r1,#0x80
  tst  r6,r1
  beq  nb
  movs r0,#0
nb:
  movs r1,#3
  subs r1,r1,r0
  lsls r2,r1,#1
  adds r1,r1,r2
  adds r1,r1,r4
  ldr  r2,=0x081322bd
  ldrb r0,[r2,r1]
  ldr  r2,[sp,#20]
  adds r0,r0,r2             @ y
  ldr  r1,[sp,#28]
  ldr  r2,[sp,#8]
  lsls r2,r2,#3
  adds r1,r1,r2             @ OAM entry
  ldr  r2,[sp,#16]          @ x
  ldr  r3,[sp,#24]
  ldrb r3,[r3,r5]           @ tile
  bl   emit
  ldr  r0,[sp,#16]
  adds r0,#8
  str  r0,[sp,#16]
  ldr  r0,[sp,#8]
  adds r0,#1
  str  r0,[sp,#8]
  adds r5,#1
  cmp  r5,#4
  blt  jloop
  @ ---- fifth digit sprite (OAM entry 116+n), 8 px left of the first digit
  ldr  r0,[sp,#12]
  ldr  r1,=0x{FIFTH:x}
  ldrb r3,[r1,r0]
  cmp  r3,#0
  beq  nofifth
  adds r1,r0,#0
  adds r1,#116
  lsls r1,r1,#3
  ldr  r2,[sp,#28]
  adds r1,r1,r2
  adds r2,r4,#12
  cmp  r2,#46
  ble  iok
  movs r2,#46
iok:
  ldr  r0,=0x081322bd
  ldrb r0,[r0,r2]
  ldr  r2,[sp,#20]
  adds r0,r0,r2
  ldr  r2,[sp,#16]
  subs r2,#40               @ (x0 + 32) - 40 = x0 - 8
  bl   emit
nofifth:
  ldr  r0,[sp,#12]
  ldr  r1,=0x13f6c
  adds r1,r7,r1
  ldrb r2,[r1,r0]
  adds r2,#1
  strb r2,[r1,r0]
  cmp  r2,#0x30
  bne  nnext
  ldr  r1,=0x13ef3
  adds r1,r7,r1
  movs r2,#0
  strb r2,[r1,r0]
nnext:
  ldr  r0,[sp,#12]
  adds r0,#1
  str  r0,[sp,#12]
  cmp  r0,#12
  bge  after
  b    nloop
after:
  movs r1,#0
  ldr  r2,=0x13ef3
  adds r2,r7,r2
chk:
  ldrb r0,[r2,r1]
  cmp  r0,#0
  bne  out
  adds r1,#1
  cmp  r1,#11
  ble  chk
  bl   clear
  movs r0,#0
  ldr  r1,=0xea12
  strb r0,[r7,r1]
out:
  add  sp,#32
  pop  {{r4,r5,r6,r7}}
  pop  {{r0}}
  bx   r0
.ltorg
clear:                        @ clears OAM entries 8..55 and 116..127; caller's [sp]=0x200 fill word, caller's [sp+28]=OAM base
  push {{lr}}
  ldr  r1,[sp,#32]
  adds r1,#0x40
  add  r0,sp,#4
  ldr  r2,=0x01000060
  ldr  r3,=0x08101dd5
  bl   thunk3
  ldr  r1,[sp,#32]
  ldr  r2,=0x3a0
  adds r1,r1,r2
  add  r0,sp,#4
  ldr  r2,=0x01000018
  ldr  r3,=0x08101dd5
  bl   thunk3
  pop  {{r0}}
  bx   r0
thunk3:
  bx   r3
emit:                         @ r0=y r1=OAM entry r2=x r3=tile byte (0xff=blank) ; r6 = act | flag<<8
  strb r0,[r1]
  ldr  r0,=0x1ff
  ands r2,r0
  ldrh r0,[r1,#2]
  lsrs r0,r0,#9
  lsls r0,r0,#9
  orrs r0,r2
  strh r0,[r1,#2]
  ldrh r2,[r1,#4]
  cmp  r3,#0xff
  bne  e1
  ldr  r0,=0x3ff
  orrs r2,r0
  b    e2
e1:
  ldr  r0,=0x3c8
  adds r3,r3,r0
  lsrs r0,r2,#10
  lsls r2,r0,#10
  lsls r3,r3,#22
  lsrs r3,r3,#22
  orrs r2,r3
e2:
  strh r2,[r1,#4]
  ldrb r0,[r1,#5]
  movs r2,#3
  ands r0,r2
  lsrs r2,r6,#8
  cmp  r2,#0x35
  bne  e3
  movs r2,#0xc0
  b    e4
e3:
  movs r2,#0xd0
e4:
  orrs r0,r2
  strb r0,[r1,#5]
  ldrb r0,[r1,#1]
  movs r2,#3
  bics r0,r2
  strb r0,[r1,#1]
  bx   lr
.ltorg
""")
print('hp2 %x dig %x miss %x render %x end %x' % (hp2, dig, miss, render, cur))
assert cur < BASE + 0x400

# ---------------------------------------------------------------- hook the vanilla code
# 1) HP apply literal
P(0xE8B88, bytes.fromhex('39b07008'), struct.pack('<I', (0x08000000 + hp2) | 1))
# 2) digit routine epilogue: pop{r3}; mov r8,r3; pop{r4,r5,r6}; pop{r0}; bx r0; (pad)
P(0x772F0, bytes.fromhex('08bc9846 70bc 01bc 0047 0000'.replace(' ', '')),
  bytes.fromhex('0148 0047 c046 c046') + struct.pack('<I', (0x08000000 + dig) | 1))
# 3) miss popup tiles
P(0x775B4, bytes.fromhex('8900'), bytes.fromhex('094b 1847'))
P(0x775DC, bytes.fromhex('0b3f0100'), struct.pack('<I', (0x08000000 + miss) | 1))
# 4) renderer
P(0x871D8, bytes.fromhex('f0b5'), bytes.fromhex('0149 0847 c046 c046'))
rom[0x871E0:0x871E4] = struct.pack('<I', (0x08000000 + render) | 1)
open(OUT, 'wb').write(rom)
print('wrote', OUT)
