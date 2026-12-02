# AWS-LC memory-safety review: findings

Review of the AWS-LC C/C++ sources at commit `d8be7f39a` (`main`), run on 2026-12-02.

**Scope:** memory leaks, stack addresses escaping their function, buffer overruns, and how the
library behaves on error paths, including an error *while handling an error*.

**Environment:** Linux x86-64 (WSL2), Clang 18.1.3 for the sanitizer and fuzz builds, GCC 13.3
for the normal build in this directory.

All commands below run from the **AWS-LC source root** (the parent of this directory) unless stated
otherwise.

---

## 1. Summary

| Category | Count | Details |
|---|---|---|
| **Library bugs on error paths** | **6** | §2: 2 crashes (NULL dereference), 4 leaks |
| **Latent buffer overflows** (not reachable with today's callers) | **2** | §3 |
| Deliberate `abort()` on allocation failure (by design) | 5 sites | §4 |
| Bugs in test code (not the library) | 33 signatures | §5 |
| Checks that came back clean | 7 | §6 |

### Library bugs at a glance

| # | Location | Problem | Impact | Reproduce (§7.2) |
|---|---|---|---|---|
| L1 | `crypto/x509/v3_ncons.c:99-100` | `GENERAL_SUBTREE_new()` result used without a NULL check | **Crash** on allocation failure | `X509Test.NameConstraintsCNRequiresDNSConstraint`, N=34 |
| L2 | `crypto/pkcs7/pkcs7.c:233-237` (and each `case` after it) | `PKCS7_set_type` sets `p7->type` before allocating the body | Object left in an inconsistent state, so **later calls crash** | `PKCS7Test.GettersSetters`, N=11 / 35 / 63 / 82 |
| L3 | `crypto/evp_extra/p_dsa.c:122-124` | Failure path uses `OPENSSL_free(dsa)` instead of `DSA_free(dsa)` | Leaks the `DSA`'s `p`/`q`/`g` | `EVPExtraTest.DSAKeygen`, sweep |
| L4 | `crypto/obj/obj.c:61` / `:94` | `OBJ_dup` error path frees the local `data` (always NULL), not `r->data` | Leaks the OID bytes | `ASN1Test.ParseASN1Object`, N=2 |
| L5 | `crypto/conf/conf.c:102-132` | `NCONF_new_section` error path doesn't free `v->section` | Leaks the section name | `ConfTest.Parse`, N=12 |
| L6 | `crypto/ex_data.c:147-149` | `CRYPTO_free_ex_data` returns early if its own allocation fails | Leaks, and **the application's ex_data free callbacks are never called** | `BIOTest.ExternalData`, N=8 |

Every N above was re-run 3 times and reproduced 3 of 3, except L3, whose allocation numbering
depends on random numbers (see its entry).

---

## 2. Library bugs on error paths

These were found by **allocation-failure injection** (§7.2). Each test is run with its Nth library
allocation made to fail. In `cascade` mode, every allocation after it fails too, so cleanup code
that itself allocates also hits failures. AddressSanitizer and LeakSanitizer stay on throughout.

> Leak sizes reported under the injector include its 16-byte bookkeeping header per block.

### L1: NULL dereference in `v2i_NAME_CONSTRAINTS` (crash)

`crypto/x509/v3_ncons.c`
```c
    sub = GENERAL_SUBTREE_new();
    if (!v2i_GENERAL_NAME_ex(sub->base, method, ctx, &tval, 1)) {   // line 100: sub may be NULL
```
- **Impact:** if `GENERAL_SUBTREE_new()` fails, `sub->base` dereferences NULL. This can be reached
  through public API (`X509V3_EXT_nconf`, `X509V3_EXT_conf_nid` with a `nameConstraints` value), so
  running out of memory there crashes the process instead of returning an error.
- **Fix:** `sub = GENERAL_SUBTREE_new(); if (sub == NULL) { goto err; }`
- **Reproduce:**
  ```sh
  FAILINJ_N=34 build-asan/crypto/crypto_test_failinj \
      --gtest_filter=X509Test.NameConstraintsCNRequiresDNSConstraint
  # ERROR: AddressSanitizer: SEGV on unknown address 0x000000000000
  #   #0 v2i_NAME_CONSTRAINTS crypto/x509/v3_ncons.c:100
  ```

### L2: `PKCS7_set_type` leaves a half-built object on failure (crash in later calls)

`crypto/pkcs7/pkcs7.c`
```c
    case NID_pkcs7_signed:
      p7->type = obj;                     // type committed first...
      p7->d.sign = PKCS7_SIGNED_new();    // ...then the body is allocated
      if (p7->d.sign == NULL) {
        return 0;                         // p7 now claims "signed" with a NULL body
      }
```
- **Impact:** after a failed `PKCS7_set_type`, `p7` claims a content type but its body is NULL. Any
  later call that trusts `p7->type` dereferences it. ASan caught this in four places:
  `PKCS7_set_content` (`pkcs7.c:346`, `:350`) and `PKCS7_set_cipher` (`pkcs7.c:324`, `:327`). The
  same pattern is in every `case` of the `switch`. A caller that checks the return value and
  stops using `p7` is safe; one that retries or keeps going crashes.
- **Fix:** allocate the body into a local, and set `p7->type` and `p7->d.*` only once that has succeeded:
  ```c
    case NID_pkcs7_signed: {
      PKCS7_SIGNED *sign = PKCS7_SIGNED_new();
      if (sign == NULL || !ASN1_INTEGER_set(sign->version, 1)) {
        PKCS7_SIGNED_free(sign);
        return 0;
      }
      p7->type = obj;
      p7->d.sign = sign;
      break;
    }
  ```
- **Reproduce** (each N hits a different crash site):
  ```sh
  for n in 11 35 63 82; do
    FAILINJ_N=$n build-asan/crypto/crypto_test_failinj --gtest_filter=PKCS7Test.GettersSetters 2>&1 \
      | grep -m1 -A1 'ERROR: AddressSanitizer'
  done
  ```

### L3: `pkey_dsa_paramgen` frees a `DSA` with `OPENSSL_free` (leak)

`crypto/evp_extra/p_dsa.c`
```c
end:
  BN_GENCB_free(pkey_ctx_cb);
  if (ret != 1) {
    OPENSSL_free(dsa);      // should be DSA_free(dsa)
  }
```
- **Impact:** `OPENSSL_free` releases only the `DSA` struct, not what it owns. The leak shows when
  `dsa_internal_paramgen` has already copied `p`/`q`/`g` into `dsa` (`crypto/dsa/dsa.c:419-421`)
  and a later copy fails. ASan reports 1 direct and 3 indirect leaks.
  - I also tested cancelling generation from the progress callback. That does **not** leak, because
    `dsa` owns nothing yet at that point. So it's a wrong cleanup call on every failure path, but
    it only leaks visibly in this case.
- **Fix:** `DSA_free(dsa);`
- **Reproduce:** DSA parameter generation uses random numbers, so the allocation numbering changes
  between runs and no single N is reliable. A sweep finds it 6–7 times per run every time:
  ```sh
  seq 0 1200 | xargs -P 12 -I{} sh -c 'FAILINJ_N={} \
      build-asan/crypto/crypto_test_failinj --gtest_filter=EVPExtraTest.DSAKeygen 2>&1 \
      | grep -q dsa_internal_paramgen && echo "leak at N={}"' 2>/dev/null
  ```
  (The deliberate RNG aborts from §4 also fire during this sweep. The `2>/dev/null` hides the shell's
  `Aborted` messages.)

### L4: `OBJ_dup` error path frees the wrong pointer (leak)

`crypto/obj/obj.c`
```c
  unsigned char *data = NULL;                     // line 41: never assigned again
  ...
  r->data = OPENSSL_memdup(o->data, o->length);   // line 61
  ...
err:
  OPENSSL_free(ln);
  OPENSSL_free(sn);
  OPENSSL_free(data);                             // line 94: always NULL; r->data leaks
  OPENSSL_free(r);
```
- **Impact:** if copying `ln` or `sn` fails, the OID bytes in `r->data` leak. This can be reached through
  `OBJ_dup`, `ASN1_OBJECT_create` and `c2i_ASN1_OBJECT`/`d2i_ASN1_OBJECT`.
- **Fix:** `OPENSSL_free(r->data);` in the `err:` block (or assign through `data` and set `r->data = data` at the end).
- **Reproduce:**
  ```sh
  FAILINJ_N=2 build-asan/crypto/crypto_test_failinj --gtest_filter=ASN1Test.ParseASN1Object
  # ERROR: LeakSanitizer ... OBJ_dup crypto/obj/obj.c:61 <- ASN1_OBJECT_create crypto/asn1/a_object.c:176
  ```

### L5: `NCONF_new_section` leaks the section name (leak)

`crypto/conf/conf.c`
```c
  v->section = OPENSSL_strdup(section);
  ...
  if (!lh_CONF_VALUE_insert(conf->data, &old_value, v)) {
    goto err;                       // hash-table insert can fail when it grows
  }
  ...
err:
  if (!ok) {
    sk_CONF_VALUE_free(sk);
    OPENSSL_free(v);                // v->section is not freed
```
- **Impact:** 24 bytes leak per failed section creation while loading a config (`NCONF_load_bio`).
- **Fix:** add `if (v != NULL) { OPENSSL_free(v->section); }` before `OPENSSL_free(v)`.
- **Reproduce:**
  ```sh
  FAILINJ_N=12 build-asan/crypto/crypto_test_failinj --gtest_filter=ConfTest.Parse
  # SUMMARY: AddressSanitizer: 24 byte(s) leaked ... NCONF_new_section crypto/conf/conf.c:112
  # With FAILINJ_TRACE=1 the failing allocation is in lh_CONF_VALUE_insert (crypto/lhash/lhash.c:232).
  ```

### L6: `CRYPTO_free_ex_data` gives up silently if its own allocation fails (leak; callbacks skipped)

`crypto/ex_data.c`
```c
  STACK_OF(CRYPTO_EX_DATA_FUNCS) *func_pointers;
  if (!get_func_pointers(&func_pointers, ex_data_class)) {   // copies the callback list
    // TODO(davidben): This leaks memory on malloc error.
    return;
  }
```
- **Impact:** this is an error *during* error handling (cleanup). If copying the callback list fails
  while an object with ex_data is being freed (`BIO_free`, `X509_STORE_free`, `SSL_free`, …):
  1. `ad->sk` leaks.
  2. **The application's registered `free_func` callbacks are never called**, so whatever the
     application stored in ex_data leaks too.
  3. Nothing reports the problem: the free function returns `void`, and the test **passes**.

  The code already marks this with a `TODO`. It's listed here because it's the clearest example of
  failing cleanup and it affects application-owned memory.
- **Fix (sketch):** don't allocate on the free path. Iterate the class's function list under its
  lock without copying it, or fall back to freeing `ad->sk` (and skipping only the callbacks) when
  the copy fails.
- **Reproduce:**
  ```sh
  FAILINJ_N=8 build-asan/crypto/crypto_test_failinj --gtest_filter=BIOTest.ExternalData
  # [  PASSED  ] 1 test.
  # SUMMARY: AddressSanitizer: 108 byte(s) leaked in 3 allocation(s).
  # With FAILINJ_TRACE=1: sk_CRYPTO_EX_DATA_FUNCS_dup <- get_func_pointers <- CRYPTO_free_ex_data
  #                       crypto/ex_data.c:147 <- BIO_free
  ```

---

## 3. Latent buffer overflows (found by code review)

Neither can be triggered with today's callers. Both are real defects in the bounds handling and
would overflow if a future caller passed larger input.

### O1: `hexdump()` output buffer is one byte too small; overflows past 2561 bytes

`crypto/fipsmodule/self_check/self_check.c:38-48`
```c
#define MAX_HEXDUMP_SIZE (MLDSA44_PRIVATE_KEY_BYTES * 2)   // 5120: no room for the '\0'
static void hexdump(char buf[MAX_HEXDUMP_SIZE], const uint8_t *in, size_t in_len) {
    assert(in_len * 2 < MAX_HEXDUMP_SIZE);                 // compiled out in release builds
    size_t pos = 0;
    for (size_t i = 0; i < in_len; i++) {
        pos += snprintf(buf + pos, MAX_HEXDUMP_SIZE - pos, "%02x", in[i]);
    }
}
```
- `snprintf` returns the length it *would* have written, so `pos` keeps growing after the output is
  cut off, and `MAX_HEXDUMP_SIZE - pos` wraps to a huge `size_t`.

| `in_len` | What happens |
|---|---|
| ≤ 2559 | Correct |
| **2560** (today's largest caller: ML-DSA-44 private key, line 2286) | Release builds: last hex digit silently dropped. Debug builds: the `assert` aborts instead of reporting the self-test failure. |
| 2561 | `pos` goes past the end of the buffer; the loop happens to stop |
| **≥ 2562** | **Stack buffer overflow** (ASan: `WRITE of size 3`) |

- **Exposure:** only on a FIPS self-test *failure*, with fixed inputs. Low severity.
- **Unrelated, same function's caller:** `assert(sizeof(name) < MAX_NAME)` at line 57 measures a
  *pointer* (always 8), so it never checks anything.
- **Fix:** size the buffer `MLDSA44_PRIVATE_KEY_BYTES * 2 + 1`, and replace the `assert` with a check
  that returns early (or stop when `snprintf` truncates).
- **Reproduce:** copy of the function in Appendix C.1:
  ```sh
  clang -g -fsanitize=address -DNDEBUG hexdump_repro.c -o hexdump_repro
  ./hexdump_repro 2560    # strlen=5119 (want 5120): truncated
  ./hexdump_repro 2562    # ERROR: AddressSanitizer: stack-buffer-overflow ... WRITE of size 3
  ```

### O2: `PEM_dek_info()` bounds check can wrap around

`crypto/pem/pem_lib.c:48-67`
```c
  size_t buf_len = strlen(buf);                     // strlcat stops this at 1023
  if (len > (PEM_BUFSIZE - buf_len - 2) / 2) {      // 1024 - 1023 - 2 wraps to SIZE_MAX
    return;
  }
  ... buf[buf_len + len * 2] = '\n';                // written past the end
```
- **Impact:** a `type` string of **1012 or more** characters makes the subtraction wrap, so the
  check passes and the hex digits, `\n` and `\0` are written past the 1024-byte buffer.
- **Exposure:** internal function (`crypto/pem/internal.h`). Both callers pass a built-in cipher's
  short name (about 11 characters), an IV of at most 16 bytes, and `assert` the size first. Not
  reachable today; low severity.
- **Fix:** `if (buf_len + 2 > PEM_BUFSIZE || len > (PEM_BUFSIZE - buf_len - 2) / 2) return;`
- **Reproduce:** copy of the function in Appendix C.2:
  ```sh
  clang -g -fsanitize=address dek_repro.c -o dek_repro
  ./dek_repro 1012        # ERROR: AddressSanitizer: heap-buffer-overflow ... 0 bytes after 1024-byte region
  ```

---

## 4. Deliberate `abort()` on allocation failure (by design, but worth knowing)

| Site | When |
|---|---|
| `crypto/fipsmodule/rand/rand.c:593` | allocating per-thread RNG state |
| `crypto/fipsmodule/rand/rand.c:428` | initialising RNG state |
| `crypto/fipsmodule/rand/entropy/tree_drbg_jitter_entropy.c:252`, `:270`, `:297` | setting up jitter entropy |

`RAND_bytes` has no way to report failure, so these paths deliberately kill the process rather
than hand back predictable output. That's the right security trade-off, but it means **any
operation that needs random numbers (key generation, signing, RSA blinding, encryption IVs) can kill
the process under memory pressure, especially the first use on a new thread.** In the injection
run these accounted for 764 runs (573 `once`, 191 `cascade`).

Reproduce any of them: `FAILINJ_N=29 build-asan/crypto/crypto_test_failinj --gtest_filter=PKCS7Test.TestEnveloped`
(the allocation number varies with RSA key generation, so scan nearby values if it doesn't fire).

---

## 5. Bugs in test code (library behaved correctly)

In each of these, the library returned an error correctly and the **test** mishandled it. They don't
affect AWS-LC users, but they make the tests crash or leak instead of failing cleanly. Common fixes:
use `ASSERT_TRUE` on every constructor and on any result used afterwards, and hold every allocation in
a `bssl::UniquePtr` straight away.

| Pattern | File:line | What's wrong |
|---|---|---|
| **Double free (use-after-free)** | `crypto/pkcs7/pkcs7_test.cc:1740-1742` | `rsa_x509.reset(sk_X509_value(...))` borrows without a reference. The `X509_up_ref` comes one line *after* an `ASSERT`, so if `X509_set_pubkey` fails both owners free the cert. Fix: `rsa_x509 = bssl::UpRef(sk_X509_value(certs.get(), 0));` |
| `EXPECT` then use NULL | `pkcs7_test.cc:1748-1749` | `EXPECT_TRUE(p7)` then `PKCS7_type_is_enveloped(p7)` |
| | `x509_test.cc:6807-6809` | `issuer` used after `EXPECT_TRUE(issuer)` |
| | `x509_test.cc:7961-7963` | `evp_pkey` used after `EXPECT_TRUE` |
| | `x509_test.cc:4996-5009` | `X509_NAME_add_entry_by_txt` only `EXPECT`ed; `get_entry` then returns NULL |
| Constructor result unchecked | `pkcs7_test.cc:2027` | `RSA_new()` |
| | `pkcs7_test.cc:2065` | `sk_X509_new_null()` |
| | `pkcs7_test.cc:2180` | `EVP_PKEY_new()` |
| | `pkcs7_test.cc:2256` | `X509_STORE_new()` |
| | `pkcs7_test.cc:2343`, `:2347` | `PKCS7_new()` (×2) |
| | `pkcs7_test.cc:2549` | `BIO_get_mem_ptr` leaves `buf` unset |
| | `pkcs7_test.cc:2590`, `:2603` | `pkcs7_with_other()` helper (×2) |
| | `asn1_test.cc:1092` | `ASN1_UTCTIME_set()` |
| | `ocsp_test.cc` `ExtractAndVerifyBasicOCSP` (lines +19, +24) | `CertFromPEM()`: NULL certificate pushed into the verify stack |
| | `ocsp_test.cc:708` | `ASN1_TIME_new()`: then `ASN1_TIME_set(NULL, …)` allocates a new time that is leaked |
| | `ocsp_test.cc:1830` | `OCSP_REQUEST` creation |
| | `ocsp_test.cc:2121` | `ASN1_OCTET_STRING_new()` (2 signatures) |
| | `ocsp_test.cc:2228` | `BN_new()` |
| | `bio_test.cc:653` | `BUF_MEM_new()` |
| | `bio_test.cc:797` | `BIO_new()` |
| | `x509_test.cc:2066` | `CertFromPEM()` |
| | `x509_test.cc:10180` | `certs_from_pem()` |
| | `evp_extra_test.cc:4117` | `EVP_parse_public_key()` |
| Return value ignored | `x509_test.cc:4455` | `EVP_DigestSignInit` not checked; `X509_sign_ctx` then gets a context with no key |
| Raw pointer leaked on early `ASSERT` return | `pkcs7_test.cc:1495` | `PKCS7_SIGNER_INFO *p7si` |
| | `pkcs7_test.cc:2728` | `OPENSSL_malloc`'d `sig` / `attr_der` |
| | `bio_test.cc:612` | `BUF_MEM *m` |
| | `bio_test.cc:804-807`, `x509_test.cc:9716-9719` | `malloc`'d `custom_data` when `*_set_ex_data` fails (ownership not transferred) |
| | `bio_test.cc:1224-1227` | raw `BIO *bio` |

The use-after-free was confirmed with reference tracing (`-DFAILINJ_REFTRACE_WRAP`, §7.2). It
reproduced 9 times in N = 560–820. Every time, the failure was inside `X509_set_pubkey` at test line
1741, there were **zero** `X509_up_ref` calls, and both `X509_free` calls came from the test's own
destructors. The library's failure path (`PKCS7_encrypt` → `PKCS7_add_recipient` →
`PKCS7_RECIP_INFO_set`) never touches the certificate's reference count.

---

## 6. Checks that came back clean

| Check | Result |
|---|---|
| ASan + LeakSanitizer, full `crypto_test` (3196 tests) and `ssl_test` (3042 tests) | Clean. 3195 passed / 1 skipped; 2993 passed / 49 skipped (certificate-slot cases not configured in this build) |
| Same, with `detect_stack_use_after_return=1` | Clean |
| Clang static analyzer (`core.StackAddressEscape`) over 294 library sources in `crypto/` + `ssl/` | No stack-address escapes. Clang 18 only covers escapes to globals and return values. |
| Text scan for stack addresses stored through out-parameters / into caller structs | 5 candidates, all false positives (`cbc.c:103`, `cfb.c:54/75` copy byte values; `ssl_cipher.cc:680-681` points into a heap `Array<>` that is moved to the caller) |
| Unbounded string functions (`sprintf`, `strcpy`, `strcat`, `strncpy`, `gets`, `scanf %s`, `alloca`) in `crypto/`, `ssl/`, `tool/`, `tool-openssl/` | None used |
| Review of `snprintf`, `sscanf`, `fgets`/`BIO_gets`, `strlcpy`/`strlcat` call sites (input readers: PEM, config, ASN.1 integer, OCSP HTTP, crypto-policy, console password, CLI prompts, `ca.cc` filename builders) | All bounded and NUL-terminated correctly, apart from O1 and O2 |
| libFuzzer + ASan, 12 parser targets × 10 min (~107 M inputs): `asn1parse cert conf der_roundtrip ocsp pkcs12 pkcs7_decrypt pkcs7_verify pkcs8 privkey read_pem spki` | No crashes, leaks, timeouts or out-of-memory failures |
| libFuzzer + ASan, 9 TLS targets × 10 min (~81 M inputs): `client server dtls_client dtls_server session ssl_ctx_api ssl_buffer ssl_serialization decode_client_hello_inner` | No crashes, leaks, timeouts or out-of-memory failures |

### Allocation-failure injection run (where §2, §4 and §5 came from)

- **Suites:** `PKCS7Test PEMTest PKCS8Test PKCS12Test ASN1Test ConfTest OCSPTest BIOTest CBSTest X509Test EVPExtraTest`
  (336 tests, 373,671 library allocations).
- **Coverage:** every allocation was failed for tests with ≤ 250 allocations. Larger tests got the first
  100 plus 150 evenly spaced samples.
- **58,636 runs:** 44,260 `once` and 14,376 `cascade`. Cascade runs were only done where code kept
  allocating after the first failure. That was true in 13,984 of them, and **369,721 further
  allocations were failed during error handling.**

| Mode | handled | abort (§4) | ASan | leak |
|---|---|---|---|---|
| once | 42,522 | 573 | 940 | 225 |
| cascade | 13,677 | 191 | 500 | 8 |

These were grouped into 47 unique signatures: 9 library (L1–L6), 5 deliberate aborts, 33 test.

### Not covered
- `ssl_test` and the other `crypto_test` suites were **not** fault-injected.
- Error paths no test reaches can't be found by injection.
- The fuzz runs were short (10 min per target) and used `BORINGSSL_UNSAFE_FUZZER_MODE`, which skips
  real MAC/signature checks so the fuzzer can get past them.

---

## 7. How to reproduce

### 7.1 ASan build (used by everything below)

```sh
CC=clang CXX=clang++ cmake -GNinja -B build-asan -DASAN=1 -DCMAKE_BUILD_TYPE=Debug .
ninja -C build-asan crypto_test ssl_test

# Plain sanitizer runs (§6). Run from the source root: tests read data files relative to it.
ASAN_OPTIONS=detect_leaks=1 build-asan/crypto/crypto_test
ASAN_OPTIONS=detect_leaks=1 build-asan/ssl/ssl_test
ASAN_OPTIONS=detect_leaks=1:detect_stack_use_after_return=1 build-asan/crypto/crypto_test
```

### 7.2 Allocation-failure injection

The repo's own shim (`crypto/test/malloc.cc`) can't be used for this. It's compiled out under ASan,
fails only a single allocation, and isn't linked into the gtest binaries (see the TODO at
`util/all_tests.go:30`). `failinj.cc` (Appendix A) uses AWS-LC's weak `OPENSSL_memory_*` hooks
instead, so ASan keeps working.

```sh
# 1. Save Appendix A as failinj.cc in the source root, then compile it (both variants).
clang++ -std=c++17 -g -O1 -fsanitize=address -fno-omit-frame-pointer \
    -Ithird_party/googletest/include -c failinj.cc -o build-asan/failinj.o
clang++ -std=c++17 -g -O1 -fsanitize=address -fno-omit-frame-pointer \
    -Ithird_party/googletest/include -DFAILINJ_REFTRACE_WRAP -c failinj.cc -o build-asan/failinj_reftrace.o

# 2. Re-link crypto_test with it, reusing ninja's own link command (writes new binaries;
#    the originals are untouched).
cd build-asan
eval "$(ninja -t commands crypto/crypto_test | tail -1 | \
  sed 's# -o crypto/crypto_test # -o crypto/crypto_test_failinj failinj.o #')"
eval "$(ninja -t commands crypto/crypto_test | tail -1 | \
  sed 's# -o crypto/crypto_test # -o crypto/crypto_test_reftrace -Wl,--wrap=X509_free -Wl,--wrap=X509_up_ref failinj_reftrace.o #')"
cd ..

# 3. Sanity check: count a suite's allocations, then fail the first one.
FAILINJ_COUNT_FILE=/tmp/n.txt build-asan/crypto/crypto_test_failinj --gtest_filter='PKCS7Test.*'; cat /tmp/n.txt
FAILINJ_N=0 build-asan/crypto/crypto_test_failinj --gtest_filter='PKCS7Test.CertReparseNSS'
```

**Running a single case:** run **one test per process** with `--gtest_filter=Suite.Test`, so N
counts only that test's allocations.

| Variable | Effect |
|---|---|
| `FAILINJ_N=<k>` | fail the k-th (0-based) library allocation in the test body |
| `FAILINJ_MODE=cascade` | also fail every allocation after it |
| `FAILINJ_TRACE=1` | print the stack of the allocation being failed |
| `FAILINJ_REFTRACE=1` | (`crypto_test_reftrace` only) print every `X509_free` / `X509_up_ref` |
| `ASAN_OPTIONS=detect_leaks=1:handle_abort=1` | leak checks and stack traces for aborts |

Example: the `TestEnveloped` double free with reference tracing. The test generates a fresh RSA key,
so scan for an N that triggers it:
```sh
for n in $(seq 560 820); do
  FAILINJ_REFTRACE=1 FAILINJ_TRACE=1 FAILINJ_N=$n ASAN_OPTIONS=detect_leaks=0 \
    build-asan/crypto/crypto_test_reftrace --gtest_filter=PKCS7Test.TestEnveloped > /tmp/rt.txt 2>&1
  grep -q heap-use-after-free /tmp/rt.txt && { echo "N=$n"; grep -E '^(###|===)' /tmp/rt.txt; break; }
done
# Expect: '=== FAILINJ' (inside X509_set_pubkey), then two '### X509_free' and no '### X509_up_ref'.
```

**Full run** (Appendix B; about 1 hour on 12 cores):
```sh
DENSE_LIMIT=250 DENSE_PREFIX=100 SAMPLES=150 python3 -I drive.py \
    build-asan/crypto/crypto_test_failinj out-crypto \
    'PKCS7Test.*' 'PEMTest.*' 'PKCS8Test.*' 'PKCS12Test.*' 'ASN1Test.*' 'ConfTest.*' \
    'OCSPTest.*' 'BIOTest.*' 'CBSTest.*' 'X509Test.*' 'EVPExtraTest.*'
# One report per unique signature in out-crypto/reports/NNN.txt; the first line of each
# is its single-command repro. Totals are in out-crypto/summary.json.
# DRY_RUN=1 prints the number of runs without executing them.
```

### 7.3 Fuzzing

```sh
CC=clang CXX=clang++ cmake -GNinja -B build-fuzz -DFUZZ=1 -DCMAKE_BUILD_TYPE=RelWithDebInfo .
ninja -C build-fuzz asn1parse cert conf der_roundtrip ocsp pkcs12 pkcs7_decrypt pkcs7_verify \
    pkcs8 privkey read_pem spki client server dtls_client dtls_server session ssl_ctx_api \
    ssl_buffer ssl_serialization decode_client_hello_inner

# Per target (new inputs go to a scratch folder; the repo corpus is a read-only seed):
t=cert; mkdir -p /tmp/fz/$t/{corpus,crashes}
ASAN_OPTIONS=detect_leaks=1 build-fuzz/fuzz/$t -max_total_time=600 -max_len=10000 -timeout=25 \
    -rss_limit_mb=4096 -artifact_prefix=/tmp/fz/$t/crashes/ /tmp/fz/$t/corpus fuzz/${t}_corpus
```
`max_len` values used: `cert ocsp pkcs12 pkcs7_* :10000`, `asn1parse conf der_roundtrip :4096`, `pkcs8 privkey :2048`,
`spki :1024`, `read_pem :512`, `client :20000`, `server :4096`, `dtls_client :50000`, `dtls_server :42000`,
`session ssl_serialization decode_client_hello_inner :8192`, `ssl_ctx_api ssl_buffer :256`.

### 7.4 Stack-escape static check

```sh
ninja -C build-asan -t compdb > compile_commands.json
# For each crypto/ or ssl/ library source, re-run its compile command with
#   --analyze -o /dev/null      (and without -c, -o, -M*, -fsanitize*, -Werror)
# and look for 'core.StackAddressEscape' warnings.
# Note: don't add '-analyzer-disable-all-checks'. It turns off the checker you asked for, so the
# run silently checks nothing (verify with a planted bug first).
```

---

## Appendix A: `failinj.cc`

```cpp
// failinj.cc -- allocation-failure injector for AWS-LC gtest binaries.
//
// Provides strong definitions of AWS-LC's weak OPENSSL_memory_* hooks
// (crypto/mem.c), so every OPENSSL_malloc/zalloc/calloc/realloc in libcrypto
// and libssl is routed here. Underlying storage comes from plain malloc/free,
// so ASan/LSan still see every block.
//
// Counting is armed only while a gtest test body runs (via a listener), so
// gtest bookkeeping and library init are never failed.
//
// Environment:
//   FAILINJ_N=<k>          fail the k-th (0-based) armed allocation
//   FAILINJ_MODE=once      fail only allocation k                (default)
//   FAILINJ_MODE=cascade   fail allocation k and every later one in the test
//   FAILINJ_COUNT_FILE=<p> on exit, write "<armed allocation count>\n" to <p>
//   FAILINJ_TRACE=1        print the stack of the allocation being failed
//   FAILINJ_REFTRACE=1     print every X509_free/X509_up_ref while armed
//                          (only when built with -DFAILINJ_REFTRACE_WRAP and
//                          linked with -Wl,--wrap=X509_free,--wrap=X509_up_ref)
//
// These hooks must not call back into AWS-LC (see the contract in mem.c).
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include <gtest/gtest.h>
#include <sanitizer/common_interface_defs.h>

namespace {

struct Header {
  size_t size;
  size_t pad;  // keep 16-byte alignment for the returned pointer
};

std::atomic<bool> g_armed{false};
std::atomic<unsigned long long> g_count{0};
long long g_fail_at = -1;
bool g_cascade = false;
bool g_trace = false;
const char *g_count_file = nullptr;

bool ShouldFail() {
  if (!g_armed.load(std::memory_order_relaxed)) {
    return false;
  }
  unsigned long long n = g_count.fetch_add(1, std::memory_order_relaxed);
  if (g_fail_at < 0) {
    return false;
  }
  unsigned long long k = (unsigned long long)g_fail_at;
  bool fail = g_cascade ? n >= k : n == k;
  if (fail && n == k && g_trace) {
    fprintf(stderr, "=== FAILINJ: failing allocation #%llu here:\n", n);
    __sanitizer_print_stack_trace();
  }
  return fail;
}

void WriteCount() {
  if (g_count_file == nullptr) {
    return;
  }
  FILE *f = fopen(g_count_file, "w");
  if (f != nullptr) {
    fprintf(f, "%llu\n", g_count.load());
    fclose(f);
  }
}

class ArmListener : public testing::EmptyTestEventListener {
  void OnTestStart(const testing::TestInfo &) override {
    g_armed.store(true);
  }
  void OnTestEnd(const testing::TestInfo &) override {
    g_armed.store(false);
  }
};

struct Init {
  Init() {
    if (const char *n = getenv("FAILINJ_N")) {
      g_fail_at = atoll(n);
    }
    const char *mode = getenv("FAILINJ_MODE");
    g_cascade = mode != nullptr && strcmp(mode, "cascade") == 0;
    g_trace = getenv("FAILINJ_TRACE") != nullptr;
    g_count_file = getenv("FAILINJ_COUNT_FILE");
    atexit(WriteCount);
    testing::UnitTest::GetInstance()->listeners().Append(new ArmListener);
  }
} g_init;

}  // namespace

extern "C" {

void *OPENSSL_memory_alloc(size_t size) {
  if (ShouldFail()) {
    return nullptr;
  }
  if (size > SIZE_MAX - sizeof(Header)) {
    return nullptr;
  }
  Header *h = static_cast<Header *>(malloc(sizeof(Header) + size));
  if (h == nullptr) {
    return nullptr;
  }
  h->size = size;
  return h + 1;
}

void OPENSSL_memory_free(void *ptr) {
  if (ptr == nullptr) {
    return;
  }
  Header *h = static_cast<Header *>(ptr) - 1;
  // Match mem.c's default behaviour of wiping freed memory.
  memset(ptr, 0, h->size);
  free(h);
}

size_t OPENSSL_memory_get_size(void *ptr) {
  return ptr == nullptr ? 0 : (static_cast<Header *>(ptr) - 1)->size;
}

void *OPENSSL_memory_realloc(void *ptr, size_t size) {
  if (ptr == nullptr) {
    return OPENSSL_memory_alloc(size);
  }
  void *ret = OPENSSL_memory_alloc(size);
  if (ret == nullptr) {
    return nullptr;  // original block is left intact, as realloc requires
  }
  size_t old = OPENSSL_memory_get_size(ptr);
  memcpy(ret, ptr, old < size ? old : size);
  OPENSSL_memory_free(ptr);
  return ret;
}

}  // extern "C"

#if defined(FAILINJ_REFTRACE_WRAP)
// Reference tracing for X509 ownership bugs. Requires linking with
//   -Wl,--wrap=X509_free -Wl,--wrap=X509_up_ref
extern "C" {
struct x509_st;
void __real_X509_free(x509_st *x);
int __real_X509_up_ref(x509_st *x);

static bool RefTraceOn() {
  return getenv("FAILINJ_REFTRACE") != nullptr && g_armed.load();
}

void __wrap_X509_free(x509_st *x) {
  if (RefTraceOn() && x != nullptr) {
    fprintf(stderr, "### X509_free(%p) from:\n", (void *)x);
    __sanitizer_print_stack_trace();
  }
  __real_X509_free(x);
}

int __wrap_X509_up_ref(x509_st *x) {
  if (RefTraceOn()) {
    fprintf(stderr, "### X509_up_ref(%p) from:\n", (void *)x);
    __sanitizer_print_stack_trace();
  }
  return __real_X509_up_ref(x);
}
}  // extern "C"
#endif
```

---

## Appendix B: `drive.py` (injection driver)

```python
#!/usr/bin/env python3
"""Drive allocation-failure injection over gtest tests.

For each test (one process per run):
  1. Run it clean to count armed OPENSSL allocations (A).
  2. For selected N in [0, A): run with FAILINJ_N=N in 'once' and 'cascade'
     modes, and classify the outcome.

Outcomes:
  handled  exit 0, or gtest failure (exit 1) with no sanitizer report
  asan     AddressSanitizer report (UAF, double free, overflow, ...)
  leak     LeakSanitizer report
  signal   killed by a signal with no sanitizer report (SEGV, abort, ...)
  timeout  exceeded the per-run time limit
  other    any other exit code

Usage (run from the AWS-LC source root, or set AWSLC_SRC):
  drive.py <binary> <out_dir> <gtest_filter> [<gtest_filter> ...]
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor

BINARY, OUT = sys.argv[1], sys.argv[2]
FILTERS = sys.argv[3:]
CWD = os.environ.get('AWSLC_SRC', os.getcwd())  # AWS-LC source root (test data is read relative to it)
WORKERS = int(os.environ.get('WORKERS', '12'))
DENSE_LIMIT = int(os.environ.get('DENSE_LIMIT', '600'))
DENSE_PREFIX = int(os.environ.get('DENSE_PREFIX', '200'))
SAMPLES = int(os.environ.get('SAMPLES', '400'))
DRY_RUN = os.environ.get('DRY_RUN') == '1'
TIMEOUT = 60

BASE_ENV = dict(os.environ)
BASE_ENV['ASAN_OPTIONS'] = ('detect_leaks=1:abort_on_error=0:symbolize=1:'
                           'handle_abort=1:print_summary=1')

os.makedirs(os.path.join(OUT, 'reports'), exist_ok=True)
CASCADE_STATS = []
ONCE_ATTEMPTS = {}


def list_tests():
    tests = []
    for flt in FILTERS:
        out = subprocess.run([BINARY, '--gtest_list_tests', f'--gtest_filter={flt}'],
                             cwd=CWD, capture_output=True, text=True, env=BASE_ENV).stdout
        suite = None
        for line in out.splitlines():
            if not line.strip() or line.startswith(('Running', 'Note')):
                continue
            if not line.startswith(' '):
                suite = line.split()[0]
            else:
                tests.append(suite + line.split()[0])
    return tests


def run(test, n=None, mode='once', count_file=None):
    own_count = count_file is None and n is not None
    if own_count:
        count_file = os.path.join(OUT, f'.c{os.getpid()}_{threading.get_ident()}')
    env = dict(BASE_ENV)
    if n is not None:
        env['FAILINJ_N'] = str(n)
        env['FAILINJ_MODE'] = mode
    if count_file:
        env['FAILINJ_COUNT_FILE'] = count_file
    try:
        r = subprocess.run([BINARY, f'--gtest_filter={test}'], cwd=CWD, env=env,
                           capture_output=True, text=True, timeout=TIMEOUT,
                           errors='replace')
    except subprocess.TimeoutExpired:
        return 'timeout', ''
    out = r.stdout + r.stderr
    if own_count:
        try:
            attempted = int(open(count_file).read().strip() or 0)
        except (OSError, ValueError):
            attempted = -1
        CASCADE_STATS.append((mode, n, attempted))
        if mode == 'once':
            ONCE_ATTEMPTS[(test, n)] = attempted
    if 'ERROR: LeakSanitizer' in out:
        return 'leak', out
    if 'ERROR: AddressSanitizer: ABRT' in out:
        return 'abort', out
    if 'ERROR: AddressSanitizer' in out:
        return 'asan', out
    if r.returncode < 0:
        return 'signal', out
    if r.returncode in (0, 1):
        return 'handled', ''
    return 'other', out


def count_allocs(test):
    with tempfile.NamedTemporaryFile(dir=OUT, suffix='.cnt', delete=False) as f:
        path = f.name
    outcome, _ = run(test, count_file=path)
    try:
        a = int(open(path).read().strip() or 0)
    except (OSError, ValueError):
        a = 0
    os.unlink(path)
    return test, a, outcome


def choose(a):
    if a <= DENSE_LIMIT:
        return list(range(a))
    rest = range(DENSE_PREFIX, a)
    step = max(1, len(rest) // SAMPLES)
    return list(range(DENSE_PREFIX)) + list(rest[::step])


# Signature for de-duplication: sanitizer kind + first frame in AWS-LC
# library code (falling back to first frame anywhere).
FRAME_RE = re.compile(r'#\d+ 0x[0-9a-f]+ in (\S+) (\S+?):(\d+)')


def signature(kind, text):
    head = ''
    m = re.search(r'ERROR: (?:AddressSanitizer|LeakSanitizer): ([\w-]+)', text)
    if m:
        head = m.group(1)
    frames = FRAME_RE.findall(text)
    lib = [f for f in frames if '/aws-lc/crypto/' in f[1] or '/aws-lc/ssl/' in f[1]]
    lib = [f for f in lib if '_test' not in f[1] and '/test/' not in f[1]
           and not f[1].endswith('crypto/mem.c')]
    pick = (lib or frames or [('?', '?', '0')])[0]
    loc = pick[1].split('/aws-lc/')[-1]
    return f'{kind}:{head}:{pick[0]}@{loc}:{pick[2]}'


def main():
    tests = list_tests()
    with ThreadPoolExecutor(WORKERS) as ex:
        counts = list(ex.map(count_allocs, tests))
    jobs = []
    for test, a, outcome in counts:
        if outcome != 'handled':
            print(f'!! baseline {test} -> {outcome}; skipping', flush=True)
            continue
        for n in choose(a):
            jobs.append((test, n, 'once'))
    total_allocs = sum(a for _, a, _ in counts)
    print(f'{len(tests)} tests, {total_allocs} allocations, {len(jobs)} once-runs '
          f'(+ cascade where needed)', flush=True)
    if DRY_RUN:
        return

    tally, bugs = {}, {}
    done = 0

    def work(job):
        test, n, mode = job
        outcome, text = run(test, n, mode)
        return job, outcome, text

    def record(job, outcome, text):
        nonlocal done
        test, n, mode = job
        done += 1
        tally[(mode, outcome)] = tally.get((mode, outcome), 0) + 1
        if outcome != 'handled':
            sig = signature(outcome, text)
            if sig not in bugs:
                rpt = os.path.join(OUT, 'reports', f'{len(bugs):03d}.txt')
                with open(rpt, 'w') as f:
                    f.write(f'test={test} N={n} mode={mode} outcome={outcome}\n')
                    f.write(f'repro: FAILINJ_N={n} FAILINJ_MODE={mode} '
                            f'{BINARY} --gtest_filter={test}\n\n{text}')
                bugs[sig] = {'report': rpt, 'first': [test, n, mode], 'hits': 0}
                print(f'NEW {sig}  ({test} N={n} {mode})', flush=True)
            bugs[sig]['hits'] += 1
        if done % 5000 == 0:
            print(f'.. {done} runs', flush=True)

    with ThreadPoolExecutor(WORKERS) as ex:
        for job, outcome, text in ex.map(work, jobs):
            record(job, outcome, text)
    cascade_jobs = [(t, n, 'cascade') for (t, n), a in ONCE_ATTEMPTS.items() if a > n + 1]
    print(f'cascade phase: {len(cascade_jobs)} runs', flush=True)
    with ThreadPoolExecutor(WORKERS) as ex:
        for job, outcome, text in ex.map(work, cascade_jobs):
            record(job, outcome, text)

    casc = [(n, a) for m, n, a in CASCADE_STATS if m == 'cascade']
    kept_going = sum(1 for n, a in casc if a > n + 1)
    extra_failed = sum(max(0, a - n - 1) for n, a in casc)
    print(f'cascade runs where code kept allocating after the first failure: '
          f'{kept_going}/{len(casc)} ({extra_failed} further allocations failed)')
    summary = {'tests': len(tests), 'cascade_kept_going': kept_going,
               'cascade_extra_failed_allocs': extra_failed, 'allocations': total_allocs, 'runs': len(jobs),
               'tally': {f'{m}/{o}': c for (m, o), c in sorted(tally.items())},
               'unique_issues': bugs}
    json.dump(summary, open(os.path.join(OUT, 'summary.json'), 'w'), indent=2)
    print(json.dumps(summary['tally'], indent=2))
    print(f'{len(bugs)} unique issue signature(s)')


main()
```

---

## Appendix C: stand-alone reproductions for the latent overflows

### C.1 `hexdump_repro.c` (O1)

```c
// Verbatim copy of hexdump() from crypto/fipsmodule/self_check/self_check.c
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define MLDSA44_PRIVATE_KEY_BYTES 2560
#define MAX_HEXDUMP_SIZE (MLDSA44_PRIVATE_KEY_BYTES * 2)
static void hexdump(char buf[MAX_HEXDUMP_SIZE], const uint8_t *in, size_t in_len) {
    assert(in_len * 2 < MAX_HEXDUMP_SIZE);
    size_t pos = 0;
    for (size_t i = 0; i < in_len; i++) {
        pos += snprintf(buf + pos, MAX_HEXDUMP_SIZE - pos, "%02x", in[i]);
    }
}
int main(int argc, char **argv) {
  size_t n = (size_t)atoi(argv[1]);
  uint8_t *in = malloc(n); memset(in, 0xab, n);
  char buf[MAX_HEXDUMP_SIZE] = {0};
  hexdump(buf, in, n);
  printf("in_len=%zu strlen=%zu (want %zu) last='%c'\n", n, strlen(buf), 2 * n, buf[strlen(buf)-1]);
  return 0;
}
```

### C.2 `dek_repro.c` (O2)

```c
// PEM_dek_info copied verbatim from crypto/pem/pem_lib.c; strlcat is a
// stand-in with OPENSSL_strlcat's semantics.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define PEM_BUFSIZE 1024
static size_t OPENSSL_strlcat(char *dst, const char *src, size_t dst_size) {
  size_t l = 0;
  for (; dst_size > 0 && *dst; dst_size--, dst++) l++;
  size_t sl = strlen(src);
  if (dst_size) { size_t n = sl < dst_size - 1 ? sl : dst_size - 1; memcpy(dst, src, n); dst[n] = 0; }
  return l + sl;
}
void PEM_dek_info(char buf[PEM_BUFSIZE], const char *type, size_t len,
                         char *str) {
  static const unsigned char map[17] = "0123456789ABCDEF";

  OPENSSL_strlcat(buf, "DEK-Info: ", PEM_BUFSIZE);
  OPENSSL_strlcat(buf, type, PEM_BUFSIZE);
  OPENSSL_strlcat(buf, ",", PEM_BUFSIZE);
  size_t buf_len = strlen(buf);
  if (len > (PEM_BUFSIZE - buf_len - 2) / 2) {
    return;
  }
  for (size_t i = 0; i < len; i++) {
    buf[buf_len + i * 2] = map[(str[i] >> 4) & 0x0f];
    buf[buf_len + i * 2 + 1] = map[(str[i]) & 0x0f];
  }
  buf[buf_len + len * 2] = '\n';
  buf[buf_len + len * 2 + 1] = '\0';
}
int main(int argc, char **argv) {
  size_t tlen = (size_t)atoi(argv[1]);
  char *type = malloc(tlen + 1); memset(type, 'A', tlen); type[tlen] = 0;
  char iv[16] = {0};
  char *buf = malloc(PEM_BUFSIZE);  // heap so ASan bounds it exactly
  buf[0] = 0;
  PEM_dek_info(buf, type, sizeof(iv), iv);
  printf("type_len=%zu ok, strlen(buf)=%zu\n", tlen, strlen(buf));
  return 0;
}
```
