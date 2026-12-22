# A look inside `bcm-delocated.S`

`fips_check` in this directory is statically linked against the AWS-LC FIPS
build in `../aws-lc/build-fips/`. Before `main()` runs, the FIPS module hashes
its own code and compares the result with a value stored in the binary. For
that to work, the hashed region must contain no relocations, because the
linker and loader would otherwise patch bytes inside it and change the hash.

The static FIPS build gets there in four steps:

1. gcc compiles the whole module (`crypto/fipsmodule/bcm.c`) to assembly text
   with `-S` instead of to an object file.
2. The `delocate` tool (Go, from `util/fipstools/delocate`) rewrites that
   assembly, together with the module's hand-written `.S` files, into
   `bcm-delocated.S`.
3. `bcm-delocated.S` is assembled with `cc -c`.
4. The `inject_hash` tool computes the integrity HMAC and patches it in,
   producing the `bcm.o` that goes into `libcrypto.a`.

This file walks through four excerpts of the step 2 output:

    ../aws-lc/build-fips/crypto/fipsmodule/bcm-delocated.S

It is about 15 MB and 560,000 lines. Line numbers below are from the build
made here (AWS-LC 5.19.0, gcc 13.3, x86-64, Release) and will differ in other
builds.

## 1. The top of the file: hash placeholder and start marker

```asm
.text
.file 1 "inserted_by_delocate.c"
.loc 1 1 0
.type BORINGSSL_bcm_text_hash, @object
.size BORINGSSL_bcm_text_hash, 32
BORINGSSL_bcm_text_hash:
.byte 0xae
.byte 0x2c
.byte 0xea
   ...                      (32 bytes in total)
BORINGSSL_bcm_text_start:
	.file	"bcm.c"
	.text
	.p2align 4
	.type	aes_nohw_sub_bytes, @function
.Laes_nohw_sub_bytes_local_target:
aes_nohw_sub_bytes:
```

The 32 bytes are the slot for the expected hash, which `inject_hash` fills in
afterwards. It sits just before `BORINGSSL_bcm_text_start`, so it is outside
the hashed region. Everything after the start marker is gcc's output for
`bcm.c`.

## 2. `BORINGSSL_integrity_test` itself (line 248801)

```asm
BORINGSSL_integrity_test:
	endbr64
	pushq	%r13
	pushq	%r12
	pushq	%rbp
	pushq	%rbx
	subq	$1304, %rsp
# WAS movq	BORINGSSL_bcm_text_start@GOTPCREL(%rip), %rbx
	leaq	BORINGSSL_bcm_text_start(%rip), %rbx
# WAS movq	AES_encrypt@GOTPCREL(%rip), %rdi
	leaq	.LAES_encrypt_local_target(%rip), %rdi
	...
# WAS movq	BORINGSSL_bcm_text_end@GOTPCREL(%rip), %rbp
	leaq	BORINGSSL_bcm_text_end(%rip), %rbp
	cmpq	%rbx, %rdi
	jb	.L29449
	cmpq	%rbp, %rdi
	jnb	.L29449
```

Each `# WAS` comment is the instruction gcc originally emitted, and the line
below it is the replacement. gcc wanted to load addresses through the global
offset table, which needs a relocation filled in at load time. `delocate`
turns each one into a direct position-relative `leaq`, which needs none.

The `cmpq`/`jb`/`jnb` pairs check that functions such as `AES_encrypt` really
lie between the start and end markers. The `.cfi` debug directives are left
out of this excerpt for readability.

## 3. A call that leaves the module (line 24120)

```asm
# WAS call	memcpy@PLT
	call	.Lbcm_redirector_memcpy
```

## 4. The end marker and the redirectors (line 614397)

```asm
BORINGSSL_bcm_text_end:
.type .Lbcm_redirector_AWSLC_non_fips_pkey_evp_asn1_methods, @function
.Lbcm_redirector_AWSLC_non_fips_pkey_evp_asn1_methods:
	jmp	AWSLC_non_fips_pkey_evp_asn1_methods@PLT
	...
.Lbcm_redirector_memcpy:
	jmp	memcpy@PLT
.Lbcm_redirector_memmove:
	jmp	memmove@PLT
```

This is how calls to libc work without breaking the hash. Inside the module,
the call goes to a local stub. The stub sits after `BORINGSSL_bcm_text_end`,
so the jump that the linker has to patch is outside the hashed region.

## Why it is done this way

The reasons below are taken from the design notes in
`../aws-lc/crypto/fipsmodule/FIPS.md` ("Integrity Test" and "Linux Static
build"), matched to what is visible in the excerpts above.

**Why a self-hash at all.** FIPS 140 requires a module to compute an HMAC of
its own code in a constructor and compare it with a known-good value before
any cryptography is used. That is a compliance requirement aimed at detecting
corruption; it is not a defence against deliberate tampering (the key is
fixed and all-zero, and the expected value is stored in the same file).

**Why the hash is computed when AWS-LC is built, not when your program is
linked.** `libcrypto.a` is linked into many different binaries. If each one
had to be post-processed to compute its own hash, every consumer would need
an extra build step. Computing the value once, inside the library build, is
why `fips_check` here is built with an ordinary `cc` command. The price is
that the module's bytes must already be final before the last link, so the
hashed region cannot contain anything the linker or loader would later fill
in.

**Why `-S` and a text-rewriting tool.** Normal compiler output is full of
relocations: slots where the linker inserts an address it only knows at the
end. `-fPIC` removes many of them by making code address things relative to
the current instruction, but not all. Rewriting the assembly text is the
practical way to remove the rest, because the instructions are still easy to
recognise and replace at that stage. The shared-library FIPS build does not
need this; there a linker script and the shared-object link fix the module's
contents. The static build has no such link step of its own, so it takes
this route.

**Why one big file (`bcm.c`).** Compiling all of the module's C sources as a
single unit gives one block of assembly to process and place between the two
markers, with no cross-file references inside the module left for the linker
to resolve.

**Why the `# WAS ...@GOTPCREL` rewrites and the `_local_target` labels
(excerpts 1 and 2).** For a global symbol such as `AES_encrypt`, the compiler
emits a relocation even in position-independent code, because another object
file could override that symbol at link time. `delocate` gives every global a
duplicate local label (`.LAES_encrypt_local_target`) and points references at
the duplicate. A local label in the same section is at a fixed distance, so
the assembler can encode it directly and no relocation is left behind.

**Why redirectors (excerpts 3 and 4).** The module still has to call things
it does not contain: `memcpy`, `malloc` and other libc functions, and
non-cryptographic support code elsewhere in AWS-LC. Where those end up is
unknown until the final link, so a relocation is unavoidable. The trick is to
move it: the module calls a stub at a fixed distance, and the stub, placed
after `BORINGSSL_bcm_text_end`, holds the one jump the linker patches. The
patched bytes are outside the hashed region, so the hash is unaffected.

**Why read-only data lives in `.text`.** Constants would normally go in a
separate `.rodata` section, but the distance between sections is also only
decided at the final link. `delocate` moves that data into the module's text
section so code can reach it at a fixed offset, and so the constants are
covered by the hash as well. The design notes acknowledge the cost: data in
an executable section can make some exploitation techniques easier.

**Why writable data is reached indirectly.** Mutable variables cannot live in
the text section, which is mapped read-only, and their final location is
again unknown before the link. `delocate` generates small accessor functions
outside the module (named with a `_bss_get` suffix) that return the address
of each variable, using the same idea as the redirectors.

**Why the hash slot is outside the markers (excerpt 1).** The expected value
cannot be part of the data it is a hash of. It is assembled with placeholder
bytes just before `BORINGSSL_bcm_text_start`, and `inject_hash` overwrites it
once the module's final bytes exist.

**What this design does not cover.** Only the bytes between the two markers
are checked. The application's own code, the non-module parts of libcrypto,
libc and the dynamic loader are all outside it.

## Looking for yourself

```sh
F=../aws-lc/build-fips/crypto/fipsmodule/bcm-delocated.S
head -45 "$F"                                   # hash slot and start marker
grep -n '^BORINGSSL_integrity_test:' "$F"       # the check itself
grep -n -m5 '# WAS' "$F"                        # rewritten instructions
grep -n 'BORINGSSL_bcm_text_end:' "$F"          # end marker, redirectors follow
```
