"""Attack Demo hub: native lessons for nonce reuse and birthday collisions.

This file only chooses which lesson is visible. The calculations stay in the
core package, while the two PySide6 pages present the results interactively.
"""
from __future__ import annotations

from typing import Any, TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget

if TYPE_CHECKING:
    from ecdsa_edu.gui.tabs.attack_lessons import BirthdayAttackTab, NonceReuseTab

__all__ = ["AttackTab"]


class AttackTab(QWidget):
    """Place the two security lessons under the existing Attack Demo entry."""

    HELP = (
        "Nonce reuse shows how repeating ECDSA's secret k can reveal the private key. "
        "Birthday attack shows why two different messages can eventually share a hash output. "
        "Use the two buttons at the top to compare them; they are separate attacks."
    )

    def __init__(self, state: Any) -> None:
        """Build the two lesson buttons; each lesson is created only when first shown."""
        super().__init__()
        self.state = state
        self._current_curve: Any = getattr(state, "curve", None)
        self._nonce_lesson: NonceReuseTab | None = None
        self._birthday_lesson: BirthdayAttackTab | None = None

        self.nonce_button = QPushButton("Nonce reuse")
        self.birthday_button = QPushButton("Birthday attack")
        self.nonce_button.setCheckable(True)
        self.birthday_button.setCheckable(True)
        self.nonce_button.setChecked(True)
        self.nonce_button.setProperty("primary", True)

        group = QButtonGroup(self)
        group.setExclusive(True)
        group.addButton(self.nonce_button)
        group.addButton(self.birthday_button)

        choices = QHBoxLayout()
        choices.setContentsMargins(20, 8, 20, 8)
        choices.addWidget(self.nonce_button)
        choices.addWidget(self.birthday_button)
        choices.addStretch(1)

        self._activities = QStackedWidget()
        waiting = QLabel("Open a lesson above to begin.")
        waiting.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._activities.addWidget(waiting)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(choices)
        layout.addWidget(self._activities, 1)

        self.nonce_button.clicked.connect(self._show_nonce_reuse)
        self.birthday_button.clicked.connect(self._show_birthday_attack)
        self._style_choices(self.nonce_button)

    def set_curve(self, curve: Any) -> None:
        """Forward curve changes without discarding either lesson's progress."""
        self._current_curve = curve
        if self._nonce_lesson is not None:
            self._nonce_lesson.set_curve(curve)
        if self._birthday_lesson is not None:
            self._birthday_lesson.set_curve(curve)

    @property
    def nonce_lesson(self) -> "NonceReuseTab":
        """Create the long nonce lesson only when the user opens Attack Demo."""
        if self._nonce_lesson is None:
            from ecdsa_edu.gui.tabs.attack_lessons.nonce_reuse_tab import NonceReuseTab
            self._nonce_lesson = NonceReuseTab(self.state)
            if self._current_curve is not None:
                self._nonce_lesson.set_curve(self._current_curve)
            self._activities.addWidget(self._nonce_lesson)
        return self._nonce_lesson

    @property
    def birthday_lesson(self) -> "BirthdayAttackTab":
        """Create the long birthday lesson only when its button is selected."""
        if self._birthday_lesson is None:
            from ecdsa_edu.gui.tabs.attack_lessons.birthday_attack_tab import BirthdayAttackTab
            self._birthday_lesson = BirthdayAttackTab(self.state)
            if self._current_curve is not None:
                self._birthday_lesson.set_curve(self._current_curve)
            self._activities.addWidget(self._birthday_lesson)
        return self._birthday_lesson

    def showEvent(self, event) -> None:  # noqa: N802
        """Load the default lesson when this page actually becomes visible."""
        if self._nonce_lesson is None and self.nonce_button.isChecked():
            self._show_nonce_reuse()
        super().showEvent(event)

    def _show_nonce_reuse(self) -> None:
        """Switch to the nonce-reuse lesson."""
        self.nonce_button.setChecked(True)
        self._activities.setCurrentWidget(self.nonce_lesson)
        self._style_choices(self.nonce_button)

    def _show_birthday_attack(self) -> None:
        """Switch to the birthday-attack lesson."""
        self.birthday_button.setChecked(True)
        self._activities.setCurrentWidget(self.birthday_lesson)
        self._style_choices(self.birthday_button)

    def _style_choices(self, active: QPushButton) -> None:
        """Keep the selected lesson visually obvious in both app themes."""
        for button in (self.nonce_button, self.birthday_button):
            button.setProperty("primary", button is active)
            button.style().unpolish(button)
            button.style().polish(button)
