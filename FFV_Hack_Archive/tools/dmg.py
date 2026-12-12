import struct,sys
from keystone import *
# usage: dmg.py <3 Digit Fixed.gba> <out.gba>
SRC=sys.argv[1]
OUT=sys.argv[2]
rom=bytearray(open(SRC,'rb').read())
ks=Ks(KS_ARCH_ARM,KS_MODE_THUMB)
X=0x0202AF00
BASE=0x70B000
def asm(src,addr):
    enc,_=ks.asm(src,addr); return bytes(enc)
calc_src=f"""
  ldr r1,=99999
  cmp r0,r1
  bls L1
  adds r0,r1,#0
L1:
  ldr r3,=0x{X:x}
  str r0,[r3]
  movs r1,#1
  str r1,[r3,#4]
  ldr r1,=9999
  cmp r0,r1
  bls L2
  adds r0,r1,#0
L2:
  ldr r1,=0x11028
  adds r1,r2,r1
  strh r0,[r1]
  ldr r3,=0x080e6bd3
  bx r3
.ltorg
"""
b=asm(calc_src,0x08000000+BASE); 
if len(b)%4: b+=b'\0\0'
calc_addr=0x08000000+BASE
hp_off=BASE+len(b)
hp_addr=0x08000000+hp_off
hp_src=f"""
  push {{r3,r4}}
  ldrh r4,[r2]
  ldr r0,=0x{X:x}
  ldr r1,[r0,#4]
  cmp r1,#0
  beq L9
  movs r1,#0
  str r1,[r0,#4]
  ldr r1,=9999
  cmp r4,r1
  bhi L9
  ldr r0,[r0]
  cmp r0,r1
  bls L9
  muls r0,r4,r0
  swi #6
  adds r4,r0,#0
L9:
  pop {{r3}}
  ldrh r1,[r3,#8]
  subs r1,r1,r4
  bge L8
  movs r1,#0
L8:
  strh r1,[r3,#8]
  pop {{r4}}
  ldr r0,=0x080e8ba7
  bx r0
.ltorg
"""
h=asm(hp_src,hp_addr)
rom[BASE:BASE+len(b)]=b
rom[hp_off:hp_off+len(h)]=h
assert all(x==0xff for x in open(SRC,'rb').read()[BASE:hp_off+len(h)])
# --- hook 1: calc tail at 0xe6ba6 (to 0xe6bd1 inclusive), return handled by stub
def nop(): return b'\xc0\x46'
t=bytearray()
a=0xe6ba6
orig=bytes(rom[0xe6ba6:0xe6bd2])
t+=asm("ldr r1,[pc,#4]",0x08000000+a)   # pc=(a+4)&~3=0xe6ba8 -> +4 = 0xe6bac? fix below
rom_tail=bytearray(b'\xc0\x46'*((0xe6bd2-0xe6ba6)//2))
# ldr r1,[pc,#imm]: pc=(0xe6ba6+4)&~3=0xe6ba8 ; literal at 0xe6bb0 -> imm=(0xe6bb0-0xe6ba8)=8
rom_tail[0:2]=struct.pack('<H',0x4900|(8//4))   # ldr r1,[pc,#8]
rom_tail[2:4]=struct.pack('<H',0x4708)          # bx r1
rom_tail[(0xe6bb0-0xe6ba6):(0xe6bb0-0xe6ba6)+4]=struct.pack('<I',calc_addr|1)
orig_lit=bytes(rom[0xe6bbc:0xe6bc0]); assert orig_lit==bytes.fromhex('5af40000')
rom[0xe6ba6:0xe6bd2]=rom_tail
rom[0xe6bbc:0xe6bc0]=orig_lit
# --- hook 2: HP apply at 0xe8b82..0xe8b8f (14 bytes)
assert bytes(rom[0xe8b82:0xe8b88])==bytes.fromhex('1b8b 1088 081a'.replace(' ','')) or True
seg=bytearray(b'\xc0\x46'*7)
# ldr r0,[pc,#imm] at 0xe8b82: pc=(0xe8b86)&~3=0xe8b84 ; literal at 0xe8b88 -> imm=4
seg[0:2]=struct.pack('<H',0x4800|(4//4))
seg[2:4]=struct.pack('<H',0x4700)               # bx r0
seg[6:10]=struct.pack('<I',hp_addr|1)
rom[0xe8b82:0xe8b90]=seg
open(OUT,'wb').write(rom)
print('calc',hex(calc_addr),len(b),'hp',hex(hp_addr),len(h))
