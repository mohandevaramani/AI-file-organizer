import os
import shutil
import hashlib
import re
from collections import defaultdict
from pathlib import Path
from typing import List, Tuple, Dict, Any, Optional
import logging

logger = logging.getLogger("sortwise.organizer")

EXTENSION_TYPE_MAP = {
    ".pdf": "PDFs",
    ".docx": "Word", ".doc": "Word", ".odt": "Word",
    ".pptx": "Presentations", ".ppt": "Presentations",
    ".xlsx": "Spreadsheets", ".xls": "Spreadsheets", ".csv": "Spreadsheets", ".tsv": "Spreadsheets",
    ".txt": "Text", ".rtf": "Text", ".md": "Text", ".markdown": "Text",
    ".jpg": "Images", ".jpeg": "Images", ".png": "Images", ".gif": "Images",
    ".webp": "Images", ".svg": "Images", ".bmp": "Images", ".tiff": "Images", ".tif": "Images",
    ".mp4": "Videos", ".mov": "Videos", ".mkv": "Videos", ".avi": "Videos", ".webm": "Videos",
    ".mp3": "Audio", ".wav": "Audio", ".m4a": "Audio", ".flac": "Audio",
    ".py": "Code", ".js": "Code", ".jsx": "Code", ".ts": "Code", ".tsx": "Code",
    ".html": "Code", ".htm": "Code", ".css": "Code", ".java": "Code", ".cpp": "Code",
    ".c": "Code", ".cs": "Code", ".go": "Code", ".rs": "Code", ".sql": "Code", ".json": "Code",
    ".zip": "Archives", ".rar": "Archives", ".7z": "Archives", ".tar": "Archives", ".gz": "Archives",
    ".exe": "Installers", ".msi": "Installers", ".msix": "Installers", ".appx": "Installers",
}

PROGRAMMING_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".htm", ".css",
    ".java", ".cpp", ".c", ".h", ".cs", ".go", ".rs", ".sql", ".sh", ".ps1",
}

INSTALLER_EXTENSIONS = {".exe", ".msi", ".msix", ".appx"}

DOCUMENT_EXTENSIONS = {
    ".pdf", ".docx", ".doc", ".odt", ".rtf", ".txt", ".md", ".markdown",
    ".xlsx", ".xls", ".csv", ".tsv", ".pptx", ".ppt", ".json", ".xml", ".yaml", ".yml",
}

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif", ".gif", ".svg"}

CATEGORY_FOLDER_ALIASES = {
    "finance": "Financial",
    "financial": "Financial",
    "invoices": "Financial",
    "tax": "Financial",
    "bank": "Banking",
    "banking": "Banking",
    "bank statements": "Banking",
    "personal documents": "Personal",
    "personal": "Personal",
    "office & work": "Office",
    "office": "Office",
    "work": "Office",
    "resume": "Office",
    "resumes": "Office",
    "education": "Education",
    "academic": "Education",
    "computer science": "Programming",
    "programming": "Programming",
    "code": "Programming",
    "needs review": "Needs Review",
    "mathematics": "Education",
    "electronics": "Education",
    "identity": "Identity",
    "id": "Identity",
    "government": "Identity",
    "certificates": "Certificates",
    "certificate": "Certificates",
    "other": "Others",
    "others": "Others",
    "general": "Others",
}

WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
}

PROHIBITED_CHARS_PATTERN = re.compile(r'[<>:"|?*\x00-\x1f]')


def normalize_path_key(path: Path) -> str:
    """Case-normalized resolved path string for safe Windows path equality checks."""
    return os.path.normcase(str(path.resolve()))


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

    if "/" in clean or "\\" in clean:
        raise ValueError(f"Filename '{clean}' must not contain path separators ('/' or '\\').")

    if clean in (".", ".."):
        raise ValueError("Filename cannot be '.' or '..'.")

    if PROHIBITED_CHARS_PATTERN.search(clean):
        raise ValueError(f"Filename '{clean}' contains illegal characters (e.g. < > : \" | ? * or control characters).")

    base_stem = Path(clean).stem.upper()
    if base_stem in WINDOWS_RESERVED_NAMES:
        raise ValueError(f"Filename base '{base_stem}' is a reserved Windows device name.")

    return clean


def ensure_preserved_extension(new_name: str, original_name: str) -> str:
    """
    Validate filename and ensure the original file extension is preserved if missing.
    Prevents accidental extension stripping during rename overrides.
    """
    clean = validate_safe_filename(new_name)
    orig_suffix = Path(original_name).suffix
    if orig_suffix and not Path(clean).suffix:
        clean = f"{clean}{orig_suffix.lower()}"
        clean = validate_safe_filename(clean)
    return clean


def validate_target_folder(dest_root: Path, target_folder: str) -> Path:
    """
    Validate that target_folder is a legitimate relative directory path inside dest_root.
    Rejects absolute paths, UNC paths, drive letters, and traversal attempts ('..').
    """
    if not target_folder or not isinstance(target_folder, str):
        raise ValueError("Target folder cannot be empty.")

    raw = target_folder.strip().replace("\\", "/")

    if raw.startswith("/") or raw.startswith("//") or (len(raw) >= 2 and raw[1] == ":"):
        raise ValueError("Target folder must be a relative path and cannot specify drive letters or UNC roots.")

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


def compute_duplicate_hashes(
    files: List[Tuple[Path, os.stat_result]],
    source_dir: Path,
) -> Dict[str, List[str]]:
    """
    Fast duplicate detection: groups files by byte size first, and only computes
    SHA-256 hashes for size groups containing 2+ files.
    """
    size_groups: Dict[int, List[Path]] = defaultdict(list)
    for p, st in files:
        size_groups[st.st_size].append(p)

    hashes: Dict[str, List[str]] = defaultdict(list)
    for _size, paths in size_groups.items():
        if len(paths) < 2:
            continue
        for p in paths:
            digest = sha256_file(p)
            if digest:
                hashes[digest].append(str(p.relative_to(source_dir)))
    return hashes


def scan_files(
    source_dir: Path,
    excluded_extensions: List[str],
    exclude_dir: Optional[Path] = None,
) -> List[Tuple[Path, os.stat_result]]:
    """
    Scan directory recursively, excluding hidden files, symlinks,
    user-specified extensions, and optionally an output directory inside source_dir.
    Returns deterministically sorted (Path, stat_result) tuples.
    """
    results: List[Tuple[Path, os.stat_result]] = []
    excluded = {
        ext.strip().lower() if ext.strip().startswith(".") else f".{ext.strip().lower()}"
        for ext in excluded_extensions
        if ext and ext.strip()
    }

    source_resolved = source_dir.resolve()
    exclude_resolved = exclude_dir.resolve() if exclude_dir else None
    should_prune_exclude = (
        exclude_resolved is not None
        and exclude_resolved != source_resolved
        and source_resolved in exclude_resolved.parents
    )

    for root, dirs, filenames in os.walk(source_resolved, followlinks=False):
        root_path = Path(root)

        # Prune hidden directories and excluded destination subtree in-place
        kept_dirs = []
        for d in dirs:
            if d.startswith("."):
                continue
            d_path = root_path / d
            if d_path.is_symlink():
                continue
            if should_prune_exclude and (d_path == exclude_resolved or exclude_resolved in d_path.parents):
                continue
            kept_dirs.append(d)
        dirs[:] = sorted(kept_dirs, key=str.lower)

        for fname in sorted(filenames, key=str.lower):
            if fname.startswith("."):
                continue
            p = root_path / fname
            if p.is_symlink():
                continue
            if p.suffix.lower() in excluded:
                continue
            try:
                st = p.stat()
                if st.st_size > 1024 * 1024 * 1024:
                    continue
                results.append((p, st))
            except OSError:
                continue

    # Deterministic order: shallowest paths and cleanest filenames first
    results.sort(key=lambda item: (
        len(item[0].relative_to(source_resolved).parts),
        len(item[0].name),
        item[0].name.lower(),
        str(item[0]).lower(),
    ))
    return results


def _clean_folder_segment(raw: str, fallback: str = "Others") -> str:
    cleaned = re.sub(r'[\\/*?:"<>|\x00-\x1f]', "_", (raw or "").strip()).strip(". ")
    return cleaned or fallback


def normalize_category_folder(subject: str, known_subjects: Optional[List[str]] = None) -> str:
    """
    Normalize a subject/category into a clean, canonical folder name without duplicates.
    Respects explicit user-defined subject names when present.
    """
    clean = _clean_folder_segment(subject, "Others")
    if known_subjects:
        for ks in known_subjects:
            if ks.strip().lower() == clean.lower():
                return _clean_folder_segment(ks)
    return CATEGORY_FOLDER_ALIASES.get(clean.lower(), clean)


def build_clean_target_folder(
    file_path: Path,
    subject: str,
    subcategory: str,
    mode: str = "subject",
    is_document_content: bool = False,
    known_subjects: Optional[List[str]] = None,
) -> str:
    """
    Build a simple, meaningful, shallow folder structure without over-nesting or duplicate folders.

    - In 'type' mode: clean 1-level folders by file type (PDFs, Word, Spreadsheets, Images, Code, etc.).
    - In 'subject' mode:
      - Documents and document-like images -> Documents/<Category> (e.g. Documents/Education, Documents/Identity)
      - Non-document media (videos, audio, plain non-document photos) -> Media/Videos, Media/Audio, Media/Images
      - Archives -> Archives
      - Standalone code -> Code (unless classified under an active subject like Education)
    """
    ext = file_path.suffix.lower()
    type_group = EXTENSION_TYPE_MAP.get(ext, "Others")

    if mode == "type":
        return type_group

    cat_folder = normalize_category_folder(subject, known_subjects)

    # Video / Audio / Archives / Installers stay cleanly separated from Documents
    if type_group == "Videos":
        return "Media/Videos"
    if type_group == "Audio":
        return "Media/Audio"
    if type_group == "Archives":
        return "Archives"
    if type_group == "Installers":
        return "Installers"

    # Images: only place under Documents/<Category> if genuinely recognized as a document category
    if ext in IMAGE_EXTENSIONS:
        if cat_folder in ("Needs Review", "Others", "Media", "Images"):
            return "Media/Images"
        if is_document_content or cat_folder != "Others":
            return f"Documents/{cat_folder}"
        return "Media/Images"

    # Needs Review documents
    if cat_folder == "Needs Review":
        return "Documents/Needs Review"

    # Programming files / documents
    if type_group == "Code" and cat_folder in ("Others", "Code", "Programming"):
        return "Documents/Programming"

    # All documents (PDF, DOCX, XLSX, PPTX, TXT, CSV, etc.)
    return f"Documents/{cat_folder}"


# Backward-compatible alias
def build_nested_target_folder(
    file_path: Path,
    subject: str,
    subcategory: str,
    mode: str = "subject",
    is_document_content: bool = False,
    known_subjects: Optional[List[str]] = None,
) -> str:
    return build_clean_target_folder(
        file_path=file_path,
        subject=subject,
        subcategory=subcategory,
        mode=mode,
        is_document_content=is_document_content,
        known_subjects=known_subjects,
    )


def generate_smart_rename(file_path: Path, subject: str, subcategory: str) -> str:
    """
    Generate a clean, meaningful filename incorporating subject and subcategory.
    Strictly preserves the original extension and validates filename safety.
    """
    ext = file_path.suffix.lower()
    orig_stem = file_path.stem

    clean_subj = re.sub(r'[^a-zA-Z0-9_-]+', '_', subject).strip('_')
    clean_subcat = re.sub(r'[^a-zA-Z0-9_-]+', '_', subcategory).strip('_')

    parts = [p for p in (clean_subj, clean_subcat) if p and p.lower() not in ("general", "others")]
    prefix = "_".join(parts)

    if prefix and not orig_stem.lower().startswith(prefix.lower()):
        candidate = f"{prefix}_{orig_stem[:60]}{ext}"
    else:
        candidate = f"{orig_stem[:80]}{ext}"

    clean_candidate = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', candidate)
    return ensure_preserved_extension(clean_candidate, file_path.name)


def generate_unique_destination(target_dir: Path, filename: str) -> Path:
    """
    Ensure file destination NEVER overwrites existing files.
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


def _record_missing_ancestors(target_dir: Path, stop_root: Optional[Path], created_dirs: List[str]) -> None:
    """Record directories that do not yet exist and are about to be created."""
    to_create: List[Path] = []
    curr = target_dir.resolve()
    stop_resolved = stop_root.resolve() if stop_root else None
    seen = set(created_dirs)

    while not curr.exists():
        to_create.append(curr)
        if stop_resolved is not None and curr == stop_resolved:
            break
        parent = curr.parent
        if parent == curr:
            break
        curr = parent

    for d in reversed(to_create):
        d_str = str(d)
        if d_str not in seen:
            created_dirs.append(d_str)
            seen.add(d_str)


def perform_safe_move(
    src_path: Path,
    dest_path: Path,
    created_dirs: Optional[List[str]] = None,
    dest_root: Optional[Path] = None,
) -> Path:
    """Safely move a file, creating parent directories, tracking created dirs, and avoiding collisions."""
    if created_dirs is not None:
        _record_missing_ancestors(dest_path.parent, dest_root, created_dirs)

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    final_dest = generate_unique_destination(dest_path.parent, dest_path.name)
    shutil.move(str(src_path), str(final_dest))
    return final_dest


def cleanup_created_empty_dirs(
    created_dirs: List[str],
    allowed_root: Optional[Path] = None,
) -> int:
    """
    Safely remove ONLY empty directories that were created by SortWise during the corresponding session.
    Processes deepest directories first and never deletes non-empty directories or pre-existing folders.
    """
    if not created_dirs:
        return 0

    root_resolved = allowed_root.resolve() if allowed_root else None
    unique_dirs = sorted(
        {str(Path(d).resolve()) for d in created_dirs if d},
        key=lambda p: len(Path(p).parts),
        reverse=True,
    )

    removed = 0
    for dir_str in unique_dirs:
        d = Path(dir_str)
        try:
            if not d.exists() or not d.is_dir() or d.is_symlink():
                continue
            if root_resolved is not None:
                if d == root_resolved or root_resolved not in d.parents:
                    continue
            if not any(d.iterdir()):
                d.rmdir()
                removed += 1
        except OSError as e:
            logger.debug(f"Could not remove directory {d}: {e}")
    return removed


def rollback_moves(
    completed_moves: List[Dict[str, str]],
    created_dirs: Optional[List[str]] = None,
    dest_root: Optional[Path] = None,
) -> Tuple[int, List[Dict[str, str]]]:
    """
    Roll back already completed moves when a batch operation fails.
    Restores files from destination back to their original source locations,
    then removes any empty directories created during the aborted batch.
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
                    "error": f"Moved file missing at {src_current}",
                })
                continue

            orig_dest.parent.mkdir(parents=True, exist_ok=True)

            if orig_dest.exists() and normalize_path_key(orig_dest) != normalize_path_key(src_current):
                orig_dest = generate_unique_destination(
                    orig_dest.parent, f"{orig_dest.stem}_restored{orig_dest.suffix}"
                )

            shutil.move(str(src_current), str(orig_dest))
            restored += 1
        except Exception as e:
            errors.append({
                "from": str(src_current),
                "to": str(orig_dest),
                "error": str(e),
            })

    if created_dirs:
        cleanup_created_empty_dirs(created_dirs, allowed_root=dest_root)

    return restored, errors
