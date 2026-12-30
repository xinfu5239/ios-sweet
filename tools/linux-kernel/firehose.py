import subprocess,os
H=os.environ.get('SWEET_LX','/home/claude/lx')+'/'; R='/Users/runner/work/ios-sweet/ios-sweet/dxb/'
E=R+'build/xnu.obj/EXPORT_HDRS/'
cmd=['clang','-target','arm64-apple-macos15.0','-c','-Os','-std=gnu11','-mkernel','-nostdinc','-w','-fno-builtin','-mcpu=generic','-march=armv8.2-a+crypto','-ferror-limit=5',
 '-DKERNEL=1','-DDISPATCH_USE_DTRACE=0','-DOS_ATOMIC_CONFIG_MEMORY_ORDER_DEPENDENCY=1','-DOS_ATOMIC_CONFIG_STARVATION_FREE_ONLY=0','-DHAVE_CONFIG_H','-DPRIVATE=1','-DKERNEL_PRIVATE=1','-D__DARWIN_NON_CANCELABLE=1',
 '-I'+H+'stubinc','-I'+H+'libdispatch']+['-I'+E+d for d in ('osfmk','bsd','libkern','iokit','pexpert')]+['-I'+R+'xnu/EXTERNAL_HEADERS','-I'+R+'fakeroot/usr/local/include/kernel','-I'+R+'fakeroot/usr/local/include/kernel/os','-I'+E+'libkern/firehose','-I'+R+'fakeroot/usr/local/include',
 H+'libdispatch/src/firehose/firehose_buffer.c','-o',H+'new/firehose_buffer.o']
r=subprocess.run(cmd,capture_output=True,text=True); print(r.returncode); print(r.stderr[:2000])
