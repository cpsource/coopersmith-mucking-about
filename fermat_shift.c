/* fermat_shift.c
 *
 * Fermat factoring built only from shift / add / subtract / compare.
 *   - multiply      = shift-and-add
 *   - square root   = shift-and-subtract (binary digit-by-digit)
 *   - divide        = shift-and-subtract (binary long division)
 * No '*', '/', or '%' operators are used in the number crunching.
 *
 * A translation of the Python version. The composite factored in main()
 * is 2027651281 = 44021 * 46061, the classic close-prime Fermat example.
 *
 * Build:  cc -O2 -o fermat_shift fermat_shift.c
 */

#include <stdio.h>
#include <stdint.h>
#include <time.h>

typedef uint64_t u64;

/* multiply: shift-and-add. r = a*b, accumulated one set bit at a time. */
static u64 mul_shift(u64 a, u64 b) {
    u64 r = 0;
    while (b) {
        if (b & 1u) r += a;
        a <<= 1;
        b >>= 1;
    }
    return r;
}

/* integer square root: shift-and-subtract, one root bit per step, MSB first. */
static u64 isqrt_shift(u64 n) {
    if (n == 0) return 0;
    u64 x = 0, bit;
    /* largest power of four <= n: start the "digit" at the top */
    int top = 63;
    while (((n >> top) & 1u) == 0) top--;   /* position of leading bit */
    bit = (u64)1 << (top & ~1);             /* round down to an even position */
    while (bit) {
        if (n >= x + bit) {
            n -= x + bit;
            x = (x >> 1) + bit;
        } else {
            x >>= 1;
        }
        bit >>= 2;
    }
    return x;
}

/* divide: binary long division, shift-and-subtract. quotient returned,
 * remainder written through *rem. */
static u64 divmod_shift(u64 num, u64 den, u64 *rem) {
    u64 q = 0, r = 0;
    int i;
    if (den == 0) { *rem = 0; return 0; }   /* caller guards against this */
    for (i = 63; i >= 0; i--) {
        r = (r << 1) | ((num >> i) & 1u);   /* bring down the next bit */
        if (r >= den) {
            r -= den;
            q |= (u64)1 << i;
        }
    }
    *rem = r;
    return q;
}

/* is n a perfect square? if so, *root holds its square root. */
static int is_square(u64 n, u64 *root) {
    u64 r = isqrt_shift(n);
    *root = r;
    return mul_shift(r, r) == n;
}

/* Fermat: walk a up from ceil(sqrt(N)) until a^2 - N is a perfect square.
 * Returns the two factors through *p and *q, and the step count through *steps. */
static void fermat_factor(u64 N, u64 *p, u64 *q, u64 *steps) {
    if ((N & 1u) == 0) {                     /* even: peel a 2 with a shift */
        *p = 2; *q = N >> 1; *steps = 0;
        return;
    }
    u64 a = isqrt_shift(N);
    if (mul_shift(a, a) < N) a += 1;         /* ceil(sqrt(N)) */
    u64 s = 0, b;
    for (;;) {
        u64 b2 = mul_shift(a, a) - N;
        if (is_square(b2, &b)) {
            *p = a - b;
            *q = a + b;
            *steps = s;
            return;
        }
        a += 1;
        s += 1;
    }
}

/* average ns per factorization: repeat until at least ~50 ms elapses,
 * so the per-row time is stable rather than single-shot noise. */
static double time_ns_per_run(u64 N) {
    u64 p, q, st;
    long reps = 1;
    for (;;) {
        struct timespec a, b;
        clock_gettime(CLOCK_MONOTONIC, &a);
        for (long i = 0; i < reps; i++) fermat_factor(N, &p, &q, &st);
        clock_gettime(CLOCK_MONOTONIC, &b);
        double ns = (double)(b.tv_sec - a.tv_sec) * 1e9 +
                    (double)(b.tv_nsec - a.tv_nsec);
        if (ns > 5e7 || reps > 200000000L) return ns / (double)reps;
        reps *= 4;
    }
}

int main(void) {
    /* primes all anchored near 1e7, so only the gap changes row to row.
     * N values precomputed from real primes p ~ 1e7, q = nextprime(p + gap). */
    struct { u64 N; long target; } cases[] = {
        { 100010720020007ULL,    1000 },
        { 100100420190437ULL,   10000 },
        { 101000661900893ULL,  100000 },
        { 110000479000513ULL, 1000000 },
    };
    int ncases = (int)(sizeof(cases) / sizeof(cases[0]));

    printf("%10s  %10s  %9s  %14s  %-25s\n",
           "target gap", "actual gap", "steps", "time/run", "factors");
    printf("------------------------------------------------------------------------------\n");

    for (int i = 0; i < ncases; i++) {
        u64 N = cases[i].N, p, q, steps;
        fermat_factor(N, &p, &q, &steps);          /* deterministic: steps, factors */
        double ns = time_ns_per_run(N);            /* averaged timing */

        char tbuf[32];
        if (ns < 1000.0)      snprintf(tbuf, sizeof tbuf, "%.0f ns", ns);
        else if (ns < 1e6)    snprintf(tbuf, sizeof tbuf, "%.2f us", ns / 1e3);
        else                  snprintf(tbuf, sizeof tbuf, "%.2f ms", ns / 1e6);

        char fbuf[40];
        snprintf(fbuf, sizeof fbuf, "%llu x %llu",
                 (unsigned long long)p, (unsigned long long)q);

        printf("%10ld  %10llu  %9llu  %14s  %-25s\n",
               cases[i].target,
               (unsigned long long)(q - p),
               (unsigned long long)steps,
               tbuf, fbuf);
    }
    return 0;
}
