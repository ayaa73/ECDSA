"""Birthday-attack arithmetic for the Learn pages (P3).

A birthday attack hashes messages one at a time until two different messages share a digest. This module holds
the maths and the search, so the GUI only draws results and shows the traces:

    pairs of messages      m(m - 1) / 2
    chance one pair matches   1 / N                    (N = number of possible digests)
    expected matching pairs   lambda = pairs / N
    P(no collision)           e^-lambda                (Poisson approximation)
    P(at least one)           1 - e^-lambda
    50% point                 m50 = sqrt(2 N ln 2) = 1.1774 * sqrt(N)

The same square-root rule says how soon a nonce k repeats by chance: use N = n - 1 possible values of k.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from secrets import token_hex

from ecdsa_edu.core.hashing import HASHES
from ecdsa_edu.core.trace import add_step

MAX_SEARCH_BITS = 32  # the search remembers every digest it has seen, so the digest size is capped to keep it fast


def truncated_hash(msg: bytes, bits: int, hash_name: str = "sha256") -> int:
    """Return the leftmost bits of H(msg) as an integer.

    ECDSA does the same thing when it turns the hash output into e: it keeps the leftmost bits and drops
    the rest. So on a curve whose order n has this many bits, the result matches hash_message(msg, curve, hash_name).
    """
    if not isinstance(msg, bytes):
        raise TypeError("msg must be bytes")
    if not isinstance(bits, int) or isinstance(bits, bool) or bits < 1:
        raise ValueError("bits must be a positive integer")
    if not isinstance(hash_name, str) or hash_name.lower() not in HASHES:
        raise ValueError(f"unsupported hash algorithm: {hash_name!r}; choose one of {', '.join(HASHES)}")
    digest = hashlib.new(hash_name.lower(), msg).digest()
    return int.from_bytes(digest, "big") >> max(0, len(digest) * 8 - bits)


def count_pairs(m: int) -> int:
    """Number of different pairs that can be made from m messages: m(m - 1) / 2."""
    if not isinstance(m, int) or isinstance(m, bool) or m < 0:
        raise ValueError("m must be a non-negative integer")
    return m * (m - 1) // 2


def collision_probability(m: int, outputs: int, trace=None) -> float:
    """Probability of at least one collision when m samples are drawn from N equally likely outputs."""
    if not isinstance(outputs, int) or isinstance(outputs, bool) or outputs < 1:
        raise ValueError("the number of possible outputs N must be a positive integer")
    pairs = count_pairs(m)
    lam = pairs / outputs
    p_none = math.exp(-lam)
    p = -math.expm1(-lam)  # 1 - e^-lambda, accurate for small lambda
    add_step(trace, "Count the pairs of messages", "pairs = m(m - 1) / 2", m=m, pairs=pairs)
    add_step(trace, "Chance that one pair matches", "P(pair) = 1 / N", N=outputs, p_pair=f"{1 / outputs:.6g}")
    add_step(trace, "Expected number of matching pairs", "lambda = pairs * (1 / N)", lam=f"{lam:.6g}")
    add_step(trace, "Chance of no collision", "P(none) = e^-lambda", p_none=f"{p_none:.6g}")
    add_step(trace, "Chance of at least one collision", "P = 1 - e^-lambda", p_collision=f"{p:.6g}")
    return p


def fifty_percent_point(outputs: int, trace=None) -> float:
    """Samples needed for a 50% chance of a collision: sqrt(2 N ln 2), about 1.1774 * sqrt(N)."""
    if not isinstance(outputs, int) or isinstance(outputs, bool) or outputs < 1:
        raise ValueError("the number of possible outputs N must be a positive integer")
    m50 = math.sqrt(2 * outputs * math.log(2))
    add_step(trace, "Samples for a 50% chance", "set lambda = ln 2, so m50 = sqrt(2 N ln 2) = 1.1774 * sqrt(N)",
             N=outputs, m50=f"{m50:.6g}")
    return m50


def fifty_percent_log2(outputs: int) -> float:
    """log2 of the 50% point, so huge values can be shown as a power of two, like 2^128.2."""
    return 0.5 * (math.log2(2 * math.log(2)) + math.log2(outputs))


@dataclass(frozen=True)
class SearchStep:
    """One hashed message. "earlier" holds the (message, index) of an earlier message with the same digest, or None."""

    index: int
    message: str
    digest: int
    earlier: tuple[str, int] | None


class CollisionSearch:
    """Hashes new messages one at a time until two of them share the same truncated digest."""

    def __init__(self, bits: int, hash_name: str = "sha256", prefix: str = "Memo"):
        """Check the settings and start with no messages seen."""
        if not isinstance(bits, int) or isinstance(bits, bool) or not 1 <= bits <= MAX_SEARCH_BITS:
            raise ValueError(f"bits must be an integer from 1 to {MAX_SEARCH_BITS}")
        truncated_hash(b"", 1, hash_name)  # validates the hash name early, with the usual clear error
        self.bits, self.hash_name, self.prefix = bits, hash_name, prefix
        self.count = 0
        self._seen: dict[int, tuple[str, int]] = {}

    def step(self, trace=None) -> SearchStep:
        """Hash one new teaching message and report whether its digest has appeared before."""
        self.count += 1
        # The counter keeps messages distinct within one run, and the random suffix
        # makes each run land on a different collision.
        message = f"{self.prefix} {self.count}·{token_hex(3)}"
        digest = truncated_hash(message.encode(), self.bits, self.hash_name)
        earlier = self._seen.get(digest)
        # Only the first message for each digest is stored, so a collision points back to it.
        if earlier is None:
            self._seen[digest] = (message, self.count)
        add_step(trace, "Hash a new message", "digest = leftmost b bits of H(message)",
                 index=self.count, digest=format(digest, f"0{self.bits}b"),
                 collision="yes" if earlier else "no")
        return SearchStep(self.count, message, digest, earlier)

    def run_to_collision(self) -> SearchStep:
        """Keep hashing new messages until the first collision is found."""
        while True:
            result = self.step()
            if result.earlier is not None:
                return result


def trial_counts(bits: int, hash_name: str = "sha256", runs: int = 25) -> list[int]:
    """Runs several independent searches and records how many messages each one needed to find a collision."""
    if not isinstance(runs, int) or isinstance(runs, bool) or runs < 1:
        raise ValueError("runs must be a positive integer")
    out = []
    for _ in range(runs):
        search = CollisionSearch(bits, hash_name)
        search.run_to_collision()
        out.append(search.count)
    return out
