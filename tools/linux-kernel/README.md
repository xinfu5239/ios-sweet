# Incremental kernel builds on Linux

Rebuilds `kernel.development.sweet` in seconds from the objects of one finished
CI run, without a macOS runner. CI is still needed when a change touches
exported headers, `.defs`, `.iig`, `conf/` options, `makedefs/`, or a file that
uses `kalloc_type` (Apple's clang builtins `__builtin_xnu_type_*`).

Setup, once per CI run (`SWEET_LX` = work directory):

1. `gh workflow run buildtree-to-branch.yml --ref fp4 -f run_id=RUN`; fetch branch
   `buildtree-RUN`; check SHA256SUMS; `cat link.txz.part* | tar xJ`;
   extract the archive's objects to `$SWEET_LX/objs` (`llvm-ar x`) and
   `buildtree.tgz` to `$SWEET_LX/dxb`.
2. `gh run view RUN --log > $SWEET_LX/build.log` (compile and link commands).
3. `ln -s $SWEET_LX/dxb /Users/runner/work/ios-sweet/ios-sweet/dxb` so the paths
   in the log work.
4. ld64: tpoechtrager/apple-libdispatch, then cctools-port, both into
   `$SWEET_LX/tool` (`--target=aarch64-apple-darwin23`).
5. `$SWEET_LX/libdispatch` = apple-oss-distributions/libdispatch tag
   `libdispatch-1415.140.2`; `include/` to `$SWEET_LX/stubinc`; then
   `python3 cc.py nonlto.o`, `python3 firehose.py`, and
   `clang -target arm64-apple-macos15.0 -mcpu=generic -c rt.s -o $SWEET_LX/new/rt.o`.

Build: `python3 build.py PATCHED_XNU_TREE OUT_KERNEL`.
Check: `python3 cmpcode.py CI_KERNEL OUT_KERNEL` compares every function,
pointer and segment; only the changed files should differ (plus `adrp`/`nop`
from the linker's address shortcuts and the PGO helpers of libcc_kext, which
are replaced by stubs in rt.s).

`__TEXT,__copyio_vectors` has no alignment in Apple's source; link.py forces
16 bytes. No CTF section is added (only DTrace reads it).

**Always pass `-mcpu=generic` with `-march=armv8.2-a+crypto`.** For macOS targets
clang defaults to `apple-m1`, and `-march` alone does not undo it: the first
Linux kernel panicked on the phone with an ARMv8.4 `stlur` in firehose
(2026-12-31, "Undefined kernel instruction instr=d9010308"). build.py runs
isascan.py against the CI kernel (`$SWEET_LX/kernel.ci`) and refuses such a kernel.
