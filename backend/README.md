# SortWise local API (FastAPI)

## Run
```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set SORTWISE_ALLOWED_ROOT to a folder you explicitly want SortWise to access.
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
API docs: http://127.0.0.1:8000/docs

## Safety model
- API binds to loopback by default; do not expose it to a network.
- All source paths are restricted to `SORTWISE_ALLOWED_ROOT`.
- Files are moved only after the client explicitly confirms an inspected preview.
- Duplicate detection is report-only; it never deletes files.
- Every apply operation writes a JSON move manifest under `~/.sortwise`; undo replays it in reverse.
- This starter implementation reads plain-text/code content for local classification. PDFs, Office docs and images currently use filenames/extensions unless a parser/OCR service is added.

## AI provider
The classifier is deterministic by default. To enable an optional local LLM, start Ollama on your machine, pull a model (for example `ollama pull llama3.2`), then set `OLLAMA_URL` and `OLLAMA_MODEL` in `.env`. The organizer sends only a bounded text sample to the local Ollama service, validates the returned subject against an allow-list, and falls back to deterministic classification on errors. It does not call a hosted AI provider.
