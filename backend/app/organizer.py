import os
import shutil
import hashlib
import re
import uuid
from pathlib import Path
from typing import List, Tuple, Dict, Any, Optional
import logging

from .extractors import extract_document_text
from .ollama_client import classify_document
from .clustering import auto_discover_clusters
from .db import get_active_subjects, get_setting

logger = logging.getLogger("sortwise.organizer")

EXTENSION_TYPE_MAP = {
    ".pdf": "PDFs",
    ".docx": "Word", ".doc": "Word",
    ".pptx": "Presentations", ".ppt": "Presentations",
    ".xlsx": "Spreadsheets", ".xls": "Spreadsheets", ".csv": "Spreadsheets",
    ".txt": "Text", ".rtf": "Text", ".md": "Text",
    ".jpg": "Images", ".jpeg": "Images", ".png": "Images", ".gif": "Images", ".webp": "Images", ".svg": "Images",
    ".mp4": "Videos", ".mov": "Videos", ".mkv": "Videos", ".avi": "Videos",
    ".mp3": "Audio", ".wav": "Audio", ".m4a": "Audio", ".flac": "Audio",
    ".py": "Code", ".js": "Code", ".ts": "Code", ".html": "Code", ".css": "Code", ".java": "Code", ".cpp": "Code",
    ".zip": "Archives", ".rar": "Archives", ".7z": "Archives", ".tar": "Archives", ".gz": "Archives"
}

WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"
}

PROHIBITED_CHARS_PATTERN = re.compile(r'[<>:"|?*\x00-\x1f]')

def validate_safe_filename(name: str) -> str:
    """
    Strictly validate a filename.
    Rejects path traversal, path separators, UNC/drive letters, control characters, and reserved Windows names.
    """
    if not name or not isinstance(name, str):
        raise ValueError("Filename cannot be empty.")

    clean = name.strip()
    if not clean:
        raise ValueError("Filename cannot consist only of whitespace.")

    if len(clean) > 255:
        raise ValueError("Filename exceeds 255 character limit.")

    # Reject path separators
    if "/" in clean or "\\" in clean:
        raise ValueError(f"Filename '{clean}' must not contain path separators ('/' or '\\').")

    # Reject relative navigation
    if clean in (".", ".."):
        raise ValueError("Filename cannot be '.' or '..'.")

    # Reject null bytes and prohibited characters
    if PROHIBITED_CHARS_PATTERN.search(clean):
        raise ValueError(f"Filename '{clean}' contains illegal characters (e.g. < > : \" | ? * or control characters).")

    # Reject reserved device names on Windows
    base_stem = Path(clean).stem.upper()
    if base_stem in WINDOWS_RESERVED_NAMES:
        raise ValueError(f"Filename base '{base_stem}' is a reserved Windows device name.")

    return clean

def validate_target_folder(dest_root: Path, target_folder: str) -> Path:
    """
    Validate that target_folder is a legitimate relative directory path inside dest_root.
    Rejects absolute paths, UNC paths, drive letters, and traversal attempts ('..').
    """
    if not target_folder or not isinstance(target_folder, str):
        raise ValueError("Target folder cannot be empty.")

    raw = target_folder.strip().replace("\\", "/")

    # Reject absolute, drive-letter, and UNC injection
    if raw.startswith("/") or raw.startswith("//") or (len(raw) >= 2 and raw[1] == ":"):
        raise ValueError("Target folder must be a relative path and cannot specify drive letters or UNC roots.")

    # Split and check each segment
    segments = [s.strip() for s in raw.split("/") if s.strip()]
    if not segments:
        return dest_root.resolve()

    for seg in segments:
        if seg == "..":
            raise ValueError("Target folder cannot contain '..' directory traversal.")
        if seg == ".":
            continue
        if PROHIBITED_CHARS_PATTERN.search(seg):
            raise ValueError(f"Target folder segment '{seg}' contains illegal characters.")
        if Path(seg).stem.upper() in WINDOWS_RESERVED_NAMES:
            raise ValueError(f"Target folder segment '{seg}' uses a reserved Windows device name.")

    resolved = (dest_root / "/".join(segments)).resolve()

    # Traversal escape check
    resolved_root = dest_root.resolve()
    if resolved != resolved_root and resolved_root not in resolved.parents:
        raise ValueError("Target folder escapes destination directory.")

    return resolved

def safe_resolve_folder(path_str: str, allowed_root: Optional[Path] = None) -> Path:
    """
    Validate and safely resolve a folder path.
    Prevents path traversal and symlink escapes outside allowed_root if configured.
    """
    if not path_str or not isinstance(path_str, str) or not path_str.strip():
        raise ValueError("Folder path cannot be empty.")

    clean_str = path_str.strip()
    p = Path(clean_str).expanduser().resolve()

    if allowed_root:
        allowed_root_resolved = allowed_root.resolve()
        if p != allowed_root_resolved and allowed_root_resolved not in p.parents:
            raise ValueError(f"Path '{p}' is outside allowed root '{allowed_root_resolved}'.")

    if not p.exists():
        raise ValueError(f"Folder '{p}' does not exist.")
    if not p.is_dir():
        raise ValueError(f"Path '{p}' is not a directory.")

    return p

def sha256_file(path: Path) -> Optional[str]:
    """Calculate SHA256 digest of file."""
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None

def scan_files(source_dir: Path, excluded_extensions: List[str]) -> List[Tuple[Path, os.stat_result]]:
    """Scan directory recursively, excluding hidden files and user-specified extensions."""
    results = []
    excluded = {ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in excluded_extensions if ext}
    for p in source_dir.rglob("*"):
        if not p.is_file() or p.is_symlink():
            continue
        # Skip hidden files or files in hidden folders (.git, .vscode, etc.)
        if any(part.startswith(".") for part in p.relative_to(source_dir).parts):
            continue
        if p.suffix.lower() in excluded:
            continue
        try:
            st = p.stat()
            # Skip files larger than 1GB to prevent memory issues
            if st.st_size > 1024 * 1024 * 1024:
                continue
            results.append((p, st))
        except OSError:
            pass
    return results

def build_nested_target_folder(
    file_path: Path,
    subject: str,
    subcategory: str,
    mode: str = "subject"
) -> str:
    """
    Builds clean, logical nested folder structure:
    e.g. PDFs/Computer Science/Python or Images/General or Finance/Invoices
    """
    ext = file_path.suffix.lower()
    type_group = EXTENSION_TYPE_MAP.get(ext, "Other")
    
    clean_subj = re.sub(r'[\\/*?:"<>|]', '_', subject).strip() or "General"
    clean_subcat = re.sub(r'[\\/*?:"<>|]', '_', subcategory).strip() or "General"
    
    if mode == "type":
        return f"{type_group}/{clean_subcat}" if clean_subcat != "General" else type_group
        
    # Nested folder: Type / Subject / Subcategory or Subject / Subcategory
    if type_group in ("PDFs", "Word", "Presentations", "Text"):
        if clean_subcat and clean_subcat.lower() != "general":
            return f"{type_group}/{clean_subj}/{clean_subcat}"
        else:
            return f"{type_group}/{clean_subj}"
    else:
        if clean_subcat and clean_subcat.lower() != "general":
            return f"{type_group}/{clean_subcat}"
        return type_group

def generate_smart_rename(file_path: Path, subject: str, subcategory: str) -> str:
    """
    Generates a clean, meaningful filename incorporating subject and subcategory.
    Validates that the output is strictly safe and preserves the original extension.
    """
    ext = file_path.suffix.lower()
    orig_stem = file_path.stem

    clean_subj = re.sub(r'[^a-zA-Z0-9_-]+', '_', subject).strip('_')
    clean_subcat = re.sub(r'[^a-zA-Z0-9_-]+', '_', subcategory).strip('_')

    parts = [p for p in (clean_subj, clean_subcat) if p and p.lower() != "general"]
    prefix = "_".join(parts)

    if prefix and not orig_stem.lower().startswith(prefix.lower()):
        candidate = f"{prefix}_{orig_stem[:60]}{ext}"
    else:
        candidate = f"{orig_stem[:80]}{ext}"

    # Final sanitization
    clean_candidate = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', candidate)
    return validate_safe_filename(clean_candidate)

def generate_unique_destination(target_dir: Path, filename: str) -> Path:
    """
    Ensures file destination NEVER overwrites existing files.
    Appends _1, _2, etc. if collision occurs.
    """
    dest = target_dir / filename
    if not dest.exists():
        return dest
        
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    counter = 1
    while True:
        candidate = target_dir / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1

def perform_safe_move(src_path: Path, dest_path: Path) -> Path:
    """Safely move a file, creating parent directories and avoiding collisions."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    final_dest = generate_unique_destination(dest_path.parent, dest_path.name)
    shutil.move(str(src_path), str(final_dest))
    return final_dest

def rollback_moves(completed_moves: List[Dict[str, str]]) -> Tuple[int, List[Dict[str, str]]]:
    """
    Rolls back already completed moves when a batch operation fails.
    Restores files from destination back to their original source locations.
    Never overwrites files that may have been recreated at the source location.
    Returns (restored_count, errors_list).
    """
    restored = 0
    errors = []

    for m in reversed(completed_moves):
        to_val = m.get("to") or m.get("moved")
        from_val = m.get("from") or m.get("original")
        if not to_val or not from_val:
            continue

        src_current = Path(to_val)
        orig_dest = Path(from_val)

        try:
            if not src_current.exists():
                errors.append({
                    "from": str(src_current),
                    "to": str(orig_dest),
                    "error": f"Moved file missing at {src_current}"
                })
                continue

            orig_dest.parent.mkdir(parents=True, exist_ok=True)

            # Collision check at original destination
            if orig_dest.exists() and orig_dest != src_current:
                orig_dest = generate_unique_destination(orig_dest.parent, f"{orig_dest.stem}_restored{orig_dest.suffix}")

            shutil.move(str(src_current), str(orig_dest))
            restored += 1
        except Exception as e:
            errors.append({
                "from": m["to"],
                "to": m["from"],
                "error": str(e)
            })

    return restored, errors
