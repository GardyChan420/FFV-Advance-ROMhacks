import sys,random,struct
from unicorn import *
from unicorn.arm_const import *
old=open(sys.argv[1],'rb').read(); new=open(sys.argv[2],'rb').read()
CTX=0x0200F98C; TGT=0x02020000; X=0x0202AF00; SLOT=CTX+0x1102c; END=0x080e8ba6
def mk(rom):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    uc.mem_map(0x08000000,0x01000000); uc.mem_write(0x08000000,rom[:0x01000000])
    uc.mem_map(0x02000000,0x40000); uc.mem_map(0x03000000,0x8000)
    def intr(uc,n,ud):
        pc=uc.reg_read(UC_ARM_REG_PC)
        num=struct.unpack('<H',bytes(uc.mem_read(pc-2,2)))[0]&0xff
        assert num==6,num
        a=uc.reg_read(UC_ARM_REG_R0); b=uc.reg_read(UC_ARM_REG_R1)
        a=a-(1<<32) if a>>31 else a; b=b-(1<<32) if b>>31 else b
        q=int(a/b); r=a-q*b
        uc.reg_write(UC_ARM_REG_R0,q&0xffffffff); uc.reg_write(UC_ARM_REG_R1,r&0xffffffff); uc.reg_write(UC_ARM_REG_R3,abs(q))
    uc.hook_add(UC_HOOK_INTR,intr)
    return uc
def go(uc,entry,seed):
    r=random.Random(seed)
    uc.mem_write(CTX,bytes(0x1c000))
    slot=r.choice([r.randint(0,9999),9999,9999,0,r.randint(1,5000)]); hp=r.randint(0,9999)
    W=r.choice([r.randint(0,99999),99999,12345,0]); valid=r.choice([0,1,1,1])
    uc.mem_write(SLOT,struct.pack('<H',slot)); uc.mem_write(TGT+8,struct.pack('<H',hp))
    uc.mem_write(X,struct.pack('<II',W,valid))
    uc.mem_write(CTX+0xf44b,bytes([r.randint(0,3)])); uc.mem_write(CTX+0x10f36,bytes([r.randint(0,9)]))
    sp=0x03007000; uc.reg_write(UC_ARM_REG_SP,sp)
    regs={UC_ARM_REG_R2:SLOT,UC_ARM_REG_R3:TGT,UC_ARM_REG_R4:CTX,UC_ARM_REG_R5:0,UC_ARM_REG_R6:0x66666666,UC_ARM_REG_R7:0x77777777}
    for k,v in regs.items(): uc.reg_write(k,v)
    uc.emu_start(entry|1,END,count=100000)
    out=[struct.unpack('<H',bytes(uc.mem_read(TGT+8,2)))[0],struct.unpack('<I',bytes(uc.mem_read(X+4,4)))[0]]
    out+= [uc.reg_read(k) for k in (UC_ARM_REG_R3,UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_SP)]
    return out,(slot,hp,W,valid)
ok=bad=0
for seed in range(1000):
    a,inp=go(mk(old),0x0870b038,seed); b,_=go(mk(new),0x0870b100,seed)
    if a==b: ok+=1
    else:
        bad+=1
        if bad<4: print('MISMATCH',inp,a,b)
print('HP stub: identical to old stub in',ok,'/',ok+bad)
