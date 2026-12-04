import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# Allowed root for filesystem operations
_env_root = os.getenv("SORTWISE_ALLOWED_ROOT", "").strip()
if _env_root:
    try:
        p = Path(_env_root).expanduser().resolve()
        ALLOWED_ROOT = p if p.exists() else None
    except Exception:
        ALLOWED_ROOT = None
else:
    ALLOWED_ROOT = None

# Default Ollama configuration
DEFAULT_OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
DEFAULT_OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
