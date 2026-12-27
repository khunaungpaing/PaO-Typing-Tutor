"""Unit tests for shifted QWERTY key normalization and lesson view zoom/width."""

from __future__ import annotations

import os
import unittest
from pathlib import Path

from PyQt6.QtCore import QEvent, QPoint, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication

from core.key_mapping import (
    SHIFTED_TO_PHYSICAL_KEY, mapped_character, normalize_physical_key,
)
from core.lesson_loader import LessonLoader
from gui.main_window import MainWindow
from gui.typing_area import TypingArea, WIDTH_OPTIONS, ZOOM_DEFAULT, ZOOM_MAX, ZOOM_MIN


class TestShiftedKeyMapping(unittest.TestCase):
    """Verify shifted US-QWERTY key codes resolve to their physical Pa-O bindings."""

    def test_colon_maps_to_ga(self) -> None:
        self.assertEqual(
            normalize_physical_key(Qt.Key.Key_Colon.value),
            Qt.Key.Key_Semicolon.value,
        )
        self.assertEqual(mapped_character(Qt.Key.Key_Colon.value, shifted=True), "ဂ")
        self.assertEqual(mapped_character(Qt.Key.Key_Colon.value, shifted=False), "ဂ")

    def test_all_shifted_punctuation_and_digits_resolve(self) -> None:
        expected = {
            Qt.Key.Key_AsciiTilde.value: "ဎ",
            Qt.Key.Key_Exclam.value: "ဍ",
            Qt.Key.Key_At.value: "ဠ",
            Qt.Key.Key_NumberSign.value: "ဋ",
            Qt.Key.Key_Dollar.value: "ၓ",
            Qt.Key.Key_Percent.value: "ၔ",
            Qt.Key.Key_AsciiCircum.value: "ၕ",
            Qt.Key.Key_Ampersand.value: "ရ",
            Qt.Key.Key_Asterisk.value: "*",
            Qt.Key.Key_ParenLeft.value: "(",
            Qt.Key.Key_ParenRight.value: ")",
            Qt.Key.Key_Underscore.value: "_",
            Qt.Key.Key_Plus.value: "+",
            Qt.Key.Key_BraceLeft.value: "ဧ",
            Qt.Key.Key_BraceRight.value: "ဪ",
            Qt.Key.Key_Bar.value: "ၑ",
            Qt.Key.Key_Colon.value: "ဂ",
            Qt.Key.Key_QuoteDbl.value: '"',
            Qt.Key.Key_Less.value: "၊",
            Qt.Key.Key_Greater.value: "။",
            Qt.Key.Key_Question.value: "?",
        }
        self.assertEqual(set(expected), set(SHIFTED_TO_PHYSICAL_KEY))
        for shifted_key, output in expected.items():
            self.assertEqual(mapped_character(shifted_key, shifted=True), output)


class TestTypingAreaZoomAndMainWindowInput(unittest.TestCase):
    """Verify TypingArea zoom/width controls and MainWindow Shift+; input handling."""

    @classmethod
    def setUpClass(cls) -> None:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        cls.app = QApplication.instance() or QApplication([])

    def test_zoom_in_out_reset_and_width_cycle(self) -> None:
        area = TypingArea()
        area.resize(900, 300)
        self.assertEqual(area.zoom_percent, ZOOM_DEFAULT)
        self.assertEqual(area.width_percent, WIDTH_OPTIONS[0])

        area.zoom_in()
        self.assertEqual(area.zoom_percent, 110)
        self.assertIn("font-size: 29px;", area.target_label.styleSheet())
        self.assertIn("font-size: 20px;", area.input_edit.styleSheet())

        area.zoom_out()
        area.zoom_out()
        self.assertEqual(area.zoom_percent, 90)
        self.assertIn("font-size: 23px;", area.target_label.styleSheet())

        area.set_zoom(500)
        self.assertEqual(area.zoom_percent, ZOOM_MAX)
        self.assertFalse(area.zoom_in_button.isEnabled())

        area.set_zoom(10)
        self.assertEqual(area.zoom_percent, ZOOM_MIN)
        self.assertFalse(area.zoom_out_button.isEnabled())

        area.reset_zoom()
        self.assertEqual(area.zoom_percent, ZOOM_DEFAULT)

        area.cycle_width()
        self.assertEqual(area.width_percent, WIDTH_OPTIONS[1])
        margins = area._content_row.contentsMargins()
        self.assertGreater(margins.left(), 0)
        self.assertEqual(margins.left(), margins.right())

        area.cycle_width()
        self.assertEqual(area.width_percent, WIDTH_OPTIONS[2])
        area.cycle_width()
        self.assertEqual(area.width_percent, WIDTH_OPTIONS[0])
        self.assertEqual(area._content_row.contentsMargins().left(), 0)

    def test_main_window_shift_semicolon_types_ga(self) -> None:
        assets_dir = Path("assets").resolve()
        lessons = LessonLoader(assets_dir / "lessons.json").load()
        font_path = str(assets_dir / "fonts" / "KhamThaton-Exp-Regular-0.3.ttf")
        window = MainWindow(lessons, "KhamThaton-Exp", font_path, assets_dir)
        try:
            window.resize(1140, 820)
            window.show()
            self.app.processEvents()
            title_pos = window.title_label.mapTo(window, QPoint(0, 0))
            metrics_pos = window.metrics.mapTo(window, QPoint(0, 0))
            next_btn_pos = window.next_button.mapTo(window, QPoint(0, 0))
            picker_pos = window.lesson_picker.mapTo(window, QPoint(0, 0))
            lang_pos = window.language_picker.mapTo(window, QPoint(0, 0))
            self.assertGreater(picker_pos.x(), title_pos.x())
            self.assertGreater(metrics_pos.x(), next_btn_pos.x())
            self.assertGreater(lang_pos.x(), metrics_pos.x())
            self.assertLess(abs(metrics_pos.y() - title_pos.y()), 25)
            self.assertLess(abs(metrics_pos.y() - picker_pos.y()), 20)
            self.assertLess(abs(metrics_pos.y() - lang_pos.y()), 20)

            event = QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_Colon,
                Qt.KeyboardModifier.ShiftModifier,
                ":",
            )
            handled = window.eventFilter(window.input_edit, event)
            self.assertTrue(handled)
            self.assertEqual(window.input_edit.text(), "ဂ")
            self.assertTrue(window.keyboard.keys[Qt.Key.Key_Semicolon.value].is_pressed)
        finally:
            window.close()
