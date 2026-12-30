#!/usr/bin/env python3
"""Compare two SWEET kernels: segments, sections, symbols, code with addresses masked, data, relocations."""
import struct,sys,bisect,collections
class K:
    def __init__(s,p):
        s.d=d=open(p,'rb').read(); n=struct.unpack_from('<I',d,16)[0]; o=32
        s.segs=[];s.secs=[];s.cmds=[]
        for _ in range(n):
            c,z=struct.unpack_from('<II',d,o); s.cmds.append(c)
            if c==0x19:
                nm=d[o+8:o+24].rstrip(b'\0').decode(); va,vs,fo,fs,mp,ip,ns,fl=struct.unpack_from('<QQQQIIII',d,o+24)
                s.segs.append((nm,va,vs,fo,fs,mp,ip,fl))
                for i in range(ns):
                    q=o+72+80*i; a,sz=struct.unpack_from('<QQ',d,q+32); off,al,ro,nr,f=struct.unpack_from('<IIIII',d,q+48)
                    s.secs.append((d[q+16:q+32].rstrip(b'\0').decode(),d[q:q+16].rstrip(b'\0').decode(),a,sz,off,al,f))
            elif c==2: s.sym=struct.unpack_from('<IIII',d,o+8)
            elif c==0xb: s.dy=struct.unpack_from('<18I',d,o+8)
            elif c==5: s.pc=struct.unpack_from('<Q',d,o+16+32*8)[0]
            o+=z
        so,ns,st,_=s.sym; s.syms={}; s.addr=collections.defaultdict(list)
        for i in range(ns):
            x,t,sc,de,v=struct.unpack_from('<IBBHQ',d,so+16*i)
            if t&0xe0 or (t&0xe)!=0xe: continue
            nm=d[st+x:d.index(b'\0',st+x)].decode(); s.syms.setdefault(nm,[]).append(v); s.addr[v].append(nm)
        s.rel=set(); lo,nl=s.dy[16],s.dy[17]
        s.relraw=[struct.unpack_from('<iI',d,lo+8*i) for i in range(nl)]
        s.base=min(g[1] for g in s.segs if g[2] and g[0]!='__PRELINK_TEXT')
        s.sa=sorted(s.addr)
    def sect(s,a):
        for x in s.secs:
            if x[2]<=a<x[2]+x[3]: return x
    def rd(s,a,n):
        x=s.sect(a)
        if not x or (x[6]&0xff)==1: return None
        return s.d[x[4]+a-x[2]:x[4]+a-x[2]+n]
if __name__=='__main__':
    A,B=K(sys.argv[1]),K(sys.argv[2])
    sa={(x[0],x[1]):x for x in A.secs}; sb={(x[0],x[1]):x for x in B.secs}
    print('segment order same:',[x[0] for x in A.segs]==[x[0] for x in B.segs]); 
    if [x[0] for x in A.segs]!=[x[0] for x in B.segs]: print([x[0] for x in A.segs]);print([x[0] for x in B.segs])
    ga={g[0]:g for g in A.segs}
    for g in B.segs:
        h=ga.get(g[0])
        if not h: print('seg only in B',g); continue
        if (h[1],h[2],h[5],h[6],h[7])!=(g[1],g[2],g[5],g[6],g[7]): print('seg %s va %x/%x size %x/%x prot %x,%x/%x,%x fl %x/%x'%(g[0],h[1],g[1],h[2],g[2],h[5],h[6],g[5],g[6],h[7],g[7]))
    for k in list(sa)+[k for k in sb if k not in sa]:
        a,b=sa.get(k),sb.get(k)
        if not a or not b: print('section only in','A' if a else 'B',k,(a or b)[3]); continue
        if a[3]!=b[3] or a[5]!=b[5] or a[6]!=b[6]: print('sect',k,'size %x/%x align %d/%d flags %x/%x'%(a[3],b[3],a[5],b[5],a[6],b[6]))
    na,nb=set(A.syms),set(B.syms); print('symbols',len(na),len(nb),'only A',sorted(na-nb)[:25],len(na-nb),'only B',sorted(nb-na)[:25],len(nb-na))
    print('relocs',len(A.relraw),len(B.relraw),'types',collections.Counter(r[1]>>24 for r in A.relraw),collections.Counter(r[1]>>24 for r in B.relraw))
    print('entry',A.addr.get(A.pc),B.addr.get(B.pc),'cmds',[hex(c) for c in A.cmds if c!=0x19],[hex(c) for c in B.cmds if c!=0x19])
