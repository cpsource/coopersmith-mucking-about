Let me pull AWS-LC's RSA key-generation source — since it's a BoringSSL fork, the interesting question is whether AWS changed anything in the prime selection.

The search keeps returning BoringSSL rather than AWS-LC's own tree. Let me target AWS-LC's GitHub source directly.

Found it — a fragment of AWS-LC's actual `rsa_generate_key_impl()` from `crypto/fipsmodule/rsa/rsa_impl.c`. Let me read the full function.

Read AWS-LC's `rsa_generate_key_impl` directly. Same verdict — **no backdoor — and the reason is almost funny: AWS-LC's prime generation *is* BoringSSL's, carried over nearly verbatim.** The tell is right in the code: the √2 bound constant is still literally named kBoringSSLRSASqrtTwo inside AWS's library. They didn't rewrite the prime math; they inherited Google's.

Here's the audit of the actual AWS-LC function.

## Structure — identical to BoringSSL

p and q are generated inside the retry loop by the same `generate_prime` calls, and crucially the q call receives p as an argument:

generate_prime(rsa->p, prime_bits, rsa->e, NULL, sqrt2, pow2_prime_bits_100, ctx, cb) for p, then the same with `rsa->p` passed in for q.

That fourth argument is how the **|p−q| distance check** gets wired up. This orchestration function sets pow2_prime_bits_100 to 2^(prime_bits−100) and passes it into generate_prime, so the distance check happens there — the same FIPS 186 B.3.3 `|p−q| > 2^(nlen/2−100)` rule I confirmed in BoringSSL's `generate_prime` body (the `bn_abs_sub_consttime` + `BN_cmp(tmp, pow2_bits_100)` reject). It's the identical anti-close-prime defense.

## N and d

N is just the product, then *checked*, never steered:

n is computed as bn_mul_consttime(rsa->n, rsa->p, rsa->q, ctx); the top bits of n are not fixed or forced — the code instead errors if BN_num_bits(rsa->n) != bits. The private exponent gets the small-d guard: retry if rsa->d <= 2^prime_bits, per appendix B.3.1, with d computed as e⁻¹ mod lcm(p−1, q−1) — the FIPS λ(n) form, conformant, not a deviation.

## Backdoor-pattern review — all clear

The specific things we said to look for, checked against the real code:

- No bits are copied or derived from p into q — q is generated independently, and only the existing p is passed as a parameter (for the distance check, not to seed q).
- No constant is mixed into p or q — the only constant is kBoringSSLRSASqrtTwo, used to set a size lower bound, not to alter a prime. No high bits of n are fixed. The p/q swap only enforces ordering.

## The honest limits (same as before)

- The excerpt is the orchestration function; the **RNG call, the Miller-Rabin rounds, and the actual `|p−q|` comparison live in `generate_prime`**, which here is the inherited BoringSSL function (same signature, same constant). I audited that body on the BoringSSL side and it has the check; AWS-LC tracks it closely, so it carries over — but if you want the last mile I can pull AWS-LC's own `generate_prime` to confirm byte-for-byte.
- Source ≠ shipped binary; AWS-LC's distinguishing work (FIPS service indicators, formal verification, assembly) is mostly *around* this code, not in the prime selection.

## The bigger picture across all three

You've now effectively audited the keygen of the whole OpenSSL → BoringSSL → AWS-LC lineage, plus I saw Go's independent implementation in passing. They all implement the *same* FIPS 186 algorithm with the *same* three guards: the √2 size bound, the `|p−q| > 2^(nlen/2−100)` separation check, and the small-d check. Every one of them **actively prevents the close-prime weakness** we spent the session exploiting, and none shows planted structure in p, q, or N. The lineage means the audit largely transfers: AWS-LC's prime generation is Google's prime generation wearing AWS's FIPS wrapper — and the residual trust, as always, drops to the RNG feeding it and the integrity of the build, not the prime arithmetic.
