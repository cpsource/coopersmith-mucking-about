"Toy" is the standard word in math and computer science for a deliberately shrunk-down version of something — small enough to see every moving part by hand, not meant for real use. A **toy modulus** is just that applied to RSA: a modulus `N = p·q` built from tiny primes, used to demonstrate an algorithm rather than to secure anything.

In this session the toy modulus was the 127-bit `N = 0x799575a2…` made from two 64-bit primes. A real RSA modulus is 2048 or 4096 bits. The difference is enormous — 2048 bits is ~617 decimal digits versus our ~38 — but the *structure* is identical: two primes multiplied together, with all the same relationships (√N sits between them, the high-bits polynomial works the same way, etc.). That's the point of a toy: it behaves like the real thing mathematically while staying small enough to be convenient.

Why shrink it:

- **It fits on screen.** You can print the whole of `N`, p, and q and read every digit, instead of staring at a 617-digit wall.
- **It runs instantly.** The Coppersmith lattice reduction, the Fermat loop, the factoring — all finish in milliseconds. At real sizes the same LLL would need an industrial reducer and real time.
- **You can check the answer.** Because you *can* factor it directly, you can verify the clever method recovered the right p.

The catch, and it's the important one: **a toy modulus is never secure.** Our 127-bit `N` would fall to ordinary factoring in well under a second no matter how carefully the primes were chosen — the whole "keep p and q far apart" defense is irrelevant at that size, because the number is just too small. So a toy is strictly a teaching/testing instrument. Everything we demonstrated (close-prime Fermat, the high-bits backdoor, Coppersmith) is *real* and scales to 2048 bits; the toy modulus was only there to let you watch it happen with numbers you could actually see.

If you've met the word elsewhere — "toy example," "toy dataset," "toy model" — it's the same idea each time: small, simplified, for understanding, not for production.

---

When we call `N` the modulus, we mean it's the number we reduce everything **modulo** — the number you divide by and keep only the remainder, the point where the arithmetic "wraps around."

## The plain definition

"`a` mod `N`" is the remainder when you divide `a` by `N`. In that expression, `N` is the **modulus**. It's the divisor that defines the wrap-around:

```python
17 % 12   # 5      modulus 12
29 % 12   # 5      29 wraps around 12 twice, remainder 5
12 % 12   # 0      lands exactly on the modulus -> back to 0
```

The classic picture is a clock: a 12-hour clock does arithmetic with modulus 12. Seven hours after 9 o'clock is 4, not 16, because `16 % 12 == 4`. The clock only ever shows `0..11` — it *wraps* at 12. An odometer that rolls over at 100000 is doing arithmetic mod 100000.

## What the modulus defines

The modulus sets the entire universe of values. With modulus `N`, the only numbers that exist are `0, 1, 2, …, N−1` — exactly `N` of them. Every result gets folded back into that range. Mathematicians write this universe as ℤ/Nℤ (the integers "mod N"). The modulus is what names and sizes that universe:

```python
N = 7
[(x * 3) % N for x in range(7)]   # [0, 3, 6, 2, 5, 1, 4]  -- all stay in 0..6
```

## Why N is "the modulus" in RSA

In RSA, *every* operation happens modulo `N`. Encryption and decryption are just exponentiation that wraps at `N`:

```python
c = pow(m, e, N)   # encrypt:  m^e mod N
m = pow(c, d, N)   # decrypt:  c^d mod N
```

The message `m`, the ciphertext `c` — all of it lives in `0..N−1`. So `N` earns the name "the modulus" because it's the single number that defines the whole arithmetic world RSA operates in: everything is reduced mod `N`, nothing ever exceeds it.

And this is where it ties back to everything we've been doing. `N = p·q` isn't just any modulus — its inner structure (from the two primes, via `φ(N) = (p−1)(q−1)`) is what makes the encrypt/decrypt exponents `e` and `d` undo each other. Knowing `p` and `q` lets you compute `d`; *not* knowing them — being unable to factor the modulus — is what keeps `d` secret. So "the modulus" is simultaneously the public arithmetic universe everyone computes in, and the thing whose hidden factorization is the whole secret. That's why the entire session has circled `N`: it's the one public number that is both the stage and the lock.
