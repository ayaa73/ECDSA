# 4.4 Verification and the nonce-reuse attack

<!-- The security notes eventually move to 07_security.md (Mira) and the testing summary to 05_testing.md (Aya). -->

*Author: P4. Code: `core/verify.py`, `core/attacks.py`, `gui/tabs/verify_tab.py`, `gui/tabs/attack_tab.py`.*

Notation follows the rest of the report: curve $E: y^2 = x^3 + ax + b \pmod p$, generator $G$ of prime
order $n$, private key $d \in [1, n-1]$, public key $Q = dG$, message hash $e$ (the hash output as an
integer, truncated to the bit length of $n$), nonce $k$, signature $(r, s)$, point at infinity $\mathcal{O}$.

## 4.4.1 The verification algorithm

Our `verify(pub, msg, sig)` implements SEC 1 v2, section 4.1.4. Given $Q$, a message $m$ and $(r, s)$:

1. **Range check.** Reject unless $1 \le r \le n-1$ and $1 \le s \le n-1$.
2. **Public-key check.** Reject unless $Q \ne \mathcal{O}$ and $Q$ satisfies the curve equation.
   (For a cofactor $h > 1$ we also require $nQ = \mathcal{O}$; all our curves have $h = 1$.)
3. **Hash.** $e = H(m)$, truncated exactly as in signing (section 4.3).
4. $w = s^{-1} \bmod n$.
5. $u_1 = e\,w \bmod n$, $\quad u_2 = r\,w \bmod n$.
6. $X = u_1 G + u_2 Q$. Reject if $X = \mathcal{O}$.
7. Accept if and only if $x_X \bmod n = r$.

Two design decisions:

- **`verify` never raises.** Every failure, including malformed inputs and internal errors, returns
  `False`. A verifier that throws on hostile input is a denial-of-service risk and is easy to misuse
  (a caller that catches the exception might treat the signature as "not rejected").
- **Every rejection is explained.** The last trace step is titled `INVALID: <reason>`, for example
  `r out of range`, `public key is not on the curve` or `x1 mod n != r`. The Verify tab shows this
  reason under the red INVALID banner, so a student sees *which* check failed, not just that one did.

`verify_file` is identical except that $e$ comes from the chunked `hash_file` (section 4.3), so large
files are never loaded into memory at once.

On Verify, the student can load an X.509 certificate issued for the signer and use the public key
inside to verify the message signature. ECDSA Lab extracts the key without checking issuer trust and
does not create or export certificates for the student’s own key. A trusted certificate authority (CA)
can attest who owns a key. A self-made certificate signed with that same key provides no independent
evidence of ownership.

## 4.4.2 Why verification works

The signer computed $R = kG$, $r = x_R \bmod n$ and $s = k^{-1}(e + rd) \bmod n$. Multiplying the last
equation by $k\,s^{-1} = k\,w$ gives

$$k \equiv w\,(e + rd) \pmod n.$$

The verifier does not know $d$ or $k$, but $Q = dG$ lets it multiply by $d$ "inside a point":

$$u_1 G + u_2 Q = (ew)\,G + (rw)\,(dG) = w\,(e + rd)\,G = kG = R.$$

Hence $x_X \bmod n = x_R \bmod n = r$ for every correctly made signature. Conversely, if $m$, $r$, $s$ or
$Q$ is changed, the scalar $w(e + rd)$ changes, $X$ lands on an unrelated point, and the comparison
fails except with probability about $2/n$, which is negligible for a 256-bit $n$. Recovering $d$ from
$Q$ instead would require solving the ECDLP.

### Worked example (toy-17)

$E: y^2 = x^3 + 2x + 2 \pmod{17}$, $G = (5, 1)$, $n = 19$ (the example from Paar and Pelzl).
Alice has $d = 7$, so $Q = 7G = (0, 6)$. She signs a message with $e = 26$ using $k = 10$:
$R = 10G = (7, 11)$, $r = 7$, $s = 10^{-1}(26 + 7 \cdot 7) = 2 \cdot 75 \equiv 17 \pmod{19}$.

| Step | Computation | Result |
|---|---|---|
| Range | $1 \le 7,\ 17 \le 18$ | pass |
| Key | $(0, 6)$: $36 \equiv 0 + 0 + 2 \pmod{17}$ | on curve |
| $w$ | $17^{-1} \bmod 19$ | $9$ |
| $u_1$ | $26 \cdot 9 \bmod 19$ | $6$ |
| $u_2$ | $7 \cdot 9 \bmod 19$ | $6$ |
| $X$ | $6G + 6Q = (16, 13) + (3, 1)$ | $(7, 11)$ |
| Compare | $7 \bmod 19 \overset{?}{=} 7$ | **valid** |

If the message is altered so that $e = 25$, then $u_1 = 25 \cdot 9 \equiv 16$ and
$X = 16G + 6Q = 16G + 42G = 58G = G = (5, 1)$. Since $5 \ne 7$, the signature is **invalid**.

These are exactly the values the app's trace shows (they are checked by
`test_textbook_example_valid` in `tests/test_verify.py`).

## 4.4.3 Investigator verification game

We turned the verification algorithm into **Case File: The Signed Threat**, an investigation game embedded in
the desktop application through Qt WebEngine. A case contains a threatening message, an ECDSA signature and
between three and five suspects whose public keys are pinned to an evidence board. The game randomly chooses
either one listed suspect or an unlisted outsider as the signer. For every generated case it checks that only
the intended listed key verifies; this avoids accidental ambiguity on tiny teaching curves. The player tests
the public keys, accuses a matching suspect or crosses off a non-matching one. If the player dismisses the real
signer, the result screen identifies the mistake and reveals the complete calculation for every suspect.

The same mathematical verification is presented at three levels. **Beginner** reveals the six steps one at a
time; **Investigator** supplies only two case-wide hints; and **Expert** supplies no computed trail before the
decision. Cases may correctly end with “none of the suspects”, so the activity teaches that verification answers
whether a particular public key matches rather than proving that the signer must be one of the supplied names.

### Curves, hashes and host integration

The first prototype was fixed to toy-97. The final game supports toy-17, toy-97 and validated custom teaching
curves. Its Python wrapper sends compatible curves from the application's registry into the embedded HTML and
keeps the active small curve and hash synchronized. Built-in names are deduplicated, and changing the host curve
or hash resets the current case so that a message, signature and public keys generated under different parameters
can never be mixed.

Custom input is accepted only after all of the following checks:

1. $p$, $a$, $b$ and both coordinates of $G$ are integers, with prime $7 \le p < 5000$;
2. $4a^3 + 27b^2 \not\equiv 0 \pmod p$, so the curve is non-singular;
3. $G$ satisfies $y^2 = x^3 + ax + b \pmod p$;
4. repeated point addition finds a prime order $n$ for $G$, with $n \ge 11$; and
5. that order divides the total number of curve points, giving an integral cofactor $h$.

The lower bound $p \ge 7$ follows from the game's separate requirement $n \ge 11$, not from ECDSA in general.
Hasse's bound gives $\#E(\mathbb{F}_p) \le p + 1 + 2\sqrt{p}$. For $p=5$, the integer group size is therefore
at most $10$, so no generator over $\mathbb{F}_5$ can have order at least $11$. Seven is the next prime and permits
group sizes up to $13$. The upper bound keeps exhaustive point counting responsive; real curves such as P-256
and secp256k1 are intentionally excluded from this hand-calculation game and the wrapper falls back to toy-97.

The player may compare SHA-256, SHA-384, SHA-512 and legacy SHA-1. The browser computes the complete digest with
the Web Crypto API, displays it on demand, and highlights the leftmost $\operatorname{bitlength}(n)$ bits used as
$e$. Thus changing the curve automatically changes the number of digest bits used by the ECDSA calculation.

## 4.4.4 The nonce-reuse attack

If the same $k$ signs two messages with hashes $e_1 \ne e_2$, both signatures share $R = kG$ and so the
same $r$. The two signing equations are

$$s_1 k \equiv e_1 + rd, \qquad s_2 k \equiv e_2 + rd \pmod n.$$

Subtracting eliminates $d$, and then the first equation gives $d$:

$$k \equiv \frac{e_1 - e_2}{s_1 - s_2} \pmod n, \qquad d \equiv \frac{s_1 k - e_1}{r} \pmod n.$$

`recover_from_nonce_reuse` implements this and traces each step. It then **checks its answer** by
computing $Q' = dG$ and verifying both signatures under $Q'$, so it never returns a wrong key silently.
It raises `ValueError` when the input cannot be a nonce-reuse pair ($r_1 \ne r_2$, identical signatures,
or $e_1 \equiv e_2$).

**Low-s signers.** Many implementations replace $s$ by $n - s$ when $s > n/2$ (section 7). That is the
same as signing with $-k$, and if only one of the two signatures was flipped, the formula above returns
a wrong $d$. Our function also tries $s_2 \to n - s_2$ and keeps the candidate whose key verifies both
signatures. This also covers the edge case where the flipped $s_2$ equals $s_1$ exactly.

### Worked example (toy-17)

Same key $d = 7$ and the same nonce $k = 10$ (so $r = 7$) used for two messages with $e_1 = 26$ and
$e_2 = 13$:

| | $e$ | $s = k^{-1}(e + rd) \bmod 19$ |
|---|---|---|
| Message 1 | 26 | $2 \cdot (26 + 49) = 150 \equiv 17$ |
| Message 2 | 13 | $2 \cdot (13 + 49) = 124 \equiv 10$ |

The attacker sees $r_1 = r_2 = 7$ and computes, with $7^{-1} \equiv 11 \pmod{19}$:

- $k = (26 - 13) \cdot (17 - 10)^{-1} = 13 \cdot 11 = 143 \equiv 10$
- $d = (17 \cdot 10 - 26) \cdot 7^{-1} = 144 \cdot 11 \equiv 11 \cdot 11 = 121 \equiv 7$
- Check: $7G = (0, 6) = Q$. The private key is recovered.

In 2010 this exact mistake exposed Sony's PlayStation 3 signing key, because the same $k$ was used for
every signature. The Attack Demo tab replays the attack live on toy-17 or secp256k1.

## 4.4.5 Security notes

This application is **educational and must not be used to protect real keys**:

- **Not constant-time.** Python integers and our double-and-add scalar multiplication take time that
  depends on the scalar. Timing leaks of even a few nonce bits enable lattice attacks (e.g. Minerva and
  TPM-FAIL, 2019).
- **Nonce generation.** Signing uses RFC 6979 deterministic nonces by default (section 4.3), which removes
  the dependence on a random number generator and rules out accidental reuse. The Attack Demo forces a
  repeated $k$ on purpose.
- **Malleability.** If $(r, s)$ is valid then so is $(r, n - s)$. `normalize_low_s` (section 4.3) produces
  the canonical low-s form. Our verifier accepts both forms, as SEC 1 requires.
- **Input validation.** The range and public-key checks in 4.1 are mandatory. Java 15–18 omitted the
  range check and accepted $r = s = 0$ for any message (CVE-2022-21449).
- **Keys on disk.** Private keys are saved as plain JSON (section 4.2), without encryption.

## 4.4.6 Testing summary

All tests run with `pytest`. Correctness is cross-checked against independent libraries, which are used
only inside tests.

| Area | What is tested | Status (22 Nov, real code of all four members) |
|---|---|---|
| Verification (toy-17) | Textbook example gives $w = 9$, $u_1 = u_2 = 6$, $X = (7, 11)$, valid | Passes |
| Rejection reasons | Tampered message, $r$ or $s$; $r$ or $s$ equal to 0 or $\ge n$; wrong key; key not on curve; garbage input never raises | Passes |
| Library interop (theirs → ours) | Signatures from `cryptography` on secp256k1 and P-256 verify with our code | Passes |
| Library interop (ours → theirs) | Our signatures (RFC 6979 and random $k$) verify in `cryptography`, and fail for a changed message | Passes |
| RFC 6979 test vectors | Deterministic $k$ and signatures match the RFC | Passes (Mira, section 4.3) |
| Nonce-reuse attack | Recovers the true $d$ on toy-17, toy-97, secp256k1; low-s flip; flipped $s_2 = s_1$ edge case; errors for $r_1 \ne r_2$ and identical signatures | Passes |
| Fuzzing | 1000 round trips on toy-97, 50 each on P-256 and secp256k1; garbage into `verify()`, the point and key-file parsers and the attack | Passes; signature-encoding parsers pending Mira's `sig_encoding.py` |
| Learn wizard, Verify, Attack Demo, Start here, History, Learn steps 3–5 | Page logic, Back/Next, curve toggle, quiz scoring, VALID → tamper → INVALID, attack → MATCH | Logic tests pass; pytest-qt GUI tests need PySide6 |

A measured property of toy curves: on toy-97 ($n = 79$) a signature still verified for about 2.8% of changed
messages, close to the expected $2/n \approx 2.5\%$, because $x_X \bmod n$ only has $n$ possible values. On 256-bit
curves this chance is negligible, and the fuzz test requires every changed message to fail.

*Final pass/fail counts go in section 5 (Testing) once all branches are merged.*
