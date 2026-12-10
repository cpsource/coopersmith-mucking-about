#!/usr/bin/env python3
"""Can you '1-shot' the factors by picking the trial pair whose gap histogram
best fits the geometric law -- or at least keep the top 50% to halve the work?

Two tests:
  A. single N: rank all survivors by goodness-of-fit to geometric, show the
     top-1 pick is NOT the true pair and where the true pair actually lands.
  B. many random (p,q): the true pair's fit-rank is ~uniform, so 'keep top 50%'
     retains it only ~half the time -- and the balance filter already drops it
     ~12% of the time.  A target-independent score trades set size against hit
     probability one-for-one; expected work is unchanged.

Usage:  python3 oneshot_fit.py [num_low_bits] [num_random_trials]
"""
import sys
import collections

M = int(sys.argv[1]) if len(sys.argv) > 1 else 16
TRIALS = int(sys.argv[2]) if len(sys.argv) > 2 else 40
mod = 1 << M


def pc(x):
    return bin(x).count("1")


def gaps(x, w=M):
    g, run = [], 0
    for i in range(w):
        if (x >> i) & 1:
            g.append(run); run = 0
        else:
            run += 1
    return g


def fit(p, q):
    """L2 distance of the pair's pooled gap-frequency histogram from the
    geometric ideal 2^-(g+1).  Smaller = 'more textbook-geometric'."""
    pool = gaps(p) + gaps(q)
    n = len(pool)
    if n == 0:
        return float("inf")
    c = collections.Counter(pool)
    return sum((c.get(g, 0) / n - 2 ** -(g + 1)) ** 2
               for g in range(0, max(max(c), 6) + 1))


def survivors(n_low):
    """trial pairs consistent with N mod 2^M, after the |pc diff|<=4 filter."""
    out = []
    for p in range(1, mod, 2):
        q = (n_low * pow(p, -1, mod)) % mod
        if abs(pc(p) - pc(q)) <= 4:
            out.append((p, q))
    return out


def test_A():
    try:
        import rsa_params as rp
    except ModuleNotFoundError:
        sys.exit("rsa_params.py not found -- run gen_params.py first")
    p_true, q_true = rp.P % mod, rp.Q % mod
    n_low = rp.N % mod
    surv = survivors(n_low)
    ranked = sorted(surv, key=lambda pq: fit(*pq))
    bp, bq = ranked[0]
    print(f"A. single N, {len(surv)} survivors ranked by fit to geometric\n")
    print(f"   TOP-1 PICK: p'=0x{bp:0{(M+3)//4}x} q'=0x{bq:0{(M+3)//4}x}   "
          f"is true pair: {(bp, bq) == (p_true, q_true)}")
    if (p_true, q_true) in surv:
        td = fit(p_true, q_true)
        rank = ranked.index((p_true, q_true)) + 1
        print(f"   TRUE pair : p'=0x{p_true:0{(M+3)//4}x} q'=0x{q_true:0{(M+3)//4}x}"
              f"   rank {rank}/{len(surv)} (top {100*rank/len(surv):.1f}%)")
        print(f"   candidates fitting >= as well as the truth: "
              f"{sum(1 for pq in surv if fit(*pq) <= td)}")
    else:
        print(f"   TRUE pair was cut by the balance filter (pc diff > 4)")


def test_B():
    import random
    random.seed(1)
    pcts, cut = [], 0
    for _ in range(TRIALS):
        p_true = random.randrange(1, mod, 2)
        q_true = random.randrange(1, mod, 2)
        surv = survivors((p_true * q_true) % mod)
        if (p_true, q_true) not in surv:
            cut += 1
            continue
        td = fit(p_true, q_true)
        better = sum(1 for a, b in surv if fit(a, b) < td)
        pcts.append(100 * (better + 1) / len(surv))
    top50 = sum(1 for x in pcts if x <= 50)
    print(f"\nB. {TRIALS} random (p,q): true-pair fit-percentile (lower=better)")
    print(f"   mean percentile      : {sum(pcts)/len(pcts):.1f}%  "
          f"(uniform would be ~50)")
    print(f"   true pair in top 50% : {top50}/{len(pcts)} = "
          f"{100*top50/len(pcts):.0f}%   (a coin flip -- no real reduction)")
    print(f"   true pair CUT by the balance filter: {cut}/{TRIALS} = "
          f"{100*cut/TRIALS:.0f}%   (step 1 itself discards the answer)")


if __name__ == "__main__":
    test_A()
    test_B()
