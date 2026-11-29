"""Learn page: ECDSA nonce reuse, step by step (PySide6).

The live demo uses the app's own back end (``sign`` with a supplied k, ``generate_k_candidates`` for real
RFC 6979 nonces, and ``recover_from_nonce_reuse``), so what you see is what your Sign page would produce.
Page contract: ``NonceReuseTab(state)``, ``set_curve(curve)``, ``HELP``.
"""
from __future__ import annotations

from secrets import randbelow, token_hex

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QGridLayout, QHeaderView, QHBoxLayout, QPushButton,
    QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from ecdsa_edu.core.attacks import recover_from_nonce_reuse
from ecdsa_edu.core.birthday import fifty_percent_point
from ecdsa_edu.core.curve import scalar_mult
from ecdsa_edu.core.curves_registry import get_curve
from ecdsa_edu.core.hashing import hash_message
from ecdsa_edu.core.keys import generate_keypair
from ecdsa_edu.core.rfc6979 import generate_k_candidates
from ecdsa_edu.core.sign import sign

from .lesson_kit import AskRow, LessonPage, N, RingWidget, card, colors, eq, label, scroll_log

HASH = "sha256"


def _random_ks(n: int):
    while True:
        yield randbelow(n - 1) + 1


class NonceReuseTab(LessonPage):
    HELP = ("If the same secret nonce k signs two different messages, the two signatures share the same r, and anyone can "
            "calculate k and then the private key d with a little algebra. Use the live demo to watch a repeat happen, then "
            "solve for k and d yourself.")

    def __init__(self, state=None):
        super().__init__("ECDSA nonce reuse, step by step",
                         "How signing the same secret number twice hands over the private key, and why it is a different "
                         "problem from a hash collision.")
        self.state = state
        self.curve = get_curve("toy-97")  # n = 79: small enough to follow by hand
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.sign_one(self._msg()))
        self._sections()
        self.reset_demo()

    def set_curve(self, curve) -> None:  # the lesson is written around toy-97 (n = 79)
        pass

    # ------------------------------------------------------------------------------------ the text
    def _sections(self):
        n = self.curve.n
        s = self.section(1, "What goes into one signature")
        s.addWidget(label("To sign a message, Alice needs her private key <b>d</b> and a fresh secret number <b>k</b> called the "
                          f"<b>nonce</b> (“number used once”). Everything is worked modulo <b>n</b>, the order of the curve’s base "
                          f"point G. We use the tiny curve toy-97, where {N(f'n = {n}')}, so every number can be followed by hand."))
        s.addWidget(eq("R = k·G &nbsp;&nbsp; r = x-coordinate of R, mod n<br><b>s = k⁻¹ · (e + r·d) mod n</b>"))
        s.addWidget(label(f"Here <b>e</b> is the message’s hash turned into an integer and cut down to the size of n (many textbooks "
                          f"call it <b>z</b>; the same thing). The signature is the pair {N('(r, s)')}."))
        row = QHBoxLayout()
        for name, text in (("card", f"<b>Public: anyone sees</b><br>the message, {N('e')}, {N('r')}, {N('s')}, and Alice’s public key {N('Q = d·G')}"),
                           ("warnCard", f"<b>Secret: only Alice</b><br>the private key {N('d')} and the nonce {N('k')}")):
            c, lay = card(name)
            lay.addWidget(label(text))
            row.addWidget(c, 1)
        s.addLayout(row)

        s = self.section(2, "One signature leaks nothing")
        s.addWidget(label("Rearrange the signing equation and you get one equation with <b>two unknowns</b>:"))
        s.addWidget(eq("s · k = e + r · d &nbsp;(mod n)"))
        s.addWidget(label(f"We know {N('s')}, {N('e')} and {N('r')}, but not {N('k')} or {N('d')}. For <i>any</i> guess of d there is a k "
                          "that makes the equation true:"))
        s.addWidget(eq("k = (e + r·d) ÷ s &nbsp;(mod n)"))
        s.addWidget(label(f"So all {n - 1} possible values of d stay consistent, and a single signature rules nothing out. Step 3 "
                          "shows what changes when a second signature reuses the same k."))

        s = self.section(3, "Why two signatures with the same k break it")
        c, lay = card("noteCard")
        lay.addWidget(label("<b>Why reuse is the weak spot: counting unknowns.</b> With a fresh k for each signature, two signatures "
                            "give two equations but <b>three</b> unknowns (d, k₁, k₂), and every new signature brings a new unknown "
                            "nonce, so an attacker never catches up. If k₁ = k₂ there are only <b>two</b> unknowns (d and k) for two "
                            "equations, so they can be solved."))
        s.addWidget(c)
        s.addWidget(label("Notice what <b>r</b> depends on: only k (it is the x-coordinate of k·G). So if two signatures use the same k, "
                          "they have <b>the same r</b>, and r is public. That repeated r is the tell-tale sign. Write the equation "
                          "for each signature:"))
        s.addWidget(eq("s₁ · k = e₁ + r·d<br>s₂ · k = e₂ + r·d"))
        s.addWidget(label("Subtract them and the unknown d cancels:"))
        s.addWidget(eq("(s₁ − s₂)·k = e₁ − e₂ &nbsp;⇒&nbsp; <b>k = (e₁ − e₂) · (s₁ − s₂)⁻¹ mod n</b>"))
        s.addWidget(label("Now k is known, so put it back into the first equation and solve for d:"))
        s.addWidget(eq("<b>d = (s₁·k − e₁) · r⁻¹ mod n</b>"))
        s.addWidget(label("This needs the two messages to be <b>different</b> (e₁ ≠ e₂). If the same message is signed twice with the "
                          "same k, the two signatures are identical and nothing new is learned.", "why"))

        s = self.section(4, "Watch it happen")
        s.addWidget(label(f"Alice signs message after message. Each signature secretly draws its own k from 1 to {n - 1}. The ring "
                          "shows every possible k as a slot, and each dot is a k that Alice used (the attacker cannot see this ring; "
                          "it is a teaching view). The attacker only watches the public numbers on the right and waits for an r that "
                          "repeats. For example:"))
        s.addWidget(eq("signature 1: (r = <b>47</b>, s = 19)<br>signature 2: (r = <b>47</b>, s = 62) &nbsp;← same r: the warning sign"))
        s.addWidget(label("The messages and signatures are all public, and that is enough. (Edge case: k and n−k also give the same r, "
                          "because the points R and −R share an x-coordinate. The attacker then tries both formulas and checks the "
                          "result against Q.)", "dim"))
        self._demo(s)

        s = self.section(5, "Why this is a bug, not bad luck")
        s.addWidget(label(f"Could the same k come up by chance? Yes, with the same square-root effect as the birthday attack: with "
                          f"<b>K</b> possible values of k, about {N('1.1774 × √K')} signatures give a 50% chance of a repeat. That is "
                          "about 10 signatures on toy-97, but:"))
        table = QTableWidget(4, 2)
        table.setObjectName("lessonTable")
        table.setHorizontalHeaderLabels(("Curve size n", "Signatures for a 50% chance of a repeat"))
        table.verticalHeader().hide()
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sizes = (
            ("79 (toy-97)", 78),
            ("2^32", 1 << 32),
            ("2^64", 1 << 64),
            ("2^256 (P-256, secp256k1)", 1 << 256),
        )
        for row, (name, possible_nonces) in enumerate(sizes):
            half = fifty_percent_point(possible_nonces)
            if half < 1_000_000:
                amount = f"≈ {round(half):,}"
            else:
                coefficient, exponent = f"{half:.2e}".split("e")
                amount = f"≈ {coefficient} × 10^{int(exponent)}"
            table.setItem(row, 0, QTableWidgetItem(name))
            table.setItem(row, 1, QTableWidgetItem(amount))
            table.setRowHeight(row, 36)
        table.setFixedHeight(196)
        s.addWidget(table)
        s.addWidget(label("On a real curve a chance repeat never happens. Real incidents come from <b>implementation faults</b>: a constant "
                          "or low-entropy random-number generator, or a library that reuses k. Famous cases include the 2010 PlayStation 3 "
                          "signing key leak and weak random numbers in some Android Bitcoin wallets in 2013."))
        s.addWidget(label("<b>Typical causes:</b><br>• a broken random-number generator, or too little entropy when a device starts up;<br>"
                          "• restoring a virtual-machine snapshot, or a counter that resets after a reboot;<br>"
                          "• a hard-coded or wrongly cached k, concurrency bugs, or devices sharing badly synchronised state;<br>"
                          "• a faulty home-made deterministic-nonce scheme."))
        s.addWidget(label("An exact repeat is not even required. <b>Biased, predictable or partly leaked</b> nonces can also give the key "
                          "away: with enough signatures, lattice techniques can recover d. So the rule covers revealing <i>part</i> of k too."))

        s = self.section(6, "The fix: derive k from the key and the message")
        s.addWidget(label("<b>RFC 6979</b> removes the random-number generator from signing. It computes k with HMAC from the private "
                          "key d and the message hash e. Two consequences:"))
        s.addWidget(eq("same message → same k → <b>identical signature</b> (harmless)<br>different message → different k (no reuse)"))
        s.addWidget(label("Try the “Deterministic k (RFC 6979)” mode in step 4 and press <b>Sign the same message twice</b>: the signatures "
                          "match and nothing leaks. The demo uses your app’s real RFC 6979 code. (On toy-97 with n = 79, two different "
                          "messages can still land on the same k by chance, which is why the demo can still end in a recovery there. On a "
                          "real curve that would take about 2<sup>128</sup> signatures.)"))
        s.addWidget(label("Why signing one message twice is safe: then e₁ = e₂ and s₁ = s₂, so the recovery formula becomes k = 0 / 0, which "
                          "says nothing. Reuse is only dangerous across <b>different</b> message hashes."))
        s.addWidget(label("A sound construction k = F(d, e) must make sure that:<br>• the same (d, e) always gives the same k;<br>"
                          "• different messages give unrelated nonces;<br>• outsiders cannot calculate k;<br>"
                          "• no fresh randomness is needed for each signature."))
        s.addWidget(label("Use a well-tested cryptographic library for this; application code should never invent its own nonce method."))
        c, lay = card("noteCard")
        lay.addWidget(label("<b>The rule:</b> for different message hashes, never use the same ECDSA nonce, and never reveal even part of it."))
        s.addWidget(c)

        s = self.section(7, "Nonce reuse versus a birthday attack")
        g = QGridLayout()
        g.setHorizontalSpacing(20)
        g.setVerticalSpacing(8)
        rows = (("<b>Attack</b>", "<b>The failure</b>", "<b>Typical consequence</b>"),
                ("Birthday attack", "two messages have the same hash", "a signature can transfer between the colliding messages"),
                ("Nonce reuse", "two different hashes are signed with the same k", "the private key can be recovered"))
        for i, r in enumerate(rows):
            for j, t in enumerate(r):
                lab = label(t)
                g.addWidget(lab, i, j)
        for j in range(3):
            g.setColumnStretch(j, 1)
        s.addLayout(g)
        s.addWidget(label("A birthday attack exploits the <b>hash function</b>. Nonce reuse exploits the <b>algebra of ECDSA itself</b>."))

        s = self.section("!", "Often mistaken for…")
        row = QHBoxLayout()
        row.setSpacing(12)
        for title, text in (
            ("A hash collision", f"The birthday attack on a hash finds two <i>messages</i> with the same digest, so one signature fits both. "
             f"Here the <i>hashes</i> differ; it is the secret {N('k')} that repeats. No private key is revealed by a hash collision."),
            ("SHA-1’s weakness", "SHA-1 is unsafe because of cryptanalysis of the hash’s structure. That is unrelated to how k is chosen. "
             "A broken hash and a reused nonce are separate failures."),
            ("“A repeated key”", f"Nothing about the private key d repeats here. The same d is used for every signature as usual. What repeats "
             f"is the one-time number {N('k')}, and that repeat is what lets d be calculated."),
        ):
            c, lay = card()
            lay.addWidget(label(f"<b>{title}</b>", "lh2"))
            lay.addWidget(label(text))
            c.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            row.addWidget(c, 1)
        s.addLayout(row)

    # ------------------------------------------------------------------------------------ the demo
    def _demo(self, section):
        self.mode = QComboBox()
        self.mode.addItems(["Random k each time", "Deterministic k (RFC 6979)"])
        section.addWidget(self.mode)
        self.mode_note = label("", "dim")
        section.addWidget(self.mode_note)
        c, lay = card()
        top = QHBoxLayout()
        self.ring = RingWidget(self.curve.n - 1, self._center)
        self.ring.setMinimumSize(260, 260)
        top.addWidget(self.ring, 5)
        right = QVBoxLayout()
        self.b_new = QPushButton("Alice signs a new message")
        self.b_new.setProperty("primary", True)
        self.b_run = QPushButton("▶ Run until r repeats")
        self.b_bug = QPushButton("🐞 Broken RNG: reuse last k")
        self.b_same = QPushButton("Sign the same message twice")
        self.b_reset = QPushButton("↺ Reset")
        for b in (self.b_new, self.b_run, self.b_bug, self.b_same, self.b_reset):
            right.addWidget(b)
        right.addWidget(label("<b>What the attacker sees</b>", "dim"))
        self.q_lab = label("", "dim")
        right.addWidget(self.q_lab)
        self.rows_lab = label("", "mono")
        self.rows_lab.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.rows_scroll = scroll_log(self.rows_lab, 105)
        right.addWidget(self.rows_scroll)
        right.addStretch(1)
        top.addLayout(right, 6)
        lay.addLayout(top)
        section.addWidget(c)
        self.result_prompt = label("", "why")
        self.result_prompt.hide()
        section.addWidget(self.result_prompt)
        self.panel = QVBoxLayout()
        section.addLayout(self.panel)
        self.b_new.clicked.connect(lambda: self.sign_one(self._msg()))
        self.b_run.clicked.connect(self._toggle_run)
        self.b_bug.clicked.connect(self._broken_rng)
        self.b_same.clicked.connect(self._same_twice)
        self.b_reset.clicked.connect(self.reset_demo)
        self.mode.currentIndexChanged.connect(lambda _: self.reset_demo())

    def _center(self):
        if self.done:
            return "SAME k!" if self.done[0] else "r repeats", self.done[1]
        return f"{len(self.rows)} signatures", "dots = secret k values"

    @staticmethod
    def _msg():
        return f"Transfer {randbelow(999) + 1} coins {token_hex(3)}"

    def reset_demo(self):
        self.timer.stop()
        self.b_run.setText("▶ Run until r repeats")
        self.priv, self.pub = generate_keypair(self.curve)
        self.rows, self.by_r, self.done, self.reveal, self.hit = [], {}, None, set(), None
        while self.panel.count():
            w = self.panel.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.ring.reset(self.curve.n - 1)
        self.result_prompt.hide()
        for b in (self.b_new, self.b_run, self.b_bug, self.b_same):
            b.setEnabled(True)
        self.mode_note.setText("Alice draws a fresh random k for every signature." if self.mode.currentIndex() == 0 else
                               "k comes from the app’s RFC 6979 code: the same message always gets the same k, a different message "
                               "normally gets a different k.")
        self.q_lab.setText(f"Q = {N(str(self.pub.Q))}, n = {N(self.curve.n)}")
        self._render_rows()

    def _render_rows(self):
        c = colors()
        out = []
        for row in reversed(self.rows[-9:]):
            k = f"k = {row['k']}" if row["i"] in self.reveal else "k = ?"
            style = f' style="background-color:{c["pink"]};"' if row["i"] == self.hit else ""
            out.append(f"<span{style}>#{row['i']} e={row['e']} r={row['r']} s={row['s']} &nbsp;{k}</span>")
        self.rows_lab.setText("<br>".join(out))
        self.rows_scroll.verticalScrollBar().setValue(0)

    def _toggle_run(self):
        if self.timer.isActive():
            self.timer.stop()
            self.b_run.setText("▶ Run until r repeats")
        else:
            self.b_run.setText("❚❚ Pause")
            self.timer.start(170)

    def _same_twice(self):
        m = self._msg()
        self.sign_one(m)
        if not self.done:
            self.sign_one(m)

    def _broken_rng(self):
        if not self.rows:
            self.sign_one(self._msg())
        if not self.done:
            self.sign_one(self._msg(), forced_k=self.rows[-1]["k"])

    def sign_one(self, msg: str, forced_k: int | None = None):
        if self.done:
            return
        curve, n, data = self.curve, self.curve.n, msg.encode()
        e = hash_message(data, curve, HASH)
        if forced_k:
            ks = iter([forced_k])
        elif self.mode.currentIndex() == 0:
            ks = _random_ks(n)
        else:
            ks = generate_k_candidates(self.priv.d, e, n, HASH)  # real RFC 6979
        sig = k = None
        for k in ks:
            try:
                sig = sign(self.priv, data, HASH, k=k)  # the app's own signer, with the nonce supplied
                break
            except ValueError:
                continue
        if sig is None:
            return
        # Keep the original public inputs so the core recovery function can do the algebra.
        row = dict(i=len(self.rows) + 1, e=e, k=k, r=sig.r, s=sig.s, msg=data, sig=sig)
        prev = self.by_r.get(sig.r)
        self.rows.append(row)
        self.ring.drop(k - 1)
        if prev is None:
            self.by_r[sig.r] = row
            self._render_rows()
            return
        self.hit = row["i"]
        if (prev["e"] - e) % n == 0:
            self._render_rows()
            self._note("The same message hash (as far as ECDSA can tell, e mod n) and the same k: the same signature again "
                       f"(s = {sig.s}). Nothing new leaks. This is the harmless case, and it is exactly what deterministic signing "
                       "does for a repeated message.")
            return
        win = self._solve(prev, row)
        if win is None:
            # r matched only because x mod n wrapped around (x and x + n are different points): not a reused k
            self.hit = None
            self.by_r[sig.r] = row
            self._render_rows()
            self._note(f"r = {sig.r} appeared twice, but the two signatures did <b>not</b> share a nonce: on this small curve the "
                       "x-coordinates of two different points reduce to the same r (x and x + n). The algebra finds no key, so the "
                       "attacker keeps watching.")
            return
        self._collision(prev, row, win)

    def _solve(self, prev: dict, row: dict):
        n = self.curve.n
        try:
            d2, k2 = recover_from_nonce_reuse(
                self.curve, prev["msg"], prev["sig"], row["msg"], row["sig"], HASH
            )
        except ValueError:
            return None

        same_k = prev["k"] == row["k"]
        return {
            "lab": "the same k" if same_k else "k and n−k (same x-coordinate)",
            "op": "−" if same_k else "+",
            "den": ((prev["s"] - row["s"]) if same_k else (prev["s"] + row["s"])) % n,
            "k": k2,
            "d": d2,
        }

    def _note(self, html: str, name: str = "noteCard"):
        c, lay = card(name)
        lay.addWidget(label(html))
        self.panel.addWidget(c)

    def _collision(self, prev: dict, row: dict, win: dict):
        n, r = self.curve.n, row["r"]
        self.done = (prev["k"] == row["k"], f"k = {row['k']}" if prev["k"] == row["k"] else f"k = {prev['k']} and {row['k']}")
        self.timer.stop()
        self.b_run.setText("▶ Run until r repeats")
        for b in (self.b_new, self.b_run, self.b_bug, self.b_same):
            b.setEnabled(False)
        self.ring.collide(prev["k"] - 1, row["k"] - 1)
        self.reveal = {prev["i"], row["i"]}
        self._render_rows()
        self.result_prompt.setText(
            "<b>A repeated r was found.</b> The signatures, recovery questions and explanation are directly below this animation. "
            "Scroll down when you are ready."
        )
        self.result_prompt.show()
        self._note(f"<b>The attacker sees r = {r} twice</b> (signatures #{prev['i']} and #{row['i']}), with different message hashes "
                   f"e = {prev['e']} and e = {row['e']}. In truth, Alice used k = {prev['k']} and k = {row['k']}.", "warnCard")
        if win["lab"] != "the same k":
            self._note("Here r matched because the two k values are <b>k and n−k</b>, which give points with the same x-coordinate. The "
                       "attacker tries both versions of the formula and keeps the one that matches Q.")
        self.panel.addWidget(eq(f"sig {prev['i']}: e₁ = {prev['e']}, s₁ = {prev['s']}<br>sig {row['i']}: e₂ = {row['e']}, s₂ = {row['s']}<br>r = {r}"))
        self.panel.addWidget(label("<b>Your turn.</b> Calculate one final number for each step. You can type it or press Show me."))
        pe, ps, re_, op, den, kk, dd = prev["e"], prev["s"], row["e"], win["op"], win["den"], win["k"], win["d"]
        hint_a = N(f"= ({pe} − {re_}) · ({den})⁻¹ mod {n}")
        hint_b = N(f"= ({ps}·{kk} − {pe}) · {r}⁻¹ mod {n}")
        a = AskRow(f"<b>Step A.</b> k = (e₁ − e₂) · (s₁ {op} s₂)⁻¹ mod {n} &nbsp;{hint_a}", kk, "k")
        self.panel.addWidget(a)

        def step_b():
            b = AskRow(f"<b>Step B.</b> d = (s₁·k − e₁) · r⁻¹ mod {n} &nbsp;{hint_b}", dd, "d")
            self.panel.addWidget(b)
            b.done.connect(lambda: self._note(
                f"<b>Check:</b> d·G = {N(str(scalar_mult(self.curve, dd, self.curve.G)))} = Q ✓<br>"
                f"<b>Private key recovered: d = {dd}.</b> The attacker can now sign anything as Alice.", "hitCard"))

        a.done.connect(step_b)
