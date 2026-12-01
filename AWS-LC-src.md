Yes — **github.com/aws/aws-lc**, and unlike BoringSSL, GitHub is its actual home, not a mirror. Development happens there in the open: pull requests, issues, releases, CI all on GitHub, which fits AWS's goal of it being a library outsiders can actually use and contribute to. (That's the practical contrast with BoringSSL: Google develops that on their own Gerrit and only mirrors it to GitHub read-only.)

A few things you'll find in that org/repo:

- **`aws/aws-lc`** — the library itself (the `crypto/fipsmodule/rsa/rsa_impl.c` we just looked at lives there). Licensed Apache-2.0 / ISC, plus the inherited OpenSSL/BoringSSL license on the carried-over code.
- **`aws/aws-lc-rs`** — the Rust bindings (the `ring`-alternative that rustls can use).
- **`aws/s2n-tls`** — separate repo, the TLS layer that sits on top of AWS-LC.
- It has tagged releases and a FIPS branch/validation history, which is the whole point of AWS maintaining it rather than depending on BoringSSL.

So if you want to read the real generate_prime body — the one piece I audited via BoringSSL rather than AWS-LC's own copy — it's directly viewable at `github.com/aws/aws-lc` under `crypto/fipsmodule/rsa/`. Want me to pull AWS-LC's own `generate_prime` from there and close that last gap byte-for-byte?
