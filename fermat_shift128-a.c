/* fermat_shift128.c
 *
 * The shift-only Fermat factorizer widened to 128-bit (unsigned __int128),
 * so the primes can live at a larger scale and the gap can be pushed to
 * 10 M, 100 M, a billion while still staying far below sqrt(N).
 *
 * mul_shift = shift-and-add, divmod_shift = shift-and-subtract.
 * The square root now uses Newton's method (isqrt_newton) as the default:
 * it jumps to an estimate and lets the error square each step, reaching the
 * exact floor-sqrt in ~5 iterations instead of ~64 bit-steps. Newton needs a
 * division each iteration (the built-in 128-bit /), so it is not pure-shift;
 * the original shift-and-subtract root is kept below as isqrt_shift for
 * reference. On the gap=1e8 case this trims per-step cost by ~30%. It changes
 * no step counts — the gap-squared wall is untouched.
 * The decimal-printing helper also uses the built-in / and % (to render digits).
 *
 * Build:  cc -O2 -o fermat_shift128 fermat_shift128.c
 */

#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <time.h>

typedef unsigned __int128 u128;

/* bit length: position of the highest set bit, + 1 (0 for zero). */
static int bitlen(u128 n) {
    int b = 0;
    while (n) { n >>= 1; b++; }
    return b;
}

/* multiply: shift-and-add. */
static u128 mul_shift(u128 a, u128 b) {
    u128 r = 0;
    while (b) {
        if (b & 1u) r += a;
        a <<= 1;
        b >>= 1;
    }
    return r;
}

/* integer square root, bit-by-bit: shift-and-subtract, one root bit per step.
 * Pure shift/add/sub/compare. Kept for reference; the default is Newton below. */
__attribute__((unused))
static u128 isqrt_shift(u128 n) {
    if (n == 0) return 0;
    u128 x = 0;
    u128 bit = (u128)1 << ((bitlen(n) - 1) & ~1);   /* top even bit position */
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

/* integer square root, Newton's method: jump to an estimate above the root,
 * then y = (x + n/x)/2 halves the overshoot and squares the error each step.
 * ~5 iterations to the exact floor-sqrt at 128-bit. Uses the built-in divide. */
static u128 isqrt_newton(u128 n) {
    if (n < 2) return n;
    u128 x = (u128)1 << ((bitlen(n) + 1) / 2);      /* first guess >= sqrt(n) */
    for (;;) {
        u128 y = (x + n / x) >> 1;
        if (y >= x) break;                          /* stop when it stops shrinking */
        x = y;
    }
    return x;                                        /* floor(sqrt(n)) */
}

/* divide: binary long division, shift-and-subtract. Kept for reference. */
__attribute__((unused))
static u128 divmod_shift(u128 num, u128 den, u128 *rem) {
    u128 q = 0, r = 0;
    if (den == 0) { *rem = 0; return 0; }
    for (int i = bitlen(num) - 1; i >= 0; i--) {
        r = (r << 1) | ((num >> i) & 1u);
        if (r >= den) { r -= den; q |= (u128)1 << i; }
    }
    *rem = r;
    return q;
}

static int is_square(u128 n, u128 *root) {
    u128 r = isqrt_newton(n);
    *root = r;
    return mul_shift(r, r) == n;
}

static void fermat_factor(u128 N, u128 *p, u128 *q, u128 *steps) {
    if ((N & 1u) == 0) { *p = 2; *q = N >> 1; *steps = 0; return; }
    u128 a = isqrt_newton(N);
    if (mul_shift(a, a) < N) a += 1;
    u128 s = 0, b;
    for (;;) {
        u128 b2 = mul_shift(a, a) - N;
        if (is_square(b2, &b)) { *p = a - b; *q = a + b; *steps = s; return; }
        a += 1; s += 1;
    }
}

/* render a u128 as decimal (built-in / and %, printing only). */
static char *u128_str(u128 v, char *buf, size_t n) {
    char tmp[48]; int i = 0;
    if (v == 0) tmp[i++] = '0';
    while (v) { tmp[i++] = (char)('0' + (int)(v % 10)); v /= 10; }
    size_t j = 0;
    while (i > 0 && j + 1 < n) buf[j++] = tmp[--i];
    buf[j] = '\0';
    return buf;
}

/* averaged ns per factorization: repeat until at least ~50 ms elapses. */
static double time_ns_per_run(u128 N) {
    u128 p, q, st;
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

struct row { unsigned long long p, q; long target; };

static void run_table(const char *title, struct row *rows, int n) {
    printf("%s\n", title);
    printf("%12s  %13s  %11s  %13s\n", "target gap", "actual gap", "steps", "time/run");
    printf("--------------------------------------------------------------\n");
    char sb[48];
    for (int i = 0; i < n; i++) {
        u128 N = (u128)rows[i].p * (u128)rows[i].q;
        u128 p, q, steps;
        fermat_factor(N, &p, &q, &steps);
        double ns = time_ns_per_run(N);

        char tbuf[32];
        if (ns < 1000.0)   snprintf(tbuf, sizeof tbuf, "%.0f ns", ns);
        else if (ns < 1e6) snprintf(tbuf, sizeof tbuf, "%.2f us", ns / 1e3);
        else if (ns < 1e9) snprintf(tbuf, sizeof tbuf, "%.2f ms", ns / 1e6);
        else               snprintf(tbuf, sizeof tbuf, "%.3f s",  ns / 1e9);

        printf("%12ld  %13llu  %11s  %13s\n",
               rows[i].target,
               (unsigned long long)(q - p),
               u128_str(steps, sb, sizeof sb),
               tbuf);
    }
    printf("\n");
}

int main(void) {
    /* small scale: primes ~1e7, gaps 1e3..1e6 (fits 64-bit, shown for continuity) */
    struct row small[] = {
        { 10000019ULL, 10001053ULL,    1000L },
        { 10000019ULL, 10010023ULL,   10000L },
        { 10000019ULL, 10100047ULL,  100000L },
        { 10000019ULL, 11000027ULL, 1000000L },
    };
    /* large scale: primes ~1e10, gaps 1e6..1e9 (needs 128-bit) */
    struct row large[] = {
        { 10000000019ULL, 10001000069ULL,    1000000L },
        { 10000000019ULL, 10010000029ULL,   10000000L },
        { 10000000019ULL, 10100000021ULL,  100000000L },
        { 10000000019ULL, 11000000021ULL, 1000000000L },
    };

    run_table("primes ~ 1e7  (sqrt N ~ 1e7)", small, 4);
    run_table("primes ~ 1e10 (sqrt N ~ 1e10)", large, 4);
    return 0;
}
