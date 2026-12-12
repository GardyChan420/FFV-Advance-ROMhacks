# EXP curve math for the Lv255 hack.
# usage: exp_curve.py [vanilla.gba]      (if given, verifies the formula against the ROM table at 0x145A28)
#
#   f(L) = total EXP required to level up at Level L = sum_{n=1..L} floor(0.41*n^3 + 10*n)
#          (exact for the 99 ROM entries L=0..98: table[L] at 0x08145A28 + 8*L, first dword)
#   g(L) = floor(k * f(L))          k = 1/44
import sys, struct
from fractions import Fraction as F
def e(n): return (41*n**3 + 1000*n)//100
def table(N):
    f=[0]*(N+1)
    for n in range(1,N+1): f[n]=f[n-1]+e(n)
    return f
f=table(1000)
K=F(1,44)
g=[ (K*f[L]).numerator//(K*f[L]).denominator for L in range(1001)]
if __name__=='__main__':
    if len(sys.argv)>1:
        b=open(sys.argv[1],'rb').read()
        T=[struct.unpack_from('<I',b,0x145a28+8*i)[0] for i in range(99)]
        print('formula matches ROM table:', T==f[:99])
    print('k window: g(254)>900000 and g(255)<1e7 ->', float(F(900000)/f[254]), float(F(10**7)/f[255]))
    print('k=%s: g(254)=%d g(255)=%d'%(K,g[254],g[255]))
    print('first 12 g:',g[1:13]); print('g(20),g(50),g(99):',g[20],g[50],g[99])
    assert g[255]<10**7 and g[254]>900000 and all(g[i]<=g[i+1] for i in range(255))
