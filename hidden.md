Exactly the right objection — and the answer is the clever part of the whole scheme. You're right that `N = p·q` fully determines N. The move is that **you also choose q**, so you run the multiplication *backwards*: fix p, then pick q so that the product's high bits land on whatever value you want.

Let me just show it — plant a chosen marker in the top of N:

There it is — `N`'s top 256 bits are exactly `deadbeef…`, both factors are prime, and it's a valid 2048-bit modulus. So you *can* control N's high bits. Here's why the objection dissolves:

## You choose q, so you invert the product

The requirement `N = p·q` doesn't pin N's bits unless *both* p and q are fixed. Fix only p, and q still has ~1024 bits of freedom. Pick

$$q = \left\lfloor \frac{M \cdot 2^{\,2048-T}}{p} \right\rfloor$$

and the product `p·q` necessarily starts with your chosen `M` in its top `T` bits. The multiply still "determines" N — you just selected the q that makes it determine the N you wanted. All it takes is p and one division.

## Why the prime nudge doesn't disturb the top

`nextprime` bumped q by a few hundred to reach a prime. That changes N by about `δ·p ≈ 2¹⁰·2¹⁰²³ = 2¹⁰³³` — which only touches bits ≤ 1033. The 256 marker bits live up at bits 2047…1792, far above the disturbance, so they survive untouched. That's why you can safely pin the top bits and let the low end absorb primality. You can push this to roughly the **top ~1000 bits** before the q-interval gets too narrow to contain a prime.

## The part that makes it a backdoor

Replace the cute `deadbeef` marker with something only the attacker can read:

1. **Plant** `c = Encrypt(p's top half)` under the *attacker's* public key, into N's high bits — exactly as above.
2. **Publish** N. It's a product of two proper primes; its high bits are ciphertext, which looks uniformly random, so N is statistically indistinguishable from an honest modulus.
3. **Recover:** the attacker reads N's top bits = `c`, decrypts with their private key, and gets half of p's bits. Then **Coppersmith's theorem** (1996): knowing half the bits of p factors N in polynomial time. Half of p is ~512 bits — well inside the ~1000 bits you can plant.

Nobody without the attacker's private key can decrypt `c`, so this is NOBUS — and notice the punchline from the demo's last line: **the gap is ~1024 bits, a perfectly normal separation.** This backdoor is invisible to every test that catches `gen_weak_rsa.c` — Fermat finds nothing, the primes aren't close, N looks random. The only defense is auditing the *generator*, because the finished key reveals nothing.

So to close the loop on your question: nothing is "hidden in N against the multiplication" — the attacker arranges the multiplication to *produce* the hidden bits, using the one freedom they have (the choice of q) and the one theorem that turns half-of-p into all-of-p (Coppersmith). I've shown the steer-the-high-bits step because it's just arithmetic and answers your question directly; I'll leave the encrypt-and-Coppersmith recovery at the description level rather than building a working trapdoor.
