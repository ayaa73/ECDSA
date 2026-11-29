"""pytest-qt tests for P4's pages: Verify, Attack Demo and Start here.

They need PySide6 and pytest-qt (pip install PySide6 pytest-qt) and are skipped
without them. Background jobs are awaited with qtbot.waitUntil.
"""
from __future__ import annotations

import importlib.util

import pytest

HAS_QT = all(importlib.util.find_spec(m) for m in ("PySide6", "pytestqt"))
pytestmark = pytest.mark.skipif(not HAS_QT, reason="needs PySide6 and pytest-qt")

WAIT = 10_000  # ms; secp256k1 runs are still well under a second


@pytest.fixture
def state():
    from ecdsa_edu.core.curves_registry import get_curve
    from ecdsa_edu.gui.app_state import AppState
    return AppState(get_curve("toy-17"))


@pytest.fixture
def signed_state(state):
    from ecdsa_edu.core.keys import PrivateKey, public_from_private
    from ecdsa_edu.core.sign import sign
    # Some toy-curve keys also verify the changed message.
    priv = PrivateKey(2, state.curve)
    state.set_keys(priv, public_from_private(priv))
    state.set_signature(sign(priv, b"Hello Bob", "sha512"), b"Hello Bob", "sha512")  # as the Sign page does
    return state


# --- Verify ---------------------------------------------------------------------
def test_verify_valid_then_tamper_invalid(qtbot, signed_state):
    from ecdsa_edu.gui.tabs.verify_tab import VerifyTab
    tab = VerifyTab(signed_state)
    qtbot.addWidget(tab)
    assert tab.msg_edit.toPlainText() == "Hello Bob"  # pre-filled from the last signature

    tab.verify_button.click()
    qtbot.waitUntil(lambda: tab.banner.headline == "VALID", timeout=WAIT)
    assert tab.banner.kind == "good"

    tab.tamper_button.click()
    qtbot.waitUntil(lambda: tab.banner.headline == "INVALID", timeout=WAIT)
    assert tab.msg_edit.toPlainText() != "Hello Bob"
    assert tab.banner.kind == "bad"


def test_verify_without_key_explains_next_step(qtbot, state):
    from ecdsa_edu.gui.tabs.verify_tab import VerifyTab
    tab = VerifyTab(state)
    qtbot.addWidget(tab)
    tab.show()
    assert tab.key_go.isVisible()  # "Make a key on the Keys page"
    tab.verify_button.click()
    assert tab.banner.headline == "Not ready yet"


def test_verify_curve_change_clears(qtbot, signed_state):
    from ecdsa_edu.core.curves_registry import get_curve
    from ecdsa_edu.gui.tabs.verify_tab import VerifyTab
    tab = VerifyTab(signed_state)
    qtbot.addWidget(tab)
    signed_state.set_curve(get_curve("secp256k1"))
    tab.set_curve(signed_state.curve)
    assert "Curve changed" in tab.banner.headline


@pytest.mark.parametrize("completion", ["on_done", "on_error"])
def test_verify_discards_an_in_flight_result_after_input_changes(qtbot, signed_state, monkeypatch, completion):
    from ecdsa_edu.gui.tabs import verify_tab

    tab = verify_tab.VerifyTab(signed_state)
    qtbot.addWidget(tab)
    reported = []
    signed_state.verificationCompleted.connect(reported.append)
    callbacks = {}

    with monkeypatch.context() as worker:
        worker.setattr(verify_tab, "run_in_background", lambda *args, **kwargs: callbacks.update(kwargs))
        tab.verify_button.click()
        assert not tab.verify_button.isEnabled()
        tab.hash_combo.setCurrentIndex(tab.hash_combo.findData("sha256"))
        tab.hash_combo.setCurrentIndex(tab.hash_combo.findData("sha512"))
        assert tab.banner.headline == "Inputs changed"

        if completion == "on_done":
            callbacks[completion](True)
        else:
            assert callbacks[completion](ValueError("Stale worker error")) is True

    assert tab.banner.headline == "Inputs changed"
    assert tab.verify_button.isEnabled()
    assert reported == []

    tab.verify_button.click()
    qtbot.waitUntil(lambda: tab.banner.headline == "VALID", timeout=WAIT)
    assert reported == [True]


# --- Attack Demo ------------------------------------------------------------------
def test_nonce_reuse_lesson_recovers_key(qtbot, state):
    from ecdsa_edu.gui.tabs.attack_tab import AttackTab
    from ecdsa_edu.gui.tabs.attack_lessons.lesson_kit import AskRow
    tab = AttackTab(state)
    qtbot.addWidget(tab)
    lesson = tab.nonce_lesson
    original_scroll = lesson.scroll.verticalScrollBar().value()

    # The broken-RNG button intentionally reuses the previous nonce.
    for _ in range(20):
        if lesson.done:
            break
        lesson._broken_rng()
    assert lesson.done is not None
    assert len(lesson.rows) >= 2
    assert lesson.rows_scroll.height() == 105
    assert not lesson.result_prompt.isHidden()
    assert lesson.scroll.verticalScrollBar().value() == original_scroll

    question = lesson.findChild(AskRow)
    question._reveal()
    assert "Answer: k =" in question.msg.text()


def test_attack_demo_opens_native_birthday_lesson_without_resetting_nonce_demo(qtbot, state):
    from ecdsa_edu.gui.tabs.attack_lessons import BirthdayAttackTab
    from ecdsa_edu.gui.tabs.attack_tab import AttackTab
    tab = AttackTab(state)
    qtbot.addWidget(tab)
    tab.show()
    tab.nonce_lesson.b_new.click()
    nonce_rows = list(tab.nonce_lesson.rows)

    tab.birthday_button.click()
    assert tab._activities.currentWidget() is tab.birthday_lesson
    assert isinstance(tab.birthday_lesson, BirthdayAttackTab)
    tab.birthday_lesson.bits.setValue(4)
    ring_height = tab.birthday_lesson.ring.height()
    for _ in range(17):
        if tab.birthday_lesson.coll:
            break
        tab.birthday_lesson.hash_one()
    assert tab.birthday_lesson.coll is not None
    assert tab.birthday_lesson.collision_prompt.isVisible()
    assert tab.birthday_lesson.ring.height() == ring_height == 460
    assert tab.birthday_lesson.rows_scroll.height() == 130

    tab.nonce_button.click()
    assert tab._activities.currentWidget() is tab.nonce_lesson
    assert tab.nonce_lesson.rows == nonce_rows


# --- Start here -------------------------------------------------------------------
def test_tutorial_story_and_demo(qtbot, state):
    from ecdsa_edu.gui.tutorial.tutorial_content import FRAMES
    from ecdsa_edu.gui.tutorial.tutorial_tab import TutorialTab
    tab = TutorialTab(state)
    qtbot.addWidget(tab)
    assert not hasattr(tab, "play_button")
    assert not hasattr(tab, "timer")
    assert "Welcome to ECDSA Lab" in tab.welcome_heading.text()
    assert "sidebar" in tab.how_label.text()
    assert (tab.prev_button.text(), tab.next_button.text()) == ("Previous", "Next")
    qtbot.wait(100)
    assert tab.canvas.frame == 0

    for i in range(len(FRAMES) - 1):
        assert tab.canvas.frame == i
        tab.next_button.click()
    assert tab.canvas.frame == len(FRAMES) - 1 and not tab.next_button.isEnabled()
    tab.canvas.grab()  # paints the last frame (catches drawing errors)

    tab.keys_button.click()
    qtbot.waitUntil(lambda: tab.sign_button.isEnabled(), timeout=WAIT)
    tab.sign_button.click()
    qtbot.waitUntil(lambda: tab.verify_button.isEnabled(), timeout=WAIT)
    tab.verify_button.click()
    qtbot.waitUntil(lambda: tab.banner.headline == "VALID", timeout=WAIT)
    tab.tamper_button.click()
    qtbot.waitUntil(lambda: tab.banner.headline == "INVALID", timeout=WAIT)
    assert state.pub is None  # the practice key never replaces the student's key


def test_tutorial_tamper_verification_stays_off_the_gui_thread(qtbot, state, monkeypatch):
    from threading import get_ident

    from ecdsa_edu.gui.tutorial import tutorial_tab

    tab = tutorial_tab.TutorialTab(state)
    qtbot.addWidget(tab)
    tab.keys_button.click()
    qtbot.waitUntil(tab.sign_button.isEnabled, timeout=WAIT)
    tab.sign_button.click()
    qtbot.waitUntil(tab.tamper_button.isEnabled, timeout=WAIT)

    threads = []
    actual_verify = tutorial_tab.verify

    def record_thread(*args):
        threads.append(get_ident())
        if len(threads) == 1:
            return True  # simulate an edit that happens to verify on the tiny curve
        return actual_verify(*args)

    monkeypatch.setattr(tutorial_tab, "verify", record_thread)
    tab.tamper_button.click()
    assert tab.message_edit.isReadOnly()
    qtbot.waitUntil(lambda: tab.banner.headline == "INVALID", timeout=WAIT)
    assert not tab.message_edit.isReadOnly()
    assert len(threads) >= 2
    assert get_ident() not in threads


def test_learning_keys_explain_random_d_and_manual_learning_choice(qtbot, state):
    from ecdsa_edu.gui.learn.pages_keys import KeysPage
    from ecdsa_edu.gui.learn.model import LearnState

    page = KeysPage()
    qtbot.addWidget(page)
    page.enter(LearnState(state.curve))
    text = page.text_label.text()
    assert "selected randomly" in text
    assert "learning walkthrough" in text


def test_tutorial_every_frame_paints(qtbot):
    from ecdsa_edu.gui.tutorial.tutorial_content import FRAMES
    from ecdsa_edu.gui.tutorial.tutorial_tab import StoryCanvas
    canvas = StoryCanvas()
    qtbot.addWidget(canvas)
    canvas.resize(700, 230)
    for i in range(len(FRAMES)):
        canvas.set_frame(i)
        assert not canvas.grab().isNull()



def test_tutorial_adventure_cards_open_pages(qtbot, state):
    from ecdsa_edu.gui.tutorial.tutorial_tab import QuestCard, TutorialTab
    requested = []
    state.pageRequested.connect(requested.append)
    tab = TutorialTab(state)
    qtbot.addWidget(tab)
    cards = tab.findChildren(QuestCard)
    assert cards
    for card in cards:
        card.click()
    qtbot.wait(50)
    assert requested and all(isinstance(page, str) and page for page in requested)


# --- Overview -----------------------------------------------------------------------
def test_overview_greeting_follows_the_clock():
    from PySide6.QtCore import QTime
    from ecdsa_edu.gui.overview_tab import greeting
    assert greeting(QTime(8, 0)) == "Good morning"
    assert greeting(QTime(14, 30)) == "Good afternoon"
    assert greeting(QTime(21, 0)) == "Good evening"
    assert greeting(QTime(2, 0)) == "Good evening"


def test_overview_diagram_opens_pages(qtbot, state):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QPushButton
    from ecdsa_edu.gui.overview_tab import OverviewTab
    requested = []
    state.pageRequested.connect(requested.append)
    tab = OverviewTab(state)
    qtbot.addWidget(tab)
    tab.resize(900, 600)
    tab.show()
    assert tab.findChildren(QPushButton) == []
    assert "Welcome to ECDSA Lab" in tab.heading.text()
    qtbot.mouseClick(tab.canvas, Qt.MouseButton.LeftButton, pos=tab.canvas.node_center("priv").toPoint())
    qtbot.keyClick(tab.canvas, Qt.Key.Key_Home)
    qtbot.keyClick(tab.canvas, Qt.Key.Key_Return)
    assert requested == ["Keys", "Curve Explorer"]
