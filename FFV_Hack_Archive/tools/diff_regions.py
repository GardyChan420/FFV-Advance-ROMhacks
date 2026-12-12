# usage: diff_regions.py <parent.gba> <child.gba>   -> prints changed byte regions (merged when <= 8 bytes apart) as "start end length"
import sys
a = open(sys.argv[1], 'rb').read(); b = open(sys.argv[2], 'rb').read(); assert len(a) == len(b)
ch = [i for i in range(len(a)) if a[i] != b[i]]; i = 0
while i < len(ch):
    s = e = ch[i]
    while i + 1 < len(ch) and ch[i + 1] - e <= 8: i += 1; e = ch[i]
    i += 1; print('0x%06X 0x%06X %d' % (s, e + 1, e + 1 - s))
