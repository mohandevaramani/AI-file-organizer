====================================================================
SortWise - AI File Organizer (Windows Desktop Edition v2.2.0)
====================================================================

Thank you for using SortWise, a 100% local, privacy-first AI file
organizer for Windows.

1. WHAT IS INCLUDED IN THIS RELEASE
--------------------------------------------------------------------
- SortWise Setup.exe     : Standard Windows installer (recommended).
                           Lets you choose an installation folder and
                           creates Desktop & Start Menu shortcuts.
- SortWise Portable.exe  : Standalone portable executable that runs
                           without installation.
- SortWise.exe           : Unpacked desktop executable (inside
                           win-unpacked) for direct execution.
- README.txt             : This setup, installation, and transfer guide.

No Python installation, Node.js installation, VS Code, or terminal
commands are required to run SortWise. The Python FastAPI backend,
Scikit-learn TF-IDF semantic engine, and document parsers are bundled
inside the application and launch automatically when you open SortWise.


2. SYSTEM REQUIREMENTS (ANY WINDOWS LAPTOP)
--------------------------------------------------------------------
- Operating System : Windows 10 or Windows 11 (64-bit)
- Disk Space       : ~550 MB for SortWise + ~2.2 GB if installing the
                     local Llama 3.2 3B AI model via Ollama
- RAM              : 8 GB recommended when running local Llama 3.2 3B


3. AI PREREQUISITE: OLLAMA + LLAMA 3.2 3B (FOR LLM CLASSIFICATION)
--------------------------------------------------------------------
SortWise works immediately out of the box using built-in Scikit-learn
TF-IDF semantic matching and structural rules. To enable full local LLM
document understanding with Llama 3.2 3B on this or another Windows
laptop:

  Step 1: Download and install Ollama for Windows from:
          https://ollama.com

  Step 2: Open Command Prompt or PowerShell once and run:
          ollama pull llama3.2:3b

  Step 3: Ensure Ollama is running (it runs in the Windows system
          tray automatically after installation, or run `ollama serve`).

  Step 4: Open SortWise -> Settings to verify the Ollama Engine shows
          "Ready" and model "llama3.2:3b" is selected.

Note: If Ollama is not installed or paused, SortWise displays a clear
status banner and automatically classifies documents using its bundled
Scikit-learn TF-IDF + rule-based engine without crashing.


4. OCR FOR SCANNED PDFs & IMAGES
--------------------------------------------------------------------
Text extraction works out of the box for PDFs, Word (.docx), PowerPoint
(.pptx), Excel (.xlsx), code files, and plain text documents.
For scanned PDFs and image documents (e.g., Aadhaar, PAN, marks cards):
- SortWise automatically uses Windows 10/11 built-in offline OCR
  (no extra installation required on Windows 10/11 with English OCR).
- Optionally, if Tesseract OCR is installed on Windows, SortWise will
  automatically detect and use it as well.


5. CLEAN FOLDER STRUCTURE
--------------------------------------------------------------------
SortWise organizes documents by actual content into clean folders:
  Documents/
    Education/      (SSLC & PUC marks cards, study notes, CS/Math)
    Identity/       (Aadhaar, PAN, Passport, Govt IDs)
    Banking/        (Bank statements, passbooks, transactions)
    Financial/      (Invoices, bills, tax docs, receipts, salary)
    Certificates/   (Degree, course completion, official certificates)
    Office/         (Resumes, CVs, proposals, HR, meeting minutes)
    Personal/       (Medical records, travel, correspondence)
    Others/         (Ambiguous or miscellaneous documents)


6. USER DATA & SQLITE DATABASE LOCATION
--------------------------------------------------------------------
All user settings, custom subjects, classification cache, and sorting /
undo history are stored safely in your per-user Windows AppData folder:

  %APPDATA%\sortwise\sortwise.db

Diagnostic backend logs (if needed for troubleshooting) are written to:

  %APPDATA%\sortwise\backend.log


7. INSTALLATION & RUNNING ON ANOTHER WINDOWS LAPTOP
--------------------------------------------------------------------
Option A — Using Installer (Recommended):
  1. Copy "SortWise Setup.exe" to the target Windows 10/11 laptop.
  2. Double-click "SortWise Setup.exe" and follow the wizard.
  3. Launch "SortWise" from the Desktop or Start Menu shortcut.
  4. (Optional for LLM mode) Install Ollama and run:
     `ollama pull llama3.2:3b`

Option B — Portable (Zero Installation):
  1. Copy "SortWise Portable.exe" to a USB drive or folder.
  2. Double-click "SortWise Portable.exe" to run immediately.

To Uninstall:
  Windows Settings -> Apps -> Installed apps ->
  "SortWise AI File Organizer" -> Uninstall.
