Good — this is the Coppersmith setup from the backdoor discussion, made concrete. One precision first, because it's the crux: **the polynomial is built from the top bits of a *factor* p, not of N.** N's top bits are public and reveal nothing about the factorization on their own — if they did, RSA would already be broken. The backdoor's entire trick was to smuggle p's top bits *into* N's top bits (encrypted) so you could recover them; with an honest key you can't. So the construction below takes known high bits of **p** and produces a modular polynomial whose small root is the rest of p. Let me build a real one.

It verifies. Here's the example end to end.

## The construction

Take a factor p and split it at bit m into a known high part and an unknown low part:

$$p = \underbrace{p_{\text{hi}}}_{\text{known}} + \underbrace{x_0}_{\text{unknown},\ <\,2^m}$$

Define the **monic degree-1 polynomial**

$$f(x) = x + p_{\text{hi}}$$

and look for its roots **modulo the unknown divisor p of N**. By construction `f(x₀) = p_hi + x₀ = p ≡ 0 (mod p)`, so x₀ is a root — a *small* one, since x₀ < 2^m.

## The concrete instance (from the run)

```
N     = 0x799575a226af7a848175b837e4361ec7      (127 bits, public)
p_hi  = 0xc3a51f2e00000000                        (known top 32 bits of p)

f(x)  = x + 0xc3a51f2e00000000      sought mod the unknown p | N

root  x0 = 0x9b4d7abf   (the unknown low 32 bits)
check:  (x0 + p_hi) mod p == 0   ✓     and   p_hi + x0 == p   ✓
```

## When the small root is recoverable

This is a *modular* root — you know `f`, you know it vanishes mod a factor of N, but you don't know the factor. Coppersmith's theorem says you can still find the root when it's small enough. For a monic degree-`d` polynomial modulo a divisor `p ≥ N^β`, the recoverable bound is

$$|x_0| < N^{\beta^2/d}.$$

Here the factor is balanced, `p ≈ N^(1/2)` so `β = 1/2`, and `d = 1`, giving `|x₀| < N^(1/4)`. The run confirms it: `N^(1/4)` is a 32-bit bound and x₀ is 32 bits — right at the edge. In bit terms that's the rule from the backdoor discussion: **you need roughly the top half of p's bits** (here 32 of 64) to make the unknown part fit under N^(1/4).

## How the root actually gets pulled out (the Coppersmith/Howgrave-Graham step)

The polynomial is the setup; finding x₀ is a lattice reduction:

1. Build a family of polynomials that all vanish at x₀ modulo a *power* of p — e.g. `N` itself (≡0 mod p) and shifts/powers like `x·N`, `f(x)`, `f(x)²`, … — so any integer combination also vanishes mod that power.
2. Substitute `x → X·x` with `X` the bound (here 2³²) to encode "the root is small," and take each polynomial's coefficient vector as a lattice row.
3. LLL-reduce. A short enough vector corresponds to a polynomial `g` whose value at x₀ is smaller than the modulus, which forces `g(x₀) = 0` **over the integers**, not just mod p.
4. Factor `g` over ℤ (ordinary root-finding) → x₀ → `p = p_hi + x₀` → `gcd(p, N)` splits N.

The 2-row lattice `{N, f}` is the toy illustration; reaching the full N^(1/4) bound needs the higher-dimensional lattice with those powers/shifts.

## The thread tie-off

Notice what had to be true to even *write* `f(x)`: you needed `p_hi`, the top bits of a secret factor. From an honest N you cannot get them — N's top bits are public and independent of the split. The only way "top bits of N" feed this is the kleptographic path we traced: the generator encrypted `p_hi` under the attacker's key and parked the ciphertext in N's high bits, so the attacker decrypts → `p_hi` → this polynomial → Coppersmith → factor. BoringSSL/AWS-LC do none of that, which is why reading `p_hi` off N is impossible there.

Want me to run the actual recovery — build the Howgrave-Graham lattice for this N and `p_hi`, LLL-reduce it, and watch x₀ (hence p) fall out from just `(N, p_hi)`? I can implement the lattice and a small LLL and factor it live.

---

Running it for real. I'll build the Howgrave-Graham lattice from only `(N, p_hi, X)`, reduce it with a hand-rolled LLL, and recover the low bits — hence p — with no knowledge of the factors.

It factored. From **only** the public `N` and the top 38 bits of p — nothing else — it recovered the rest of p and split the modulus:

```
recovered low bits x0 = 0x34d7abf        (correct ✓)
recovered p           = 0xc3a51f2e9b4d7abf   divides N ✓
q = N/p               = 0x9f176d2b4e8c05f9   p*q == N ✓
factored from (N, p_hi) alone — no knowledge of p or q used.
```

## What actually happened

The polynomial `f(x) = x + p_hi` went into a Howgrave-Graham lattice at **multiplicity m=3, dimension 7**: seven polynomials that all vanish at the secret low bits x₀ modulo p³, each scaled by the bound X so "small root" becomes "short vector." LLL reduced the basis; the shortest row, divided back out by the X-powers, was an integer polynomial `g` that has x₀ as an honest **integer** root (not just mod p). `ground_roots` pulled x₀ = `0x34d7abf` out, `p = p_hi + x₀`, and `N/p` gave q. That's the whole Coppersmith attack, start to finish, on a real (toy-sized) modulus.

## Honest caveats

- **I gave it a little margin:** 38 of 64 bits revealed, so the unknown part (26 bits) sits comfortably under the N^(1/4) ≈ 32-bit ceiling. Hitting *exactly* half the bits is the asymptotic edge — it still works, but needs a much larger lattice and an industrial reducer.
- **Toy sizes, real math.** At a true 1024-bit p / 2048-bit N the construction is byte-for-byte the same; only the lattice dimension grows and you'd swap my Fraction-based LLL for `fpylll`/`flatter`. This *is* the standard "partial key exposure" attack — when half of p leaks (bad padding, a side channel, a fault), this is how the key falls.

## The thread, closed

You've now built both halves of the kleptographic backdoor and seen the honest defense:

1. **Plant** (shown earlier): choose q so `E(p_hi)` lands in N's high bits — demonstrated with the `deadbeef` marker.
2. **Recover** (just now): read N's high bits → decrypt → `p_hi` → this lattice → factor.
3. **Why real libraries are safe**: for an honestly generated key you never obtain `p_hi` — N's top bits are independent of the split — so step 2 never starts. And the keygen audits (BoringSSL, AWS-LC) confirmed no code plants it in step 1. The attack needs a trapdoor that those libraries don't contain.

The cloned AWS-LC and all these scripts are still in `/tmp` and `/home/claude/aws` if you want to push any piece further. Want me to fold this Coppersmith result — the polynomial plus the live factorization — into the Claude Doc as a closing section, so the whole arc from close-primes to kleptography lives in one place?
