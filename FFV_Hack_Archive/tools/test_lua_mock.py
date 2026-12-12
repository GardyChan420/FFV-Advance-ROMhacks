import sys,struct
from lupa.lua54 import LuaRuntime
lua_path,rom_path,dump_path=sys.argv[1:4]
rom=open(rom_path,'rb').read()
ram={}
for l in open(dump_path):
    if l.startswith('DUMP'):
        a=int(l.split()[1].rstrip(':'),16); 
        for i,x in enumerate(l.split(':')[1].split()): ram[a+i]=int(x,16)
writes=[]
def rd(a,n):
    if 0x08000000<=a<0x0A000000: return int.from_bytes(rom[a-0x08000000:a-0x08000000+n],'little')
    return int.from_bytes(bytes(ram.get(a+i,0) for i in range(n)),'little')
def wr(a,n,v):
    writes.append((a,n,v&((1<<(8*n))-1)))
    for i in range(n): ram[a+i]=(v>>(8*i))&255
L=LuaRuntime(unpack_returned_tuples=True)
state={'frame':0,'keys':0,'cb':None,'log':[]}
class Emu:
    def read8(s,a): return rd(a,1)
    def read16(s,a): return rd(a,2)
    def read32(s,a): return rd(a,4)
    def write8(s,a,v): wr(a,1,v)
    def write16(s,a,v): wr(a,2,v)
    def write32(s,a,v): wr(a,4,v)
    def currentFrame(s): return state['frame']
    def getKeys(s): return state['keys']
class Callbacks:
    def add(s,name,fn): state['cb']=fn
class Console:
    def log(s,m): state['log'].append(m); print('LOG:',m)
g=L.globals()
g.emu=Emu(); g.callbacks=Callbacks(); g.console=Console()
g.C=L.eval("{GBA_KEY={A=0,B=1,SELECT=2,START=3,RIGHT=4,LEFT=5,UP=6,DOWN=7,R=8,L=9}}")
L.execute(open(lua_path).read())
def frames(n,keys=0):
    for _ in range(n):
        state['frame']+=1; state['keys']=keys; state['cb']()
BEFORE=dict(ram)
frames(1)                       # frame 1: not a multiple of 30 -> nothing
print('writes after frame 1:',len(writes))
frames(29)                      # frame 30 -> auto apply
print('writes after auto-apply:',len(writes))
w1=list(writes)
frames(40)                      # must not re-apply
print('re-applied without hotkey?',len(writes)!=len(w1))
# hotkey L+R+Select
sel=(1<<9)|(1<<8)|(1<<2); frames(1,sel); frames(1,0)
print('writes after L+R+Select:',len(writes)-len(w1))
# stat lock
st=(1<<9)|(1<<8)|(1<<3); n0=len(writes); frames(1,st); frames(1,0); frames(30)
print('stat lock writes:',len(writes)-n0)
base=0x0200dabc
for s in range(4):
    p=base+s*0x64
    print('slot',s,'lvl',rd(p+2,1),'exp',rd(p+4,4),'hp',rd(p+8,2),rd(p+0xa,2),'mp',rd(p+0xc,2),rd(p+0xe,2),'stats',[rd(p+0x2e+i,1) for i in range(4)],[rd(p+0x32+i,1) for i in range(4)])
# job levels
req=[rom[0x14B1FC+k] for k in range(24)]
bad=0
for s in range(4):
    for k in range(24):
        v=rd(base+0x4c4+s*0x34+k*2,2)
        if (v>>12)<req[k]: bad+=1
print('jobs below mastery requirement after run:',bad,' req table:',req)
open(sys.argv[4],'w').write(''.join('w%d %08x %x\n'%(8 if n==1 else 32 if n==4 else 16,a,v) for a,n,v in w1))
