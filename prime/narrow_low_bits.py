#!/usr/bin/env python3
"""Stack two heuristics on the 2^(m-1) low-m-bit trial pairs (p', q') consistent
with N mod 2^m (see low_from_n.py), and see whether they narrow the set toward
the true factors.

  step 1: reject pairs whose one-bit counts are more than 4 apart
          (|popcount(p') - popcount(q')| > 4)
  step 2: score survivors by the "1 x 1" gap model (a gap of g zeros before a
          one has probability 2^-(g+1); the leading zero-run of r bits costs
          2^-r), and rank pairs by score(p')*score(q').

Spoiler (and the whole point): neither helps, for different reasons.  The
balance filter never looks at N, so it only reshapes the prior on candidates.
The normalized gap score is UNIFORM -- every width-bit pattern is 2^-width --
so it ranks nothing at all; the apparent discrimination in an earlier version
was a bug (it dropped the leading zero-run, handing sparse numbers like 0x0001
the top score).  The "0x0001 should fail" intuition is really popcount, already
caught by step 1.  Two information-free heuristics compose to one.

Usage:  python3 narrow_low_bits.py [num_low_bits]   (default 16)
"""
import sys

try:
    import rsa_params as rp
except ModuleNotFoundError:
    sys.exit("rsa_params.py not found -- run:  python3 gen_params.py  first")


def popcount(x):
    return bin(x).count("1")


def gap_score(x, width):
    """Probability of the width-bit pattern under the '1 x 1' gap model: a gap
    of g zeros before a 1 costs 2^-(g+1); the leading zero-run of r bits above
    the top set bit (no terminating 1) costs 2^-r.  The lengths tile the whole
    field, so the product is 2^-width for EVERY pattern -- the model is uniform.

    (An earlier version dropped the leading run, which wrongly gave sparse-high
    numbers like 0x0001 the maximum score instead of 2^-width.  The sparsity
    intuition that 0x0001 'should fail' is a popcount fact -- step 1 -- not a
    gap-probability one.)"""
    s = 1.0
    run = 0
    for i in range(width):
        if (x >> i) & 1:
            s *= 2 ** -(run + 1)
            run = 0
        else:
            run += 1
    s *= 2 ** -run                 # leading zero-run, no terminating 1
    return s


def main():
    m = int(sys.argv[1]) if len(sys.argv) > 1 else 16
    mod = 1 << m
    N = rp.N
    n_low = N % mod
    p_true, q_true = rp.P % mod, rp.Q % mod

    # all trial pairs: one per odd p'
    pairs = [(p, (N * pow(p, -1, mod)) % mod) for p in range(1, mod, 2)]
    total = len(pairs)

    print(f"N mod 2^{m} = 0x{n_low:0{(m + 3) // 4}x}   "
          f"true pair (0x{p_true:0{(m + 3) // 4}x}, 0x{q_true:0{(m + 3) // 4}x})")
    print(f"  popcount(p')={popcount(p_true)}  popcount(q')={popcount(q_true)}  "
          f"|diff|={abs(popcount(p_true) - popcount(q_true))}\n")

    # step 1: popcount-balance filter
    surv = [(p, q) for (p, q) in pairs if abs(popcount(p) - popcount(q)) <= 4]
    print(f"step 1  reject if |pc(p')-pc(q')| > 4")
    print(f"  before: {total}   after: {len(surv)}   "
          f"({100 * len(surv) / total:.1f}% kept)")
    print(f"  true pair survives: {(p_true, q_true) in surv}")
    print(f"  (the filter never consulted N -- it only trims lopsided shapes)")
    # the sparsest guess p'=1 is rejected here, not by any gap test:
    q1 = n_low  # q' = N * 1^-1 mod 2^m
    print(f"  e.g. p'=1 forces q'=0x{q1:0{(m + 3) // 4}x} (pc {popcount(q1)}): "
          f"|diff|={abs(1 - popcount(q1))} -> "
          f"{'kept' if abs(1 - popcount(q1)) <= 4 else 'rejected by step 1'}\n")

    # step 2: joint gap-model score -- which is uniform, so it ranks nothing
    scores = [round(gap_score(p, m) * gap_score(q, m), 20) for (p, q) in surv]
    levels = set(scores)
    print(f"step 2  score survivors by gap-model score score(p')*score(q')")
    print(f"  distinct score levels among {len(surv)} survivors: {len(levels)}")
    if len(levels) == 1:
        print(f"  -> uniform ({scores[0]:.3e} = 2^-{2 * m}); the gap score ranks "
              f"NOTHING")
        print(f"     (it cannot even reject p'=1: 0x0001 scores the same as "
              f"everyone)")
    print(f"\n-> the low-{m}-bit set stays at effective size 2^{m - 1}; "
          f"the entropy floor is intact.")


if __name__ == "__main__":
    main()
