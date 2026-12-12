import glob, struct, sys
from keystone import *
# usage: build.py <vanilla.gba> <out.gba>
ROM=sys.argv[1]
OUT=sys.argv[2]
CAP=255
HOOK=0x70AE80            # free 0xFF space (file offset); 0x0870AE80 in memory
ks=Ks(KS_ARCH_ARM,KS_MODE_THUMB)
src=f"""
hook:
  push {{r4,r5,r6,r7,lr}}
  sub  sp,#4
  adds r4,r0,#0            @ r4 = ctx   ([r4]=slot idx, [r4+4]=char struct P)
  ldr  r5,[r4,#4]          @ r5 = P
  ldrb r6,[r5,#1]          @ r6 = current job j
  ldr  r2,=0x2a1
  adds r2,r4,r2            @ r2 = &acc[0]   (vanilla accumulator: ability maxima so far)
  @ ---- acc = max(acc, V_j)  (V_j = job row; Freelancer/Mime rows are 24s) ----
  cmp  r6,#25
  bls  1f
  movs r6,#24              @ clamp bogus job ids to Freelancer row
1:
  ldr  r7,=0x08156e04
  lsls r0,r6,#2
  adds r7,r7,r0            @ r7 = &row[j]
  movs r3,#0
2:
  ldrb r0,[r7,r3]
  ldrb r1,[r2,r3]
  cmp  r0,r1
  bls  3f
  strb r0,[r2,r3]
3:
  adds r3,#1
  cmp  r3,#4
  blt  2b
  @ ---- level-data base for this character: P + 0x4c4 - idx*0x30 ----
  ldrb r0,[r4]
  movs r1,#3
  ands r0,r1
  lsls r1,r0,#4
  lsls r0,r0,#5
  adds r0,r0,r1
  ldr  r1,=0x4c4
  adds r1,r5,r1
  subs r1,r1,r0
  str  r1,[sp]
  movs r3,#0               @ r3 = k
10:
  cmp  r3,r6
  beq  19f                 @ k == j : excluded
  lsls r0,r3,#1
  ldr  r1,[sp]
  ldrh r0,[r1,r0]
  lsrs r0,r0,#12           @ job level
  ldr  r1,=0x0814b1fc
  ldrb r1,[r1,r3]          @ level needed for mastery
  cmp  r1,r0
  bhi  19f                 @ not mastered
  ldr  r7,=0x08156e04
  lsls r0,r3,#2
  adds r7,r7,r0            @ r7 = &row[k]
  movs r5,#0
11:
  ldrb r0,[r7,r5]
  cmp  r0,#24
  bls  18f
  subs r0,#24              @ max(0, V_k - 24)
  ldrb r1,[r2,r5]
  adds r0,r0,r1
  cmp  r0,#{CAP}
  bls  17f
  movs r0,#{CAP}
17:
  strb r0,[r2,r5]
18:
  adds r5,#1
  cmp  r5,#4
  blt  11b
19:
  adds r3,#1
  cmp  r3,#24
  blt  10b
  @ ---- add per-character stat diff (same as vanilla) and write out to P+0x2e.. ----
  ldr  r5,[r4,#4]
  ldrb r0,[r5]
  movs r1,#7
  ands r0,r1
  lsls r0,r0,#2
  ldr  r1,=0x08155f98
  adds r1,r1,r0            @ r1 = &chardiff[char]
  movs r3,#0
20:
  ldrb r0,[r1,r3]
  ldrb r7,[r2,r3]
  adds r0,r0,r7
  cmp  r0,#{CAP}
  bls  21f
  movs r0,#{CAP}
21:
  strb r0,[r2,r3]
  adds r7,r5,r3
  adds r7,#0x2e
  strb r0,[r7]
  adds r3,#1
  cmp  r3,#4
  blt  20b
  add  sp,#4
  pop  {{r4,r5,r6,r7}}
  pop  {{r0}}
  bx   r0
  .ltorg
"""
# keystone local numeric labels aren't supported -> rename
import re
names={}
def conv(s):
    # convert numeric labels to named labels
    out=[];cnt={}
    lines=s.split('\n')
    # first pass: assign unique names to definitions in order
    defs=[]  # (num, idx_line, name)
    res=[]
    uid=0
    for ln in lines:
        m=re.match(r'^(\d+):\s*$',ln)
        if m:
            uid+=1; res.append(('def',m.group(1),f'L{m.group(1)}_{uid}')); continue
        res.append(('line',ln))
    # second pass: resolve references
    final=[]
    for i,r in enumerate(res):
        if r[0]=='def': final.append(r[2]+':'); continue
        ln=r[1]
        m=re.search(r'\b(\d+)([fb])\b\s*(@.*)?$',ln)
        if m:
            num,dirn=m.group(1),m.group(2)
            if dirn=='f':
                tgt=next(x[2] for x in res[i+1:] if x[0]=='def' and x[1]==num)
            else:
                tgt=[x[2] for x in res[:i] if x[0]=='def' and x[1]==num][-1]
            ln=ln[:m.start()]+tgt
        final.append(ln)
    return '\n'.join(final)
src2=conv(src)
base=0x08000000+HOOK
code,_=ks.asm(src2,base)
code=bytes(code)
rom=bytearray(open(ROM,'rb').read())
assert all(b==0xff for b in rom[HOOK:HOOK+len(code)+8]), 'space not free'
rom[HOOK:HOOK+len(code)]=code
# stub at 0xFEBC6
stub_at=0xFEBC6
stub_src=f"""
  adds r0,r4,#0
  ldr  r3,[pc,#8]
  bl   0x8101fb8
  pop  {{r4,r5,r6,r7}}
  pop  {{r0}}
  bx   r0
"""
sc,_=ks.asm(stub_src,0x08000000+stub_at)
sc=bytes(sc)
print('stub len',len(sc),sc.hex())
# literal at 0xFEBD4 (must be 4-aligned): stub is 2+2+4+2+2+2=14 bytes -> ends 0xFEBD4
assert stub_at+len(sc)==0xFEBD4
rom[stub_at:stub_at+len(sc)]=sc
rom[0xFEBD4:0xFEBD8]=struct.pack('<I',base|1)
# neutralise the now-dead remainder of the old tail up to 0xFEC50 (keep its literal pool at 0xFEC54+)
LIVE_LIT=(0xFEBDC,0xFEBE0)   # live literal 0x08155E10 used by the stat-floor code: must survive
assert bytes(rom[LIVE_LIT[0]:LIVE_LIT[1]])==bytes.fromhex('105e1508'), 'live literal moved/changed'
for a in range(0xFEBD8,0xFEC52,2):
    if LIVE_LIT[0]<=a<LIVE_LIT[1]: continue
    rom[a:a+2]=bytes([0xC0,0x46])  # nop (mov r8,r8)
assert bytes(rom[LIVE_LIT[0]:LIVE_LIT[1]])==bytes.fromhex('105e1508')
open(OUT,'wb').write(rom)
print('hook bytes',len(code),'at',hex(HOOK))
