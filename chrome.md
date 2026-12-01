Good question — it cuts to what the browser actually does versus what it just *uses*. Let me verify the current key-exchange default, since that part has moved recently.

Short version: **for normal browsing, Chrome never generates RSA p, q, N — and the "DH" it does on every connection is elliptic-curve, so it has no large primes either.** The distinction matters, so here it is in full.

## RSA: Chrome *uses* it, doesn't *generate* it

In TLS the browser is an RSA **verifier**, not a key generator. When you hit an HTTPS site, the server sends its certificate containing *its* public key `(N, e)`. Chrome verifies the CA's signature chain over that cert — public-key operations on a modulus somebody else already made. It never picks p and q.

- Old TLS ≤1.2 had an RSA key-transport mode where the browser RSA-*encrypted* a secret to the server's public key — still the server's `N`, still no generation. TLS 1.3 removed that mode entirely.
- **The one path where Chrome really does generate p, q, N** is the **WebCrypto API**: if a page's JavaScript calls `crypto.subtle.generateKey` with an RSA algorithm, BoringSSL runs full prime generation — the primality testing and the close-prime / shared-bit checks we've been discussing all live there. Some enterprise client-certificate enrollment flows do the same. But that's a page asking for it, not browsing itself.

So everything we built — prime generation, Fermat, the close-prime weakness — is about *RSA keypair creation*, which the browser pushes onto servers and CAs (and onto BoringSSL only when WebCrypto asks).

## "DH" on every handshake — but elliptic-curve, no prime modulus

Chrome does generate fresh key-exchange material on essentially every HTTPS connection (ephemeral = new keys each handshake). Today the default is X25519MLKEM768, the default key exchange in Chrome since version 131 (November 2024) — a hybrid of two parts:

- **X25519**: Diffie-Hellman, but over Curve25519. The X25519 part is a standard elliptical curve cypher. The browser generates a random 32-byte scalar and a curve point — **no large prime modulus, no primality testing, nothing factoring-related.**
- **ML-KEM-768**: a lattice KEM; its keys are matrices over a tiny modulus (q = 3329). Also no big primes.

The motive for adding the lattice half is the Shor's-algorithm thread from earlier: Kyber/ML-KEM defends against harvest-now-decrypt-later attacks — relevant even if quantum computers do not yet exist.

## Classic finite-field DH — the only place a big prime would appear

Classic DH (a large prime modulus p and generator g) is the one key-exchange that uses a p like ours. Browsers have essentially dropped it: TLS 1.3 removed finite-field DHE in practice, and Chrome pulled classic DHE cipher suites years ago. Even when it was used, the prime was a **fixed, standardized group** (ffdhe2048 and friends) or server-supplied — the browser never generated it.

## The clean answer

| Primitive | Does Chrome generate p/q/primes? |
|---|---|
| RSA keypair (p, q, N) | No in browsing; **only** via WebCrypto `generateKey` or cert enrollment |
| TLS key exchange (X25519 / ML-KEM) | Fresh keys every connection, but ECC scalars + lattice keys — **no primes** |
| Classic finite-field DH prime | Never generated; fixed standardized groups, and basically retired |

So the per-connection keys your browser mints by the thousand are elliptic-curve and lattice objects, whose security rests on the elliptic-curve discrete log and lattice problems — not integer factoring. Fermat and the close-prime attack simply don't apply to them. The factoring story touches the browser only indirectly, through the server certificates it verifies and the occasional WebCrypto RSA key. (You can see the live choice yourself: DevTools → Security tab shows the key exchange, e.g. `X25519MLKEM768`, on any HTTPS page.)
