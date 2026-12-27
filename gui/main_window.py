"""Main application window and presentation coordination."""

from __future__ import annotations

import html
import time
from pathlib import Path
from typing import Dict, List

from PyQt6.QtCore import QEvent, QObject, QSettings, QStandardPaths, Qt, QTimer
from PyQt6.QtGui import QFont, QKeyEvent, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QMainWindow, QMessageBox, QPushButton, QScrollArea, QSplitter, QVBoxLayout, QWidget,
)

from core.content_store import (
    add_user_lesson, add_user_lessons, import_lessons, load_user_lessons,
)
from core.font_features import pao_font
from core.key_mapping import mapped_character, normalize_physical_key
from core.keyboard_layouts import activate_layout, discover_layouts
from core.localization import Localizer
from core.metrics import MetricsCalculator
from core.sound_manager import SoundManager
from core.typing_engine import CharacterResult, TypingEngine
from core.version import APP_NAME
from gui.metrics_bar import MetricsBar
from gui.about_dialog import AboutDialog
from gui.content_dialogs import LessonEditorDialog, ManageLessonsDialog
from gui.icons import icon
from gui.typing_area import TypingArea
from gui.virtual_keyboard import VirtualKeyboard


NATIVE_WINDOW_TITLE = "Pa-O Typing Tutor (Experimental)"


class MainWindow(QMainWindow):
    """Top-level typing tutor window."""

    def __init__(self, lessons: List[Dict[str, str]], font_family: str,
                 keyboard_font_path: str, assets_directory: Path) -> None:
        super().__init__()
        self.assets_directory = assets_directory
        app_data = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppLocalDataLocation
        )
        if app_data:
            user_data_dir = Path(app_data)
            try:
                user_data_dir.mkdir(parents=True, exist_ok=True)
                self.custom_lessons_path = user_data_dir / "custom_lessons.json"
                legacy_file = assets_directory / "custom_lessons.json"
                if legacy_file.is_file() and not self.custom_lessons_path.is_file():
                    import shutil
                    shutil.copy2(legacy_file, self.custom_lessons_path)
            except OSError:
                self.custom_lessons_path = assets_directory / "custom_lessons.json"
        else:
            self.custom_lessons_path = assets_directory / "custom_lessons.json"
        self.keyboard_directory = assets_directory / "keyboards"
        self.built_in_lessons = [lesson.copy() for lesson in lessons]
        self.lessons = [*self.built_in_lessons, *load_user_lessons(self.custom_lessons_path)]
        self.font_family = font_family
        self.keyboard_font_path = keyboard_font_path
        self.keyboard_layouts, self.keyboard_warnings = discover_layouts(
            self.keyboard_directory
        )
        self.current_layout_index = 0
        activate_layout(self.keyboard_layouts[0])
        self.localizer = Localizer(assets_directory / "locales")
        self.settings = QSettings("Pa-O", "Typing Tutor")
        self.localizer.set_language(str(self.settings.value("language", "pao")))
        self.sound = SoundManager(assets_directory / "sounds")
        self.engine = TypingEngine()
        self.started_at: float | None = None
        self.finished = False
        self.error_history: List[CharacterResult] = []
        self.setWindowTitle(NATIVE_WINDOW_TITLE)
        self.setMinimumSize(940, 660)
        self.resize(1140, 820)
        self._build_ui()
        self._translate_ui()
        self._apply_theme()
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self._refresh_metrics)
        self._load_lesson(0)

        # Always keep focus on the typing input. When any other widget in
        # the main window receives focus (buttons, combos, etc.), schedule
        # an immediate refocus so the learner never has to click back.
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is not None:
            app.focusChanged.connect(self._on_focus_changed)

        # 3-second delayed background quiet check for updates
        QTimer.singleShot(3000, lambda: self.check_for_updates(silent=True))

    def _on_focus_changed(self, _old: QWidget | None, new: QWidget | None) -> None:
        """Re-focus the typing input when focus drifts to another widget."""
        if (new is not None
                and new is not self.input_edit
                and self.isAncestorOf(new)
                and not self.finished
                and self.input_edit.isEnabled()):
            QTimer.singleShot(0, self.input_edit.setFocus)

    def _create_menus(self) -> None:
        """Create standard application menu bar with Help and Update options."""
        menu_bar = self.menuBar()
        help_menu = menu_bar.addMenu("&Help")

        check_update_action = help_menu.addAction("Check for Updates…")
        check_update_action.triggered.connect(lambda: self.check_for_updates(silent=False))

        about_action = help_menu.addAction(f"About {APP_NAME}")
        about_action.triggered.connect(self._open_about_dialog)

    def check_for_updates(self, silent: bool = False) -> None:
        """Trigger update check dialog (interactively or silently in background)."""
        from ui.update_dialog import UpdateDialog

        self._update_dialog = UpdateDialog(silent_mode=silent, parent=self)
        if not silent:
            self._update_dialog.exec()

    def _build_ui(self) -> None:
        self._create_menus()
        root = QWidget()
        root.setObjectName("centralRoot")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 12, 16, 8)
        layout.setSpacing(8)

        top_bar = QFrame()
        top_bar.setObjectName("topBar")
        header = QHBoxLayout(top_bar)
        header.setContentsMargins(12, 6, 12, 6)
        header.setSpacing(8)
        self.title_label = QLabel()
        self.title_label.setObjectName("appTitle")
        self.title_label.setMaximumWidth(280)
        self.lesson_picker = QComboBox()
        self.lesson_picker.setMinimumWidth(140)
        self.lesson_picker.addItems([lesson["title"] for lesson in self.lessons])
        self.lesson_picker.currentIndexChanged.connect(self._load_lesson)
        self.previous_button = QPushButton()
        self.previous_button.setObjectName("secondaryButton")
        self.previous_button.setFixedSize(34, 36)
        self.previous_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.previous_button.clicked.connect(self._previous_lesson)
        self.next_button = QPushButton()
        self.next_button.setObjectName("secondaryButton")
        self.next_button.setFixedSize(34, 36)
        self.next_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.next_button.clicked.connect(self._next_lesson)
        self.language_picker = QComboBox()
        self.language_picker.setObjectName("languagePicker")
        for code, name in self.localizer.names.items():
            self.language_picker.addItem(name, code)
        selected_language = self.language_picker.findData(self.localizer.current)
        self.language_picker.setCurrentIndex(max(0, selected_language))
        self.language_picker.currentIndexChanged.connect(self._change_language)
        self.interface_icon = QLabel()
        self.interface_icon.setObjectName("contextIcon")
        self.interface_label = QLabel()
        self.interface_label.setObjectName("contextLabel")
        self.interface_label.hide()
        self.add_lesson_button = QPushButton()
        self.add_lesson_button.setObjectName("iconButton")
        self.add_lesson_button.setFixedSize(36, 36)
        self.add_lesson_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.add_lesson_button.clicked.connect(self._open_lesson_editor)
        self.manage_lessons_button = QPushButton()
        self.manage_lessons_button.setObjectName("iconButton")
        self.manage_lessons_button.setFixedSize(36, 36)
        self.manage_lessons_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.manage_lessons_button.clicked.connect(self._open_manage_lessons)
        self.about_button = QPushButton()
        self.about_button.setObjectName("iconButton")
        self.about_button.setFixedSize(36, 36)
        self.about_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.about_button.clicked.connect(self._open_about_dialog)

        lesson_bar = QFrame()
        lesson_bar.setObjectName("lessonBar")
        lesson_layout = QHBoxLayout(lesson_bar)
        lesson_layout.setContentsMargins(0, 0, 0, 0)
        lesson_layout.setSpacing(4)
        lesson_layout.addWidget(self.previous_button)
        lesson_layout.addWidget(self.lesson_picker, 1)
        lesson_layout.addWidget(self.next_button)

        self.metrics = MetricsBar(self.localizer.localize_digits)

        actions_row = QHBoxLayout()
        actions_row.setContentsMargins(0, 0, 0, 0)
        actions_row.setSpacing(4)
        actions_row.addWidget(self.interface_icon)
        actions_row.addWidget(self.language_picker)
        actions_row.addWidget(self.add_lesson_button)
        actions_row.addWidget(self.manage_lessons_button)
        actions_row.addWidget(self.about_button)

        header.addWidget(self.title_label)
        header.addWidget(lesson_bar, 2)
        header.addWidget(self.metrics, 2)
        header.addLayout(actions_row)
        layout.addWidget(top_bar)
        self.typing_area = TypingArea()
        self.typing_area.set_font_family(self.font_family)
        self.target_label = self.typing_area.target_label
        self.input_edit = self.typing_area.input_edit
        self.hint_label = self.typing_area.hint_label
        self.restart_button = self.typing_area.restart_button
        self.sound_button = self.typing_area.sound_button
        self.input_edit.textChanged.connect(self._on_text_changed)
        self.input_edit.installEventFilter(self)
        self.restart_button.clicked.connect(self._restart)
        self.sound_button.toggled.connect(self._toggle_sound)
        self.typing_area.zoom_changed.connect(self._on_zoom_changed)
        self.typing_area.width_changed.connect(self._on_width_changed)

        keyboard_card = QFrame()
        keyboard_card.setObjectName("keyboardCard")
        keyboard_layout = QVBoxLayout(keyboard_card)
        keyboard_layout.setContentsMargins(10, 8, 10, 6)
        self.keyboard = VirtualKeyboard(Path(self.keyboard_font_path), self.font_family)
        keyboard_layout.addWidget(self.keyboard)

        self.main_splitter = QSplitter(Qt.Orientation.Vertical)
        self.main_splitter.setObjectName("mainSplitter")
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.setHandleWidth(6)
        self.main_splitter.addWidget(self.typing_area)
        self.main_splitter.addWidget(keyboard_card)
        self.main_splitter.setStretchFactor(0, 1)
        self.main_splitter.setStretchFactor(1, 1)
        layout.addWidget(self.main_splitter, 1)

        self._restore_view_settings()
        self._install_zoom_shortcuts()
        self.setCentralWidget(root)
        self._refresh_icons()

    def _apply_theme(self) -> None:
        self.setFont(pao_font(self.font_family, 12))
        self.setStyleSheet(f"""
            * {{ font-family: '{self.font_family}'; color: #e6edf7; }}
            QMainWindow, #centralRoot {{ background: #090f1d; }}
            QMenuBar {{
                background: #090f1d;
                color: #e6edf7;
                border-bottom: 1px solid #1d2b42;
                font-size: 13px;
                padding: 2px 4px;
            }}
            QMenuBar::item {{
                background: transparent;
                padding: 4px 10px;
                border-radius: 6px;
            }}
            QMenuBar::item:selected {{
                background: #1c2940;
            }}
            QMenu {{
                background: #111a2b;
                color: #e6edf7;
                border: 1px solid #1d2b42;
                border-radius: 8px;
                padding: 4px;
                font-size: 13px;
            }}
            QMenu::item {{
                padding: 6px 20px;
                border-radius: 6px;
            }}
            QMenu::item:selected {{
                background: #6d5ce7;
                color: #ffffff;
            }}
            #mainScroll {{ background: #090f1d; border: 0; }}
            QScrollBar:vertical {{ background: #090f1d; width: 9px; margin: 2px; }}
            QScrollBar::handle:vertical {{ background: #31425d; border-radius: 4px; min-height: 36px; }}
            QScrollBar::handle:vertical:hover {{ background: #4d6282; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
            QLabel {{ background: transparent; }}
            #topBar {{ background: #111a2b; border: 1px solid #1d2b42; border-radius: 10px; }}
            #appTitle {{ font-size: 15px; font-weight: 700; color: #f8fafc; }}
            #contextLabel {{ color: #91a2b9; font-size: 11px; font-weight: 600; }}
            #contextIcon {{ min-width: 16px; max-width: 16px; }}
            #lessonBar {{ background: transparent; }}
            QComboBox {{ background: #172235; border: 1px solid #2b3a52;
                border-radius: 10px; padding: 5px 26px 5px 10px; color: #edf2f9; min-height: 24px; }}
            QComboBox:hover {{ border-color: #4a5e7a; }}
            QComboBox:focus {{ border: 1px solid #7c6df2; }}
            QComboBox::drop-down {{ border: 0; width: 24px; }}
            QComboBox QAbstractItemView {{ background: #172235; border: 1px solid #344661;
                border-radius: 10px; padding: 4px; selection-background-color: #6d5ce7; }}
            QComboBox#languagePicker {{ min-width: 78px; max-width: 96px; }}
            #practiceCard {{ background: #111a2b; border: 1px solid #1d2b42; border-radius: 10px; }}
            #typingInput {{ background: #0c1424; border: 1px solid #2a3951;
                border-radius: 10px; padding: 9px 13px; color: #f8fafc;
                font-size: 18px; min-height: 28px; selection-background-color: #6757df; }}
            #typingInput:focus {{ border: 2px solid #7565e8; padding: 8px 12px; }}
            #metricsBar {{ background: transparent; }}
            #metricCard {{ background: #0c1424; border: 1px solid #1d2b42; border-radius: 8px; }}
            #metricHeading {{ color: #7f91ab; font-size: 8px; font-weight: 700; }}
            #metricValue {{ color: #f5f7fb; font-size: 15px; font-weight: 700; }}
            #targetScroll {{ background: #0c1424; border: 1px solid #17243a; border-radius: 10px; }}
            #targetText {{ background: transparent; border: 0;
                padding: 16px; font-size: 26px; line-height: 1.4; }}
            #hintText {{ color: #93a4bc; font-size: 11px; }}
            #primaryButton {{ background: #6d5ce7; color: white; border: 0; border-radius: 10px;
                padding: 8px 16px; font-weight: 700; }}
            #primaryButton:hover {{ background: #7b6bef; }}
            #primaryButton:pressed {{ background: #5b4bc9; }}
            #secondaryButton, #iconButton, #compactButton {{ background: #151f31; color: #d9e2ef;
                border: 1px solid #2b3a52; border-radius: 10px; padding: 6px; font-weight: 600; }}
            #compactButton {{ font-size: 11px; padding: 4px 10px; }}
            #secondaryButton:hover, #iconButton:hover, #compactButton:hover {{
                background: #1c2940; border-color: #647d9f; }}
            #iconButton:checked {{ background: #352e66; border-color: #7867ff; }}
            #secondaryButton:disabled, #iconButton:disabled {{
                color: #4c5b70; border-color: #1b293d; background: #101827; }}
            QSplitter#mainSplitter::handle:vertical {{
                background: #1b273c; border-radius: 2px; margin: 1px 160px; }}
            QSplitter#mainSplitter::handle:vertical:hover {{ background: #6d5ce7; }}
            #keyboardCard {{ background: #0e1727; border: 1px solid #1d2b42; border-radius: 10px; }}
            #keyboardKey {{ background: #1b2940; color: #c8d3e2; border: 1px solid #2e405b;
                border-radius: 8px; padding: 1px; font-family: '{self.keyboard.font_family}';
                font-weight: 600; }}
            #keyboardKey[target="true"] {{ background: #26224d; color: white; border: 3px solid #8978ff; }}
            #keyboardKey[targetShift="true"] {{ background: #25264c; border: 3px solid #4cc9f0; }}
            #keyboardKey[pressed="true"] {{ background: #dc8b1e; color: #0b1120; border: 2px solid #ffc45c; }}
            #modifierKey {{ background: #151f31; color: #8fa1ba; border: 1px solid #2b3a52;
                border-radius: 8px; font-weight: 700; }}
            #modifierKey[active="true"] {{ background: #6d5ce7; color: white; border: 2px solid #a99cff; }}
            #resultDialog {{ background: #0f172a; }}
            #resultHero {{ background: #172554; border: 1px solid #3730a3; border-radius: 18px; }}
            #resultBadge {{ color: #c4b5fd; font-size: 12px; font-weight: 700; }}
            #resultTitle {{ color: white; font-size: 30px; font-weight: 800; }}
            #resultSubtitle {{ color: #bfdbfe; font-size: 13px; }}
            #resultMetric {{ background: #172033; border: 1px solid #2b3a51; border-radius: 14px; }}
            #resultMetricLabel {{ color: #94a3b8; font-size: 11px; font-weight: 700; }}
            #resultMetricValue {{ color: #f8fafc; font-size: 25px; font-weight: 800; }}
            #resultErrors {{ background: #131d2e; border: 1px solid #26354a; border-radius: 12px; }}
            #resultErrorsTitle {{ color: #cbd5e1; font-size: 12px; font-weight: 700; }}
            #resultErrorsText {{ color: #94a3b8; background: transparent; }}
            #resultSuccess {{ color: #4ade80; font-size: 13px; font-weight: 700; }}
            #contentDialog {{ background: #0b1220; }}
            #dialogHeading {{ color: #f8fafc; font-size: 22px; font-weight: 800; }}
            #dialogDescription {{ color: #91a2b9; font-size: 12px; }}
            #resourcePanel {{ background: #111f35; border: 1px solid #263b5a;
                border-radius: 12px; }}
            #resourceLabel {{ color: #b7c7da; font-size: 11px; font-weight: 700; }}
            #contentDialog QLineEdit, #contentDialog QPlainTextEdit, #contentDialog QTableWidget,
            #contentDialog QListWidget {{
                background: #111a2b; border: 1px solid #2b3a52; border-radius: 12px;
                padding: 10px; selection-background-color: #6d5ce7; }}
            #contentDialog QListWidget::item {{ padding: 10px; border-radius: 8px; }}
            #contentDialog QListWidget::item:selected {{ background: #352e66; color: white; }}
            #contentDialog QTableWidget {{ gridline-color: #25344b; padding: 0; }}
            #contentDialog QHeaderView::section {{ background: #172235; color: #9fb0c7;
                border: 0; border-right: 1px solid #2b3a52; padding: 8px; }}
            #contentDialog QPushButton {{ background: #172235; color: #dbe5f2;
                border: 1px solid #30425e; border-radius: 12px; padding: 9px 16px; }}
            #contentDialog QPushButton:hover {{ background: #21304a; border-color: #5b7395; }}
            #contentDialog #primaryButton {{ background: #6d5ce7; color: white; border: 0; }}
            #contentDialog #primaryButton:hover {{ background: #7b6bef; }}
            #contentDialog #dangerButton {{ background: #3a1d2a; color: #fecdd3;
                border: 1px solid #713246; }}
            #contentDialog #dangerButton:hover {{ background: #562437; border-color: #a34460; }}
        """)
        title_font = pao_font(self.font_family, 15)
        title_font.setWeight(QFont.Weight.Bold)
        self.title_label.setFont(title_font)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Translate physical QWERTY events into Pa-O Unicode input."""
        if watched is self.input_edit and isinstance(event, QKeyEvent):
            raw_key = event.key()
            key = normalize_physical_key(raw_key)
            if event.type() == QEvent.Type.KeyRelease:
                self.keyboard.set_pressed_key(None)
                if raw_key == Qt.Key.Key_Shift.value:
                    self.keyboard.set_shifted(False)
                    return True
                self.keyboard.set_shifted(bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            if event.type() == QEvent.Type.KeyPress:
                if raw_key == Qt.Key.Key_Shift.value:
                    self.keyboard.set_shifted(True)
                    return True
                shifted = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier) or (key != raw_key)
                self.keyboard.set_shifted(shifted)
                shortcut_modifiers = (Qt.KeyboardModifier.ControlModifier
                                      | Qt.KeyboardModifier.AltModifier
                                      | Qt.KeyboardModifier.MetaModifier)
                if event.modifiers() & shortcut_modifiers:
                    return super().eventFilter(watched, event)
                character = mapped_character(key, shifted)
                if character is not None:
                    self.keyboard.set_pressed_key(key)
                    self.input_edit.insert(character)
                    return True
        return super().eventFilter(watched, event)

    def _load_lesson(self, index: int) -> None:
        if not 0 <= index < len(self.lessons):
            return
        self.engine.reset(self.lessons[index]["text"])
        self.started_at = None
        self.finished = False
        self.error_history = []
        self.timer.stop()
        self.input_edit.clear()
        # Do not cap this to len(target): OpenType glyphs can contain multiple
        # Unicode code points and a mapped key can emit a multi-codepoint string.
        self.input_edit.setMaxLength(32767)
        self.input_edit.setEnabled(True)
        self.previous_button.setEnabled(index > 0)
        self.next_button.setEnabled(index < len(self.lessons) - 1)
        self.metrics.update_metrics(0, 0, 0, 100)
        self._render_target()
        self._update_key_hint()
        self.input_edit.setFocus()

    def _restart(self) -> None:
        self._load_lesson(self.lesson_picker.currentIndex())

    def _previous_lesson(self) -> None:
        """Open the previous lesson when available."""
        self.lesson_picker.setCurrentIndex(max(0, self.lesson_picker.currentIndex() - 1))

    def _next_lesson(self) -> None:
        """Open the next lesson when available."""
        self.lesson_picker.setCurrentIndex(min(len(self.lessons) - 1,
                                               self.lesson_picker.currentIndex() + 1))

    def _open_lesson_editor(self) -> None:
        t = self.localizer.text
        dialog = LessonEditorDialog({
            "title": t("lesson_editor.title"), "heading": t("lesson_editor.heading"),
            "description": t("lesson_editor.description"), "name": t("lesson_editor.name"),
            "text": t("lesson_editor.text"), "title_placeholder": t("lesson_editor.title_placeholder"),
            "text_placeholder": t("lesson_editor.text_placeholder"),
            "invalid": t("common.invalid"), "required": t("lesson_editor.required"),
            "import": t("common.import"), "resources": t("common.resources"),
            "sample": t("common.download_sample"),
            "save_as": t("common.save_as"), "failed": t("common.download_failed"),
            "downloaded": t("common.downloaded"),
        }, self.assets_directory / "samples", self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            if dialog.import_requested:
                filename, _ = QFileDialog.getOpenFileName(
                    self, t("lesson_editor.import"), "",
                    "Lesson files (*.json *.csv);;JSON (*.json);;CSV (*.csv)")
                if not filename:
                    return
                added = add_user_lessons(
                    self.custom_lessons_path, import_lessons(Path(filename)))
            else:
                added = [add_user_lesson(
                    self.custom_lessons_path, dialog.lesson_title, dialog.lesson_text)]
        except (OSError, UnicodeError, ValueError) as exc:
            QMessageBox.warning(self, t("common.invalid"), str(exc))
            return
        self.lessons.extend(added)
        self.lesson_picker.addItems([lesson["title"] for lesson in added])
        self.lesson_picker.setCurrentIndex(len(self.lessons) - 1)

    def _open_manage_lessons(self) -> None:
        t = self.localizer.text
        dialog = ManageLessonsDialog(self.custom_lessons_path, {
            "title": t("lesson_manager.title"), "heading": t("lesson_manager.heading"),
            "description": t("lesson_manager.description"),
            "name": t("lesson_editor.name"), "text": t("lesson_editor.text"),
            "title_placeholder": t("lesson_editor.title_placeholder"),
            "text_placeholder": t("lesson_editor.text_placeholder"),
            "save": t("lesson_manager.save"), "delete": t("lesson_manager.delete"),
            "close": t("lesson_manager.close"), "confirm": t("lesson_manager.confirm"),
            "invalid": t("common.invalid"),
        }, self)
        dialog.exec()
        if dialog.changed:
            self._reload_lessons()

    def _reload_lessons(self) -> None:
        custom_lessons = load_user_lessons(self.custom_lessons_path)
        self.lessons = [*self.built_in_lessons, *custom_lessons]
        index = max(0, min(self.lesson_picker.currentIndex(), len(self.lessons) - 1))
        self.lesson_picker.blockSignals(True)
        self.lesson_picker.clear()
        self.lesson_picker.addItems([lesson["title"] for lesson in self.lessons])
        self.lesson_picker.setCurrentIndex(index)
        self.lesson_picker.blockSignals(False)
        self._load_lesson(index)

    def _change_language(self, index: int) -> None:
        code = self.language_picker.itemData(index)
        if not isinstance(code, str):
            return
        self.localizer.set_language(code)
        self.settings.setValue("language", code)
        self._translate_ui()
        self._refresh_metrics()
        self._update_key_hint()

    def _toggle_sound(self, muted: bool) -> None:
        self.sound.set_muted(muted)
        self._refresh_icons()
        self.sound_button.setToolTip(self.localizer.text(
            "controls.sound_on" if muted else "controls.sound_off"))

    def _refresh_icons(self) -> None:
        self.previous_button.setIcon(icon(self, "chevron-left"))
        self.next_button.setIcon(icon(self, "chevron-right"))
        self.restart_button.setIcon(icon(self, "undo"))
        self.sound_button.setIcon(icon(
            self, "volume-off" if self.sound_button.isChecked() else "volume-high"))
        self.typing_area.zoom_out_button.setIcon(icon(self, "zoom-out"))
        self.typing_area.zoom_in_button.setIcon(icon(self, "zoom-in"))
        self.typing_area.width_button.setIcon(icon(self, "width"))
        self.interface_icon.setPixmap(icon(self, "globe").pixmap(15, 15))
        self.add_lesson_button.setIcon(icon(self, "plus"))
        self.manage_lessons_button.setIcon(icon(self, "list"))
        self.about_button.setIcon(icon(self, "info"))

    def _install_zoom_shortcuts(self) -> None:
        """Bind Ctrl/Cmd + +, -, and 0 to lesson view zooming."""
        for sequence, handler in (
            (QKeySequence.StandardKey.ZoomIn, self.typing_area.zoom_in),
            (QKeySequence("Ctrl+="), self.typing_area.zoom_in),
            (QKeySequence.StandardKey.ZoomOut, self.typing_area.zoom_out),
            (QKeySequence("Ctrl+0"), self.typing_area.reset_zoom),
        ):
            shortcut = QShortcut(sequence, self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(handler)

    def _restore_view_settings(self) -> None:
        """Restore saved zoom, lesson width, and splitter proportions."""
        try:
            saved_zoom = int(self.settings.value("lesson_zoom", 100))
        except (TypeError, ValueError):
            saved_zoom = 100
        try:
            saved_width = int(self.settings.value("lesson_width", 100))
        except (TypeError, ValueError):
            saved_width = 100
        self.typing_area.set_zoom(saved_zoom)
        self.typing_area.set_width_percent(saved_width)

        raw_sizes = self.settings.value("lesson_splitter_sizes")
        if isinstance(raw_sizes, list) and len(raw_sizes) == 2:
            try:
                sizes = [int(value) for value in raw_sizes]
            except (TypeError, ValueError):
                sizes = []
            if len(sizes) == 2 and all(size > 0 for size in sizes):
                self.main_splitter.setSizes(sizes)

    def _on_zoom_changed(self, zoom: int) -> None:
        self.settings.setValue("lesson_zoom", zoom)
        self._update_view_controls()

    def _on_width_changed(self, width: int) -> None:
        self.settings.setValue("lesson_width", width)
        self._update_view_controls()

    def _update_view_controls(self) -> None:
        t = self.localizer.text
        zoom = self.typing_area.zoom_percent
        width = self.typing_area.width_percent
        self.typing_area.zoom_out_button.setText("")
        self.typing_area.zoom_in_button.setText("")
        self.typing_area.zoom_reset_button.setText(self.localizer.localize_digits(f"{zoom}%"))
        self.typing_area.width_button.setText(self.localizer.localize_digits(f"{width}%"))
        self.typing_area.zoom_out_button.setToolTip(t("controls.zoom_out"))
        self.typing_area.zoom_reset_button.setToolTip(t("controls.zoom_reset"))
        self.typing_area.zoom_in_button.setToolTip(t("controls.zoom_in"))
        self.typing_area.width_button.setToolTip(t(
            "controls.lesson_width", width=self.localizer.localize_digits(str(width))))

    def _open_about_dialog(self) -> None:
        dialog = AboutDialog(self, self.assets_directory)
        dialog.exec()

    def _translate_ui(self) -> None:
        t = self.localizer.text
        # macOS renders this native title with its system font and does not
        # expose OpenType features. The styled Pa-O title is the in-app label.
        self.setWindowTitle(NATIVE_WINDOW_TITLE)
        self.title_label.setText(t("app.title"))
        self.previous_button.setText("")
        self.next_button.setText("")
        self.restart_button.setText("")
        self.sound_button.setText("")
        self.interface_label.setText(t("controls.interface_language"))
        self.previous_button.setToolTip(t("controls.previous"))
        self.next_button.setToolTip(t("controls.next"))
        self.restart_button.setToolTip(t("controls.restart"))
        self.sound_button.setToolTip(t(
            "controls.sound_on" if self.sound_button.isChecked() else "controls.sound_off"))
        self.add_lesson_button.setToolTip(t("controls.add_lesson"))
        self.manage_lessons_button.setToolTip(t("controls.manage_lessons"))
        self.about_button.setToolTip(t("controls.about"))
        self.language_picker.setToolTip(t("controls.language"))
        self.input_edit.setPlaceholderText(t("typing.placeholder"))
        self._update_view_controls()
        self.metrics.set_titles({key: t(f"metrics.{key}") for key in self.metrics.headings})

    def _on_text_changed(self, text: str) -> None:
        if self.finished:
            return
        if text and self.started_at is None:
            self.started_at = time.monotonic()
            self.timer.start()
        previous_length = len(self.engine.typed)
        results = self.engine.update(text)
        if len(text) > previous_length:
            new_results = results[previous_length:]
            self.error_history.extend(result for result in new_results if not result.correct)
            if new_results:
                self.sound.play_key(all(result.correct for result in new_results))
        self._render_target()
        self._refresh_metrics()
        self._update_key_hint()
        if self.engine.complete:
            self._finish_lesson()

    def _render_target(self) -> None:
        parts: List[str] = []
        for index, character in enumerate(self.engine.target):
            # Spaces must remain visible in the reference text. Otherwise an
            # incorrect or missing space is impossible to locate visually.
            escaped = html.escape("␣" if character == " " else character)
            if index < len(self.engine.typed):
                is_correct = (
                    self.engine.results[index].correct
                    if index < len(self.engine.results)
                    else (self.engine.typed[index] == character)
                )
                color = "#4ade80" if is_correct else "#f87171"
                parts.append(f'<span style="color:{color};">{escaped}</span>')
            elif index == len(self.engine.typed):
                parts.append(f'<span style="background-color:#4c1d95;color:#fff;">{escaped}</span>')
            else:
                parts.append(f'<span style="color:#d1d5db;">{escaped}</span>')
        self.target_label.setText("".join(parts))

    def _elapsed(self) -> float:
        return time.monotonic() - self.started_at if self.started_at is not None else 0.0

    def _refresh_metrics(self) -> None:
        elapsed = self._elapsed()
        correct = self.engine.correct_count
        total = len(self.engine.typed)
        self.metrics.update_metrics(
            int(elapsed), MetricsCalculator.wpm(correct, elapsed),
            MetricsCalculator.cpm(correct, elapsed), MetricsCalculator.accuracy(correct, total),
        )

    def _update_key_hint(self) -> None:
        character = self.engine.next_character
        remaining = self.engine.target[len(self.engine.typed):]
        key_character = self.keyboard.highlight_target(remaining)
        if character is None:
            self.hint_label.setText(self.localizer.text("typing.complete"))
        elif character == " ":
            self.hint_label.setText(self.localizer.text(
                "typing.next", character=self.localizer.text("typing.space")))
        elif key_character:
            self.hint_label.setText(self.localizer.text(
                "typing.next_key", character=character, key=key_character))
        else:
            self.hint_label.setText(self.localizer.text("typing.next", character=character))

    def _finish_lesson(self) -> None:
        self.finished = True
        self.timer.stop()
        self.sound.play_complete()
        self.input_edit.setEnabled(False)
        self._refresh_metrics()
        elapsed = max(self._elapsed(), 0.001)
        correct = self.engine.correct_count
        accuracy = MetricsCalculator.accuracy(correct, len(self.engine.typed))
        wpm = MetricsCalculator.wpm(correct, elapsed)
        error_lines = [
            self.localizer.text("result.error", position=error.index + 1,
                                expected=self._describe_character(error.expected),
                                actual=self._describe_character(error.actual))
            for error in self.error_history
        ]
        dialog = QDialog(self)
        dialog.setObjectName("resultDialog")
        dialog.setWindowTitle(self.localizer.text("result.window"))
        dialog.setModal(True)
        dialog.setMinimumWidth(620)
        body = QVBoxLayout(dialog)
        body.setContentsMargins(24, 24, 24, 24)
        body.setSpacing(16)

        hero = QFrame()
        hero.setObjectName("resultHero")
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(24, 18, 24, 20)
        badge = QLabel(self.localizer.text("result.badge"))
        badge.setObjectName("resultBadge")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading = QLabel(self.localizer.text("result.heading"))
        heading.setObjectName("resultTitle")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle = QLabel(self.localizer.text("result.subtitle"))
        subtitle.setObjectName("resultSubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hero_layout.addWidget(badge)
        hero_layout.addWidget(heading)
        hero_layout.addWidget(subtitle)
        body.addWidget(hero)

        metrics_grid = QGridLayout()
        metrics_grid.setHorizontalSpacing(10)
        metric_values = (
            (self.localizer.text("metrics.speed"),
             self.localizer.localize_digits(f"{wpm:.1f} WPM")),
            (self.localizer.text("metrics.accuracy"),
             self.localizer.localize_digits(f"{accuracy:.1f}%")),
            (self.localizer.text("metrics.time"), self.localizer.localize_digits(
                f"{int(elapsed) // 60:02d}:{int(elapsed) % 60:02d}")),
        )
        for column, (label_text, value_text) in enumerate(metric_values):
            card = QFrame()
            card.setObjectName("resultMetric")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(16, 12, 16, 12)
            label = QLabel(label_text)
            label.setObjectName("resultMetricLabel")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            value = QLabel(value_text)
            value.setObjectName("resultMetricValue")
            value.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card_layout.addWidget(label)
            card_layout.addWidget(value)
            metrics_grid.addWidget(card, 0, column)
        body.addLayout(metrics_grid)

        detail = QFrame()
        detail.setObjectName("resultErrors")
        detail_layout = QVBoxLayout(detail)
        detail_layout.setContentsMargins(16, 12, 16, 12)
        detail_title = QLabel(self.localizer.text("result.review", count=len(self.error_history)))
        detail_title.setObjectName("resultErrorsTitle")
        detail_layout.addWidget(detail_title)
        if error_lines:
            scroll = QScrollArea()
            scroll.setObjectName("resultErrorsText")
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setMaximumHeight(105)
            error_text = QLabel("\n".join(error_lines))
            error_text.setObjectName("resultErrorsText")
            error_text.setWordWrap(True)
            scroll.setWidget(error_text)
            detail_layout.addWidget(scroll)
        else:
            success = QLabel(self.localizer.text("result.perfect"))
            success.setObjectName("resultSuccess")
            detail_layout.addWidget(success)
        body.addWidget(detail)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        practice_again = QPushButton(self.localizer.text("result.again"))
        practice_again.setIcon(icon(self, "undo"))
        practice_again.setObjectName("secondaryButton")
        practice_again.setMinimumHeight(44)
        practice_again.clicked.connect(lambda: dialog.done(2))
        next_lesson = QPushButton(self.localizer.text("result.next"))
        next_lesson.setIcon(icon(self, "chevron-right"))
        next_lesson.setObjectName("primaryButton")
        next_lesson.setMinimumHeight(44)
        has_next = self.lesson_picker.currentIndex() < len(self.lessons) - 1
        next_lesson.setEnabled(has_next)
        next_lesson.setText(self.localizer.text(
            "result.course_complete" if not has_next else "result.next"))
        next_lesson.clicked.connect(lambda: dialog.done(3))

        if has_next:
            next_lesson.setDefault(True)
            next_lesson.setAutoDefault(True)
            practice_again.setAutoDefault(False)
            next_lesson.setFocus()
        else:
            practice_again.setDefault(True)
            practice_again.setAutoDefault(True)
            next_lesson.setAutoDefault(False)
            practice_again.setFocus()

        actions.addWidget(practice_again)
        actions.addStretch()
        actions.addWidget(next_lesson)
        body.addLayout(actions)

        def _on_dialog_key(event: QKeyEvent) -> None:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if practice_again.hasFocus():
                    dialog.done(2)
                elif has_next:
                    dialog.done(3)
                else:
                    dialog.done(2)
                event.accept()
                return
            QDialog.keyPressEvent(dialog, event)

        dialog.keyPressEvent = _on_dialog_key  # type: ignore[assignment]

        result = dialog.exec()
        if result == 3 or (result == QDialog.DialogCode.Accepted and has_next):
            self._next_lesson()
        elif result == 2 or result == QDialog.DialogCode.Accepted:
            self._restart()

    def _describe_character(self, character: str) -> str:
        """Use a readable name for whitespace in error feedback."""
        return self.localizer.text("typing.space") if character == " " else repr(character)

    def closeEvent(self, event: object) -> None:
        """Stop background timer and persist view layout before closing."""
        self.timer.stop()
        self.settings.setValue("lesson_splitter_sizes", self.main_splitter.sizes())
        super().closeEvent(event)  # type: ignore[arg-type]
