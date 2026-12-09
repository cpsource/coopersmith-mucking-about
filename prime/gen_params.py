#!/usr/bin/env python3
"""Generate realistic RSA-style parameters and write them to rsa_params.py.

Python has no header files; the equivalent is a module you import. This writes
rsa_params.py (P, Q, N, BITS) which low_bits.py then "includes" via import.

Usage:  python3 gen_params.py [bits_per_prime]   (default 512 -> 1024-bit N)
"""
import os, sys, secrets


def is_probable_prime(n, rounds=40):
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % p == 0:
            return n == p
    d = n - 1
    r = 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(rounds):                 # Miller-Rabin, random secret bases
        a = secrets.randbelow(n - 3) + 2
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def rand_prime(bits):
    while True:
        n = int.from_bytes(os.urandom(bits // 8), "big")
        n |= (1 << (bits - 1)) | (1 << (bits - 2)) | 1   # top two bits set, odd
        if is_probable_prime(n):
            return n


def main():
    bits = int(sys.argv[1]) if len(sys.argv) > 1 else 512
    if bits % 8 or bits < 16:
        sys.exit("bits must be a multiple of 8 and >= 16")
    p = rand_prime(bits)
    q = rand_prime(bits)
    while q == p:
        q = rand_prime(bits)
    if p > q:
        p, q = q, p                          # convention p < q
    N = p * q
    with open(os.path.join(os.path.dirname(__file__) or ".", "rsa_params.py"), "w") as f:
        f.write('"""Generated RSA parameters (the \'header\'). Do not edit by hand."""\n')
        f.write(f"BITS = {bits}\n")
        f.write(f"P = {p}\n")
        f.write(f"Q = {q}\n")
        f.write(f"N = {N}\n")
    print(f"wrote rsa_params.py: two {bits}-bit primes, N is {N.bit_length()} bits")


if __name__ == "__main__":
    main()
