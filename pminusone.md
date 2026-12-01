Let me check the actual AWS-LC source I cloned rather than answer from memory.

Checked the cloned source directly — **no.** AWS-LC's `generate_prime` has nothing that looks at the factorization of `p−1` or `p+1`. It makes *random probable primes* (FIPS 186-4 method B.3.3), full stop. The only `p−1` references in the RSA code are for computing `d` (the Carmichael totient `lcm(p−1,q−1)`) and the `gcd(p−1, e)` check — neither is a Pollard defense.

## What `generate_prime` actually accepts/rejects

Reading the loop (rsa_impl.c lines ~883–937), a candidate is kept only after:

1. `BN_rand(...)` — random, top bit and low bit set;
2. reject if too close to the other prime (`|p−q| > 2^(bits−100)`);
3. reject if below the √2 size bound;
4. trial division by small primes;
5. `gcd(out−1, e) == 1` — **not** a Pollard check; it only ensures `e` is invertible mod `p−1` so `d` exists and the key works;
6. Miller-Rabin (`BN_primality_test`).

There is no "is `p−1` smooth?", no auxiliary-prime construction, no `p+1` test. (The `safe prime` code the grep found lives in `bn/prime.c`'s general prime generator — `BN_generate_prime_ex` with the safe flag — which RSA keygen does **not** call.)

## Why skipping it is correct, not a gap

Pollard's p−1 only succeeds if `p−1` is **smooth** — all its prime factors below some bound B. For a random ~1024-bit prime, `p−1` almost always contains a large prime factor, so Pollard p−1 fails with overwhelming probability. You get that resistance *for free* from randomness; there's nothing to check. Williams' p+1 is the same story for `p+1`.

More fundamentally, the attack that actually threatens RSA — the General Number Field Sieve — doesn't care about the structure of `p±1` at all; its cost depends only on the **size** of `N`. "Strong primes" (primes where `p−1` and `p+1` have large factors) defend against p−1/p+1, which randomness already defeats, and do nothing against GNFS. So the modern consensus — and FIPS 186's default B.3.3 method — is that strong primes are **unnecessary** for RSA at proper key sizes. RSA Labs reached that conclusion decades ago.

## The thread connection

This is the same pattern as libgcrypt/nettle skipping the explicit `|p−q|` check: **rely on the overwhelming probability that random large primes avoid the weakness, rather than spend code enforcing it.** The difference is that here *all three* libraries skip the strong-prime check — including OpenSSL and BoringSSL — because unlike the close-prime gap (cheap to check, cheap to exploit if you're unlucky), the Pollard case has no cheap exploit against random primes and no defense against the real threat, so a check would buy nothing.

If you *wanted* strong primes, FIPS 186-4 does specify a method for it (B.3.6, "primes with conditions" using auxiliary primes `p1 | p−1`, `p2 | p+1`). AWS-LC, BoringSSL, and OpenSSL's default all deliberately use B.3.3 instead. So: not an oversight, and not a backdoor — a settled engineering judgment that the check is dead weight.
