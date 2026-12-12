import glob,struct,sys
from capstone import *
# usage: tdis.py <rom.gba> <start hex> <end hex>
f=sys.argv[1]
d=open(f,'rb').read()
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
s=int(sys.argv[2],16); e=int(sys.argv[3],16)
for i in md.disasm(d[s:e],0x08000000+s):
    a=i.address-0x08000000
    extra=''
    if i.mnemonic=='ldr' and 'pc' in i.op_str:
        off=int(i.op_str.split('#')[1].rstrip(']'),16)
        la=((a+4)&~3)+off
        extra='  ; =%08x'%struct.unpack('<I',d[la:la+4])[0]
    print(hex(a),i.mnemonic,i.op_str,extra)
