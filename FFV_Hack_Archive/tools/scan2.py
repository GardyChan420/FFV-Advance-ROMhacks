import struct
# usage: scan2.py <rom.gba>
import sys
rom=open(sys.argv[1],'rb').read()
H=lambda a:struct.unpack_from('<H',rom,a)[0]
hits=[]
for a in range(0x1000,0x100000,2):
    h=H(a)
    dbl = (h>>11==0 and (h>>6)&31==1) or (h>>9==0x0C and ((h>>3)&7)==(h&7)==((h>>6)&7))  # lsls#1 or adds rd,rn,rn
    if not dbl: continue
    rd=h&7
    for k in range(1,9):
        g=H(a+2*k)
        if g==(0x3003|(rd<<8)) or (g>>9==0x0E and (g>>6)&7==3 and (g&7)==rd) :
            hits.append(a);break
print(len(hits),[hex(x) for x in hits])
