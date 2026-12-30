#!/usr/bin/env python3
"""Fail if a kernel has instructions the phone's ARMv8.2 cores (Cortex-A77/A55) lack.
usage: isascan.py KERNEL [CI_KERNEL]  - with a CI kernel, only words in functions the CI kernel does not have count"""
import sys,subprocess,re,collections
def scan(p):
    t=subprocess.run(['llvm-objdump','-d','--mattr=+all',p],capture_output=True,text=True).stdout
    allw=[]; f='?'
    base=subprocess.run(['llvm-objdump','-d','--mcpu=generic','--mattr=+v8.2a,+crypto,+aes,+sha2,+fullfp16,+dotprod',p],capture_output=True,text=True).stdout
    for l in base.splitlines():
        m=re.match(r'^\S+ <(.+)>:$',l)
        if m: f=m.group(1); continue
        if '<unknown>' in l:
            w=l.split(':',1)[1].split()[0]; allw.append((f,w))
    names={}
    for l in t.splitlines():
        q=l.split(':',1)
        if len(q)==2:
            z=q[1].split()
            if len(z)>1 and re.fullmatch('[0-9a-f]{8}',z[0]): names[z[0]]=z[1]
    return collections.Counter((f,names.get(w,'?')) for f,w in allw if names.get(w,'<unknown>')!='<unknown>')
a=scan(sys.argv[1]); b=scan(sys.argv[2]) if len(sys.argv)>2 else {}
print('beyond v8.2:',sum(a.values()),'; in CI kernel:',sum(b.values()) if b else '-')
print('by instruction',collections.Counter(n for (f,n),c in a.items() for _ in range(c)).most_common(12))
new={k:v for k,v in a.items() if b and k not in b}
print('not in the CI kernel:',new); sys.exit(1 if (new if b else a) else 0)
