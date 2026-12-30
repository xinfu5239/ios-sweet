import sys,struct,bisect,collections
from cmpk import K
A,B=K(sys.argv[1]),K(sys.argv[2]); skip=set(sys.argv[3].split(',')) if len(sys.argv)>3 else set()
na,nb=set(A.syms),set(B.syms); print('only A not profile:',[s for s in na-nb if 'llvm' not in s and 'lprof' not in s])
def s32(v,b): return v-(1<<b) if v>>(b-1)&1 else v
def desc(k,a):
    """describe an address independent of layout"""
    x=k.sect(a)
    if not x:
        for n,va,vs,*_ in k.segs:
            if va<=a<=va+vs and vs: return ('seg',n,a-va if n=='__TEXT' else 'end' if a==va+vs else a-va)
        return ('abs',a)
    if x[1] in('__cstring','__os_log'):
        d=k.d; o=x[4]+a-x[2]; return ('str',d[o:d.index(b'\0',o)])
    i=bisect.bisect_right(k.sa,a)-1; b=k.sa[i]
    return ('sym',tuple(sorted(n for n in k.addr[b])),a-b) if b>=x[2] else ('sec',x[:2],a-x[2])
def same(da,db):
    if da==db: return True
    if da[0]=='sym'==db[0] and da[2]==db[2] and set(da[1])&set(db[1]): return True
    return False
def sameat(a,b):
    if same(desc(A,a),desc(B,b)): return True
    x,y=A.sect(a),B.sect(b)
    if x and y and x[:2]==y[:2] and x[1] in('__const','__cstring','__literal8','__literal16','__text'):
        # unnamed constant / jump table: compare the bytes
        u,v=A.rd(a,16),B.rd(b,16)
        if u and u[:8]==v[:8]: return 'bytes'
    return False
def text(k):
    x=[s for s in k.secs if s[:2]==('__TEXT_EXEC','__text')][0]
    ss=[a for a in k.sa if x[2]<=a<x[2]+x[3]]+[x[2]+x[3]]; w=struct.unpack_from('<%dI'%(x[3]//4),k.d,x[4])
    return x,{n:(ss[i],ss[i+1]) for i in range(len(ss)-1) for n in k.addr[ss[i]] if len(k.syms[n])==1},w
xa,fa,wa=text(A); xb,fb,wb=text(B)
st=collections.Counter(); bad=[]
def run(k,x,w,a,e):
    out=[];page={}
    pc=a
    while pc<e:
        i=w[(pc-x[2])//4]; r=None
        if i&0x7c000000==0x14000000: r=('b',i&0xfc000000,pc+4*s32(i&0x3ffffff,26)); page={}if i>>31 else page
        elif i&0x9f000000==0x90000000:
            t=(pc&~0xfff)+(s32(((i>>5&0x7ffff)<<2)|(i>>29&3),21)<<12); page[i&31]=t; r=('adrp',i&31,None)
        elif i&0x9f000000==0x10000000: r=('ref',i&31,pc+s32(((i>>5&0x7ffff)<<2)|(i>>29&3),21))
        elif i&0xff800000==0x91000000 and (i>>5&31) in page and not i>>22&1: r=('ref',i&31,page[i>>5&31]+(i>>10&0xfff))
        elif i&0x3b000000==0x39000000 and (i>>5&31) in page:
            sz=i>>30; v=i>>26&1
            if v and i>>23&1 and sz==0: sz=4
            r=('mem',i&0xffc003ff,page[i>>5&31]+((i>>10&0xfff)<<sz))
        elif i&0x3b000000==0x18000000: r=('lit',i&0xff00001f,pc+4*s32(i>>5&0x7ffff,19))
        else: r=('i',i,None)
        # kill tracked pages on overwrite / call / end of straight-line code
        if r[0]=='mem' or r[0]=='i':
            st_=(i&0x3b000000==0x39000000 and not i>>22&3) or (i&0x3fc00000==0x3c000000)
            br_=(i&0x7c000000==0x34000000) or (i&0xff000000==0x54000000) or (i&0xff000000==0xd5000000)
            if not st_ and not br_ and not (i>>26&1 and i>>27&1): page.pop(i&31,None)
        elif r[0]=='b' and i>>31:
            pass
        out.append((pc,r)); pc+=4
    return out
for n in sorted(set(fa)&set(fb)):
    a,e=fa[n];b,f=fb[n]
    if n in skip: continue
    p=run(A,xa,wa,a,e);q=run(B,xb,wb,b,f)
    # drop trailing padding
    ok=True;why=None
    m=min(len(p),len(q))
    if len(p)!=len(q):
        t=[r[1][1] for r in (p if len(p)>len(q) else q)[m:]]
        if any(v not in(0xd503201f,0) for v in t): ok=False;why='len %d/%d'%(len(p),len(q))
    if ok:
        for (pa,ra),(pb,rb) in zip(p,q):
            if ra[0]!=rb[0] or ra[1]!=rb[1]: 
                if ra[0]=='i'==rb[0] and (ra[1]^rb[1])&~0x3ffc00==0 and (ra[1]&0xff800000==0x91000000 or ra[1]&0x3b000000==0x39000000): st['~pageoff field, base not tracked']+=1; continue
                ok=False;why='insn +%x %s %s'%(pa-a,ra,rb);break
            if ra[2] is not None and not sameat(ra[2],rb[2]):
                
                x,y=A.sect(ra[2]),B.sect(rb[2])
                if ra[0]!='b' and x and y and x[:2]==y[:2]: st['~unnamed target, same section '+x[1]]+=1; continue
                ok=False;why='target +%x %x %x %s %s'%(pa-a,ra[2],rb[2],desc(A,ra[2]),desc(B,rb[2]));break
    st['same' if ok else 'diff']+=1
    if not ok: bad.append((n,why))
print('functions/labels in __text:',dict(st)); 
for b in bad[:25]: print('  ',b[0],str(b[1])[:260])
# relocated pointers in named data
ra={B_:0 for B_ in ()}
def ptrs(k):
    base=[g for g in k.segs][0][1]; o={}
    for ad,inf in k.relraw:
        a=base+(ad&0xffffffff); v=k.rd(a,8)
        if v is None: st['reloc-unmapped']+=1; continue
        o[a]=struct.unpack('<Q',v)[0]
    return o
pa,pb=ptrs(A),ptrs(B); lo=A.base; hi=A.base+0x2000000
print('relocs mapped',len(pa),len(pb),'targets in image',sum(lo<=v<hi for v in pa.values()),sum(lo<=v<hi for v in pb.values()),st['reloc-unmapped'])
def bysym(k,o):
    r=collections.defaultdict(list)
    for a,v in o.items(): r[desc(k,a)].append(v)
    return r
ba,bb=bysym(A,pa),bysym(B,pb); c=collections.Counter(); ex=[]
for d in ba:
    if d not in bb: c['slot only in A']+=1; ex.append(('A',d)); continue
    c['ptr same' if same(desc(A,ba[d][0]),desc(B,bb[d][0])) else 'ptr differ']+=1
    if not same(desc(A,ba[d][0]),desc(B,bb[d][0])): ex.append((d,desc(A,ba[d][0]),desc(B,bb[d][0])))
print(dict(c),'slot only in B',sum(d not in ba for d in bb)); print('\n'.join(str(e)[:300] for e in ex[:14]))
