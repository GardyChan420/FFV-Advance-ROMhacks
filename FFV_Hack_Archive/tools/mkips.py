# usage: mkips.py <base.gba> <patched.gba> <out.ips>   (simple IPS writer; merges nearby changes)
import sys
a=open(sys.argv[1],'rb').read(); b=open(sys.argv[2],'rb').read(); assert len(a)==len(b)
ch=[i for i in range(len(a)) if a[i]!=b[i]]; recs=[]; i=0
while i<len(ch):
    s=e=ch[i]
    while i+1<len(ch) and ch[i+1]-e<=8: i+=1; e=ch[i]
    i+=1; recs.append((s,e+1))
out=bytearray(b'PATCH')
for s,e in recs:
    for o in range(s,e,0xFFFF):
        n=min(0xFFFF,e-o); assert o!=0x454F46
        out+=o.to_bytes(3,'big')+n.to_bytes(2,'big')+b[o:o+n]
out+=b'EOF'; open(sys.argv[3],'wb').write(out); print(len(recs),'regions,',len(out),'bytes')
