/* gen_weak_rsa.c
 *
 * Demonstration of the close-prime (Fermat) weakness on a full 2048-bit
 * RSA modulus, using GNU MP (libgmp) for the big integers.
 *
 *   1. draw a 1024-bit prime p from /dev/urandom
 *   2. place q a CHOSEN "crackable distance" above p, sized from
 *         steps ~ gap^2 / (8 * sqrt(N))
 *      so Fermat factoring finishes in about a target number of steps
 *   3. build N = p*q (a genuine 2048-bit modulus) and factor it with Fermat
 *
 * This ONLY works because q was deliberately placed near p. A real key
 * draws p and q independently; their gap is ~sqrt(N) and Fermat would need
 * ~2^822 steps -- never finishing. This is a teaching demo of a sabotaged
 * key, not an attack on well-formed RSA.
 *
 * Build:  cc -O2 -o gen_weak_rsa gen_weak_rsa.c -lgmp
 * Usage:  ./gen_weak_rsa [target_steps]      (default 100000)
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <time.h>
#include <gmp.h>

#define PRIME_BITS 1024           /* each prime; modulus N is 2048 bits */
#define MR_ROUNDS  40             /* Miller-Rabin rounds for primality */

/* Fill x with `bytes` bytes of entropy from /dev/urandom. */
static void mpz_from_urandom(mpz_t x, size_t bytes) {
    unsigned char *buf = malloc(bytes);
    if (!buf) { perror("malloc"); exit(1); }
    int fd = open("/dev/urandom", O_RDONLY);
    if (fd < 0) { perror("/dev/urandom"); exit(1); }
    size_t got = 0;
    while (got < bytes) {
        ssize_t n = read(fd, buf + got, bytes - got);
        if (n <= 0) { perror("read"); exit(1); }
        got += (size_t)n;
    }
    close(fd);
    mpz_import(x, bytes, 1, 1, 0, 0, buf);   /* big-endian bytes -> mpz */
    free(buf);
}

/* Draw a random PRIME_BITS prime: random candidate with the top two bits and
 * the low bit set, then step by 2 testing primality until one passes.
 * Returns the number of candidates tested through *tested. */
static void gen_prime(mpz_t p, unsigned long *tested) {
    mpz_from_urandom(p, PRIME_BITS / 8);
    mpz_setbit(p, PRIME_BITS - 1);           /* force full 1024-bit length */
    mpz_setbit(p, PRIME_BITS - 2);           /* top two bits -> N is full 2048-bit */
    mpz_setbit(p, 0);                        /* make it odd */
    unsigned long t = 1;
    while (mpz_probab_prime_p(p, MR_ROUNDS) == 0) {
        mpz_add_ui(p, p, 2);
        t++;
    }
    *tested = t;
}

/* Next prime at or above a given start value (same step-and-test loop). */
static void next_prime_from(mpz_t q, const mpz_t start, unsigned long *tested) {
    mpz_set(q, start);
    if (mpz_even_p(q)) mpz_add_ui(q, q, 1);
    unsigned long t = 1;
    while (mpz_probab_prime_p(q, MR_ROUNDS) == 0) {
        mpz_add_ui(q, q, 2);
        t++;
    }
    *tested = t;
}

/* Fermat factoring over GMP: walk a up from ceil(sqrt(N)) until a^2 - N is a
 * perfect square. GMP's mpz_sqrt is the optimized form of the digit-by-digit
 * / Newton root we built by hand earlier. Returns 1 on success. */
static int fermat_factor(const mpz_t N, mpz_t p, mpz_t q,
                         unsigned long *steps, unsigned long maxsteps) {
    mpz_t a, b2, b;
    mpz_inits(a, b2, b, NULL);

    mpz_sqrt(a, N);                          /* floor(sqrt(N)) */
    mpz_mul(b2, a, a);
    if (mpz_cmp(b2, N) < 0) mpz_add_ui(a, a, 1);   /* ceil */

    int ok = 0;
    unsigned long s = 0;
    for (;;) {
        mpz_mul(b2, a, a);
        mpz_sub(b2, b2, N);                   /* b2 = a^2 - N */
        if (mpz_perfect_square_p(b2)) {
            mpz_sqrt(b, b2);
            mpz_sub(p, a, b);                  /* p = a - b */
            mpz_add(q, a, b);                  /* q = a + b */
            ok = 1;
            break;
        }
        mpz_add_ui(a, a, 1);
        if (++s > maxsteps) break;
    }
    *steps = s;
    mpz_clears(a, b2, b, NULL);
    return ok;
}

/* print a big number truncated: first 24 ... last 24 digits (NN digits). */
static void print_trunc(const char *label, const mpz_t x) {
    char *s = mpz_get_str(NULL, 10, x);
    size_t n = strlen(s);
    if (n <= 54) printf("%s = %s\n", label, s);
    else printf("%s = %.24s...%s  (%zu digits)\n", label, s, s + n - 24, n);
    free(s);
}

/* print a big number in full hex, wrapped 64 hex chars (32 bytes) per line. */
static void print_hex(const char *label, const mpz_t x) {
    char *s = mpz_get_str(NULL, 16, x);          /* lowercase hex, no 0x */
    size_t n = strlen(s);
    printf("%s (0x, %zu hex digits):\n", label, n);
    for (size_t i = 0; i < n; i += 64)
        printf("  %.64s\n", s + i);
    free(s);
}

int main(int argc, char **argv) {
    unsigned long target_steps = (argc > 1) ? strtoul(argv[1], NULL, 10) : 100000UL;
    if (target_steps < 1) target_steps = 1;

    mpz_t p, q, N, offset, tmp, fp, fq;
    mpz_inits(p, q, N, offset, tmp, fp, fq, NULL);

    unsigned long tp = 0, tq = 0;

    /* 1. random 1024-bit prime p */
    gen_prime(p, &tp);

    /* 2. offset ~ sqrt(8 * sqrt(N) * target_steps); sqrt(N) ~ p since q ~ p */
    mpz_mul_ui(tmp, p, 8);
    mpz_mul_ui(tmp, tmp, target_steps);
    mpz_sqrt(offset, tmp);                    /* crackable distance */

    /* 3. q = next prime at or above p + offset */
    mpz_add(tmp, p, offset);
    next_prime_from(q, tmp, &tq);

    /* 4. modulus */
    mpz_mul(N, p, q);

    /* gap and its scale */
    mpz_t gap; mpz_init(gap);
    mpz_sub(gap, q, p);

    printf("=== generated (deliberately weak) 2048-bit key ===\n");
    printf("p: %zu bits (found after testing %lu candidates)\n", mpz_sizeinbase(p, 2), tp);
    printf("q: %zu bits (found after testing %lu candidates)\n", mpz_sizeinbase(q, 2), tq);
    printf("N: %zu bits\n", mpz_sizeinbase(N, 2));
    printf("gap q-p: %zu bits (%zu decimal digits)\n\n",
           mpz_sizeinbase(gap, 2), mpz_sizeinbase(gap, 10));
    print_trunc("p", p);
    print_trunc("q", q);
    print_trunc("N", N);
    printf("\n");
    print_hex("p", p);
    print_hex("q", q);
    print_hex("N", N);

    /* 5. factor N with Fermat, timed */
    unsigned long steps = 0, cap = target_steps * 50 + 1000;
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    int ok = fermat_factor(N, fp, fq, &steps, cap);
    clock_gettime(CLOCK_MONOTONIC, &t1);
    double secs = (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) / 1e9;

    printf("\n=== Fermat factoring ===\n");
    printf("target steps : %lu\n", target_steps);
    if (ok) {
        int match = (mpz_cmp(fp, p) == 0 && mpz_cmp(fq, q) == 0) ||
                    (mpz_cmp(fp, q) == 0 && mpz_cmp(fq, p) == 0);
        printf("actual steps : %lu\n", steps);
        printf("time         : %.4f s\n", secs);
        printf("recovered the two primes: %s\n", match ? "yes" : "no");
    } else {
        printf("gave up after %lu steps (%.2f s) -- gap too large for this cap\n", steps, secs);
    }

    printf("\nFor contrast: a proper key draws p and q independently, gap ~ 2^1023,\n");
    printf("which needs ~2^822 Fermat steps -- it would never finish.\n");

    mpz_clears(p, q, N, offset, tmp, fp, fq, gap, NULL);
    return 0;
}
