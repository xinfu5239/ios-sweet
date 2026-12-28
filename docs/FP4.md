# Fairphone 4 (SM7225 "lagoon") port notes

Branch `fp4` of ios-sweet. Observations are from the phone unless marked as from the DT.

## Measured on the phone (shim diag1/diag2, 2026-12-19)
- Stock ABL (SREL.15.20.1, Android 15) accepts `fastboot boot` of a header v2 boot.img
  (same offsets as sweet). os_version/os_patch_level mirror stock: 11.0.0 / 2026-08.
- ABL loads the shim Image at 0xa2480000, ramdisk at 0xaa3fe000, DTB at 0xaa1fd000. Entry EL1, MPIDR 0x81000000.
- Framebuffer: cont_splash 0xa0000000, 1080x2340, a8r8g8b8, stride 4320, HX83112A video mode (no kick).
- ID_AA64MMFR0 0x101122 (16K granule, 40-bit PA), ISAR0 0x0000100010211120 (v8.2: LSE, RDM, DotProd).
- PSCI 1.1 / SMCCC 1.1 over SMC. CPU_ON: all 7 secondaries, MPIDR 0x81000n00 (test with MMU off).
  SYSTEM_RESET2 is reported as supported (unlike sweet).
- GICv3 GICD 0x17a00000 / GICR 0x17a60000; GICD_CTLR 0x10 -> 0x12, ICC_CTLR 0x8440;
  vtimer INTID 19: 30 IRQs / 300 ms; SGI1 10/10; INTID 28 pending (same as sweet).
- UFS ufshc@0x1d84000 left running by ABL: UFSHCI 3.0, hce=1, hcs=0x10f; TUR/READ CAPACITY/READ ok.
  LUN0 4K blocks, ~256 GB; userdata lba 0x39d4cd (~222 GiB, f2fs), super 6 GiB.
- Shim reset (IMEM 0x77665500 + PSCI SYSTEM_RESET) boots Android, not fastboot.

## From the live DT (not yet exercised)
- RAM: <0x80000000 0x3bb00000>, <0xc0000000 0xc0000000>, <0x1_80000000 0x1_00000000>.
  All fixed no-map carve-outs are below 0xc3900000 -> kernel RAM = 0x1_00000000 + 0xf8000000 (`mkadt.py --highmem`).
- Keys: power/vol-down = PM6350 PON (SID0, PPID 0x008); vol-up = PM6350 GPIO2 (SID0, PPID 0x0c1).
- Touch: Himax HX83112A @0x48 on GENI i2c@0x988000 (QUP1 SE2), IRQ TLMM gpio22, RST gpio21,
  SDA/SCL gpio19/20 mux 1, TLMM 0xf100000. GCC (mainline gcc-sm6350.c): vote 0x52000 bits 16-19,22;
  RCG 0x22278; branches 0x22004/0x22008/0x2200c/0x22010/0x22274. Firmware lives in IC flash.
- USB: DWC3 0x0a600000 (same), QUSB2 PHY 0x088e3000 (sweet: 0x088e2000), GCC offsets differ.

## Kernel changes (xnu/patches/0082-fp4-board.patch)
- Early framebuffer 0xa0000000, 2340 lines (start.s, arm_vm_init.c, sweet_early.c).
- SweetHIDTouch: panel 1080x2340 inside the 1125x2436 canvas; surface 67x145 mm.
- sweet_keys: vol-up PPID 0x0c1.
- sweet_touch and sweet_usb default OFF (sweet hardware addresses); opt in with sweettouch=1 / sweetusb=N.

## First kernel boot (goal: "waiting for root device", nothing written)
    python3 tools/mkadt.py shim/out/fp4-hi.adt --highmem
    python3 tools/mkpayload.py xnu/out/kernel.development.sweet shim/out/fp4-hi.adt shim/out/payload.bin \
      --cmdline 'debug=0xc serial=3 cpus=1 keepsyms=1 -enable_kprintf_spam -noprogress rd=ufsroot0 wdt=-1'
    (cd shim && ./build.sh out/payload.bin)
No ufsrw / rootrw: sweet_ufs stays read-only and the persistent log (needs ufsrw) is off.
Root on f2fs userdata is expected to fail to mount: that is the stop point for this milestone.
`dtb/fp4-boot.dtb` (from the factory boot.img) is git-ignored; copy it in locally.

## First XNU boot (2026-12-19, image shim-boot-fp4-xnu1, kernel CI run 50465843876)
- CI: macos-14 runner retired (2026-11-02) -> macos-15 + Xcode 16; patch 0083 backports IORPC.kernelContent.
- Observed on screen: platform expert, SWEET AKS/WDT/SURF/HID/BATTERY registered;
  `SWEET FB: AppleCLCD 1080x2340 stride 4320 at 0xa0000000 ... presented as 1125x2436`;
  cpu0 initCPU EL1, SGI1 OK; zone_init done; BSD root ufsroot0 (major 1, minor 0).
- Stops as planned: `hfs_ValidateHFSPlusVolumeHeader: unknown Volume Signature : 19aa`,
  `cannot mount root, errno = 19`, mount(N) retried forever (userdata is still Android f2fs).
  UFS reads through the kernel driver work; nothing was written (no ufsrw/rootrw).
- Next: cpus=8 (image shim-boot-fp4-xnu2-8cpu), then the iOS root into userdata (destructive, needs backups).
- 8 cores (image shim-boot-fp4-xnu2-8cpu, cpus=8): `SWEET CPU: 8/8 CPUs initialized, SGI1 verified`
  (cpu6/7 = A77 at MPIDR 0x600/0x700, PSCI CPU_ON rc=0).
- `SWEET UFS: "userdata" on LUN 0: first block 0x39d4cd, 227303 MiB, read-only, DMA at 0x104604000`.
- `SWEET KEYS: arb=0x50010000 apids=512 ... gpio=0x1/1 mode=0/1 en=0x80/1 subtype=0x10/1`: PM6350 GPIO2
  (vol-up, PPID 0x0c1) found and configured as input. `SWEET TOUCH: disabled (sweettouch=0)` as intended.

## First iOS boot (2026-12-19, image shim-boot-fp4-ios1, root ios16-root.simg flashed to userdata)
- Root image built in WSL2 with a custom kernel (HFS+ built in; the stock WSL kernel has no hfsplus and an
  out-of-tree module is refused: "disagrees about version of symbol module_layout").
- Observed: HFS+ root mounted, launchd ran, Apple logo drawn, backboardd + SpringBoard running
  (sweet_sample "SMP --- sample 3" = >5 min uptime), backboardd IOKit matching for IOAcceleratorES (none, as on sweet),
  launchd respawning xpcproxy / fairplayd.H2 / bluetoothd. No panic seen.
- Kernel console drawn over the GUI hides it: next image shim-boot-fp4-ios2-noconsole adds sweetfb_noconsole=1.

## 🎉 Lock screen (2026-12-19 20:15 local, image shim-boot-fp4-ios2-noconsole, same root)
- iOS 16.7.16 lock screen on the FP4 panel: status bar (battery, static 100 % charging), date/clock,
  camera button, home indicator. Clock reads "Wednesday, December 31 4:24": no RTC, time starts at the
  Unix epoch (shown in US Pacific time) and counts uptime.
- Touch still off (sweettouch=0). Next: Himax HX83112A driver (porting step 7).

## Touch status (2026-12-19 evening)
- QUP1 SE2 clocks: vote 0x52000 bits 16-19,22 ok; DFS level0 = XO/1; m_ahb/s_ahb branches are
  hardware-gated (bit 1) and read CLK_OFF when idle, so their halt check is skipped (as Linux does).
- SE2: fw=0x303 (I2C), 32-bit x16 FIFOs, but GENI_IF_DISABLE_RO (0x64) bit 0 = FIFO_IF_DISABLE:
  TZ/XBL configured it for GSI (GPI DMA) only.
- Clearing SE_FIFO_IF_DISABLE (SE+0x2008) from EL1 faulted: the phone dropped into Qualcomm crash-dump
  mode (USB 05c6:900e). Reverted; 0084 now stops cleanly when the SE is GSI-only.
- Next: GPI DMA (gpi_dma1) I2C transfers as Linux i2c-qcom-geni GPI mode + qcom/gpi.c.
- GPI DMA path (polled gpi.c port) reached the SMMU check: apps SMMU sCR0=0x2d0406 (USFCFG=1:
  unmatched streams fault), IDR0=0x4c017e47 (71 SMRs), 4 valid SMRs, none for the GPI's SID 0x4d6.
  GPII0-5 all free. Next image claims a free SMR for 0x4d6 (S2CR bypass, or the arm-smmu-qcom
  bypass quirk: last CB with SCTLR=0, CBAR S1_TRANS_S2_BYPASS).
- SMMU: S2CR bypass reads back as 0x200ff (fault): qcom bypass quirk, cb62 (SCTLR was 0x9e4671e,
  CBAR 0, not referenced by any valid SMR) -> SCTLR 0, CBAR S1_TRANS_S2_BYPASS; smr70 = 0x800004d6,
  s2cr = 0x3e. GPII0 channels start (ch 2/2, ev 1). First TX transfer (AHB addr write, 5 bytes):
  timeout, ch0 state 15 (error), glob 0x1. Next image dumps errlog fields, ring pointers and
  SMMU fault registers.
- Diagnostic boot (touch6): after the first TX doorbell: ch0 state 15, glob 0x1, errlog 0x6010
  (routine 0, type 1, code 6, chid 0), event ring empty, sGFSR 0, but cb62 FSR 0x2 (translation
  fault) FAR 0x5_1a1bf001 FSYNR0 0x600011 (write) SCTLR 0. So the bypass-quirk context bank does
  not give an identity path here (hypervisor-owned stage 2, or cb62 shared). Next idea: a real S1
  context with our own identity page table for the GPI buffers (Android uses IOVA 0x100000-0x200000).

### Touch / GPI SMMU (2026-12-20)
- No context bank reads back all-zero (CB registers reset UNKNOWN); pick by SCTLR.M=0 and no visible SMR referencing it.
- touch7b: cb61 as stage-1 (4K, T0SZ 32, IOVA 0x100000 -> DMA area) + smr70 = 0x800004d6. Read back SCTLR 0x67, CBAR 0x1f300, s2cr 0x3d.
- GPI ch0 took 3 TREs (wp 0x101030), rp stayed at 0x101000, ch0 state 5, no event, errlog 0, sGFSR 0.
- cb61 FSR 0x402 (TF, AArch64 format), FAR 0x1_1e03f28d (write), FSYNR0 0x1e0010: not one of our IOVAs, so another stream may share the bank. Next build tests each bank for foreign faults (50 ms) before routing 0x4d6 to it, and logs the fault SID (CBFRSYNRA).
- touch7c: cb61 quiet for 50 ms with translation on (no foreign stream). Fault appears already at "channels started" (before any TRE): FSR 0x402, FAR 0x5_1e03e005 (write), CBFRSYNRA SID 0x4d6 = the GPI itself. Junk address changes every boot -> GPII in MSI mode (INTSET never set) writing CH/EV_CTRL interrupts to an unset MSI_BASE. Next build sets INTSET=1, MSI_BASE=0 and the IRQ masks as gpi_config_interrupts().
- touch8: confirmed MSI mode (before: INTSET=0, MSI_BASE=c40eda451e0b730d junk). After INTSET=1/MSI_BASE=0: FSR 0x400 after start (no fault). First I2C transfer then ran; touch thread printed nothing more, phone went to 900E a few seconds later. Next build traces each step of the first 4 transfers (150 ms pause per line so it reaches the screen).
- touch8c (sweettouchdelay=3, trace): last line "x1 rung; polling", then 900E. With INTSET=1 the GPI now raises its wired SPI (GIC_SPI 0x285+gpii) at transfer end; XNU has no handler. Next build masks all GPII interrupt sources and clears the SPI at the GICD, logging its prior enable/pending/group state.
- touch8d: GIC intid 677 was already disabled (enabled=0 pending=0 group=0), still "x1 rung; polling" then 900E; the poll-0 trace after the first GPII register read never printed. Theory: GPII register reads stall while the transfer is in flight (DMA path to DDR, e.g. aggre2 NoC / QUP memory BCM unvoted) -> CPU bus hang -> watchdog -> 900E. Next build polls the event ring in RAM only and leaves the GPII registers alone if no event arrives.
- touch9 (RAM polling, no GPII reads): last line "x1 ring db ch0" (the "rung" line 150 ms later never printed), then 900E. The GPI's own traffic after the doorbell kills the SoC. qup-memory path per live DT: mas-qhm-qup-1 -> qns-a2noc-snoc -> qnm-aggre2-noc [SN6] -> qns-gemnoc-sf [SN0] -> llcc [SH0] -> ebi [MC0, ACV]. Next build votes BCMs SN6/SN0/SH0 (x=1 y=1, commit) through the apps RSC before gpi_init, and refuses to start the GPI if the vote fails.
- touch9b: RPMh BCM vote works on FP4 (apps RSC drv2 @0x18220000, TCS0, cmd-db v1 @0x80860000; SN6 0x50044, SN0 0x5002c, SH0 0x50004; done=1, cmd-status 0x10101). Still 900E after "x1 rung; polling". Next: a NOP TRE self test (GPI DMA only, no serial engine) before the first I2C transfer.
- touch10 (NOP TRE self test before any I2C TRE): no completion event in RAM within 50 ms, GPII left alone, and no 900E: the phone kept booting (3+ min). So the SoC crash needs the I2C TREs (CONFIG0/GO/DMA) to run; the NOP alone is harmless (it may simply not be valid on a protocol channel). Panics draw on this port (sweet_early_panic) and none was ever seen, so 900E here is a hardware/secure-side reset, not an XNU panic. Next: read the reset reason from the 900E Sahara memory dump (edl memorydump: RST_STAT/PMIC_PON/OCIMEM/TZ diag, plus the sweet log ring in DDR).
- 900E dump (QPST Sahara, Port_COM29): RST_STAT 0x3, PMIC_PON 40 00 02 00 40 00 00 04. TZ log in OCIMEM: "(70023c A2NOC 105 3 21 a680 102000 0 ...)" = aggre2 NoC error on address 0x102000, our TX buffer IOVA. The I2C data buffers are fetched on the QUP1 wrapper stream (qupv3_1_geni_se iommus 0x4c3; i2c-qcom-geni maps them with wrapper_dev), which had no translation. Fix: a second SMR for SID 0x4c3 -> the same context bank (cb61), so the same IOVAs work. NOP self test removed (a NOP on a protocol channel gives no event).
- touch11: with SID 0x4c3 routed to cb61 (smr69), the GPI I2C path works without crashing: each transfer gives an XFER_COMPLETE event for the DMA TRE (00101020 00000000 10000000 00220042: code 16, 0 bytes) = no ACK from 0x48. TLMM showed rst=0 (touch core in reset). Next: the vendor reset pulse (low 5 ms, high, 100 ms) before probing.
- touch12 (reset pulse): rst io 0 -> 0x3, writes to 0x48 ACKed (tx 1/1 err 0), reads complete (rx 1/1). probe: ICID 0x83112aff (HX83112A confirmed), fw-state 0. First event stack all zero ("firmware not reporting"), later event reads time out (rx 0/1). Panel unaffected by the TP reset. Device then reached the lock screen (and Siri setup via power-key long press); touch input not working yet.
- Next build (touch13): vendor power_on_init after the probe: 0x10007f00=0 (flash reload enable), 0x800204b4=0, 0x10007f04=0, 0x100072c0=0, sense_on (0x9000005c=0, 10 ms, pin reset), then poll 0x100072c0 for 0x72c0 (firmware reloaded) up to 1 s; logs fw ver (0x10007004), state (0x900000f8), status (0x900000a8). AHB writes need the GPI path (9-byte I2C write) with burst off (0x13=0x31, 0x0d=0x10).
- touch13 (iPhone video, readable): reload flag 0x72c0 at +0 ms, fw ver 0x510a0240, state 0, status (0x900000a8) 0x5: firmware running. First two event-stack reads all zero, then every read timed out (tx 1/1 rx 0/1). Cause in our RAM polling: an RX completion was taken half-written ("00101550 00000000 02000038 00000000": RX TRE, EOT, 56 bytes, dword3 still 0) and dropped as unknown. Fix: an event element counts only once dword3 (type/chid) is nonzero.
- touch14 (dword3 fix): no more read timeouts; event stack reads complete but stay all zero, also with a finger on the screen (no "event" lines). Android dmesg shows the stock hxchipset probing this panel ("Need not update") and writing himax_AlgOnoff_write(1) at init/resume: 0xa55aa55a to 0x1000748c (touch algorithm on). touch15 adds that write plus 5 s stats (zero/good/bad events, INT-low count).
- touch15 (2026-12-24): TOUCH WORKS. With the Fairphone "algorithm on" write (0x1000748c = 0xa55aa55a) after power_on_init, touches reach iOS: user customised the lock screen, unlocked to the Home Screen, opened the App Library and Settings -> General (video IMG_0013). Coordinates map correctly (taps land on the right rows). Kernel: run 50984780555 (commit cfda604), image fp4-touch15-b.img; GUI variant fp4-touch15-a.img adds sweetfb_noconsole=1.
- Touch path summary: QUP1 SE2 GSI-only -> GPI DMA (gpii0, polled; INTSET=1, IRQ sources masked); SMMU cb61 stage 1 with IOVA 0x100000 for SIDs 0x4d6 (GPI) and 0x4c3 (QUP1 wrapper data); RPMh BCM SN6/SN0/SH0; TP reset pulse; Himax power_on_init + sense_on; algorithm-on password; 10 ms polling of the 56-byte event stack.
- Open: remove the per-step GPI trace (150 ms pauses on the first 4 transfers) and other debug output; IRQ-driven reports instead of polling; multi-touch and palm handling checks; suspend/resume (re-send algorithm-on as the vendor driver does).
- touch15 feedback: typing accurate, UI sluggish, cannot leave Settings/apps (no home gesture). Cause of the latter: SweetHID marks a contact as an edge touch (kIOHIDDigitizerEventFromEdgeTip, needed for the home swipe, sweet patch 0071) only if it starts within 48 px of an edge, with the bottom edge still at sweet's y > 2399-48; the FP4 panel ends at y 2339, so no bottom-edge touch ever existed. Fixed in 0084 (2339). GPI step trace turned off.

### CPU frequency (2026-12-26)
- UI is slow (software rendering at sweetfb_hz=30). Nothing in XNU programmed the SoC's cpufreq-hw (OSM), so both clusters ran at the level ABL left. Patch 0085 adds bsd/dev/sweet_cpufreq.c: reads each domain's LUT (0x110 + 32*i: src[31:30], lval[7:0], kHz = lval*19200 or 300000 for the alternate source), logs the current index (0x920), and writes the top index unless sweetcpufreq=0. Domains from the live DT: 0x18323000 (CPU0-5), 0x18325800 (CPU6-7). The arch timer is independent of CPU clock.
- touch16 result (video IMG_0041): dom0 (CPU0-5) 10 levels 300..1804 MHz, ABL left index 6 = 1516 MHz -> set 9 = 1804 MHz; dom1 (CPU6-7) 12 levels 300..2208 MHz (.. 1497 1555 1766 1900 2073 2131 2208), ABL left index 0 = 300 MHz -> set 11 = 2208 MHz. Readback matches. The big cores had been at 300 MHz: user reports the UI is clearly snappier. Home gesture and app switcher work with the 2340-row edge fix (fp4-touch16-a.img).
- Hardware for later: haptics = Awinic AW8695 on I2C 0x5a (reset GPIO 90, irq GPIO 85) plus a PM7250B LDO vibrator node; audio = ADSP (q6) + bolero codec macros (rx/tx/va/wsa) + WCD938x + two AW882xx smart amps (I2C 0x34/0x35); Wi-Fi = WCN3990-family (wifi@18800000), BT WCN3988.

## Direct scanout + haptics test (patch 0086, 2026-12-26)
- `bsd/dev/sweet_scanout.c`: finds the DPU pipe ABL left fetching the splash buffer (SSPP vig0/dma0-2 at 0xae05000/0xae25000/0xae27000/0xae29000, size/stride must match), the active CTL (0xae02000+0x200*i, INTF_ACTIVE and LAYER nonzero), and MDP stream 0x800's SMMU path. If its context bank translates, it walks ABL's table to confirm SRC0 -> splash PA, copies that leaf's attributes, and hangs our own L3 tables (6 x 16 MB windows, below 4 GiB) into IOVA entries that were invalid. Flip = SRC0, STRIDE0, SRC_XY (+IMG if ABL used it) and CTL_FLUSH (pipe bit | LM bits | BIT17); EBUSY while the previous flush is pending; context fault -> copy path for good.
- `SweetFramebuffer.cpp`: one full-screen BGRA layer, 1:1 -> map the surface (LRU slots), clean the visible rows from the caches, flip at 60 Hz. Anything else -> copy into the splash buffer and point the pipe back. Display off copies the shown frame back first. Panic hook in serial_console.c points the pipe back at the console.
- Boot-args: `sweetscanout=0` off, `sweetscanoutdelay=N` copy path for N s after the first swap.
- `vib_test()` in sweet_touch.c (after touch init): QUP1 SE4 0x990000 clocks (vote bit 24, RCG 0x224d8), pins gpio4/5 qup14, reset gpio90, GPI channels reset with SEID 4, AW8695 @0x5a id 0x95, init per Fairphone's aw8695-haptics.c RFC with FP4 DT boost values, sine to SRAM, RAM-mode buzz 400/120/120 ms, channels back to SE2. `sweetvib=0` skips.
- scan17/18 results (2026-12-27): AW8695 works (id 0x95, 400/120/120 ms felt as long-short-short; touch fine after). Scanout probe: MDP sid 0x800 -> smr3 -> cb2 with SCTLR.M=0 (untranslated; hyp stage 2 only), pipe vig0, ctl0, flush 0x20041. Status square (sweetscanoutmark=1) is magenta = surface not mappable: CA framebuffers are not physically contiguous below 4 GiB, so no flips yet. Square toggle rate: iOS presents only ~5-15 frames/s while scrolling/swiping (peaks ~40), i.e. the CPU software renderer is the bottleneck, not the copy.
- scan19 (2026-12-27): battery works (PM7250B SID 2, 93% after charging to 95%), but plug state lagged up to 30 s -> 0089 checks USBIN/charger state every 2 s. Framebuffer pool failed ("vm_page_find_contiguous: zone_gc called"): all XNU-managed RAM starts at 0x100000000 (ADT dram-base), so nothing below 4 GiB exists for the untranslated 32-bit MDP fetch. 0089 turns scanout off in that case and stops the contiguous attempts (each one ran zone_gc). Reaching surfaces would need our own SMMU context bank for sid 0x800 (like the GPI cb61) or a low-RAM carve-out in the shim.
- bat20 (2026-12-27, patch 0089): battery percentage accurate and the charging icon/animation follows the cable within ~2 s (user confirmed). sweetbattery=1 is still a boot-arg; make it the FP4 default next time the cmdline changes.
- Crash logs pulled via OrangeFox (2026-12-27, kept on the user's PC only). Preferences: 3x SIGTRAP in PodcastsUI+0x8dda8 (same force-unwrap of URL.volumeTotalCapacity seen on sweet; About/storage path), 1x SIGSEGV in CoreImage CI::GLContext (MobileIcons icon scaling, no GL), 5x 0x8badf00d "failed to terminate gracefully after 5.0s" (killed in background). Others: assetsd uncaught ObjC exception in a PLLibraryServicesOperation (assetsd+0x162f0); PosterBoard SIGTRAP in -[PBFPosterExtensionDataStore _stateLock_setupSwitcherConfigurationForFirstTime]; mediaserverd unrecognized selector inside FigGetAlignmentForIOSurfaceOutputToDisplayService (display-service property type); SpringBoard once in CoreTelephony (no CommCenter); ScreenshotServicesService Metal assert (no GPU -> no screenshots); JetsamEvents are not memory shortage (3.6 GB free; driverkitd respawning).
- usb21 (2026-12-28): no COM port. Log: GDSC + all 7 USB clocks on, DWC3 GSNPSID 0x5533330a in device mode, but "sid 0x540 has no SMR (sCR0 0x002d0496)" -> unmatched streams fault, gadget correctly not started. 0091: own SMMU context bank + SMR for 0x540 (same scheme as GPI), IOVA 0x200000 -> USB DMA area; device addresses via ud.dma_dev.
- usb22 (2026-12-28, patch 0091): USB SERIAL WORKS. Windows shows COM5; PuTTY shows the live kernel log (backboardd IOSurface/IOKit lines). Log text uses bare LF, so PuTTY needs "Implicit CR in every LF" (or translate LF->CRLF in the pump later).
- USB serial file pull verified (2026-12-28): `sweet-serial.py crash` fetched 201 crash files; 194 byte-identical to the OrangeFox copies, 7 new.
- 0092: boot-arg sweettrace=<proc> logs every failing BSD syscall of that process (number, errno, first '/' path in arg0/arg1; max 5000 lines); serial log sends CRLF.
