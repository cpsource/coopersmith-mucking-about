# Testing whether a large number is prime

Primality tests come in two kinds. **Probable-prime tests** are fast and correct in practice. **Proofs** produce a certificate that the number really is prime. For an RSA setup, p and q should come out prime and N = pq composite. Every test below calls N composite almost instantly, but that tells you nothing about p or q.

## Fast tests (no proof, but reliable)

| Method | Idea | Weakness |
|---|---|---|
| **Trial division** | Divide by small primes up to a bound | Only catches small factors. Use it as a quick first filter. |
| **Fermat** | Check whether aⁿ⁻¹ ≡ 1 (mod n) | Carmichael numbers (561, 1105, …) pass for every base a coprime to n. Don't rely on it alone. |
| **Miller–Rabin** | Write n−1 = 2ˢ·d and check the sequence a^d, a^{2d}, … for a −1 or a 1 that comes too early | A composite passes one random base with probability at most ¼, so k bases leave at most 4⁻ᵏ. For n < 3.3×10²⁴, the first 13 primes as bases make the answer exact. This is what OpenSSL and AWS-LC (`BN_primality_test`) use, with round counts from FIPS 186. |
| **Baillie–PSW** | Miller–Rabin with base 2, plus a strong Lucas test | No composite is known to pass, even though none has been proven impossible. Used by GMP, PARI's `ispseudoprime`, sympy and Mathematica. This is the best quick test for "is it prime?" |

## Proofs (a certificate anyone can check)

- **Pocklington / Lucas (n−1 methods):** you factor n−1 partly or fully, then find a witness. This is easy when you build the prime yourself, which is how provable-prime generation works (Maurer's method, Shawe-Taylor in FIPS 186).
- **ECPP (elliptic curve primality proving):** the practical choice for general numbers with thousands of digits. It produces a certificate that can be checked independently. PARI's `isprime` and Primo use it.
- **APR-CL:** deterministic and fast up to a few thousand digits.
- **AKS:** deterministic and runs in polynomial time, which matters in theory but makes it far too slow in practice.
- **Special forms:** for example, the Lucas–Lehmer test for Mersenne numbers 2ᵖ−1.

## For the RSA case

- **Testing p and q:** Miller–Rabin with about 64 rounds, or Baillie–PSW, is the standard. Use ECPP only if you need a proof.
- **Testing N:** any test shows it's composite in milliseconds. That's a different problem from factoring it. A Miller–Rabin failure only occasionally leaks a factor, through a gcd with a nontrivial square root of 1.
- **Quick checks worth adding:** gcd(p−1, e) = 1, p ≠ q, and |p − q| large. If p and q are close, Fermat factoring breaks N (see the `fermat_shift*.c` files in the parent folder).

## Tools

On this machine, `openssl` and coreutils `factor` are installed. sympy, gmpy2, PARI/GP and Sage are not.

```bash
openssl prime 104729               # Miller–Rabin; add -hex for hex input
openssl prime -generate -bits 512  # generate a probable prime
factor 1000000016000000063         # fine up to ~40 digits, unusable for RSA sizes
```

For better tools:

- `pip install sympy gmpy2`: Baillie–PSW, and `sympy.factorint`
- `sudo apt install pari-gp`: `isprime` gives an actual proof; `ispseudoprime` is Baillie–PSW

## Can you make Miller–Rabin fail to detect a composite after 64 rounds?

Only if you control the bases. It comes down to who picks them.

- **Secret, random bases (fresh each call):** no. For *any* odd composite n, at least ¾ of the bases in [2, n−1] are witnesses that expose it. Each round with a secret random base catches a composite with probability ≥ ¾, so 64 rounds leave at most 4⁻⁶⁴ ≈ 3×10⁻³⁹. A composite can't beat that without knowing the bases in advance. The ¾ bound is close to tight — some composites have exactly ¼ non-witnesses — but ¼ per round still collapses over 64 rounds.
- **Fixed or predictable bases:** yes, easily. Many libraries use a fixed small-prime base list for speed. If you know that list, you can hand over a composite built to pass all of it. This is the **"Prime and Prejudice"** attack (Albrecht, Massimo, Paterson, Somorovsky, 2018): craft n (a Carmichael-style product of a few primes, via CRT) so every base in the target set lands on −1 or 1 at the right step. A malicious "prime" in DH parameters or a crafted key then sails through a victim's fixed-base check.

| Base choice | Can a composite pass 64 rounds? |
|---|---|
| Secret, random, fresh each call | No — 4⁻⁶⁴ |
| Fixed list (first k primes) | Yes, if the attacker supplies n and knows the list |
| Attacker learns/sets the RNG seed | Yes |

**Defenses:** draw bases from a CSPRNG; never trust a fixed base set on attacker-supplied numbers; for untrusted parameters use **Baillie–PSW** (no known composite passes it) or a real proof (ECPP).

Relevant to the AWS-LC notes: `BN_primality_test` draws its bases from `BN_rand_range` over the library RNG, not a fixed list, so this attack doesn't apply to the numbers it tests — provided the RNG is sound, which ties back to the RNG review in the other `.md` files.

### Demo: `mr_demo.py`

`python3 mr_demo.py` (stdlib only) shows it concretely. It implements a strong-probable-prime round, a naive `is_prime_fixed` (fixed public bases), and a sound `is_prime_random` (64 secret random bases), then runs both against documented **strong pseudoprimes** — smallest composites that pass every one of the first *k* primes as bases (Jaeschke 1993; Sorenson & Webster 2015). For example:

```
n = 3317044064679887385961981 = 662774419 * 5006300429537123  (composite)
  fixed checker, bases = first 13 primes [2,3,5,7,...,41]
    is_prime_fixed  -> PRIME (WRONG!)
    is_prime_random -> composite
```

Each number fools the fixed checker whose base set it targets, while the random-base checker catches all of them. These are the documented worst cases for small fixed sets; "Prime and Prejudice" generalizes the construction to any chosen base set and to cryptographic sizes.

## Do the small numbers have to be prime?

Small primes show up in two roles. In neither is primality actually *required*.

- **Trial-division divisors.** Dividing a candidate by 4 is pointless — anything divisible by 4 is already caught by 2, and anything divisible by 9 by 3. Every composite divisor is redundant because its prime factors are already in the list. Using primes is an efficiency choice, not a correctness one. OpenSSL and AWS-LC both trial-divide by a table of small primes for exactly this reason.
- **Miller–Rabin bases.** Any integer in [2, n−2] is a valid base. The random-base test (what libcrypto does) draws bases from the whole range, so most are composite — fine, the ¾-witness guarantee holds for every base. The "first k primes" sets used by fixed deterministic checkers (OEIS A014233) are just a convention; primes are the canonical choice and happen to be non-squares (see below).

So the small primes everywhere here are convention and efficiency, not a rule.

## Are perfect-square bases avoided?

A perfect-square base *is* a weaker witness, but no mainstream library avoids them explicitly — and it doesn't need to.

**Why squares are weak.** If a = b², then a's Miller–Rabin sequence is b's sequence squared, so a is a liar whenever b lands on ±1. A square base inherits b's liars and can only do worse, never better — strictly less information than testing b. Measured over all coprime bases (`python3 -c` against the `mr_demo` helpers), integer-square bases are strong liars about twice as often as random ones:

| n | liar rate, all bases | liar rate, square bases |
|---|---|---|
| 1729 | 12.4% | 50.0% |
| 2047 | 12.4% | 25.6% |
| 2821 | 12.4% | 50.0% |
| 25326001 | 10.0% | 20.1% |
| 49141 | 18.8% | 27.9% |

**Why no one filters them out.**

1. *Random sampling makes it moot.* Bases are drawn randomly from [2, n−2]; perfect squares have density 1/√n, so for an RSA-size n a random base is essentially never an integer square. The bad case doesn't occur.
2. *It wouldn't break the bound anyway.* The ≤¼ liar bound per round holds over all bases; squares being overrepresented among liars is a constant-factor nuisance inside that bound, not a hole in it. 64 random rounds still give 4⁻⁶⁴.
3. *The convention sidesteps it for free.* Fixed deterministic sets use prime bases, which are automatically non-squares, so the issue never arises there either.

"Avoided" is the wrong frame: libcrypto never *selects* squares (random bases + prime-only fixed sets), so there's no avoidance code. The rule only bites if you hand-pick a deterministic base set yourself — then skip squares like 4 or 9.
