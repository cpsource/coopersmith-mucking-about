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

---

# Multiplication as a boolean circuit, and why reversing it is hard

This is the flip side of primality: RSA multiplies two primes forward cheaply, and its security is that nobody can run that multiply backward. Treating the multiplier as a pile of boolean gates makes the asymmetry concrete.

## Multiplication as a circuit

Multiply A = aₖ₋₁…a₀ by B = bₖ₋₁…b₀. The product P fits in **2k bits** (since (2ᵏ−1)² < 2²ᵏ), so there are **m = 2k** output functions, one boolean expression per output bit.

The shift-and-add starts by forming every pairwise product pᵢⱼ = aᵢ ∧ bⱼ — an **n×n grid of k² AND gates**, the "boolean array." Output bit k is the sum of the anti-diagonal where i+j=k, plus carries from below:

- P₀ = a₀b₀
- P₁ = (a₀b₁) ⊕ (a₁b₀), carry c₁ = a₀b₁ ∧ a₁b₀
- higher bits fold in the carries below them

**How big, two regimes:**

| Representation | Size |
|---|---|
| Partial-product array | k² ANDs |
| Full array multiplier (carries reused as wires) | ~6k² gates, O(k²) |
| Flat two-level SOP per output bit (inputs only, no carries) | exponential |

The circuit is cheap (O(k²)) *because* the carries are shared intermediate wires. If you refuse intermediate variables and demand each output bit be one flat expression of the inputs, it blows up: the middle bit of multiplication is provably **not in AC⁰**, so any constant-depth (depth-2 SOP included) form is superpolynomial. Flattening the carries is what kills you.

## Reversing it: gates destroy information

"Reverse" has three meanings that come apart:

1. **Negate** the expression — trivially always possible (NOT / De Morgan).
2. **Invert** the function (inputs from output) — only clean if the function is a bijection, and almost none are. `AND` output 0 could be 00/01/10; `OR` output 1 could be 01/10/11. The gate throws the inputs away.
3. **For multiplication specifically** — the map is many-to-one (12 = 3×4 = 2×6), so there isn't even a unique inverse. The RSA exception: a semiprime p·q has an essentially unique factorization, so a unique answer exists — but existence ≠ computability.

You can always *encode* the reverse: Tseitin the circuit to CNF, fix the output bits to N, leave the inputs free → a **SAT instance** that exactly encodes "factor N." Always expressible, always brute-forceable (2ⁿ), NP-hard in general.

### What each gate loses

A 2-in/1-out gate drops ≥1 bit of input information:

| Gate | Ambiguity given the output | Info to supply |
|---|---|---|
| NOT | none (bijection) | 0 bits |
| XOR / XNOR | preimage always {00,11} or {01,10} | exactly 1 bit (keep one input) |
| AND | out=1 → 11 known; out=0 → one of {00,01,10} | 0, or ~1.58 bits |
| OR | out=0 → 00 known; out=1 → one of {01,10,11} | 0, or ~1.58 bits |

XOR is the "good" gate: loses exactly one bit, cleanly (why CNOT is reversible). AND/OR are information sinks — to *guarantee* reversal you must keep **both** inputs (3 preimages won't fit in 2 slots; this is why the reversible embedding of AND, the Toffoli gate, keeps both inputs).

### What you'd need to reverse the whole multiplier

The discarded internal wires are the k² partial products plus O(k²) carry bits. Hand over all of them and reversal is trivial. So the side information needed is **O(k²) bits** — a full consistent assignment of every carry and partial product. But the minimal sufficient key is far smaller: **one factor, p — just k bits.** Then q = N/p and every internal wire is forced. That is the trapdoor, in gate language.

## Why the obvious attacks don't get traction

**Store possibility sets and continue.** Tagging a wire "one of {00,01,10}" is classical set-valued propagation — fine, but the sets are *correlated* (AND=0 forbids 11), so you must store joint tuples, not per-wire sets. Each ambiguous AND multiplies the count by up to 3 → ~3^(k²). Compress it (BDD/CNF) and you've literally built a SAT solver; worst case still exponential. The stored set *is* the search space.

**Prune as you go.** Exactly what real solvers do (unit propagation + backtracking + conflict learning = CDCL). It's spectacular on most problems because contradictions surface early and shallow. Multiplication starves it: carries create long-range dependencies, so a wrong high guess isn't contradicted until it collides with low bits many levels later — contradictions live deep, little gets pruned, effective search ≈ 2ᵏ. Proof-complexity fingerprint: "prune as you go" is a resolution refutation, and resolution has exponential lower bounds on arithmetic formulas, so a short one *cannot* exist in general. Pruning only wins when the factors have structure — and every classical algorithm is a structural prune (Fermat: p,q close; Pollard p−1: p−1 smooth; trial division: small factor; GNFS: algebraic). RSA keygen deliberately denies all of them.

**Use that the inputs are prime.** Barely helps. Primes are dense (~1/(k·ln2)), so the constraint shaves only a factor of ~k off 2ᵏ — polynomial off an exponential (2¹⁰²⁴ → ~2¹⁰¹⁴·⁵). Worse, primality is a *global* property: it gives the pruner no early traction, firing only once the number is fully determined (where you could just divide). And you don't even need it — any nontrivial factor breaks RSA, and N's factorization is unique, so any divisor you find is automatically prime. Primality is a uniqueness guarantee, not a search lever. The only local crumbs: both factors odd (low bit 1), ≡ ±1 mod small primes — O(1) bits.

## Forward/backward 1/0/X propagation

Running the circuit with known bits filled and unknowns marked X, iterated forward/backward to a fixed point, is a standard method (three-valued simulation + implication, as in ATPG / circuit-SAT). On the multiplier it stalls at the second bit. With p,q odd (a₀=b₀=1):

- P₀ = a₀b₀ = 1 ✓
- P₁ = a₀b₁ ⊕ a₁b₀ = a₁ ⊕ b₁ = known → you learn **a₁ ⊕ b₁ = P₁**: one equation, two unknowns

That's a *relation between wires*, which per-wire 0/1/X **cannot store** — so a₁, b₁ both stay X and the XOR fact evaporates. Everything above the lowest bit freezes to X.

Structurally: it's 2k equations (output bits) in 2k unknowns (input bits), but the equations are **nonlinear** (every carry/partial product is a product aᵢbⱼ — this is the MQ problem over GF(2), NP-hard), and **each new output bit introduces two new unknowns** plus carries. You're never locally ahead, so there's no triangular order to zip up — propagation can't make progress and you fall back to search.

### Running a primality test on 1/0/X

Worst possible thing to try. Miller–Rabin computes a^d **mod n**, and the reduction depends on the *entire* value of n, so one X bit smears X across the whole word within one modular squaring → all-X, no verdict. The cheap composite detectors are global too (n mod 3 depends on all bits). The only local primality fact is oddness.

But the question points at the one place incremental reasoning *does* work — not primality, the **product constraint mod 2ᵐ**. Carries flow upward only, so p·q ≡ N (mod 2ᵐ) depends only on the low m bits, and since p is odd (invertible mod 2ᵐ) the low m bits of p **determine** the low m bits of q. You can build a factorization from the LSB up (Hensel lifting). Why it doesn't break RSA: lifting one bit gives `pₘ ⊕ qₘ = known`, which has **two** solutions, so consistent low-bit prefixes double every bit (~2ᵐ live branches) — and primality can't prune them because it's global. The structure is incremental but branches exponentially.

## Guessing the carries

Tempting: guess the carries to decouple the columns. Three problems.

1. **The count is Θ(k²), not Θ(k).** A k×k multiply has ~k² full-adder cells, each with a carry. Guessing them all is ~2^(k²) ≈ 2^(10⁶) for k=1024 — exponentially *worse* than just guessing a whole factor (2¹⁰²⁴).
2. **Carries aren't free variables** — each is a fixed function of a,b. The real degrees of freedom are k bits (p; then q = N/p). Guessing k² carries as independent inflates 2ᵏ genuine possibilities into 2^(k²) guesses, nearly all internally inconsistent (no (a,b) yields that pattern).
3. **It doesn't even finish** — fixing carries linearizes the column sums in the pᵢⱼ, but pᵢⱼ = aᵢbⱼ is still nonlinear. The products you were dodging remain.

**The floor:** the answer has ~k bits of entropy (one factor). No guess-then-solve scheme can guess fewer than ~k well-chosen bits and finish in polynomial time — else it'd be a factoring algorithm. So the minimal encoding is the factor itself: guess k bits, divide, done — still 2ᵏ, still infeasible at 2048 bits. Every other parameterization (carries, partial products) has more unknowns and more redundancy, so it's strictly worse. The hardness has a floor at the k bits of a factor, and no change of variables gets under it.

---

# The 1-bit count (popcount) under multiplication

Does the number of 1-bits in p, q, N relate — and can it help factor N? Short version: one loose deterministic bound, no usable structure, and (checked over 20000 pairs of 16-bit primes) a statistical law that actively kills any popcount-based attack.

## The one deterministic fact: pc(N) ≤ pc(p)·pc(q)

Write p and q as sums of powers of two over their set bits. Then

N = p·q = Σ_{i∈bits(p)} Σ_{j∈bits(q)} 2^(i+j),

a sum of **exactly pc(p)·pc(q)** power-of-two terms. Before carrying that's at most pc(p)·pc(q) ones; carrying only ever *merges* ones (two in a column → one in the next), so it can only reduce the count. Hence

$$\text{pc}(N) \le \text{pc}(p)\cdot\text{pc}(q),$$

with equality only when no two terms share a column (no carries at all). It held in 20000/20000 trials, but it is extremely loose: the bound averaged 81 while actual pc(N) averaged 17.

## No equality, and no modular signature

- There is **no function** pc(N) = f(pc(p), pc(q)); carries destroy it (inputs 8,7 → 20 but 8,10 → 13 in testing).
- Unlike decimal, binary popcount carries **no congruence information.** The digit-sum trick gives digit-sum ≡ n (mod base−1); for binary base−1 = 1, so pc ≡ n (mod 1) ≡ 0 — vacuous. There is no "casting out nines" for bit counts, so popcount tells you nothing modular about N.

## The statistical fact: pc(N) ≈ bits(N)/2, independent of the inputs

Over 20000 pairs of 16-bit primes:

| quantity | value |
|---|---|
| pc(N) ≤ pc(p)·pc(q) | 20000/20000 (100%) |
| pc(N) | min 5, **mean 16.63**, max 28 |
| bits(N)/2 | **15.80** |
| mean pc(p)·pc(q) (the bound) | 81.21 |

pc(N) clusters around **half the product's width** and is essentially **independent of pc(p), pc(q)**. Multiplication is a mixing map: N looks like a random number of its size, so its weight concentrates near bits(N)/2 no matter how heavy or light the factors were. (The small upward bias, 16.63 vs 15.80, comes from N≠0 and both factors having top and bottom bits set.)

## Applying these as pruning rules

Now the real question — can any of this prune the factoring search tree? Each fact, turned into a pruning rule, fails:

1. **The bound pc(N) ≤ pc(p)·pc(q) gives a vacuous constraint.** You know pc(N). Rearranged, a candidate factor must satisfy pc(p) ≥ pc(N)/pc(q). But pc(q) ≤ bits(q) = k, and for an RSA modulus pc(N) ≈ k, so the rule says only pc(p) ≥ k/k ≈ **1** — it rejects nothing except degenerate low-weight numbers (powers of two), which aren't prime anyway. The looseness that made the bound average 81-vs-17 is exactly what makes it worthless as a filter.

2. **Statistical independence means there is no target to aim at.** Pruning by a quantity requires that knowing it about N tells you what to expect of the factors. But pc(N) is independent of pc(p), pc(q) — so pc(N) sets **no target popcount** for p or q. You cannot reject a partial candidate for having the "wrong" weight, because every weight is equally consistent with the observed pc(N).

3. **Popcount is global, so it can't fire early.** During tree search p is only partially assigned; its final popcount isn't fixed until the last bit is set, and pc(N) can't be predicted from a partial p. So popcount yields no early signal — it's the same global-property wall as primality (it only speaks once the number is complete, where you could just divide).

4. **No check-digit at the leaves either.** Even as a last-step consistency test, popcount is useless: the mod-1 digit-sum means there is no popcount congruence to verify (contrast decimal, where digit sums mod 9 *do* catch bad factorizations).

**Conclusion:** the 1-bit counts carry no recoverable information about the factors. The only true relation is a loose inequality that prunes nothing, the statistic that would be needed for pruning (a target) does not exist by independence, and popcount is global and modularly silent. The very mixing that makes pc(N) ≈ half-width is what makes it a dead end for factoring — popcount joins primality on the list of global properties that give the pruner no traction.

---

# Randomness, prediction, and the cost of guessing

Everything above rests on one thing: p is drawn from a good RNG. This section makes that dependence concrete — what "good" buys you, how to measure it, and why it turns guessing into 2^(bits).

## You know the pattern probabilities — and that proves unpredictability

For an independent fair-coin stream, a specific length-L pattern occupies any given window with probability 2⁻ᴸ, and its expected count in n bits is (n−L+1)·2⁻ᴸ. Measured over a 5,000,000-bit stream, every length-5 pattern matched to <0.5%: `10101`, `10001`, `11111`, `00000` all ≈ n/32 — `10101` is exactly as common as `11111`. (Patterns differ in *clustering* and *waiting time* by self-overlap — Conway/Penney effects — but the mean frequency is identically 2⁻ᴸ.)

The decisive part: knowing these frequencies gives **zero predictive power** for the next bit. Measured P(next = 1 | just saw pattern):

| after | P(next=1) |
|---|---|
| 1010 | 0.4996 |
| 1001 | 0.5019 |
| 1000 | 0.5002 |
| 1111 | 0.4981 |
| 0000 | 0.4998 |

For a fair iid stream, P(next bit | entire history) = ½ regardless of history. Pattern statistics describe the ensemble; they predict nothing. So a well-generated p is *statistically typical*, which means *indistinguishable from every other random string* — shared structure can't single it out. The better the RNG, the less any statistical analysis helps; that is the point of using one.

The flip side: these same tests are a real attack **on a weak RNG**. If the generator is biased (P(1)≠½) or correlated (P(next=1 | 1010) ≠ ½), the tables above light up and history *does* predict bits — the mechanism behind biased-stream breaks, Debian OpenSSL's ~2¹⁵-entropy keys, and the Dual_EC backdoor. This is what the NIST SP 800-22 suite (frequency, runs, serial, template tests) checks, and it ties straight to the AWS-LC-RNG notes: the security of p lives in whether those next-bit probabilities really are 0.5000.

## Measuring the AWS-LC RNG directly

Drawn from AWS-LC's own CSPRNG via `aws-lc-build/tool/bssl rand` (which calls `RAND_bytes` — the same generator behind `BN_primality_test`'s Miller–Rabin bases): 128 numbers × 1024 bits. Each number's popcount should sit near 512 = Binomial(1024, ½).

| quantity | expected | actual |
|---|---|---|
| total 1-bits (of 131,072) | 65,536 | 65,562 (+26) |
| fraction of 1s | 0.50000 | 0.50020 |
| per-number popcount mean | 512.00 | 512.20 |
| per-number popcount sd | 16.00 | 16.02 |
| within ±2σ (480–544) | ~95% | 96% (123/128) |
| observed range | ~512 ± 16 | [480, 556] |

A textbook fit: the mean is dead on (+26 over 131,072 bits is ~0.14σ of the expected ±181 fluctuation), and — more telling — the **sd matches** (16.02 vs 16.00), so it's not a stuck or biased stream that merely gets the mean right. The range [480, 556] = −2.0σ to +2.75σ is the tails doing their job; a generator that never left ~512 would itself be a red flag. This is one lightweight slice (frequency only) — it would not catch balanced-but-correlated output, which is what the full NIST suite is for — but AWS-LC's output is exactly what a good CSPRNG should produce.

## How many guesses to hit a 1024-bit number

Since each bit is ½ and stays ½ given any history, guessing "by probabilities" is a coin flip with no edge. Probability of guessing the whole number in one attempt is 2⁻¹⁰²⁴, so the expected number of tries is

**2¹⁰²⁴ ≈ 1.8 × 10³⁰⁸.**

(Enumerating without repeats: expected ~2¹⁰²³, worst case 2¹⁰²⁴.) Scale check: give all ~10⁸⁰ atoms in the observable universe a computer each doing 10¹⁸ guesses/s (≈10⁹⁸/s total), run for the age of the universe (~4×10¹⁷ s) → ~10¹¹⁶ guesses. You need ~10³⁰⁸ — short by ~10¹⁹² universe-lifetimes.

The law underneath: **expected guesses ≈ 2^H**, where H is the entropy of the number. A perfect RNG gives each bit 1 bit of entropy, so H = 1024 and you sit at the full 2¹⁰²⁴. **Knowing the probabilities helps only when H < 1024** — i.e., when the RNG is biased or leaky:

- leak 24 bits of state → H ≈ 1000 → 2¹⁰⁰⁰ (2²⁴ times easier, still infeasible)
- badly broken (Debian, ~2¹⁵ effective) → guessed in tens of thousands

So the "probability of the next bit" is a weapon *only against a weak generator*, where it lowers H and shrinks 2^H. Against AWS-LC's full-entropy output, probabilities give no edge and the cost stays the untouched 2¹⁰²⁴ — the best guessing strategy is no better than blind brute force. That is the entire security argument, reduced to one number.

## Reparameterizing the bits: gaps, symbols, and entropy coding

A tempting idea: don't count entropy as 1024 one-bit symbols, but recode the number as a sequence of **gaps** — the run of 0s between consecutive 1s (the "1 x 1" form). In 1024 random bits there are ~512 ones, hence ~511 gaps, so this representation has only ~512 symbols — seemingly half the units.

It changes nothing, because each gap is a *fatter* symbol. The gaps are geometric: a gap of g (g zeros then a 1) has probability (½)^(g+1).

| gap g | P(g) | optimal code length −log₂P = g+1 |
|---|---|---|
| 0 | 1/2 | 1 bit |
| 1 | 1/4 | 2 bits |
| 2 | 1/8 | 3 bits |
| 3 | 1/16 ≈ 0.0625 | 4 bits |
| g | 2^−(g+1) | g+1 bits |

Measured over 20000 samples: mean gap 0.998 (predicted 1.0), entropy **1.998 bits per gap** (predicted 2.0), the P(g) column matching to <0.5%. So:

(~512 gap-symbols) × (2 bits each) = **1024 bits** — conserved.

Two things make this airtight:

- **The bits are already the optimal code.** Writing a gap of g as "g zeros then a 1" uses exactly g+1 bits = −log₂P(g). The geometric source's optimal (Shannon) code is the unary code, which is literally what the bitstring is. There is nothing to compress — confirmed on the 128 AWS-LC numbers: entropy-coding their gaps gave a compression ratio of **0.9972** (the 0.3% is just the dropped trailing run; nothing actually compresses).

- **Skewed per-symbol probabilities do NOT make any number more likely.** A full number's gap sequence has probability ∏ 2^−(g_i+1) = 2^−Σ(g_i+1) = **2⁻¹⁰²⁴**, uniform — because codeword lengths sum to the bit-count. The per-symbol skew (common small gaps, rare large ones) is exactly cancelled by small-gap numbers having *more* gaps. Every candidate stays tied at 2⁻¹⁰²⁴, so an optimal probability-ordered guesser gains nothing.

This is Shannon's source-coding theorem as a guessing statement: any recoding — 1024 one-bit symbols, ~512 two-bit gaps, any variable-length n-bit alphabet — satisfies expected total length ≥ H = 1024 bits, with equality for a full-entropy source. Entropy coding moves bits between symbols but conserves the total, and leaves guesses ≈ 2^H = 2¹⁰²⁴ untouched. It is the same lesson as reparameterizing the multiplier by carries or partial products: **a change of variables never gets under the entropy floor.**

The only escape is gaps that are *not* geometric — i.e., a biased or correlated RNG. Then the symbols carry < 2 bits each, the stream compresses (ratio < 1.0), some numbers become more likely, and the optimal guesser finishes in 2^H with H < 1024. Compressibility, sub-entropy symbols, and faster guessing are one phenomenon in three guises, and all three mean a weak generator. AWS-LC's 0.9972 says incompressible → full entropy → 2¹⁰²⁴, no shortcut. The gap-compression test is itself just another RNG audit.

---

# Are there primes embedded within a prime?

Two readings, both with real theory, both landing on: no useful structure.

## Nesting by truncation — real but finite and tiny

A **truncatable prime** stays prime as you strip digits off one end. Right-truncatable (drop the last digit): 73939133 → 7393913 → … → 7, and the **largest in base 10 is 73939133** (8 digits). Left-truncatable: the largest is **357686312646216567629137** (24 digits). Both are complete, finite, fully classified lists — they top out around 24 digits. So a **1024-bit prime (309 decimal digits) cannot be truncatable**, and testing confirms it: truncation depth 1 in both directions (drop one digit, primality gone). Base 2 is the same story (binary truncatable primes are also a finite set).

## Prime substrings anywhere — abundant but trivial

If "embedded" means prime contiguous substrings of the digits, there are many — but purely by density, not structure. In a test 1024-bit prime, 42% of 1-digit, 21% of 2-digit, 11% of 4-digit substrings were prime, exactly what PNT predicts (~1/(m·ln10) for an m-digit window). **Any** 309-digit number gives the same crowd, prime or not. Presence of prime substrings says nothing about p.

## Why no deep theory links them

Primality is **base-independent and a property of the whole number** (what divides it); digit substrings are **base-dependent and arbitrary** (change base → every substring changes, primality of p does not). Nothing makes a prime encode or contain smaller primes. Truncatable primes are the one coincidence where the notions touch, and it dies by ~24 digits. The real theory is about primes *near* a number — PNT (density ~1/ln x; ~1 in 710 near 2¹⁰²⁴), Bertrand's postulate (a prime always lies in (m, 2m)), prime gaps — not primes *inside* its digits.

## Experiment: shift a 1024-bit prime right to 1 bit

Generate a random 1024-bit prime, right-shift one bit at a time (drop the low bit), test primality at each of the 1024 lengths. Ten runs:

| run | # primes | bit-lengths that were prime (1024 = p itself) |
|---|---|---|
| 1 | 13 | 1024, 695, 384, 323, 183, 46, 41, 32, 22, 14, 9, 4, 2 |
| 2 | 10 | 1024, 980, 898, 160, 126, 105, 36, 28, 3, 2 |
| 3 | 6 | 1024, 68, 42, 8, 3, 2 |
| 4 | 15 | 1024, 413, 365, 313, 126, 108, 76, 25, 23, 17, 11, 10, 5, 3, 2 |
| 5 | 8 | 1024, 528, 300, 194, 103, 33, 3, 2 |
| 6 | 11 | 1024, 704, 204, 174, 40, 27, 21, 19, 11, 8, 2 |
| 7 | 10 | 1024, 264, 204, 106, 50, 24, 14, 10, 8, 2 |
| 8 | 9 | 1024, 551, 344, 198, 89, 86, 76, 21, 2 |
| 9 | 12 | 1024, 948, 390, 202, 46, 33, 26, 16, 11, 5, 3, 2 |
| 10 | 10 | 1024, 606, 398, 155, 95, 88, 9, 7, 4, 2 |

**counts [13,10,6,15,8,11,10,9,12,10] — mean 10.4, range 6–15.**

The count sits at ~10 every run, matching the heuristic **Σ 1/(m·ln2) ≈ 10.8** over m = 1…1024 — the PNT density summed over every bit-length the shift passes through. It's independent of the start being prime (any 1024-bit start averages the same). The spread 6–15 is just Poisson(10.8) noise (sd ≈ 3.3). Every run tops at 1024 (= p itself) and bottoms at `…3, 2` (primes are dense among tiny numbers); the middle is random scatter, thinning toward high bit-lengths. Binary right-truncatable depth was 1 every time.

**Conclusion:** shifting a prime right just lops off low bits to make an unrelated shorter number. The ~10 primes per sweep are ordinary background density, reproducible and start-independent. There is no "primes nested in primes" structure at 1024 bits — the only meaningful prime is p itself. Embedded/substring primes join popcount and whole-number primality in the "base-dependent or global, no traction" bucket.

## The mirror: dropping the highest-order bit

Running it the other way — clear the most-significant *set* bit each step (binary left-truncation) instead of shifting off the low bit — on the same 10 primes:

| run | # tested | # primes | bit-lengths that were prime (1024 = p itself) |
|---|---|---|---|
| 1 | 518 | 17 | 1024, 758, 656, 239, 237, 180, 172, 160, 104, 81, 47, 16, 11, 8, 6, 4, 2 |
| 2 | 490 | 7 | 1024, 625, 362, 115, 57, 19, 13 |
| 3 | 515 | 13 | 1024, 636, 572, 178, 102, 52, 18, 15, 10, 9, 5, 3, 2 |
| 4 | 510 | 10 | 1024, 100, 66, 27, 14, 9, 7, 5, 3, 2 |
| 5 | 514 | 11 | 1024, 373, 350, 32, 31, 30, 27, 10, 6, 4, 2 |
| 6 | 490 | 6 | 1024, 77, 65, 18, 8, 2 |
| 7 | 502 | 5 | 1024, 28, 16, 8, 3 |
| 8 | 502 | 7 | 1024, 797, 418, 17, 16, 8, 3 |
| 9 | 508 | 9 | 1024, 654, 637, 70, 10, 6, 5, 4, 3 |
| 10 | 494 | 10 | 1024, 436, 421, 185, 72, 50, 47, 42, 7, 2 |

**# primes per run: [17, 7, 13, 10, 11, 6, 5, 7, 9, 10] — mean 9.5** (right-shift was mean 10.4).

The structural difference: this tested only ~**504 values per run**, not 1024 — and that equals **popcount(p)**, because clearing the top *set* bit removes one 1-bit per step (~512 steps) while right-shift removes one position per step (1024 steps). So it visits fewer, sparser bit-lengths. Yet the count barely drops (9.5 vs 10.4): the PNT density 1/(m·ln2) is dominated by small m, and the thinned-out samples were mostly in the high-bit region where primes were rare anyway. The `…3, 2` tails still appear because the final clears land on tiny, prime-dense numbers.

Same conclusion from both directions: no nested-prime structure — just background density at each size. Run #1's 17 and run #7's 5 are the high/low tail noise, like run #3 was for the right-shift.

## Dropping a middle bit — and an artifact that looks like structure

Splice out the middle bit of the binary string each step (keeps the MSB, so bit-length drops by 1 → ~1024 steps). Same 10 primes:

| scheme | # tested | odd fraction | mean primes |
|---|---|---|---|
| right-shift (drop low bit) | 1024 | 51% | 10.4 |
| high-bit drop | ~512 | 100% | 9.5 |
| **middle-bit drop** | 1024 | **100%** | **18.2** |

Per-run middle-drop counts: [18, 14, 17, 17, 19, 15, 24, 21, 18, 19].

The count nearly doubled — and it's an artifact of the operation, not structure in p. Two independent knobs set the expected count: how many bit-lengths you sample, and what fraction are odd (odd numbers are ~2× as likely to be prime, since all evens > 2 are composite). Middle-drop maxes both:

- **Low bit never touched.** The middle index is always ≥ 1, so only interior bits are spliced out; p's bit 0 (= 1, p odd) survives every step → **every value is odd** (1024/1024, verified). Density doubles: ~1/(m·ln2) → ~2/(m·ln2).
- **Still samples all 1024 bit-lengths.**

So expected ≈ Σ 2/(m·ln2) ≈ 21.6 (observed 18.2, under from small-m edge effects). One formula explains all three schemes — **(sampling fraction) × (oddness factor) × 10.8**:

- right-shift: full sampling × 1× (dropped low bit randomizes parity, 51% odd) → ~10.8 (got 10.4)
- high-bit drop: 100% odd (2×) but ~512 values / half sampling (removes a *set* bit each step) → 2 × ½ ≈ ~10.8 (got 9.5)
- middle-drop: 100% odd (2×) × full sampling → ~21.6 (got 18.2)

The lesson is the sharpest in the series: an effect that *looks* like structure (18 vs 10) dissolves into a mundane cause — oddness — on inspection. It's a property of the transformation, not of p. Restrict all three schemes to odd values and they return to ~21. Still no nested-prime structure; just bookkeeping about which residues were kept.

# The low bits of N, and whether any heuristic narrows the factors

`gen_params.py` builds a 1024-bit N = p·q (512-bit p, q) and writes it as `rsa_params.py`; `low_bits.py` dumps N against p·q in binary and confirms they match bit-for-bit.

## N fixes a *relationship* between the low bits of p and q, not their values

`low_from_n.py` makes the point from N alone. Write p = p_low + 2ᵐ·p_hi, q = q_low + 2ᵐ·q_hi. Then N ≡ p_low·q_low (mod 2ᵐ), so **pick any odd guess p′ for the low m bits of p and q′ is forced**: q′ = N·p′⁻¹ (mod 2ᵐ), and p′·q′ ≡ N (mod 2ᵐ) holds automatically (p_low is odd and hence invertible mod 2ᵐ because p is an odd prime). Every odd p′ works, so there are exactly **2^(m−1)** valid (p′, q′) pairs, and the real one is just one of them. For m = 16 that is 32768 pairs all consistent with N mod 2¹⁶ = `0xe6c7`; N cannot pick its own factors out of them.

And the lifting only runs **downward**. The next hex digit up depends on the cross terms p_low·q_hi + q_low·p_hi, i.e. on the *secret* high bits — so the digit above the known window is `known + X (mod 16)` for a full unknown digit X ∈ 0..15, not a known value plus a carry bit. (Concretely, for this N the true low-16 product `0x68bb·0xef65 = 0x61efe6c7` spills `0xf` into the 5th digit, the cross terms add `0xa`, and `(0xf+0xa) mod 16 = 0x9` = N's 5th digit — but you only recover the `0xa` if you already know p_hi, q_hi.) This is the same wall as [the carry-guessing analysis](#guessing-the-carries): a change of variables never gets under the entropy floor.

## Can stacking popcount + gap heuristics prune the 2^(m−1) pairs?

A natural attempt: shrink the candidate set with cheap shape heuristics. `narrow_low_bits.py` stacks the two this repo has already studied, on all 32768 low-16-bit pairs:

1. **Popcount-balance filter** — reject pairs whose one-bit counts differ by more than 4, `|pc(p′) − pc(q′)| > 4`.
2. **"1×1" gap score** — score each number by the [geometric gap model](#reparameterizing-the-bits-gaps-symbols-and-entropy-coding) (a gap of g zeros before a one costs 2^−(g+1); the leading zero-run of r bits above the top set bit costs 2^−r), then rank pairs by score(p′)·score(q′).

| step | result |
|---|---|
| start | 32768 pairs |
| step 1 (balance filter) | 28764 kept (87.8%); true pair survives (pc 9 vs 11, |diff| 2) |
| step 2 (gap score) | **uniform** — all 28764 survivors score 2⁻³² identically; ranks nothing |

Neither helps, and for *different* reasons — the second one is the subtle one:

- **The balance filter never consults N.** It only trims lopsided *shapes*; the 12.2% it removes are rejected by a symmetric prior on candidates, not by anything tied to the target. As the [popcount section](#the-statistical-fact-pcn--bitsn2-independent-of-the-inputs) shows, pc(N) sets **no target popcount** for the factors, so there is nothing for the filter to aim at.
- **The gap probability is uniform, so it ranks nothing.** Because the gap lengths (each internal gap g costs 2^−(g+1), the leading run r costs 2^−r) tile the whole m-bit field, their product is 2^−ᵐ for *every* pattern. So the "1×1 test" gives all survivors the identical score — it cannot prefer the true pair, and it cannot reject even the sparsest guess.

That last point is worth dwelling on, because it is tempting to think a guess like p′ = `0x0001` *should* fail the 1×1 test — it is, after all, fifteen zeros and a single one. It does not: its gap probability is `2⁻¹⁶`, exactly the same as any typical-looking pattern. The feeling that `0x0001` is implausible is a statement about its **popcount** — one 1-bit is a wildly atypical *weight*, a tiny class of strings — not about the probability of that individual string. And popcount is step 1, which handles it directly: p′ = 1 forces q′ = N mod 2¹⁶ = `0xe6c7` (pc 10), so the pair has pc-diff 9 > 4 and is **rejected by the balance filter**, never reaching step 2. The gap test adds nothing the popcount test did not already say. (An earlier version of `narrow_low_bits.py` *appeared* to rank pairs here, with the true pair at a middling 57th percentile — but that was a bug: it dropped the leading zero-run, which wrongly handed sparse-high numbers like `0x0001` the maximum score. The corrected, normalized score is flat.)

Two information-free heuristics compose to an information-free heuristic. The low-16-bit set stays at its full effective size 2¹⁵; the entropy floor is intact. It is the same conclusion as popcount, embedded primes, and whole-number primality: these are **global or modularly-silent** properties, and no stack of them manufactures the one thing an attack would need — a target tied to N.

## Gap frequencies are geometric, but the whole-number score is flat

It is worth separating two claims that sound contradictory. The *individual* gap patterns are **not** uniform — across the 28764 survivors, a gap of g (the pattern `1` `0`×g `1`) appears at the geometric rate 2^−(g+1):

| pattern | gap g | observed freq | geometric 2^−(g+1) |
|---|---|---|---|
| `11` | 0 | 0.583 | 0.500 |
| `101` | 1 | 0.224 | 0.250 |
| `1001` | 2 | 0.105 | 0.125 |
| `10001` | 3 | 0.049 | 0.0625 |
| `100001` | 4 | 0.022 | 0.031 |

So `101` really is ~2× as common as `1001`, ~2× `10001`, etc. (The mild excess of short gaps over 2^−(g+1) is the fixed-16-bit-window edge effect — a short field cannot hold many long gaps.) Yet every *whole* candidate scores the identical 2⁻ᵐ, because the lengths tile the field: a number of common short gaps simply has *more* gaps, and a number with a rare long gap has *fewer*, so ∏ 2^−(gᵢ+1) = 2^−Σ(gᵢ+1) = 2⁻ᵐ regardless. The per-symbol skew is exactly cancelled by the symbol count — [the source-coding identity](#reparameterizing-the-bits-gaps-symbols-and-entropy-coding) again.

**And the real answer is an ordinary draw.** Pooling the true low-16 bits of p (`0x68bb`) and q (`0xef65`) gives only 20 internal gaps, so expect noise, but the mix tracks the prediction:

| gap g | its freq (n=20) | geometric |
|---|---|---|
| 0 | 0.600 | 0.500 |
| 1 | 0.300 | 0.250 |
| 2 | 0.050 | 0.125 |
| 3 | 0.050 | 0.0625 |

Right ordering, each value within one-pattern (~0.05) sampling error. The true pair's whole-number gap score is 2⁻³² — identical to all 28764 survivors. That is the attacker's problem stated as a measurement: the genuine factors do not sit at a peak of the gap distribution or anywhere special in it. They are as geometric-looking as the law requires and no more, so there is no "most-plausible" candidate to bet on — every survivor is exactly as plausible as the real one.

## You can't "1-shot" it, and keeping the top-k doesn't reduce the work

`oneshot_fit.py`. If the flat *probability* won't rank candidates, a tempting move (borrowed from how one picks among LLM samples) is to score each pair by **goodness-of-fit** to the geometric law — the L2 distance between its gap histogram and 2^−(g+1) — then take the single best-fitting pair as a "1-shot" guess. Unlike the probability, this score *does* vary across candidates. It just points at the wrong thing:

- **Top-1 pick** (closest fit to geometric): `p′=0x4325, q′=0xd47b` — **not** the true pair.
- **True pair**: rank **8643 of 28764 (30th percentile)**; **8712** candidates fit at least as well.

The reason is structural. The fit score is computed from a candidate's own bits and **never consults N**, so it is independent of factorhood — and the true factors are a random draw, not the most-textbook-geometric number, so they land mid-pack. Any score you invent to break the flat-probability tie has this defect: the only quantity correlated with the answer is `p′·q′ ≡ N (mod 2ᵐ)`, and every survivor already satisfies it exactly. N is saturated; whatever you add next is noise with respect to the target.

So why not relax from top-1 to **"keep the top 50% by fit"** and at least halve the trials? Because the cut discards the answer as often as it keeps it. Over 40 random (p, q) pairs, the true pair's fit-percentile is essentially uniform (mean **48.4%**, values from 1% to 98%), so it lands in the kept half only **21/35 ≈ 60%** of the time — a coin flip. A target-independent score trades set size against hit probability one-for-one: keep fraction f and you retain the true pair with probability f, so the expected trials to *certainly* find it stay at (|S|+1)/2 — exactly scanning in arbitrary order, no gain. Worse, the balance filter (step 1) is itself target-independent and so **drops the true pair outright in ~12% of trials** (5/40) — it keeps 87.8% of candidates and the true pair, being typical, survives at that same rate.

**The general law:** a filter or ranking shrinks the search only if it is *correlated with the target*. Every statistic in this file — popcount, gaps, geometric fit — is a property of the candidate alone, uncorrelated with which pair actually divides N, so each one either does nothing (flat score) or reshuffles at the cost of a matching drop in hit rate (any non-flat score). The lone target-correlated constraint, `p′·q′ ≡ N (mod 2ᵐ)`, is spent the moment you enumerate the survivors. There is no second one to find — that is the entropy floor, one more time.

### Scaling to 24 bits: nothing narrows, and the filter gets worse

Re-running `oneshot_fit.py 24` moves everything up by a factor of 2⁸ and changes no conclusion:

| | 16 bits | 24 bits |
|---|---|---|
| candidate pairs (2^(m−1)) | 32,768 | 8,388,608 |
| survivors after balance filter | 28,764 (87.8%) | 6,662,126 (79.4%) |
| top-1 fit pick is the true pair? | no | no |
| true pair's fit-rank | 30th pct | 50.3rd pct (3,350,045 / 6,662,126) |
| candidates fitting ≥ as well | 8,712 | 3,352,726 |

The true low-24-bit factors are `0x9768bb / 0xd5ef65` (low 16 bits still `0x68bb / 0xef65`, as they must be). The 1-shot pick is wrong and the true pair sits dead-center by fit, with 3.35 million candidates fitting at least as well.

The one number that moves is the balance filter's own false-negative rate, and it moves the *wrong* way. Popcount spread grows like √m, so `pc(p′) − pc(q′)` has standard deviation ≈ 2.8 at 16 bits but ≈ 3.5 at 24, while the `≤ 4` window is fixed. So the filter keeps fewer candidates as the width grows (87.8% → 79.4%), which means it drops the true pair *more* often — from ~12% at 16 bits to ~20% at 24. A fixed-window, target-independent filter doesn't just fail to help at scale; it deletes the answer at an increasing rate.
