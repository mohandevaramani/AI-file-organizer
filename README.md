# SortWise — Offline AI-Powered File & Document Organizer

SortWise is a complete, offline Windows desktop application that automatically categorizes and organizes files and documents using local AI models running via Ollama (`llama3.2:3b`) with a bundled Scikit-learn TF-IDF + rule-based fallback engine. It operates 100% locally with zero cloud dependencies, guarantees user privacy, provides an interactive preview before applying any filesystem changes, prevents accidental overwrites or file loss, and maintains a full SQLite-backed undo history with safe empty-folder cleanup.

---

## Key Features

1. **100% Offline AI & Semantic Document Understanding**
   - Integrates with local [Ollama](https://ollama.com) (`http://127.0.0.1:11434`) using `llama3.2:3b` with structured JSON output validation, persistent HTTP connection pooling, SQLite/memory classification caching, and circuit-breaker resilience.
   - Bundled **Scikit-learn TF-IDF + Cosine Similarity** semantic classifier and high-precision structural document rules ensure accurate classification even when Ollama is offline or paused.
   - Accurately classifies **SSLC & PUC marks cards, Aadhaar cards, PAN cards, Resumes/CVs, Educational Certificates, Bank Statements, Government Documents, Invoices & Bills, Office Documents, and Personal Documents**, with a sensible `Others` fallback for ambiguous files.

2. **Multi-Format Text Extraction & Built-In Offline OCR**
   - **PDF**: Metadata + multi-page native text extraction with automatic OCR fallback on scanned PDFs.
   - **DOCX**: Extracts headers, footers, paragraphs, and table contents.
   - **PPTX**: Extracts slide shapes, tables, and speaker notes.
   - **XLSX**: Safe XML spreadsheet text extraction with zip-bomb size guards.
   - **TXT & Code**: Strict multi-encoding decoding (`utf-8-sig`, `utf-8`, `cp1252`, `latin-1`) for plain text, markdown, CSV, JSON, and source code.
   - **Scanned Documents & Images**: Automatic EXIF orientation normalization + OCR via **Windows 10/11 built-in offline WinRT OCR** (or Tesseract OCR if installed).

3. **Clean, Intuitive Folder Structure**
   - Organizes documents cleanly by semantic category without deep nesting or duplicate folders:
     ```text
     Organized Files/
     ├── Documents/
     │   ├── Education/
     │   ├── Identity/
     │   ├── Banking/
     │   ├── Financial/
     │   ├── Certificates/
     │   ├── Office/
     │   ├── Personal/
     │   └── Others/
     ├── Media/
     │   ├── Images/
     │   ├── Videos/
     │   └── Audio/
     ├── Code/
     └── Archives/
     ```
   - **Subject Mode**: Classify documents semantically into clean `Documents/<Category>` folders.
   - **By File Type**: Organize files cleanly into single-level format folders (`PDFs`, `Word`, `Spreadsheets`, `Images`, `Code`, etc.).

4. **Safety First: Preview, Validation & Reliable Undo**
   - Interactive preview table with inline category, folder, and filename editing, duplicate file grouping (fast size-grouped SHA-256 hashing), and one-click duplicate exclusion.
   - **Zero Data Loss Guarantee**: Validates filenames and destination paths against traversal and reserved Windows names, preserves file extensions on rename, and resolves filename collisions (`_1`, `_2`) without overwriting.
   - **Reliable Rollback & Undo**: Tracks every moved file and newly created directory in SQLite (`sortwise.db`). Undo restores files to their exact original paths and removes **only** empty folders created by that sorting session.

---

## Running the Packaged Windows Application

No Python, Node.js, or terminal setup is required for end users:

- **Installer**: Run `SortWise Setup.exe` to install SortWise with Desktop and Start Menu shortcuts.
- **Portable**: Run `SortWise Portable.exe` directly without installation.
- **Unpacked**: Run `SortWise.exe` from the unpacked application folder.

### Optional AI Setup (One-Time on Any Windows Laptop)
1. Install Ollama for Windows from [https://ollama.com](https://ollama.com).
2. Open PowerShell or Command Prompt once and pull the model:
   ```cmd
   ollama pull llama3.2:3b
   ```
3. Ensure Ollama is running (`ollama serve` or via the Windows system tray).

---

## Development Setup & Build

### Prerequisites
- **Python 3.10+** (with `pip`)
- **Node.js 18+**
- **Ollama** (optional for local LLM testing)

### 1. Install Dependencies & Build Frontend
```bash
python -m pip install -r backend/requirements.txt
npm install
npm run build
```

### 2. Launch in Development Mode
```cmd
launch-desktop.bat
```
Or run backend and frontend separately:
```bash
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
npm run dev
```

### 3. Build Windows Executables (`SortWise.exe` + Installer)
```bash
# 1. Build React frontend
npm run build

# 2. Package FastAPI + Scikit-learn backend with PyInstaller
cd backend
.\.venv-pkg\Scripts\python.exe -m PyInstaller sortwise-backend.spec --noconfirm
cd ..

# 3. Package Electron app, NSIS installer, and Portable EXE
cd desktop
npm run dist:win
```
Outputs are generated in `release-build/` (`SortWise Setup.exe`, `SortWise Portable.exe`, and `win-unpacked/SortWise.exe`).

---

## Verification

Run the automated backend test suite:
```bash
python -m pytest backend/tests -v -o pythonpath=backend
```

Run frontend production build check:
```bash
npm run build
```
