#!/usr/bin/env python3
"""Why a fixed base set is dangerous, and a secret random one is not.

A single Miller-Rabin round with base a declares n a "strong probable prime"
if the sequence a^d, a^2d, ... (n-1 = 2^s * d) hits -1, or starts at 1.

For any odd composite n, at least 3/4 of the bases in [2, n-1] are WITNESSES
that expose it. So a secret, random base catches a composite with probability
>= 3/4, and 64 rounds leave at most 4^-64 ~ 3e-39.

But if the base set is FIXED and known, an attacker picks n to dodge exactly
those bases. Below are documented "strong pseudoprimes": composites that pass
every base in the first-k-primes set. A naive fixed-base checker calls them
prime; a random-base checker catches them with overwhelming probability.

This is the core of the "Prime and Prejudice" attack (Albrecht, Massimo,
Paterson, Somorovsky, 2018), which generalizes it to numbers crafted against
any chosen base set.

Pure-Python, stdlib only. Run:  python3 mr_demo.py
"""

import random

FIRST_PRIMES = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47]


def strong_probable_prime(n, a):
    """True if n is a strong probable prime to base a (one Miller-Rabin round)."""
    if n < 3 or n % 2 == 0:
        return n == 2
    a %= n
    if a == 0:
        return True  # base is a multiple of n; vacuous, not a witness
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    x = pow(a, d, n)
    if x == 1 or x == n - 1:
        return True
    for _ in range(s - 1):
        x = x * x % n
        if x == n - 1:
            return True
    return False


def is_prime_fixed(n, bases=FIRST_PRIMES):
    """Naive checker: Miller-Rabin against a FIXED, public base list.

    Fast and reproducible, but defeatable: an attacker who knows `bases`
    can hand you a composite that passes every one.
    """
    return all(strong_probable_prime(n, a) for a in bases)


def is_prime_random(n, rounds=64, rng=None):
    """Sound checker: Miller-Rabin against SECRET, random bases.

    Each round catches an odd composite with probability >= 3/4, so after
    `rounds` rounds a composite survives with probability <= 4^-rounds.
    """
    if n < 3 or n % 2 == 0:
        return n == 2
    rng = rng or random.SystemRandom()
    return all(strong_probable_prime(n, rng.randrange(2, n - 1))
               for _ in range(rounds))


# Smallest composites that are strong pseudoprimes to EVERY one of the first k
# primes as bases (Jaeschke 1993; Sorenson & Webster 2015). Each dodges the
# whole fixed base set up to that prime -- so a fixed-base checker using those
# bases is fooled, yet they are all genuinely composite.
#   (number, how many leading primes it fools, its factorization)
PSEUDOPRIMES = [
    (3215031751,                 4,  "151 * 751 * 28351"),
    (3474749660383,              6,  "1303 * 16927 * 157543"),
    (341550071728321,            8,  "10670053 * 32010157"),
    (3825123056546413051,        11, "149491 * 747451 * 34233211"),
    (318665857834031151167461,   12, "399165290221 * 798330580441"),
    (3317044064679887385961981,  13, "662774419 * 5006300429537123"),
]


def main():
    print("=" * 70)
    print("Strong pseudoprimes: composites that pass a FIXED base set")
    print("=" * 70)
    print(f"Fixed checker uses the first {len(FIRST_PRIMES)} primes as bases:")
    print(f"  {FIRST_PRIMES}\n")

    print("For each n, the fixed checker uses exactly the base set n targets")
    print("(the first k primes) -- the set a matching attacker would choose.\n")

    for n, k, factZ in PSEUDOPRIMES:
        bases = FIRST_PRIMES[:k]
        fixed = is_prime_fixed(n, bases)      # public bases the attacker targeted
        rand = is_prime_random(n, rounds=64)  # secret, random bases
        print(f"n = {n}")
        print(f"  n = {factZ} (composite)")
        print(f"  fixed checker, bases = first {k} primes {bases}")
        print(f"    is_prime_fixed  -> {'PRIME (WRONG!)' if fixed else 'composite'}")
        print(f"    is_prime_random -> {'PRIME (WRONG!)' if rand else 'composite'}")
        print()

    print("=" * 70)
    print("Sanity check: both agree on genuine primes and obvious composites")
    print("=" * 70)
    for n in [104729, 1000003, 2**61 - 1, 561, 1105, 294409]:
        print(f"n = {n}: fixed -> {is_prime_fixed(n)!s:>5},  "
              f"random -> {is_prime_random(n)!s:>5}")

    print()
    print("Takeaway: fixed bases are fooled by numbers built to dodge them.")
    print("Secret random bases make that impossible -- a composite survives")
    print("64 rounds with probability at most 4^-64 ~ 3e-39.")


if __name__ == "__main__":
    main()
