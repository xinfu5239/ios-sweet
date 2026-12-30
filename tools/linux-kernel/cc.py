#!/usr/bin/env python3
"""Recompile XNU objects on Linux with the exact flags from the CI log.
usage: cc.py [-o outdir] sweet_sd.o sweet_usb.o ...   (new files: name.o=like.o)"""
import sys,re,os,shlex,subprocess
H=os.environ.get('SWEET_LX','/home/claude/lx'); LOG=H+'/build.log'
cmds={}
def load():
    for l in open(LOG,errors='replace'):
        if 'XcodeDefault.xctoolchain/usr/bin/clang' not in l or ' -c' not in l: continue
        c=l.rstrip('\n').split('\t',2)[-1][29:]
        m=re.search(r'-MF (\S+)\.d',c)
        if m: cmds.setdefault(m.group(1),[]).append(c)
def translate(c):
    a=shlex.split(c); drop=0; out=[]
    i=0
    while i<len(a):
        x=a[i]
        if i==0: x='clang++' if x.endswith('++') else 'clang'
        elif 'MacOSX15.0.sdk' in x and x.startswith('-I'): i+=1; continue
        elif x=='-arch': i+=2; continue
        out.append(x); i+=1
    out[1:1]=['-target','arm64-apple-macos15.0','-mcpu=generic','-Qunused-arguments']
    return out
if __name__=='__main__':
    load(); outdir='new'; args=sys.argv[1:]
    if args[:1]==['-o']: outdir=args[1]; args=args[2:]
    outdir=os.path.abspath(outdir); os.makedirs(outdir,exist_ok=True); rc=0
    X=H+'/dxb/build/xnu.obj/DEVELOPMENT_ARM64_SWEET'
    for t in args:
        t,_,like=t.partition('='); name=re.sub(r'\.(o|cpo)$','',t); lk=re.sub(r'\.(o|cpo)$','',like or t)
        a=translate(cmds[lk][0])
        src=[k for k in range(len(a)) if re.search(r'\.(c|cpp|s|S)$',a[k]) and a[k].startswith('/')][-1]
        if like: a[src]=re.sub(r'[^/]+(\.\w+)$',name+r'\1',a[src])
        comp=re.search(r'dxb/(?:xnu|build/xnu.obj/DEVELOPMENT_ARM64_SWEET)/(\w+)/',a[src])
        cwd=X+'/'+comp.group(1)+'/DEVELOPMENT' if comp else X
        if not os.path.isdir(cwd): cwd=X
        ext='.cpo' if t.endswith('.cpo') else '.o'
        k=a.index('-MF'); a[k+1]=outdir+'/'+name+'.d'
        a+=['-w','-o',outdir+'/'+name+ext]
        r=subprocess.run(a,cwd=cwd); rc|=r.returncode
        print(('ok  ' if r.returncode==0 else 'FAIL'),name+ext)
    sys.exit(rc)
