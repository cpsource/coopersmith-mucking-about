#!/usr/bin/env python3
"""Derive candidate low-order bits of p and q from N ALONE (not by reading P,Q).

Key fact: pick any odd guess p' for the low m bits of p; then the low m bits of
q are forced, q' = N * p'^(-1) (mod 2^m), and p'*q' == N (mod 2^m) automatically.
Every odd p' works -> 2^(m-1) valid pairs. The true low bits are just one of them.

Usage:  python3 low_from_n.py <num_low_bits>
"""
import sys
import rsa_params as rp                      # we use ONLY rp.N below (and rp.P/Q to check)


def main():
    m = int(sys.argv[1]) if len(sys.argv) > 1 else 16
    mod = 1 << m
    N = rp.N
    n_low = N % mod

    def q_from_p(p_low):                      # q' forced by the guess p'
        return (N * pow(p_low, -1, mod)) % mod

    print(f"known: N mod 2^{m} = {n_low}\n")
    print(f"relationship:  q' = N * p'^(-1) (mod 2^{m})   for any odd guess p'\n")

    # the true low bits, read from the header ONLY to verify the derivation:
    p_true = rp.P % mod
    q_true = rp.Q % mod
    q_derived = q_from_p(p_true)
    print(f"if p' = {p_true} (the true low bits of p):")
    print(f"   q' = N * p'^(-1) mod 2^{m} = {q_derived}")
    print(f"   true low bits of q         = {q_true}")
    print(f"   match: {q_derived == q_true}\n")

    print(f"other guesses are equally valid mod 2^{m} (wrong only at full width):")
    for p_low in (3, 12345 % mod, mod - 1):
        q_low = q_from_p(p_low)
        ok = (p_low * q_low) % mod == n_low
        print(f"   p'={p_low:>6}  ->  q'={q_low:>6}   p'*q' == N (mod 2^{m}): {ok}")

    print(f"\ntotal valid (p',q') pairs mod 2^{m}: 2^{m-1} = {1 << (m - 1)}  (one per odd p')")
    print(f"the real pair ({p_true}, {q_true}) is 1 of these {1 << (m - 1)} -- N cannot pick it out")


if __name__ == "__main__":
    main()
