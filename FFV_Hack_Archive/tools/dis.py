import sys,struct
from capstone import *
rom=open(sys.argv[1],'rb').read(); s=int(sys.argv[2],16); e=int(sys.argv[3],16)
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB); md.skipdata=True
for i in md.disasm(rom[s:e],0x08000000+s):
    a=i.address-0x08000000; x=''
    if i.mnemonic=='ldr' and 'pc' in i.op_str:
        off=int(i.op_str.split('#')[1].rstrip(']'),16); la=((a+4)&~3)+off
        x='  ; =%08x'%struct.unpack('<I',rom[la:la+4])[0]
    if i.mnemonic=='.byte': continue
    print('%x %s %s%s'%(a,i.mnemonic,i.op_str,x))
