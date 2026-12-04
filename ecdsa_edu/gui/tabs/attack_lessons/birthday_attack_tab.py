"""P3 Learn page: the birthday attack on a hash, built one idea at a time (PySide6).

Follows the page contract of the app: BirthdayAttackTab(state), set_curve(curve), HELP.
The lesson is about hashing, so it does not depend on the active curve.
"""
from __future__ import annotations

import math
from collections import deque

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QVBoxLayout, QWidget,
)

from ecdsa_edu.core.birthday import (
    CollisionSearch,
    collision_probability,
    count_pairs,
    fifty_percent_log2,
    fifty_percent_point,
    trial_counts,
)

from .lesson_kit import (
    BarChart, CollisionCard, Ladder, LessonPage, N, PageScrollComboBox, ProbBar, RingWidget, card, colors, eq,
    label, sci, scroll_log,
)

HASHES = {"SHA-256": "sha256", "SHA-1": "sha1"}


def m50(bits: int) -> float:
    """Messages needed for a 50% chance of a collision: 1.1774 * 2^(b/2)."""
    return fifty_percent_point(1 << bits)


def fm(v: float) -> str:
    return f"{v:.1f}" if v < 10 else f"{round(v):,}"


def ladder_rows(b: int, m: int):
    """The worked calculation of steps 4-7, as (words, value) rows, plus P(collision)."""
    n_out = 1 << b
    trace = []
    p = collision_probability(m, n_out, trace)
    pairs = count_pairs(m)
    # The core trace supplies the intermediate values so this page only presents them.
    # trace[2] is the lambda step and trace[3] is P(no collision).
    lam = float(trace[2].values["lam"])
    p_none = float(trace[3].values["p_none"])
    rows = [
        (f"digests possible: N = 2<sup>{b}</sup>", f"{n_out:,}"),
        ("messages hashed: m", f"{m}"),
        ("pairs = m(m−1)/2", f"{pairs:,}"),
        ("chance per pair = 1/N", f"{100 / n_out:.2g}%"),
        ("expected matches λ = pairs ÷ N", f"{lam:.3f}"),
        ("P(no collision) = e<sup>−λ</sup>", f"{p_none:.3f}"),
        ("<b>P(at least one collision)</b>", f"{p * 100:.1f}%"),
    ]
    return rows, p


class BirthdayAttackTab(LessonPage):
    """Interactive P3 lesson showing why short hash outputs collide quickly."""

    HELP = ("The birthday attack looks for ANY two messages with the same hash. You hash messages one at a time; "
            "with only N possible digests, a repeat is likely after about 1.18·√N messages, far fewer than N. "
            "Use the ring to watch it happen, and the last section to see what it is often mistaken for.")

    def __init__(self, state=None):
        super().__init__("The birthday attack, step by step",
                         "Why you find two matching hashes far sooner than you would expect, built one idea at a time.")
        self.state = state
        self._steps_one_to_seven()
        self._step_eight_calculator()
        self._step_nine_demo()
        self._step_ten_table()
        self._mistaken_for()

    def set_curve(self, curve) -> None:  # the lesson does not depend on the curve
        """Accept the shared page contract; this hash lesson is independent of the active curve."""
        pass

    # ------------------------------------------------------------------ steps 1-7: the idea
    def _steps_one_to_seven(self):
        s = self.section(1, "A hash turns any message into a short fingerprint")
        s.addWidget(label("A hash function takes a message of any length and returns a <b>digest</b>: a fixed-length "
                          "string of bits. We keep digests short here so we can watch things happen. With <i>b</i> bits "
                          "there are only <b>N</b> possible digests:"))
        s.addWidget(eq("b = 7 bits &nbsp;→&nbsp; N = 2<sup>7</sup> = <b>128</b> possible digests"))
        flow = QHBoxLayout()
        for i, t in enumerate(("message<br>“Memo 41”", "hash function<br>SHA-256, SHA-1, …", "digest<br>" + N("1011001"))):
            c, lay = card(margins=(14, 8, 14, 8))
            lab = label(t)
            lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(lab)
            flow.addWidget(c)
            if i < 2:
                arrow = QLabel("→")
                arrow.setObjectName("lh2")
                flow.addWidget(arrow)
        s.addLayout(flow)
        s.addWidget(label("Real hashes are much longer (SHA-256 has 256 bits), but the idea is identical.", "dim"))

        s = self.section(2, "A collision: two different messages, one digest")
        s.addWidget(label("There are endlessly many possible messages but only N digests, so some messages must share a "
                          "digest. When two different messages do, that is a <b>collision</b>. The real question is not "
                          "whether collisions exist, but <i>how many messages you must hash before you stumble on one</i>."))

        s = self.section(3, "The attacker’s goal: any two, not a particular one")
        s.addWidget(label("The attacker is not trying to reach one chosen digest. <b>Any</b> two different messages with "
                          "the same digest will do. So the method is simple: hash messages one at a time, keep a list of "
                          "the digests seen so far, and stop the first time a new digest is already on the list."))
        s.addWidget(label("Let <b>m</b> be the number of messages hashed so far."))

        s = self.section(4, "Count the pairs of messages")
        s.addWidget(label("A collision is a <i>pair of messages</i> with the same digest, so first count the pairs. With "
                          "three messages A, B, C the pairs are A–B, A–C and B–C: that is 3 pairs. For m messages:"))
        s.addWidget(eq("pairs = <b>m(m − 1) / 2</b> &nbsp;&nbsp; e.g. m = 13 → 13 × 12 ÷ 2 = <b>78 pairs</b>"))
        s.addWidget(label("<b>Why ÷ 2?</b> m(m − 1) counts <i>ordered</i> pairs (A→B and B→A separately). But “A matches B” "
                          "and “B matches A” are the same fact, so every pair was counted twice.", "why"))

        s = self.section(5, "How likely is one pair to match?")
        s.addWidget(label("Take any single pair. The first message has some digest. The second lands on one of N digests, "
                          "and exactly one of them equals the first. So one specific pair matches with probability <b>1/N</b>:"))
        s.addWidget(eq("1 / N = 1 / 128 ≈ <b>0.8%</b>"))
        s.addWidget(label("That is tiny: one pair on its own almost never collides. It does <b>not</b> mean collisions "
                          "don’t happen, because we are not checking one pair."))

        s = self.section(6, "Add the chances up: the expected number of matches")
        s.addWidget(label("There are 78 pairs and each has that small chance. The <b>average number of matching pairs</b> is "
                          "the number of pairs times the chance per pair. Call it <b>λ</b> (lambda):"))
        s.addWidget(eq("λ = pairs × (1/N) = m(m − 1) / 2N &nbsp;&nbsp; e.g. 78 × 1/128 ≈ <b>0.61</b>"))
        s.addWidget(label("λ is an <i>average</i>, not yet a probability. The pairs grow roughly like m², while each pair’s "
                          "chance stays at 1/N, so the total piles up quickly. That is the whole birthday effect."))

        s = self.section(7, "From an average to a probability")
        s.addWidget(label("Matches are rare and nearly independent, so the number of matching pairs follows a <b>Poisson</b> "
                          "distribution with average λ. Poisson tells us how often the count is exactly zero: e<sup>−λ</sup>. Therefore:"))
        s.addWidget(eq("P(no collision) = e<sup>−λ</sup> = e<sup>−0.61</sup> ≈ 0.54<br>"
                       "P(at least one) = 1 − e<sup>−λ</sup> ≈ <b>46%</b>"))
        s.addWidget(label("Thirteen messages, a digest with only 128 possibilities, and already almost a coin flip. In general:"))
        s.addWidget(eq("P(collision) ≈ 1 − e<sup>−m(m−1) / 2N</sup>"))
        s.addWidget(label("The exact value is 1 − (1 − 1/N)(1 − 2/N)…(1 − (m−1)/N); the e<sup>−λ</sup> form is the standard "
                          "close approximation.", "dim"))

    # ------------------------------------------------------------------ step 8: calculator
    def _step_eight_calculator(self):
        s = self.section(8, "How many messages for a 50% chance?")
        s.addWidget(label("Set the probability to one half. That needs λ = ln 2 ≈ 0.693, and solving m(m − 1)/2N = ln 2 gives:"))
        s.addWidget(eq("m<sub>50</sub> ≈ √(2N ln 2) = 1.1774 × √N = <b>1.1774 × 2<sup>b/2</sup></b>"))
        s.addWidget(label(f"<b>m<sub>50</sub> is a number of messages</b> (not bits, not seconds). For 7 bits: "
                          f"1.1774 × 2<sup>3.5</sup> ≈ {N('13.3')}. Because it depends on √N, a b-bit hash gives only about "
                          f"<b>b/2 bits</b> of protection against this attack."))
        c, lay = card()
        lay.addWidget(label("<b>Try it yourself</b>"))
        self.cb = self._slider(4, 24, 7)
        self.cm = self._slider(2, 400, 13)
        self.cb_v, self.cm_v = QLabel(), QLabel()
        for text, sl, val in (("digest bits b", self.cb, self.cb_v), ("messages hashed m", self.cm, self.cm_v)):
            h = QHBoxLayout()
            name = label(text)
            name.setFixedWidth(190)
            h.addWidget(name)
            h.addWidget(sl, 1)
            val.setObjectName("mono")
            val.setMinimumWidth(34)
            h.addWidget(val)
            lay.addLayout(h)
        self.calc_ladder, self.calc_bar = Ladder(7), ProbBar()
        lay.addWidget(self.calc_ladder)
        lay.addWidget(self.calc_bar)
        s.addWidget(c)
        self.cb.valueChanged.connect(self._calc)
        self.cm.valueChanged.connect(self._calc)
        self._calc()

    @staticmethod
    def _slider(lo, hi, val):
        sl = QSlider(Qt.Orientation.Horizontal)
        sl.setRange(lo, hi)
        sl.setValue(val)
        return sl

    def _calc(self):
        b, m = self.cb.value(), self.cm.value()
        rows, p = ladder_rows(b, m)
        self.cb_v.setText(str(b))
        self.cm_v.setText(str(m))
        self.calc_ladder.set_rows(rows)
        self.calc_bar.set_value(p)

    # ------------------------------------------------------------------ step 9: the demo
    def _step_nine_demo(self):
        s = self.section(9, "Watch the attack happen")
        self.bits_label = label("")
        s.addWidget(self.bits_label)
        c, lay = card()
        self.ring = RingWidget(128, self._ring_center)
        # A stable height keeps the circle from briefly resizing when log rows appear.
        self.ring.setFixedHeight(460)
        lay.addWidget(self.ring, 0, Qt.AlignmentFlag.AlignHCenter)
        ctl = QHBoxLayout()
        self.alg = PageScrollComboBox()
        self.alg.addItems(list(HASHES))
        self.bits = self._slider(4, 20, 7)
        self.bits_v = QLabel("7 bits")
        self.bits_v.setObjectName("mono")
        ctl.addWidget(label("Hash"))
        ctl.addWidget(self.alg)
        ctl.addSpacing(12)
        ctl.addWidget(label("Digest size"))
        ctl.addWidget(self.bits, 1)
        ctl.addWidget(self.bits_v)
        lay.addLayout(ctl)
        btns = QHBoxLayout()
        self.b_one, self.b_run, self.b_reset = QPushButton("Hash one message"), QPushButton("▶ Run until collision"), QPushButton("↺ Reset")
        self.b_run.setProperty("primary", True)
        for b in (self.b_one, self.b_run, self.b_reset):
            btns.addWidget(b)
        btns.addStretch(1)
        lay.addLayout(btns)
        self.note = label("", "dim")
        lay.addWidget(self.note)
        self.live = Ladder(7)
        lay.addWidget(self.live)
        self.rows_lab = label("", "mono")
        self.rows_lab.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.rows_scroll = scroll_log(self.rows_lab, 130)
        lay.addWidget(self.rows_scroll)
        s.addWidget(c)
        self.collision_prompt = label("", "why")
        self.collision_prompt.hide()
        s.addWidget(self.collision_prompt)
        self.coll_host = QVBoxLayout()
        s.addLayout(self.coll_host)
        tc, tl = card()
        tl.addWidget(label("<b>Repeat the experiment</b>"))
        tl.addWidget(label("One run is luck. This starts from scratch 25 times, hashes until the first collision each time, "
                           "and shows how many messages each run needed.", "dim"))
        row = QHBoxLayout()
        self.b_trials = QPushButton("Repeat 25 times")
        row.addWidget(self.b_trials)
        row.addStretch(1)
        tl.addLayout(row)
        self.hist = BarChart()
        self.hist.hide()
        self.hist_note = label("", "dim")
        tl.addWidget(self.hist)
        tl.addWidget(self.hist_note)
        s.addWidget(tc)

        self.run_timer = QTimer(self)
        self.b_one.clicked.connect(self.hash_one)
        self.b_run.clicked.connect(self._toggle_run)
        self.b_reset.clicked.connect(self.reset_demo)
        self.b_trials.clicked.connect(self.run_trials)
        self.run_timer.timeout.connect(self._run_tick)
        self.bits.valueChanged.connect(self._bits_changed)
        self.alg.currentIndexChanged.connect(lambda _: self.reset_demo())
        self.reset_demo()

    def _ring_center(self):
        if self.coll:
            return "COLLISION!", f"two messages → slot {self.coll['slot']}"
        return f"{self.n} hashed", f"{2 ** self.bits.value():,} slots"

    def _bits_changed(self, b):
        self.bits_v.setText(f"{b} bits")
        self.hist.hide()
        self.hist_note.setText("")
        self.reset_demo()

    def reset_demo(self):
        self.run_timer.stop()
        self.b_run.setText("▶ Run until collision")
        self.n, self.coll = 0, None
        # Only the latest rows are kept, so the log stays small during a long run.
        self.lines = deque(maxlen=9)
        while self.coll_host.count():
            w = self.coll_host.takeAt(0).widget()
            if w:
                w.deleteLater()
        b = self.bits.value()
        self.search = CollisionSearch(b, HASHES[self.alg.currentText()], prefix="Memo")
        self.ring.reset(2 ** b)
        self.collision_prompt.hide()
        self.b_one.setEnabled(True)
        self.b_run.setEnabled(True)
        self.bits_label.setText(f"Each step makes a brand-new message, hashes it, keeps the first <b>{b}</b> bits of the digest, "
                                f"and drops a dot on that slot of the ring. Every slot is one possible digest. "
                                f"A collision is two dots landing on one slot.")
        self._info()

    def _info(self):
        b = self.bits.value()
        rows, _ = ladder_rows(b, self.n)
        self.live.set_rows(rows)
        self.note.setText(f"{self.alg.currentText()}, keeping the leftmost {b} bits. Any hash with a finite digest behaves this "
                          f"way; the choice changes nothing here because only {b} bits are kept.")
        c = colors()
        out = []
        for i, (txt, hit) in enumerate(self.lines):
            style = f' style="background-color:{c["pink"]};"' if hit else ""
            out.append(f"<span{style}>{txt}</span>")
        self.rows_lab.setText("<br>".join(reversed(out)))
        self.rows_scroll.verticalScrollBar().setValue(0)

    def hash_one(self):
        if self.coll:
            return
        b = self.bits.value()
        result = self.search.step()
        msg, h, prev = result.message, result.digest, result.earlier
        self.n = result.index
        self.ring.drop(h)
        self.lines.append((f"Message {self.n} → {h:0{b}b} &nbsp;&nbsp;{msg}", prev is not None))
        if prev is None:
            self._info()
            return
        # Stop here without scrolling the page; the prompt below tells the student where to look.
        self.coll = dict(slot=h)
        self.ring.collide(h)
        self.run_timer.stop()
        self.b_run.setText("▶ Run until collision")
        self.b_one.setEnabled(False)
        self.b_run.setEnabled(False)
        self._info()
        self.collision_prompt.setText(
            "<b>Collision found.</b> The two matching messages and what this result means are directly below the animation. "
            "Scroll down when you are ready."
        )
        self.collision_prompt.show()
        threshold = m50(b)
        footer = (f"Found after <b>{self.n}</b> messages. The 50% point is about {fm(threshold)} messages, so this run was "
                  f"<b>{'earlier' if self.n < threshold else 'later'}</b> than that ({self.n / threshold * 100:.0f}% of it).")
        cc = CollisionCard(f"Message {prev[1]}: “{prev[0]}”", f"Message {self.n}: “{msg}”", f"{h:0{b}b}", footer)
        self.coll_host.addWidget(cc)

    def _toggle_run(self):
        if self.run_timer.isActive():
            self.run_timer.stop()
            self.b_run.setText("▶ Run until collision")
            return
        self.b_run.setText("❚❚ Pause")
        # Hash several messages per tick on larger digests so a run takes roughly 30 ticks.
        self._per = max(1, math.ceil(m50(self.bits.value()) / 30))
        self.run_timer.start(110 if self._per > 1 else 260)

    def _run_tick(self):
        for _ in range(self._per):
            if self.coll:
                break
            self.hash_one()

    def run_trials(self):
        b, alg = self.bits.value(), HASHES[self.alg.currentText()]
        out = trial_counts(b, alg, runs=25)
        # With 25 runs, index 12 of the sorted list is the median.
        med, th = sorted(out)[12], m50(b)
        self.hist.set_data(out, th)
        self.hist.show()
        self.hist_note.setText(f"Some runs collide almost at once, others take far longer. The middle run needed "
                               f"{N(med)} messages; theory says half of all runs finish by about {N(fm(th))}.")

    # ------------------------------------------------------------------ step 10: table
    def _step_ten_table(self):
        s = self.section(10, "Longer digests, much more work")
        g = QGridLayout()
        g.setHorizontalSpacing(18)
        g.setVerticalSpacing(6)
        for j, t in enumerate(("Digest size b", "Possible digests N", "m<sub>50</sub> (power of 2)", "m<sub>50</sub> (messages)")):
            h = label(f"<b>{t}</b>")
            h.setAlignment(Qt.AlignmentFlag.AlignRight if j else Qt.AlignmentFlag.AlignLeft)
            g.addWidget(h, 0, j)
        for i, b in enumerate((7, 16, 32, 64, 160, 256), 1):
            outputs = 1 << b
            half = fifty_percent_point(outputs)
            half_log2 = fifty_percent_log2(outputs)
            L = math.log10(half)
            cells = (f"{b} bits", f"2<sup>{b}</sup>", f"2<sup>{half_log2:.1f}</sup>",
                     f"≈ {round(half):,}" if half < 1_000_000 else f"≈ {sci(L)}")
            for j, t in enumerate(cells):
                lab = label(N(t))
                lab.setAlignment(Qt.AlignmentFlag.AlignRight if j else Qt.AlignmentFlag.AlignLeft)
                g.addWidget(lab, i, j)
        s.addLayout(g)
        s.addWidget(label("These assume an <i>ideal</i> hash. They are the generic birthday cost, not the real security of any "
                          "particular algorithm.", "dim"))

    # ------------------------------------------------------------------ the ending
    def _mistaken_for(self):
        s = self.section("!", "Often mistaken for…")
        s.addWidget(label("“Birthday” gets attached to several different problems. They are not the same attack:"))
        row = QHBoxLayout()
        row.setSpacing(12)
        for title, text in (
            ("Reusing a nonce", f"An ECDSA <i>signature</i> uses a secret number {N('k')}. If two different messages are signed "
             f"with the same {N('k')}, the private key can be calculated. Nothing about the hash collides, and no key “repeats” "
             f"by itself. A repeated {N('k')} can happen by chance (roughly √n signatures) or, far more often, through a broken "
             f"random-number generator."),
            ("SHA-1’s real weakness", f"SHA-1 is not unsafe because of the generic bound (≈ {N('2<sup>80</sup>')} for 160 bits). "
             f"It is broken by <i>cryptanalysis</i>: published attacks need only ≈ {N('2<sup>61</sup>')} to "
             f"{N('2<sup>63</sup>')} operations. That is clever structure, not luck."),
            ("Matching a specific message", f"The birthday attack finds <i>any</i> colliding pair. Finding a second message that "
             f"matches <i>one given, already-signed</i> message (a second preimage) is far harder: about {N('2<sup>b</sup>')} work."),
        ):
            c, lay = card()
            lay.addWidget(label(f"<b>{title}</b>", "lh2"))
            t = label(text)
            lay.addWidget(t)
            c.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            row.addWidget(c, 1)
        s.addLayout(row)
