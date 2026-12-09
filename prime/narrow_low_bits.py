#!/usr/bin/env python3
"""Stack two heuristics on the 2^(m-1) low-m-bit trial pairs (p', q') consistent
with N mod 2^m (see low_from_n.py), and see whether they narrow the set toward
the true factors.

  step 1: reject pairs whose one-bit counts are more than 4 apart
          (|popcount(p') - popcount(q')| > 4)
  step 2: score survivors by the "1 x 1" gap model -- each gap g (a run of zeros
          before a one) has probability 2^-(g+1); a number's score is the
          product over its gaps.  Rank pairs by score(p')*score(q').

Spoiler (and the whole point): neither helps.  The balance filter never looks
at N, so it only reshapes the prior on candidates; the gap score is a change of
variables on a uniform distribution, so the true pair lands mid-pack in a huge
tie.  Two information-free heuristics compose to an information-free heuristic.

Usage:  python3 narrow_low_bits.py [num_low_bits]   (default 16)
"""
import sys

try:
    import rsa_params as rp
except ModuleNotFoundError:
    sys.exit("rsa_params.py not found -- run:  python3 gen_params.py  first")


def popcount(x):
    return bin(x).count("1")


def gaps(x, width):
    """Runs of zeros before each 1, scanning LSB->MSB across a fixed field.
    Trailing high zeros (above the top set bit) are dropped."""
    g, run = [], 0
    for i in range(width):
        if (x >> i) & 1:
            g.append(run)
            run = 0
        else:
            run += 1
    return g


def gap_score(x, width):
    s = 1.0
    for g in gaps(x, width):
        s *= 2 ** -(g + 1)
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
    print(f"  (the filter never consulted N -- it only trims lopsided shapes)\n")

    # step 2: rank survivors by joint gap-model score
    scored = sorted(surv, reverse=True,
                    key=lambda pq: gap_score(pq[0], m) * gap_score(pq[1], m))
    rank = scored.index((p_true, q_true)) + 1
    scores = [round(gap_score(p, m) * gap_score(q, m), 18) for (p, q) in scored]
    true_score = round(gap_score(p_true, m) * gap_score(q_true, m), 18)
    ties_with_true = sum(1 for s in scores if s == true_score)

    print(f"step 2  rank survivors by gap-model score score(p')*score(q')")
    print(f"  true pair rank: {rank} of {len(scored)}  "
          f"(top {100 * rank / len(scored):.1f}%)")
    print(f"  distinct score levels: {len(set(scores))}")
    print(f"  pairs sharing the TRUE pair's score (indistinguishable): "
          f"{ties_with_true}")
    print(f"\n-> the low-{m}-bit set stays at effective size 2^{m - 1}; "
          f"the entropy floor is intact.")


if __name__ == "__main__":
    main()
