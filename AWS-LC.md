AWS-LC ("AWS libcrypto") is Amazon's fork of BoringSSL — so it's the third step in the lineage: OpenSSL → BoringSSL → AWS-LC. Amazon's crypto team started it for the same reason Google started BoringSSL: they wanted a library they control, tuned for their own needs, rather than depending on upstream OpenSSL. It's the libcrypto underneath s2n-tls (Amazon's TLS implementation), the AWS SDKs, and a lot of AWS's internal and customer-facing services.

Where it diverges from its BoringSSL base comes down to a few priorities:

**FIPS validation.** This is probably the biggest practical difference. BoringSSL has a FIPS module but Google treats the library as "use at your own risk, no stability promises." AWS, by contrast, needs FIPS 140-validated crypto for customers in regulated sectors (government, finance, healthcare), so they actively maintain validated versions of AWS-LC on an ongoing cadence. This connects directly to our earlier FIPS thread — AWS-LC is a concrete library implementing exactly those standards, including the keygen rules like the prime-separation requirement.

**Formal verification.** AWS leans hard on formal methods. Parts of AWS-LC's crypto — including hand-written assembly — are machine-checked for correctness against mathematical specifications (using tools from AWS's verification group, like SAW/Cryptol). That's a stronger correctness story than "we tested it a lot," and it's a deliberate selling point.

**Performance across architectures.** Lots of optimized assembly, notably for ARM — Amazon runs its own Graviton ARM processors, so fast crypto there directly lowers their costs. x86-64 is well-tuned too.

**Broader usability than BoringSSL.** Where Google disclaims general use, AWS-LC is meant to be adoptable: it keeps BoringSSL-compatible APIs and adds enough OpenSSL-compatible surface that other software can build against it more easily. It's open source on GitHub (`aws/aws-lc`).

One piece worth flagging because it reaches beyond AWS: **`aws-lc-rs`**, the Rust binding, has become a maintained alternative to the `ring` crate, and `rustls` (the main Rust TLS library) can run on top of it. So AWS-LC increasingly powers crypto in the Rust ecosystem too, not just Amazon's own stack.

The through-line across all three — OpenSSL, BoringSSL, AWS-LC — is big operators deciding that the crypto library is important enough to own and shape themselves: Google for Chrome/Android, Amazon for AWS, each cutting and tuning the same ancestry toward what they specifically need. If you want, I can sketch what actually differs in the code lineage, or how s2n-tls sits on top of AWS-LC versus how Chrome sits on BoringSSL.
