import sys,random,struct
from unicorn import *
from unicorn.arm_const import *
vanilla=open(sys.argv[1],'rb').read(); new=open(sys.argv[2],'rb').read()
CTX=0x0200F98C; OAM=0x03000000; STACK=0x03007000; SENT=0x08fff000
def mk(rom):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    uc.mem_map(0x08000000,0x01000000); uc.mem_write(0x08000000,rom[:0x01000000])
    uc.mem_map(0x02000000,0x40000); uc.mem_map(0x03000000,0x8000)
    def fill(uc,addr,size,ud):
        if addr==0x08101dd4:
            src,dst,ctrl=uc.reg_read(UC_ARM_REG_R0),uc.reg_read(UC_ARM_REG_R1),uc.reg_read(UC_ARM_REG_R2)
            assert ctrl>>24&1 and not ctrl>>26&1 or ctrl>>24&1
            n=ctrl&0x1fffff; v=bytes(uc.mem_read(src,4))
            uc.mem_write(dst,v*n)
            uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,fill,begin=0x08101dd4,end=0x08101dd4)
    return uc
def run(uc,entry,args):
    for i,a in enumerate(args): uc.reg_write(UC_ARM_REG_R0+i,a)
    uc.reg_write(UC_ARM_REG_SP,STACK); uc.reg_write(UC_ARM_REG_LR,SENT|1)
    for r in (UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7): uc.reg_write(r,0x11111111)
    try: uc.emu_start(0x08000000+entry|1,SENT,count=200000)
    except UcError as e: print('ERR',e,hex(uc.reg_read(UC_ARM_REG_PC)),[hex(uc.reg_read(r)) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_LR)]); raise
    assert uc.reg_read(UC_ARM_REG_PC)==SENT, hex(uc.reg_read(UC_ARM_REG_PC))
    return [uc.reg_read(r) for r in (UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7)]
def setup(uc,seed,fifth=False):
    r=random.Random(seed)
    uc.mem_write(CTX,bytes(0x1c000))
    uc.mem_write(OAM,bytes(r.getrandbits(8) for _ in range(1024)))
    uc.mem_write(CTX+0x9cc,struct.pack('<I',OAM))
    uc.mem_write(CTX+0xea12,bytes([r.choice([0,1,1,1,2])]))
    for n in range(12):
        act=r.choice([0,0,1,1,0x81,3,0x80|1,0x41]) ; uc.mem_write(CTX+0x13ef3+n,bytes([act]))
        uc.mem_write(CTX+0x13eff+n,bytes([r.choice([0x31,0x35])]))
        uc.mem_write(CTX+0x13f6c+n,bytes([r.choice([0,1,5,20,35,36,37,47,0x2f,0x2e])]))
        uc.mem_write(CTX+0x13f3c+2*n,struct.pack('<h',r.randint(-20,240)))
        uc.mem_write(CTX+0x13f54+2*n,bytes([r.randint(0,255)]))
        uc.mem_write(CTX+0x13f0b+4*n,bytes(r.choice([0xff,*range(2,12)]) for _ in range(4)))
def snap(uc):
    return (bytes(uc.mem_read(OAM,1024)),bytes(uc.mem_read(CTX+0x13ef3,0x80)),bytes(uc.mem_read(CTX+0xea12,1)))
ok=bad=0
for seed in range(400):
    a=mk(vanilla); b=mk(new)
    setup(a,seed); setup(b,seed)
    ra=run(a,0x871d8,[CTX]); rb=run(b,0x871d8,[CTX])
    sa,sb=snap(a),snap(b)
    ea=sa[2][0]
    tail_ok = True
    if ea!=0: tail_ok = sb[0][116*8:]==bytes([0,2,0,0,0,2,0,0])*12
    else: tail_ok = sb[0][116*8:]==sa[0][116*8:]
    if sa[0][:116*8]==sb[0][:116*8] and sa[1:]==sb[1:] and ra==rb and tail_ok: ok+=1
    else:
        bad+=1
        if bad<4:
            for k,(x,y) in enumerate(zip(sa[0],sb[0])):
                if x!=y: print('seed',seed,'OAM byte',k//8,k%8,hex(x),hex(y)); break
            print(' regs',[hex(v) for v in ra],[hex(v) for v in rb], 'state same:',sa[1:]==sb[1:])
print('renderer: identical',ok,'/',ok+bad)
# miss-tile routine (0x775b4)
ok=bad=0
for seed in range(200):
    a=mk(vanilla); b=mk(new); r=random.Random(seed); slot=r.randint(0,11)
    for u in (a,b): u.mem_write(CTX,bytes(0x1c000)); u.mem_write(CTX+0x13f0b,bytes(r.getrandbits(8) for _ in range(0x30)) if False else bytes([0x55]*0x30))
    ra=run(a,0x775b4,[CTX,slot]); rb=run(b,0x775b4,[CTX,slot])
    ta=bytes(a.mem_read(CTX+0x13f0b,0x30)); tb=bytes(b.mem_read(CTX+0x13f0b,0x30))
    ok+= (ta==tb and ra==rb); bad+= not(ta==tb and ra==rb)
print('miss tiles: identical',ok,'/',ok+bad)

# ---- fifth sprite check
FIFTH=0x0202AFC0
Ytab=vanilla[0x1322bd:0x1322bd+64]
ok=bad=0
for seed in range(400):
    a=mk(vanilla); b=mk(new); setup(a,seed); setup(b,seed)
    r=random.Random(seed+9999); fifth=[r.choice([0,0,3,5,11]) for _ in range(12)]
    b.mem_write(FIFTH,bytes(fifth))
    ea=a.mem_read(CTX+0xea12,1)[0]
    # snapshot inputs before the run
    inp={n:(b.mem_read(CTX+0x13ef3+n,1)[0],b.mem_read(CTX+0x13eff+n,1)[0],b.mem_read(CTX+0x13f6c+n,1)[0],
            struct.unpack('<h',bytes(b.mem_read(CTX+0x13f3c+2*n,2)))[0],b.mem_read(CTX+0x13f54+2*n,1)[0]) for n in range(12)}
    run(a,0x871d8,[CTX]); run(b,0x871d8,[CTX])
    sa,sb=snap(a),snap(b)
    good = sa[0][:116*8]==sb[0][:116*8]
    for n in range(12):
        e=sb[0][(116+n)*8:(116+n)*8+8]
        act,flag,f,x,yb=inp[n]
        if ea and act and fifth[n]:
            f4=min(f,0x24); idx=min(f4+12,46)
            y=(Ytab[idx]+yb)&255
            a0,a1,a2=struct.unpack('<HHH',e[:6])
            exp0=(0x0200&0)|y   # attr0: y, enabled, 8x8 square
            good &= (a0==y) and ((a1&0x1ff)==((x-8)&0x1ff)) and ((a2&0x3ff)==(0x3c8+fifth[n])&0x3ff) and ((a2>>12)==(0xc if flag==0x35 else 0xd)) and ((a2>>10)&3==0) and (a1>>9)==0
        else:
            good &= e==bytes([0,2,0,0,0,2,0,0])  if ea else True
    ok+=good; bad+=not good
print('fifth sprite entries correct:',ok,'/',ok+bad)
