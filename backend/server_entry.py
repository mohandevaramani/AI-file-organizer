"""
Packaged entry point for the SortWise FastAPI backend (PyInstaller).
Ensures safe stdout/stderr handling in windowed/noconsole mode and
launches Uvicorn directly with the FastAPI app instance.
"""
import os
import sys
import logging
from pathlib import Path


def _configure_stdio_and_logging() -> None:
    data_dir = os.environ.get("SORTWISE_DATA_DIR")
    if data_dir:
        log_dir = Path(data_dir)
    else:
        appdata = os.environ.get("APPDATA")
        log_dir = (Path(appdata) / "SortWise") if appdata else (Path.home() / ".sortwise")

    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / "backend.log"
    except Exception:
        log_file = None

    if sys.stdout is None or sys.stderr is None:
        if log_file is not None:
            stream = open(log_file, "a", encoding="utf-8", buffering=1)
        else:
            stream = open(os.devnull, "w", encoding="utf-8")
        if sys.stdout is None:
            sys.stdout = stream
        if sys.stderr is None:
            sys.stderr = stream

    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if log_file is not None:
        try:
            handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
        except Exception:
            pass

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def main() -> None:
    _configure_stdio_and_logging()

    import uvicorn
    from app.main import app

    host = os.environ.get("SORTWISE_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.environ.get("SORTWISE_PORT", "8000"))

    uvicorn.run(
        app,
        host=host,
        port=port,
        log_level="info",
        log_config=None,
    )


if __name__ == "__main__":
    main()
