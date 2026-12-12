import struct,re,sys
from unicorn import *
from unicorn.arm_const import *
dump={}
for l in open(sys.argv[2] if len(sys.argv)>2 else 'emu/dump.txt'):
    m=re.match(r'DUMP ([0-9a-f]+):(.*)',l)
    dump[int(m.group(1),16)]=bytes(int(x,16) for x in m.group(2).split())
rom=open(sys.argv[1],'rb').read()
BASE=0x0200dabc
def run(idx,job=None,slot2=None):
    mu=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    mu.mem_map(0x08000000,0x800000); mu.mem_write(0x08000000,rom)
    mu.mem_map(0x02000000,0x40000); mu.mem_map(0x03000000,0x8000)
    for s in range(4):
        mu.mem_write(BASE+s*0x64,dump[BASE+s*0x64])
        mu.mem_write(BASE+0x4c4+s*0x34,dump[BASE+0x4c4+s*0x34])
    P=BASE+idx*0x64
    if job is not None: mu.mem_write(P+1,bytes([job]))
    if slot2 is not None: mu.mem_write(P+0x22,bytes([slot2]))
    CTX=0x02020000
    mu.mem_write(CTX,bytes([idx])); mu.mem_write(CTX+4,struct.pack('<I',P))
    sp=0x03007000-20
    mu.mem_write(sp,struct.pack('<5I',CTX,0,0,0,0x03000101)); mu.mem_write(0x03000100,b'\xfe\xe7')
    for r,v in {UC_ARM_REG_SP:sp,UC_ARM_REG_R4:CTX,UC_ARM_REG_R5:0,UC_ARM_REG_R6:0,UC_ARM_REG_R7:0,UC_ARM_REG_LR:0x03000101}.items(): mu.reg_write(r,v)
    mu.emu_start(0x080feb74|1,0x03000100,count=100000)
    return tuple(mu.mem_read(P+0x2e,4))
names=['Bartz','Lenna','Galuf','Faris']
print('slot chars (id&7):',[dump[BASE+s*0x64][0]&7 for s in range(4)],' commands:',[list(dump[BASE+s*0x64][0x20:0x24]) for s in range(4)])
for idx in range(4):
    print(names[idx],'as saved (Blue Mage + Barehanded):',run(idx),' stored in save:',tuple(dump[BASE+idx*0x64][0x2e:0x32]))
    print('   Blue Mage, no Barehanded:',run(idx,slot2=0), '| Freelancer+Barehanded:',run(idx,job=24,slot2=0x90),'| Freelancer, none:',run(idx,job=24,slot2=0))
