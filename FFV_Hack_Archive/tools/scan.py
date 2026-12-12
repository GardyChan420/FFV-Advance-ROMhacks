import struct,sys
# usage: scan.py <rom.gba>
rom=open(sys.argv[1],'rb').read()
# find: lsls rd,rm,#1 (0x0040|..) then within 6 halfwords adds rd,#3 (0x3003|rd<<8)
hits=[]
for a in range(0,0x400000,2):
    h=struct.unpack_from('<H',rom,a)[0]
    if h>>11==0 and (h>>6)&31==1:
        rd=h&7
        for k in range(1,5):
            g=struct.unpack_from('<H',rom,a+2*k)[0]
            if g==0x3003|(rd<<8): hits.append(hex(a)); break
print(len(hits)); print(hits[:80])
