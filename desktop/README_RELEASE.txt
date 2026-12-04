====================================================================
SortWise - AI File Organizer (Windows Desktop Edition v2.0.0)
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
- README.txt             : This setup and user guide.

No Python installation, Node.js installation, VS Code, or terminal
commands are required to run SortWise. The Python FastAPI backend and
document parsers are bundled inside the application and launch
automatically when you open SortWise.


2. SYSTEM REQUIREMENTS
--------------------------------------------------------------------
- Operating System : Windows 10 or Windows 11 (64-bit)
- Disk Space       : ~500 MB for SortWise + ~2.5 GB if installing the
                     local Llama 3.2 AI model via Ollama
- RAM              : 8 GB recommended when running local Llama 3.2


3. OPTIONAL AI PREREQUISITE: OLLAMA + LLAMA 3.2
--------------------------------------------------------------------
SortWise works immediately out of the box using built-in offline
heuristics and extension rules. To enable full local LLM document
understanding with Llama 3.2:

  Step 1: Download and install Ollama for Windows from:
          https://ollama.com

  Step 2: Open Command Prompt or PowerShell once and run:
          ollama pull llama3.2:3b
          (or: ollama pull llama3.2)

  Step 3: Ensure Ollama is running (it runs in the Windows system
          tray automatically after installation, or run `ollama serve`).

  Step 4: Open SortWise -> Settings to verify the Ollama Engine shows
          "Ready" and that your desired model name (e.g. llama3.2:3b or
          llama3.2:latest) is selected.

Note: If Ollama is not installed or the model is not yet downloaded,
SortWise displays a clear status banner and continues working cleanly
using offline heuristic classification without crashing.


4. OPTIONAL OCR FOR SCANNED PDFs & IMAGES
--------------------------------------------------------------------
Text extraction works out of the box for PDFs (text layer), Word
(.docx), PowerPoint (.pptx), code files, and plain text documents.
If you want OCR text extraction from scanned image-only PDFs or
photos, install Tesseract OCR for Windows and ensure `tesseract.exe`
is on your system PATH.


5. USER DATA & SQLITE DATABASE LOCATION
--------------------------------------------------------------------
All user settings, custom subjects, and sorting/undo history are stored
safely in your per-user Windows AppData folder:

  %APPDATA%\SortWise AI File Organizer\sortwise.db

Diagnostic backend logs (if needed for troubleshooting) are written to:

  %APPDATA%\SortWise AI File Organizer\backend.log

Your settings and history are preserved across upgrades and even if you
uninstall and reinstall SortWise.


6. INSTALLATION & UNINSTALLATION
--------------------------------------------------------------------
To Install:
  1. Double-click "SortWise Setup.exe".
  2. Choose your preferred installation folder.
  3. Keep Desktop and Start Menu shortcuts checked if desired.
  4. Launch "SortWise" from your Desktop or Start Menu.

To Uninstall:
  Open Windows Settings -> Apps -> Installed apps ->
  "SortWise AI File Organizer" -> Uninstall.
