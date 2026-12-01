#!/usr/bin/env python3
"""
coppersmith_hibits.py

Coppersmith's "factoring with high bits of p known", end to end, on a toy
RSA modulus -- using only the PUBLIC modulus N and the top bits of one prime.

Pipeline:
  1. Build the modular polynomial  f(x) = x + p_hi,  which has the unknown
     low bits x0 of p as a small root modulo the (unknown) factor p | N.
  2. Build a Howgrave-Graham lattice: several polynomials that all vanish at
     x0 modulo p^m, each scaled by the root bound X so that "small root"
     becomes "short lattice vector".
  3. LLL-reduce the lattice (hand-rolled, exact, Fraction-based).
  4. The shortest vector, rescaled, is an integer polynomial g with x0 as an
     honest integer root. Find it, then p = p_hi + x0 and q = N / p.

Math: for f monic of degree d, a root modulo a divisor p >= N^beta is
recoverable when |x0| < N^(beta^2 / d). Here p ~ N^(1/2) (beta = 1/2) and
d = 1, so the ceiling is N^(1/4) -- i.e. you must know ~the top half of p.

This is textbook cryptanalysis (Coppersmith 1996 / Howgrave-Graham 1997) and
the back half of the kleptographic backdoor discussion: a key generator that
leaks p_hi (e.g. encrypted into N's high bits) lets an attacker run exactly
this and factor the modulus. An HONESTLY generated N never exposes p_hi --
its top bits are independent of the factorization -- so this never starts.

Dependencies: sympy (nextprime, Poly, ground_roots).  No fpylll needed; the
LLL here is pure Python and fine for the toy dimension. At real key sizes the
same construction works with a bigger lattice and an industrial reducer
(fpylll / flatter).

Usage:  python3 coppersmith_hibits.py [unknown_low_bits]   # default 26
"""

import sys
from fractions import Fraction
from sympy import nextprime, Poly, Symbol


# ---------------------------------------------------------------------------
# polynomial helpers: coefficients stored low-degree first, e.g. [c0, c1, c2]
# ---------------------------------------------------------------------------
def pmul(a, b):
    r = [0] * (len(a) + len(b) - 1)
    for i, ai in enumerate(a):
        for j, bj in enumerate(b):
            r[i + j] += ai * bj
    return r


def ppow(a, e):
    r = [1]
    for _ in range(e):
        r = pmul(r, a)
    return r


# ---------------------------------------------------------------------------
# LLL lattice-basis reduction (exact, using Fraction for Gram-Schmidt).
# Input/output: list of integer row vectors. delta is the Lovasz parameter.
# ---------------------------------------------------------------------------
def lll(B, delta=Fraction(99, 100)):
    B = [[int(x) for x in row] for row in B]
    n = len(B)

    def dot(u, v):
        return sum(a * b for a, b in zip(u, v))

    def gram_schmidt():
        Bstar = []
        mu = [[Fraction(0)] * n for _ in range(n)]
        for i in range(n):
            bi = [Fraction(x) for x in B[i]]
            for j in range(i):
                mu[i][j] = Fraction(dot(B[i], Bstar[j])) / dot(Bstar[j], Bstar[j])
                bi = [bi[k] - mu[i][j] * Bstar[j][k] for k in range(n)]
            Bstar.append(bi)
        return Bstar, mu

    def norm2(v):
        return sum(x * x for x in v)

    Bstar, mu = gram_schmidt()
    k = 1
    while k < n:
        # size-reduce row k against the earlier rows
        for j in range(k - 1, -1, -1):
            if abs(mu[k][j]) > Fraction(1, 2):
                r = round(mu[k][j])
                B[k] = [B[k][i] - r * B[j][i] for i in range(n)]
                Bstar, mu = gram_schmidt()
        # Lovasz condition: keep order or swap
        if norm2(Bstar[k]) >= (delta - mu[k][k - 1] ** 2) * norm2(Bstar[k - 1]):
            k += 1
        else:
            B[k], B[k - 1] = B[k - 1], B[k]
            Bstar, mu = gram_schmidt()
            k = max(k - 1, 1)
    return B


# ---------------------------------------------------------------------------
# the attack
# ---------------------------------------------------------------------------
def factor_from_high_bits(N, p_hi, X, max_multiplicity=6):
    """Given public N, the known high part p_hi of a factor, and bound X on the
    unknown low part, recover the factor. Returns (p, q, info) or None."""
    x = Symbol("x")
    f = [p_hi, 1]  # f(x) = x + p_hi ; root (p - p_hi) modulo p

    for m in range(1, max_multiplicity + 1):
        t = m  # number of extra x-shifts (near-optimal for beta=1/2, d=1)

        # polynomials that all vanish at x0 modulo p^m:
        polys = []
        for i in range(m + 1):                     # N^(m-i) * f(x)^i
            polys.append(pmul([N ** (m - i)], ppow(f, i)))
        for j in range(1, t + 1):                  # x^j * f(x)^m
            polys.append(pmul([0] * j + [1], ppow(f, m)))

        D = m + t + 1  # lattice dimension (polynomials have degrees 0..D-1)

        # lattice basis: row = coefficients of poly(xX), i.e. coeff_k * X^k
        B = []
        for pc in polys:
            B.append([(pc[k] if k < len(pc) else 0) * (X ** k) for k in range(D)])

        R = lll(B)

        # each reduced row -> integer polynomial g(x) (undo the X^k scaling)
        for row in R:
            coeffs = [row[k] // (X ** k) for k in range(D)]
            if all(c == 0 for c in coeffs):
                continue
            g = Poly(sum(c * x ** k for k, c in enumerate(coeffs)), x)
            for root, _mult in g.ground_roots().items():
                if root.is_Integer and 0 < int(root) < X:
                    cand = p_hi + int(root)
                    if N % cand == 0:
                        return cand, N // cand, {"m": m, "dim": D, "x0": int(root)}
    return None


def main():
    unknown_low_bits = int(sys.argv[1]) if len(sys.argv) > 1 else 26

    # --- target: a toy RSA modulus (two 64-bit primes -> ~128-bit N) ---
    p = nextprime(0xC3A5_1F2E_9B4D_7A61)
    q = nextprime(0x9F17_6D2B_4E8C_05F3)
    N = p * q

    X = 1 << unknown_low_bits        # bound on the unknown low part of p
    p_hi = p - (p % X)               # KNOWN to the attacker
    x0_secret = p % X                # only used to verify the recovery

    print("=== public input to the attack ===")
    print("N       =", hex(N), "(%d bits)" % N.bit_length())
    print("p_hi    =", hex(p_hi),
          "(known top %d of %d bits of p)" % (p.bit_length() - unknown_low_bits, p.bit_length()))
    print("X bound =", hex(X), "(unknown low bits: %d; N^(1/4) ~ %d bits)"
          % (unknown_low_bits, int(N ** 0.25).bit_length()))
    print()

    result = factor_from_high_bits(N, p_hi, X)
    if result is None:
        print("not recovered -- raise max_multiplicity or reveal more top bits")
        return

    p_found, q_found, info = result
    print("=== recovered (from N and p_hi only) ===")
    print("LLL lattice : multiplicity m=%d, dimension=%d" % (info["m"], info["dim"]))
    print("low bits x0 =", hex(info["x0"]), " correct:", info["x0"] == x0_secret)
    print("p           =", hex(p_found), " divides N:", N % p_found == 0)
    print("q = N/p     =", hex(q_found), " p*q == N:", p_found * q_found == N)
    print()
    print("No knowledge of p or q was used -- only the public N and the top bits of p.")


if __name__ == "__main__":
    main()
