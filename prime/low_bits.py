#!/usr/bin/env python3
"""Show the low-order m bits of p and q, with m given on the command line.

"Includes" the generated header by importing rsa_params (run gen_params.py first).

Usage:  python3 low_bits.py <num_low_bits>
"""
import sys

try:
    import rsa_params as rp
except ModuleNotFoundError:
    sys.exit("rsa_params.py not found -- run:  python3 gen_params.py  first")


def main():
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} <num_low_bits>")
    m = int(sys.argv[1])
    if not (1 <= m <= rp.BITS):
        sys.exit(f"choose m between 1 and {rp.BITS}")

    mask = (1 << m) - 1
    p_low = rp.P & mask
    q_low = rp.Q & mask
    n_low = rp.N & mask

    print(f"N is {rp.N.bit_length()} bits; p and q are {rp.BITS} bits each\n")
    pq = rp.P * rp.Q
    W = max(rp.N.bit_length(), pq.bit_length(), rp.BITS * 2)   # full width
    nb = format(rp.N, f"0{W}b")
    pb = format(pq, f"0{W}b")
    row = 64
    print(f"N and p*q in binary ({W} bits, 64 per row; p*q aligned under N):")
    for i in range(0, W, row):
        print(f"  N   {nb[i:i + row]}")
        print(f"  pxq {pb[i:i + row]}")
        print()
    print(f"p * q == N : {pq == rp.N}\n")
    print(f"low {m} bits:")
    print(f"  p : {p_low}")
    print(f"      0b{p_low:0{m}b}")
    print(f"      0x{p_low:0{(m + 3) // 4}x}")
    print(f"  q : {q_low}")
    print(f"      0b{q_low:0{m}b}")
    print(f"      0x{q_low:0{(m + 3) // 4}x}")

    ok = (p_low * q_low) & mask == n_low
    print(f"\n  (p_low * q_low) mod 2^{m} == N mod 2^{m} : {ok}")
    print(f"  candidate (p_low, q_low) pairs consistent with N mod 2^{m} : "
          f"2^{m - 1} = {1 << (m - 1)}")
    print(f"  -> given only N, these exact low bits are 1 of {1 << (m - 1)} "
          f"equally-valid pairs")


if __name__ == "__main__":
    main()
