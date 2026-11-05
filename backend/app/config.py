import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
ALLOWED_ROOT = Path(os.getenv("SORTWISE_ALLOWED_ROOT", str(Path.home() / "Downloads"))).expanduser().resolve()
OLLAMA_URL = os.getenv("OLLAMA_URL", "").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
