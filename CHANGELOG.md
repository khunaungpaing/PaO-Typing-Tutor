# Release Notes / Changelog

All notable changes to **Pa-O Typing Tutor** are documented in this file.

## [v1.0.2] - 2026-12-27

### Fixed
- **Shifted QWERTY Key Mapping (`ဂ` and all shifted digit/symbol keys)**: Normalized Qt's shifted key codes (such as `Key_Colon` when pressing `Shift + ;`) back to their physical US-QWERTY base keys (`Key_Semicolon` → `ဂ`, `<` → `၊`, `>` → `။`, `{` → `ဧ`, `}` → `ဪ`, `|` → `ၑ`, `~` → `ဎ`, and shifted number keys `1`–`7`) so every Shift-layer Pa-O character types and highlights accurately.
- **In-App Updater SSL Verification**: Added `certifi` and `build_ssl_context()` (with OS CA bundle fallback) in `core/updater.py` and `workers/update_worker.py` to prevent `[SSL: CERTIFICATE_VERIFY_FAILED]` errors in packaged macOS/standalone builds.

### Added
- **Lesson View Zoom & Width Controls**:
  - Zoom lesson text and typing input from **60% to 200%** (`10%` steps) via footer buttons (`−`, `100%` reset, `+`), keyboard shortcuts (`Ctrl/Cmd + +`/`=`, `Ctrl/Cmd + -`, `Ctrl/Cmd + 0`), and `Ctrl/Cmd + Mouse Wheel`.
  - Scrollable target text container so zoomed-in or multi-line lessons never clip.
  - Adjustable horizontal lesson width (`100%`, `80%`, `65%`) via the footer width toggle.
  - Vertical `QSplitter` between the lesson practice card and the virtual keyboard so learners can drag to adjust vertical proportions.
  - Persists zoom, width, and splitter sizes across sessions via `QSettings`.

### Changed
- **Unified Single-Row Header**: Combined the app title, lesson navigation (`<`, lesson selector, `>`), live metrics cards (`Time`, `WPM`, `CPM`, `Accuracy`), language selector, and action buttons into a single compact top bar for maximum typing workspace height.

---

## [v1.0.1] - 2026-11-23

### Fixed
- Updated bundled `KhamThaton-Exp` font file and corrected text formatting and typos in lessons 23 and 24.

---

## [v1.0.0] - 2026-10-10

### Added
- Initial stable release for **Pa-O Kham Dom Experimental** with 28 structured lessons, responsive virtual keyboard with English physical labels, real-time WPM/CPM/Accuracy metrics, custom lesson manager, audio feedback, Pa-O/Burmese/English UI localization, and GitHub Releases in-app auto-updater.
