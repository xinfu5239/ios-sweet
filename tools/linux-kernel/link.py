#!/usr/bin/env python3
"""Link the SWEET kernel on Linux from CI objects, with replacements.
usage: link.py OUT [replacement.o ...]   replacement objects win by name; new names are added at the end of bsd"""
import sys,os,re,shlex,subprocess
H=os.environ.get('SWEET_LX','/home/claude/lx'); R='/Users/runner/work/ios-sweet/ios-sweet/dxb'
X=R+'/build/xnu.obj/DEVELOPMENT_ARM64_SWEET/'
out=os.path.abspath(sys.argv[1]); rep={os.path.basename(p):os.path.abspath(p) for p in sys.argv[2:]}
objs=[];seen=set()
order=[os.path.basename(l.strip()) for l in open(X+'link.filelist')]+['version.o','lastkerneldataconst.o','lastkernelconstructor.o']
paths=[l.strip() for l in open(X+'link.filelist')]
last_bsd=max(i for i,p in enumerate(paths) if '/bsd/DEVELOPMENT/' in p)
for i,n in enumerate(order):
    objs.append(rep.get(n,H+'/objs/'+n)); seen.add(n)
    if i==last_bsd: objs+= [p for n2,p in rep.items() if n2 not in order]
objs+=[H+'/new/nonlto.o',H+'/new/firehose_buffer.o',H+'/new/rt.o']
used=[n for n in rep if n in order]; print('replaced:',used,'added:',[n for n in rep if n not in order])
open(out+'.filelist','w').write('\n'.join(objs)+'\n')
line=[l for l in open(H+'/build.log',errors='replace') if 'clang++ -nostdlib' in l and '-o '+X in l.replace('//','/') and 'unstripped' in l][0]
a=shlex.split(line.rstrip('\n').split('\t',2)[-1][29:])
ld=[]
for x in a:
    if x.startswith('-Wl,'):
        p=x[4:].split(',')
        if p[0] in('-new_linker',): continue
        ld+=p
ld=[re.sub('//','/',x) if x.startswith('/') else x for x in ld]
cmd=[H+'/tool/bin/aarch64-apple-darwin23-ld','-arch','arm64','-platform_version','macos','15.0','15.0','-sectalign','__TEXT','__copyio_vectors','0x10']+ld+['-filelist',out+'.filelist','-o',out+'.unstripped','-map',out+'.map']
env=dict(os.environ,LD_LIBRARY_PATH=H+'/tool/lib')
r=subprocess.run(cmd,env=env,capture_output=True,text=True)
e=[l for l in r.stderr.splitlines()]
print('ld rc',r.returncode); print('\n'.join(e[:40]))
if r.returncode: sys.exit(1)
subprocess.check_call([H+'/tool/bin/aarch64-apple-darwin23-strip','-S',out+'.unstripped','-o',out],env=env)
print('ok',os.path.getsize(out))
