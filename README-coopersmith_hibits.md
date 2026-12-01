I'll write a clean, documented version you can read and run, confirm it still factors, then send it.

The default run factors correctly (dim-7 lattice). The 30-unknown-bit run sits right at the N^(1/4) edge and needs a bigger, slower lattice — my pure-Python LLL bogs down there, which is exactly the "closer to half → industrial reducer needed" caveat. Let me stop that background run and hand you the file.

That was the run I killed (exit 144), as intended. Here's the code.

`coppersmith_hibits.py` is attached. It needs only sympy (`pip install sympy`), then:

```
python3 coppersmith_hibits.py          # default: 26 unknown low bits, factors instantly
python3 coppersmith_hibits.py 30       # closer to the N^(1/4) edge; wants a bigger lattice
```

What's in it, so you know where to look:

- **`pmul` / `ppow`** — tiny polynomial arithmetic (coefficients low-degree first).
- **`lll`** — the exact, Fraction-based LLL reducer (size-reduction + Lovász swap). This is the part that bogs down near the half-the-bits edge; at real key sizes you'd swap it for `fpylll` or `flatter`.
- **`factor_from_high_bits`** — the attack: builds the polynomials `N^(m-i)·f^i` and `x^j·f^m` that vanish at x₀ mod pᵐ, scales column k by Xᵏ, LLL-reduces, then reads x₀ off the shortest vector's integer roots and returns `p, q`.
- **`main`** — sets up the toy modulus, hands the attacker only `N` and `p_hi`, and checks the recovery against the real secret.

The header comment states the math (the `N^(β²/d)` bound, why β=½ and d=1 give N^(1/4)) and spells out the honest framing — that this is the back half of the kleptographic chain and that it can't even begin against a key whose `p_hi` was never leaked.

Everything from the session is still on disk if you want more: `fermat_shift.c`, `fermat_shift128.c`, `gen_weak_rsa.c`, this file, and the cloned `aws/aws-lc` tree. Happy to bundle the C programs and these Python scripts into a single folder (or a short README tying the whole arc together) if you'd like one download.
