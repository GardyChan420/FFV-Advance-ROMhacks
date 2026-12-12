# usage: literal_users.py <rom.gba> <literal FILE OFFSET hex> [...]   for each literal word, find the ldr rN,[pc,#imm] that loads it and disassemble the code after it
import sys,struct
from capstone import *
rom=open(sys.argv[1],'rb').read()
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
for ls in sys.argv[2:]:
    lit=int(ls,16)
    # find ldr rd,[pc,#imm] whose target==lit
    for a in range(max(0,lit-0x400),lit,2):
        h=rom[a]|rom[a+1]<<8
        if (h&0xF800)==0x4800:
            t=((a+4)&~3)+((h&0xFF)<<2)
            if t==lit:
                print('=== lit %x loaded at %x (r%d)'%(lit,a,(h>>8)&7))
                for i in md.disasm(rom[a-8:a+44],0x08000000+a-8):
                    print('  %x %s %s'%(i.address-0x08000000,i.mnemonic,i.op_str))
