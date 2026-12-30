// Stand-ins for the three libcc_kext routines this kernel references.
// __chkstk_darwin: probe each 4 KiB page of a large frame. In: x9 = size.
// Uses only x9, x10 and flags, as the callers expect.
	.text
	.p2align 2
	.globl ___chkstk_darwin
	.private_extern ___chkstk_darwin
___chkstk_darwin:
	mov x10, sp
1:	cmp x9, #1, lsl #12
	b.lo 2f
	sub x10, x10, #1, lsl #12
	ldrb wzr, [x10]
	sub x9, x9, #1, lsl #12
	b 1b
2:	sub x10, x10, x9
	ldrb wzr, [x10]
	ret
// Profile (PGO) export: this kernel carries no profile data. Size 0, write fails.
	.globl ___llvm_profile_get_size_for_buffer_internal
	.private_extern ___llvm_profile_get_size_for_buffer_internal
___llvm_profile_get_size_for_buffer_internal:
	mov x0, #0
	ret
	.globl ___llvm_profile_write_buffer_internal
	.private_extern ___llvm_profile_write_buffer_internal
___llvm_profile_write_buffer_internal:
	mov w0, #1
	ret
	.subsections_via_symbols
