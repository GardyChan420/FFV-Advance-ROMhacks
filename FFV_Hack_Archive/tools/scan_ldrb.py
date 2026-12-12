# usage: scan_ldrb.py <rom.gba> <start hex> <end hex> <imm hex,imm hex,...>   list Thumb ldrb/strb with those immediate offsets (0..0x1F)
import sys
rom=open(sys.argv[1],'rb').read()
off=int(sys.argv[2],16); end=int(sys.argv[3],16)
want=[int(x,16) for x in sys.argv[4].split(',')]
# thumb ldrb/strb imm: 0111 L imm5 Rn Rd ; 0x7800 ldrb, 0x7000 strb
for a in range(off,end,2):
    h=rom[a]|rom[a+1]<<8
    if (h&0xF000)==0x7000:
        imm=(h>>6)&31
        if imm in want:
            print(hex(a),'ldrb' if h&0x800 else 'strb','r%d,[r%d,#0x%x]'%(h&7,(h>>3)&7,imm))
