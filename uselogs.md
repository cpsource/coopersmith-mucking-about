Taking logs is a lovely idea — it turns the multiplication into addition — so let me follow it honestly, because it shows *why* no reparametrization helps, and then point at the place where multiplicative structure actually does pay off.

## What log space gives you

`N = p·q` becomes

$$\log N = \log p + \log q.$$

The straddle becomes beautifully symmetric: writing the midpoint `μ = ½·log N`,

$$\log p = \mu - t, \qquad \log q = \mu + t, \qquad t = \tfrac12\log(q/p) \ge 0.$$

So in log space the two factors sit at equal distances `t` on either side of `½·log N`, and finding `p` is "find `t`." For close primes `t ≈ (q−p)/(2√N)` is tiny. Clean picture.

## Why it still won't bisect

Here's the wall, in log form. A logarithm is a **monotone bijection** — it just relabels the axis. It preserves order, so a space that was searchable stays searchable, and a space that wasn't, isn't. Applying it adds no information and, crucially, **creates no oracle that wasn't there.**

To binary-search for `t`, you'd pick a trial `t₀` and need to answer *"is the real `t` below `t₀`?"* — which is

> "does `N` have a factor with `log p ∈ [μ − t₀, μ]`?" = "a factor in the interval `[√N·e^{−t₀}, √N]`?"

That's the exact same "is there a factor in this sub-range" question that has no cheap test. Halving the log-interval is literally halving the integer interval `[√N e^{−t₀}, √N]`; the missing direction oracle is missing in both coordinates. Two more problems the logs expose rather than fix:

- **Any split is consistent.** For *any* real `x`, `log N = x + (log N − x)` holds. The constraint that `e^x` be an actual integer prime factor is the entire difficulty — and logs give you no way to detect integrality, so the additive decomposition is vacuous for locating `p`.
- **Precision.** `p` is one specific integer among ~`√N/ln` candidates. To pin it you'd need `log p` to roughly `log₂ N` bits of precision — and computing a real logarithm to that precision doesn't tell you which integer the factor is; you'd essentially have to know `p` already.

So log space restates the straddle elegantly and changes nothing about the hardness. Same arrow still missing.

## Where multiplicative structure actually works

Your instinct — exploit the multiplicative/additive structure — *is* the right frontier; it just doesn't come out as a log-bisection. It comes out as **congruences of squares**, the real generalization of Fermat:

$$x^2 \equiv y^2 \pmod N, \quad x \not\equiv \pm y \ \Rightarrow\ \gcd(x-y,\ N)\ \text{splits } N.$$

Instead of waiting for `a²−N` to be a perfect square (Fermat, linear in the gap), you collect many relations where `a²−N` is **smooth** (factors over a small prime base), then use **linear algebra** over GF(2) to combine them into a square — Dixon's method → the **Quadratic Sieve** → the **General Number Field Sieve**. That's the actual state of the art, and it genuinely uses the multiplicative structure you're reaching for.

But note where it lands: GNFS runs in **sub-exponential** time, `L_N[1/3] = exp((1.9…)(ln N)^{1/3}(ln ln N)^{2/3})`. That's dramatically faster than the `(q−p)²/√N` walk or trial division — fast enough that it *dictates key sizes* (it's why we use 2048-bit N, not 512). But it is **not polynomial**, and it is **not a log-space binary search**. It beats the linear scan by a completely different mechanism (smoothness + linear algebra), and it still leaves 2048-bit RSA out of reach.

## The meta-point you've now circled to

Every coordinate change you've tried — remainder gradient, the 60% jump, parity/residue skips, the straddle bracket, and now logs — is at bottom a **bijection or a cheap filter** on the same search. Those give constant factors, one-sided starts, and pruning; the good methods already use them. The only things that move factoring are (a) the sieve's smooth-relations machinery, which buys sub-exponential, and (b) Shor's algorithm on a quantum computer, which buys polynomial — and needs hardware that doesn't exist. No relabeling of the classical search, logs included, manufactures the direction oracle that would make it polynomial. That missing oracle is the product RSA sells, and it survives the change of coordinates every time.
