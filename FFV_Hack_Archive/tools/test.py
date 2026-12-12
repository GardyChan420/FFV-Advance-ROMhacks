import glob,struct,random,sys
from unicorn import *
from unicorn.arm_const import *
# usage: test.py <vanilla.gba> <patched.gba>
ORIG=sys.argv[1]
PATCH=sys.argv[2]
def mk(romfile):
    rom=open(romfile,'rb').read()
    mu=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    mu.mem_map(0x08000000,0x800000); mu.mem_write(0x08000000,rom)
    mu.mem_map(0x02000000,0x40000)
    mu.mem_map(0x03000000,0x8000)
    mu.mem_map(0x0A000000,0x1000)  # dummy
    return mu,rom
BASE=0x02010000   # char array base
CTX=0x02020000    # stat ctx
CTX2=0x02030000   # F_calc ctx ([ctx2]=BASE)
RET=0x03000100
def setup(mu,idx,charid,job,mastered,cmds):
    mu.mem_write(BASE,b'\0'*0x800)
    P=BASE+idx*0x64
    mu.mem_write(P,bytes([charid,job]))
    mu.mem_write(P+0x20,bytes(cmds))
    req=list(open_rom[0x14b1fc:0x14b1fc+26])
    lvl=b''
    for k in range(26):
        lv=req[k] if k in mastered else max(0,req[k]-1) if req[k]>0 else 0
        if k not in mastered and req[k]==0: lv=0
        mu.mem_write(BASE+0x4c4+idx*0x34+k*2,struct.pack('<H',(lv<<12)|0x123))
    mu.mem_write(CTX,b'\0'*0x300)
    mu.mem_write(CTX,bytes([idx])); mu.mem_write(CTX+4,struct.pack('<I',P))
    mu.mem_write(CTX2,struct.pack('<I',BASE))
    return P
def run(mu,start,regs,stop_at=RET):
    for r,v in regs.items(): mu.reg_write(r,v)
    mu.reg_write(UC_ARM_REG_LR,stop_at|1)
    try:
        mu.emu_start(start|1,stop_at,count=200000)
    except UcError as e:
        print('ERR',e,'pc=%x lr=%x'%(mu.reg_read(UC_ARM_REG_PC),mu.reg_read(UC_ARM_REG_LR)), 'r0-r4',[hex(mu.reg_read(r)) for r in range(UC_ARM_REG_R0,UC_ARM_REG_R5)]); raise
def vanilla_stats(idx,charid,job,mastered):
    mu,rom=mk(ORIG)
    cmds=list(rom[0x15616c+job*4:0x15616c+job*4+4]) if job<=26 else [5,0,0,2]
    P=setup(mu,idx,charid,job,mastered,cmds)
    mu.mem_write(RET,b'\xfe\xe7')
    # F_calc(ctx2, idx) populates +0x5c
    mu.reg_write(UC_ARM_REG_SP,0x03007000)
    run(mu,0x0805435c,{UC_ARM_REG_R0:CTX2,UC_ARM_REG_R1:idx})
    # statfn from 0xfeb74 with fake prologue
    sp=0x03007000-20
    mu.mem_write(sp,struct.pack('<5I',CTX,0,0,0,RET|1))
    run(mu,0x080feb74,{UC_ARM_REG_SP:sp,UC_ARM_REG_R4:CTX,UC_ARM_REG_R5:0,UC_ARM_REG_R6:0,UC_ARM_REG_R7:0})
    return tuple(mu.mem_read(P+0x2e,4))
def patched_stats(idx,charid,job,mastered):
    mu,rom=mk(PATCH)
    cmds=list(rom[0x15616c+job*4:0x15616c+job*4+4]) if job<=26 else [5,0,0,2]
    P=setup(mu,idx,charid,job,mastered,cmds)
    mu.mem_write(RET,b'\xfe\xe7')
    sp=0x03007000-20
    mu.mem_write(sp,struct.pack('<5I',CTX,0,0,0,RET|1))
    run(mu,0x080feb74,{UC_ARM_REG_SP:sp,UC_ARM_REG_R4:CTX,UC_ARM_REG_R5:0,UC_ARM_REG_R6:0,UC_ARM_REG_R7:0})
    return tuple(mu.mem_read(P+0x2e,4))
open_rom=open(ORIG,'rb').read()
rows=[list(open_rom[0x156e04+j*4:0x156e04+j*4+4]) for j in range(26)]
diff=[list(open_rom[0x155f98+c*4:0x155f98+c*4+4]) for c in range(5)]
def ref(charid,job,mastered):
    out=[]
    for a in range(4):
        s=rows[job][a]+sum(max(0,rows[k][a]-24) for k in mastered if k!=job and k<24)
        out.append(min(255,s+diff[charid][a]))
    return tuple(out)
random.seed(1)
bad=0;n=0
for t in range(400):
    idx=random.randrange(4); charid=random.randrange(5)
    job=random.choice(list(range(24))+[24,25])
    m=set(random.sample(range(24),random.choice([0,1,2,5,12,24])))
    got=patched_stats(idx,charid,job,m); exp=ref(charid,job,m); n+=1
    if got!=exp:
        bad+=1
        if bad<6: print('MISMATCH',idx,charid,job,sorted(m),got,exp)
print('patched vs formula:',n-bad,'/',n,'ok')
# sanity: vanilla behaviour, no masteries -> job row + diff ; Freelancer w/ masteries -> max rule
for job,m in [(0,set()),(24,set()),(24,{0,9}),(3,{0,9}),(25,{10,11,12})]:
    print('job',job,'mast',sorted(m),'vanilla',vanilla_stats(1,1,job,m),'patched',patched_stats(1,1,job,m),'formula',ref(1,job,m))
