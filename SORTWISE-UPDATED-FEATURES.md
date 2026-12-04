# SortWise — Implementation Fixes & Feature Completion Report

## 1. Critical File-Safety & Core Fixes

### 1.1 Failed-Operation Batch Rollback
- Fixed missing logger reference bug in `backend/app/main.py`.
- Implemented `rollback_moves()` in `backend/app/organizer.py`:
  - Whenever an error occurs during a batch move, all files already moved within that session are immediately restored to their original source locations.
  - Never overwrites files that may have been recreated at the source while operations were underway (uses `generate_unique_destination` collision safeguards).
  - Records batch failures and partial restoration statuses in SQLite with full error messages.

### 1.2 Path Hardening & Injection Defense
- Added `validate_safe_filename()` and `validate_target_folder()` in `backend/app/organizer.py`:
  - Rejects directory traversal attempts (`../`, `..\\`).
  - Rejects drive-letter and UNC path injections (`C:\`, `\\server\share`).
  - Rejects path separators in filenames (`/`, `\`).
  - Rejects Windows reserved device names (`CON`, `PRN`, `AUX`, `NUL`, `COM1-9`, `LPT1-9`).
  - Rejects prohibited Windows filename characters (`<`, `>`, `:`, `"`, `|`, `?`, `*`).
- Applied defensive path validation consistently at all entry points (source directories, destination overrides, target folders, custom filenames, undo destinations).

### 1.3 Reliable Undo with SQLite State Tracking
- Enhanced `undo_history()` in `backend/app/main.py`:
  - Restores files safely back to original paths.
  - Detects if an organized file was moved or deleted outside the application and records a descriptive error without claiming false success.
  - Detects if a new file sits at the original path and generates collision-safe restoration suffixes (`_restored`, `_restored_1`) to guarantee zero data loss.
  - Updates SQLite move records with `restored_path`, `restored_at`, and `error_detail`.
  - Non-destructive database migrations automatically add required columns without dropping tables.

## 2. Preview & Duplicate Handling

### 2.1 Preview Editing Bug Fix
- Eliminated the filtered array indexing bug in `src/App.tsx`.
- Changed file mutation from `updated[idx]` to stable unique key matching (`f.relative_path === file.relative_path`).
- Users can safely filter the preview table by query or category and edit `target_folder`, `category`, `subcategory`, and `new_name` without corrupting other files.

### 2.2 SHA-256 Duplicate Grouping & Exclusion
- Preview calculates SHA-256 hashes and groups duplicate files together.
- Duplicate copies clearly display duplicate badges, match details, and group IDs.
- Added a one-click **"Exclude Duplicate Copies"** action in the preview toolbar that automatically marks duplicate copies as excluded while retaining the primary file for organizing.
- Added preview filter tabs: **All Files**, **Selected**, and **Duplicates**.

## 3. Classification Modes & Content Extraction

### 3.1 Auto-Discover Mode Fix
- Fixed the asynchronous state race condition when clicking **"Organize with this structure"**.
- Passes the selected folder and discovered clusters directly into `httpApi.preview()`, immediately generating an organization preview based on the reviewed clusters without rescan delays.

### 3.2 Complete Subject Mode Subcategory CRUD
- Added API endpoints and UI actions for subcategory management:
  - `POST /api/subjects/{id}/subcategories` (Add)
  - `PUT /api/subjects/{id}/subcategories` (Rename)
  - `DELETE /api/subjects/{id}/subcategories/{subcat}` (Delete)
- Enhanced subject cards with inline rename and delete actions for both subjects and subcategories.

### 3.3 Multi-Format Content Extraction
- **PDF**: Multi-page text extraction with page bounds, text density checks, and OCR fallback via pytesseract.
- **DOCX**: Complete extraction of headings, body paragraphs, and structured table cell text.
- **PPTX**: Complete extraction of slide titles, shape text, bullet points, and speaker notes (`notes_slide.notes_text_frame`).
- **Plain Text / Code**: Safe multi-encoding decoding (UTF-8, Latin-1, ASCII) for `.txt`, `.py`, `.js`, `.ts`, `.html`, `.css`, `.json`, `.csv`, `.md`.
- Graceful handling of empty or corrupted files without unhandled exceptions.

## 4. 100% Offline Isolation & Diagnostics

### 4.1 Strict Offline Privacy
- Stripped all external Google Fonts (`preconnect` and font stylesheet links) from `index.html`.
- Uses local modern font stack.
- Zero network telemetry, cloud inference, or external API calls.
- Fast TCP socket probe (`is_port_open`) prevents UI and API hangs when Ollama is offline.
- Added automatic non-local Ollama warning banner in the UI whenever an endpoint other than local loopback (`127.0.0.1`, `localhost`) is configured.

## 5. Desktop Electron Integration

### 5.1 Startup Coordination & Process Lifecycle
- Enhanced `desktop/main.cjs` with asynchronous health polling (up to 15 seconds) so the UI doesn't report a disconnected state while the backend boots.
- Clean PID tracking ensures only backend processes spawned by SortWise are terminated on exit (`taskkill /pid ... /f /t` on Windows).
- If backend service is already active, avoids spawning duplicates and preserves existing process.

## 6. Verification & Test Suite

All 25 automated tests pass with 100% success:
```bash
python -m pytest backend/tests -v -o pythonpath=backend
```
- 8 Safety & Rollback tests (`test_safety.py`)
- 6 Text Extraction tests (`test_extractors.py`)
- 4 API & Duplicate tests (`test_api_features.py`)
- 2 End-to-End Organize & Undo tests (`test_e2e.py`)
- 5 Organizer & Classification tests (`test_organizer.py`)
