# FFV Advance (USA) text pack reader.  usage: ffv_text.py <rom.gba> [first_id_hex last_id_hex]
# TEXT pack header at 0x36DD58; u32 offset table at 0x36DD64 (entry n = start of string n, entry n+1 = end),
# offsets are relative to 0x36DD54; strings end with 0x0D.  Single-byte codes; 0x00 = space.
import struct, sys
BASE, TAB = 0x36DD54, 0x36DD64
LOW = {1:'e',2:'t',3:'a',4:'o',5:'n',6:'s',7:'r',8:'i',9:'h',0xa:'l',0xb:'.',0xc:'d',0xe:'u',0xf:'m',0x10:'g',
       0x11:'y',0x12:'c',0x13:'w',0x14:'f',0x15:'p',0x17:'b',0x19:'k',0x1a:"'",0x1c:'v',0x34:'z',0x35:'j',0x36:'q'}
UP = {0x1d:'T',0x1e:'I',0x1f:'S',0x20:'C',0x21:'G',0x22:'W',0x24:'F',0x25:'L',0x27:'B',0x28:'P',0x29:'M',0x2a:'K',
      0x2b:'H',0x2c:'A',0x2d:'D',0x2e:'E',0x2f:'R',0x30:'x',0x31:'O',0x33:'N'}
CH = {0:' ', **LOW, **UP}
def entry(d, i): return struct.unpack_from('<I', d, TAB + 4*i)[0]
def raw(d, i): return d[BASE+entry(d, i):BASE+entry(d, i+1)]
def dec(b): return ''.join(CH.get(c, '<%02x>' % c) for c in b if c != 0x0d)
if __name__ == '__main__':
    d = open(sys.argv[1], 'rb').read()
    a, b = (int(sys.argv[2], 16), int(sys.argv[3], 16)) if len(sys.argv) > 3 else (0x11e0, 0x12e3)
    for i in range(a, b):
        print('%04x ptr@%06x str@%06x  %s' % (i, TAB+4*i, BASE+entry(d, i), dec(raw(d, i))))
