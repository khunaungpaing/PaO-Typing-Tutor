"""Focused lesson practice surface."""

from __future__ import annotations

from typing import Final

from PyQt6.QtCore import QEvent, QObject, Qt, pyqtSignal
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)


ZOOM_MIN: Final[int] = 60
ZOOM_MAX: Final[int] = 200
ZOOM_STEP: Final[int] = 10
ZOOM_DEFAULT: Final[int] = 100
WIDTH_OPTIONS: Final[tuple[int, ...]] = (100, 80, 65)


class TypingArea(QFrame):
    """Own the primary target, entry, hint, zoom/width controls, and practice actions."""

    zoom_changed = pyqtSignal(int)
    width_changed = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("practiceCard")
        self.setMinimumHeight(180)
        self._zoom_percent = ZOOM_DEFAULT
        self._width_percent = WIDTH_OPTIONS[0]
        self._font_family = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 12)
        layout.setSpacing(10)

        self._content_row = QHBoxLayout()
        self._content_row.setContentsMargins(0, 0, 0, 0)
        self._content_row.setSpacing(0)

        self._content_widget = QWidget()
        content_layout = QVBoxLayout(self._content_widget)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(10)

        self.target_scroll = QScrollArea()
        self.target_scroll.setObjectName("targetScroll")
        self.target_scroll.setWidgetResizable(True)
        self.target_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.target_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.target_scroll.setMinimumHeight(96)

        self.target_label = QLabel()
        self.target_label.setObjectName("targetText")
        self.target_label.setWordWrap(True)
        self.target_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.target_scroll.setWidget(self.target_label)
        content_layout.addWidget(self.target_scroll, 1)

        self.input_edit = QLineEdit()
        self.input_edit.setObjectName("typingInput")
        self.input_edit.setClearButtonEnabled(True)
        content_layout.addWidget(self.input_edit)

        self._content_row.addWidget(self._content_widget)
        layout.addLayout(self._content_row, 1)

        self.target_scroll.viewport().installEventFilter(self)
        self.input_edit.installEventFilter(self)

        footer = QHBoxLayout()
        footer.setSpacing(6)
        self.hint_label = QLabel()
        self.hint_label.setObjectName("hintText")

        self.zoom_out_button = QPushButton()
        self.zoom_out_button.setObjectName("iconButton")
        self.zoom_out_button.setFixedSize(34, 36)
        self.zoom_out_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.zoom_out_button.clicked.connect(self.zoom_out)

        self.zoom_reset_button = QPushButton("100%")
        self.zoom_reset_button.setObjectName("compactButton")
        self.zoom_reset_button.setMinimumWidth(52)
        self.zoom_reset_button.setFixedHeight(36)
        self.zoom_reset_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.zoom_reset_button.clicked.connect(self.reset_zoom)

        self.zoom_in_button = QPushButton()
        self.zoom_in_button.setObjectName("iconButton")
        self.zoom_in_button.setFixedSize(34, 36)
        self.zoom_in_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.zoom_in_button.clicked.connect(self.zoom_in)

        self.width_button = QPushButton("100%")
        self.width_button.setObjectName("compactButton")
        self.width_button.setMinimumWidth(68)
        self.width_button.setFixedHeight(36)
        self.width_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.width_button.clicked.connect(self.cycle_width)

        self.sound_button = QPushButton()
        self.sound_button.setObjectName("iconButton")
        self.sound_button.setCheckable(True)
        self.sound_button.setFixedSize(36, 36)
        self.sound_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.restart_button = QPushButton()
        self.restart_button.setObjectName("iconButton")
        self.restart_button.setFixedSize(36, 36)
        self.restart_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        footer.addWidget(self.hint_label)
        footer.addStretch()
        footer.addWidget(self.zoom_out_button)
        footer.addWidget(self.zoom_reset_button)
        footer.addWidget(self.zoom_in_button)
        footer.addWidget(self.width_button)
        footer.addWidget(self.sound_button)
        footer.addWidget(self.restart_button)
        layout.addLayout(footer)

        self._apply_zoom_styles()

    @property
    def zoom_percent(self) -> int:
        """Current zoom percentage for the lesson view."""
        return self._zoom_percent

    @property
    def width_percent(self) -> int:
        """Current horizontal width percentage for the lesson content."""
        return self._width_percent

    def set_font_family(self, font_family: str) -> None:
        """Remember the application font family for dynamically scaled styles."""
        self._font_family = font_family
        self._apply_zoom_styles()

    def set_zoom(self, percent: int) -> None:
        """Apply a clamped zoom percentage to the target text and input box."""
        clamped = max(ZOOM_MIN, min(ZOOM_MAX, int(percent)))
        if clamped != self._zoom_percent:
            self._zoom_percent = clamped
            self._apply_zoom_styles()
            self.zoom_changed.emit(self._zoom_percent)
        else:
            self._apply_zoom_styles()

    def zoom_in(self) -> None:
        """Increase lesson zoom by one step."""
        self.set_zoom(self._zoom_percent + ZOOM_STEP)

    def zoom_out(self) -> None:
        """Decrease lesson zoom by one step."""
        self.set_zoom(self._zoom_percent - ZOOM_STEP)

    def reset_zoom(self) -> None:
        """Reset lesson zoom to 100%."""
        self.set_zoom(ZOOM_DEFAULT)

    def set_width_percent(self, percent: int) -> None:
        """Set the horizontal width percentage of the lesson box and input."""
        chosen = percent if percent in WIDTH_OPTIONS else WIDTH_OPTIONS[0]
        changed = chosen != self._width_percent
        self._width_percent = chosen
        self._update_content_width()
        if changed:
            self.width_changed.emit(self._width_percent)

    def cycle_width(self) -> None:
        """Cycle through full, medium, and compact lesson widths."""
        index = WIDTH_OPTIONS.index(self._width_percent) if self._width_percent in WIDTH_OPTIONS else 0
        self.set_width_percent(WIDTH_OPTIONS[(index + 1) % len(WIDTH_OPTIONS)])

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Support Ctrl/Cmd + mouse wheel zooming over the target and input fields."""
        if (watched in (self.target_scroll.viewport(), self.input_edit)
                and isinstance(event, QWheelEvent)
                and (event.modifiers() & Qt.KeyboardModifier.ControlModifier)):
            delta = event.angleDelta().y()
            if delta > 0:
                self.zoom_in()
                return True
            if delta < 0:
                self.zoom_out()
                return True
        return super().eventFilter(watched, event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Zoom lesson view when Ctrl/Cmd + wheel is used anywhere on the card."""
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta > 0:
                self.zoom_in()
                event.accept()
                return
            if delta < 0:
                self.zoom_out()
                event.accept()
                return
        super().wheelEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_content_width()

    def _update_content_width(self) -> None:
        if self._width_percent >= 100 or self.width() <= 0:
            self._content_row.setContentsMargins(0, 0, 0, 0)
            return
        margins = self.layout().contentsMargins()
        inner_width = max(320, self.width() - margins.left() - margins.right())
        target_width = max(min(inner_width, 420), int(inner_width * self._width_percent / 100))
        pad = max(0, (inner_width - target_width) // 2)
        self._content_row.setContentsMargins(pad, 0, pad, 0)

    def _apply_zoom_styles(self) -> None:
        scale = self._zoom_percent / 100.0
        target_px = max(14, round(26 * scale))
        target_pad = max(8, round(16 * scale))
        input_px = max(11, round(18 * scale))
        input_pad_v = max(5, round(9 * scale))
        input_pad_h = max(8, round(13 * scale))
        focus_pad_v = max(4, input_pad_v - 1)
        focus_pad_h = max(7, input_pad_h - 1)
        input_min_h = max(20, round(28 * scale))
        font_rule = f"font-family: '{self._font_family}'; " if self._font_family else ""

        self.target_label.setStyleSheet(
            f"#targetText {{ {font_rule}background: transparent; border: 0; "
            f"padding: {target_pad}px; font-size: {target_px}px; line-height: 1.4; }}"
        )
        self.input_edit.setStyleSheet(
            f"#typingInput {{ {font_rule}background: #0c1424; border: 1px solid #2a3951; "
            f"border-radius: 10px; padding: {input_pad_v}px {input_pad_h}px; color: #f8fafc; "
            f"font-size: {input_px}px; min-height: {input_min_h}px; "
            f"selection-background-color: #6757df; }} "
            f"#typingInput:focus {{ border: 2px solid #7565e8; "
            f"padding: {focus_pad_v}px {focus_pad_h}px; }}"
        )
        self.zoom_out_button.setEnabled(self._zoom_percent > ZOOM_MIN)
        self.zoom_in_button.setEnabled(self._zoom_percent < ZOOM_MAX)
