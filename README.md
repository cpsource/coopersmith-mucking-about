# coopersmith-mucking-about

Notes and small programs exploring how RSA keys can be weakened or backdoored,
and checking whether real-world libraries (BoringSSL, AWS-LC) do anything of
the kind. Everything here is for learning and auditing. The weak-key
generators only work on keys that were deliberately sabotaged; an honestly
generated RSA key is not affected by any of it.

## Code

| File | What it does |
| --- | --- |
| `coppersmith_hibits.py` | Coppersmith's "factoring with high bits of p known" end to end on a toy ~128-bit modulus: builds the polynomial, a Howgrave-Graham lattice, a hand-rolled exact LLL, and recovers p from N plus the top bits of p. |
| `gen_weak_rsa.c` | Builds a real 2048-bit modulus with q placed a chosen distance above p, then factors it with Fermat's method in roughly a target number of steps. Uses GMP. |
| `fermat_shift.c` | Fermat factoring using only shift / add / subtract / compare (no `*`, `/`, `%`) on 64-bit integers. |
| `fermat_shift128.c` | The same shift-only Fermat factorizer widened to `unsigned __int128`. |
| `fermat_shift128-a.c` | 128-bit variant that uses Newton's method for the integer square root. |

### Building and running

```sh
# Coppersmith demo (needs sympy)
pip install sympy
python3 coppersmith_hibits.py [unknown_low_bits]   # default 26

# Close-prime 2048-bit demo (needs libgmp-dev)
cc -O2 -o gen_weak_rsa gen_weak_rsa.c -lgmp
./gen_weak_rsa [target_steps]                      # default 100000

# Shift-only Fermat factorizers
cc -O2 -o fermat_shift     fermat_shift.c
cc -O2 -o fermat_shift128  fermat_shift128.c
cc -O2 -o fermat_shift128a fermat_shift128-a.c
```

The Python LLL is pure Python and exact, so it slows down sharply as the
number of unknown bits approaches the N^(1/4) limit. Around 30 unknown bits it
needs a much larger lattice than is practical without a real reducer such as
fplll.

## Notes

**Attacks and backdoors**

- `klepto.md`: why any weakening has to be visible through N alone, and how weak keys get made.
- `coppersmith.md`, `coopersmith-ChatGPT.md`: a kleptographic backdoor that hides about half of p, encrypted, inside N, then recovers the key with Coppersmith's theorem.
- `hidden.md`: how to plant chosen high bits in N by choosing q after p.
- `making_poly.md`: building the Coppersmith polynomial from known high bits of p.
- `README-coopersmith_hibits.md`: notes on writing and running `coppersmith_hibits.py`.
- `toy-modulus.md`: what a toy modulus is and how it compares with a real 2048-bit one.

**Auditing real libraries**

- `chrome.md`: what Chrome actually generates and only verifies (RSA, ECDHE, ML-KEM).
- `BoringSSL.md`, `BoringSSL-src.md`: what BoringSSL is and where its source lives.
- `BoringSSL-src-weak.md`: audit of BoringSSL's RSA prime generation for close primes, planted bits and weak primality testing.
- `BoringSSL-src-weak-RNG.md`: audit of BoringSSL's CTR-DRBG random number generator.
- `AWS-LC.md`, `AWS-LC-src.md`: what AWS-LC is and where its source lives.
- `AWS-LC-RNG.md`, `AWS-LC-RNG-verify.md`: audit of AWS-LC's RSA key generation, including its |p − q| distance check.

None of these audits found a backdoor.

## Archive

`rsa-crypto-exploration.zip` is an earlier packaged snapshot of the code plus
a write-up on RSA key generation in Ubuntu's libraries (`.md` and `.pdf`).
