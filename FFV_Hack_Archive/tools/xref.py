import struct,sys
# usage: xref.py <rom.gba> <literal FILE OFFSET hex> [...]   (offset of the literal word, not its GBA address)
rom=open(sys.argv[1],'rb').read()
lits=set(int(x,16) for x in sys.argv[2:])
refs={}
for a in range(0,0x110000,2):
    h=struct.unpack_from('<H',rom,a)[0]
    if h>>11==9:
        t=((a+4)&~3)+(h&0xff)*4
        if t in lits: refs.setdefault(t,[]).append((hex(a),h>>8&7))
for t in sorted(refs): print(hex(t),refs[t])
