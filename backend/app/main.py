import os
import shutil
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .config import ALLOWED_ROOT, DEFAULT_OLLAMA_URL, DEFAULT_OLLAMA_MODEL
from .schemas import (
    PreviewRequest, ApplyRequest, UndoRequest,
    SubjectCreate, SubjectUpdate, SubcategoryAdd, SubcategoryRename, SettingsUpdate
)
from .db import (
    init_db, get_setting, set_setting, get_all_settings,
    list_subjects, create_subject, update_subject, delete_subject,
    add_subcategory, rename_subcategory, delete_subcategory,
    record_history_session, get_history_session, list_history_sessions,
    get_session_moves, update_move_undo_status, mark_session_undone
)
from .extractors import extract_document_text
from .ollama_client import (
    check_ollama_status, classify_document, classify_with_heuristics, OllamaBatchClient
)
from .organizer import (
    EXTENSION_TYPE_MAP,
    safe_resolve_folder, validate_target_folder, ensure_preserved_extension,
    normalize_path_key, scan_files, compute_duplicate_hashes,
    build_clean_target_folder, generate_smart_rename, generate_unique_destination,
    perform_safe_move, cleanup_created_empty_dirs, rollback_moves
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sortwise.api")

init_db()

app = FastAPI(
    title="SortWise AI Organizer API",
    version="2.2.0",
    description="Offline AI-powered file and document organizer desktop API",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory store for active preview sessions (bounded to last 20 previews)
PREVIEWS: Dict[str, Dict[str, Any]] = {}


def _prune_old_previews(max_keep: int = 20) -> None:
    if len(PREVIEWS) <= max_keep:
        return
    keys_to_drop = list(PREVIEWS.keys())[:-max_keep]
    for k in keys_to_drop:
        PREVIEWS.pop(k, None)


@app.get("/")
def root():
    return {
        "name": "SortWise Local Backend Service",
        "version": "2.2.0",
        "status": "online",
        "docs": "/docs",
    }


@app.get("/api/health")
def health():
    ollama_url = get_setting("ollama_url", DEFAULT_OLLAMA_URL)
    ollama_model = get_setting("ollama_model", DEFAULT_OLLAMA_MODEL)
    ollama_info = check_ollama_status(ollama_url, ollama_model)
    return {
        "ok": True,
        "allowed_root": str(ALLOWED_ROOT) if ALLOWED_ROOT else "Unrestricted (Local Filesystem)",
        "ollama": ollama_info,
    }


@app.get("/api/ollama/status")
def ollama_status():
    ollama_url = get_setting("ollama_url", DEFAULT_OLLAMA_URL)
    ollama_model = get_setting("ollama_model", DEFAULT_OLLAMA_MODEL)
    return check_ollama_status(ollama_url, ollama_model)


@app.get("/api/settings")
def get_settings():
    settings = get_all_settings()
    url = settings.get("ollama_url", DEFAULT_OLLAMA_URL)
    model = settings.get("ollama_model", DEFAULT_OLLAMA_MODEL)
    settings["ollama_status"] = check_ollama_status(url, model)
    return settings


@app.post("/api/settings")
def save_settings(req: SettingsUpdate):
    if req.ollama_url is not None:
        set_setting("ollama_url", req.ollama_url.strip())
    if req.ollama_model is not None:
        set_setting("ollama_model", req.ollama_model.strip())
    if req.default_source is not None:
        set_setting("default_source", req.default_source.strip())
    if req.default_destination is not None:
        set_setting("default_destination", req.default_destination.strip())
    if req.theme is not None:
        set_setting("theme", req.theme.strip())
    if req.smart_rename is not None:
        set_setting("smart_rename", req.smart_rename.strip())
    if req.auto_confirm is not None:
        set_setting("auto_confirm", req.auto_confirm.strip())
    return {"ok": True, "settings": get_all_settings()}


# Subject Management Endpoints
@app.get("/api/subjects")
def get_subjects():
    return list_subjects()


@app.post("/api/subjects")
def add_subject(req: SubjectCreate):
    if not req.name.strip():
        raise HTTPException(400, "Subject name cannot be empty.")
    try:
        return create_subject(req.name, req.subcategories)
    except Exception as e:
        raise HTTPException(400, f"Could not create subject: {e}")


@app.put("/api/subjects/{subj_id}")
def edit_subject(subj_id: str, req: SubjectUpdate):
    ok = update_subject(subj_id, req.name, req.subcategories, req.is_active)
    if not ok:
        raise HTTPException(404, "Subject not found.")
    return {"ok": True, "id": subj_id}


@app.delete("/api/subjects/{subj_id}")
def remove_subject(subj_id: str):
    ok = delete_subject(subj_id)
    if not ok:
        raise HTTPException(404, "Subject not found.")
    return {"ok": True, "id": subj_id}


@app.post("/api/subjects/{subj_id}/subcategories")
def add_subj_subcategory(subj_id: str, req: SubcategoryAdd):
    if not req.subcategory.strip():
        raise HTTPException(400, "Subcategory cannot be empty.")
    ok = add_subcategory(subj_id, req.subcategory.strip())
    if not ok:
        raise HTTPException(404, "Subject not found.")
    return {"ok": True, "subject_id": subj_id}


@app.put("/api/subjects/{subj_id}/subcategories")
def edit_subj_subcategory(subj_id: str, req: SubcategoryRename):
    ok = rename_subcategory(subj_id, req.old_name, req.new_name)
    if not ok:
        raise HTTPException(400, "Could not rename subcategory.")
    return {"ok": True, "subject_id": subj_id}


@app.delete("/api/subjects/{subj_id}/subcategories/{subcat}")
def remove_subj_subcategory(subj_id: str, subcat: str):
    ok = delete_subcategory(subj_id, subcat)
    if not ok:
        raise HTTPException(404, "Subject not found.")
    return {"ok": True, "subject_id": subj_id}


# Filesystem Scanning
@app.get("/api/files")
def list_files(source: str):
    try:
        folder = safe_resolve_folder(source, ALLOWED_ROOT)
    except ValueError as e:
        raise HTTPException(400, str(e))

    files = []
    for p, st in scan_files(folder, []):
        files.append({
            "name": p.name,
            "relative_path": str(p.relative_to(folder)),
            "size": st.st_size,
            "extension": p.suffix.lower(),
            "modified": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(),
        })
    return {"source": str(folder), "count": len(files), "files": files}


def _extract_single(item: Tuple[int, Path]) -> Tuple[int, str, str, str]:
    idx, path = item
    text, method, status = extract_document_text(path)
    return idx, text, method, status


# Organize Preview
@app.post("/api/organize/preview")
def create_preview(req: PreviewRequest):
    try:
        src_folder = safe_resolve_folder(req.source, ALLOWED_ROOT)
    except ValueError as e:
        raise HTTPException(400, f"Source folder error: {e}")

    dest_folder = src_folder
    if req.destination and req.destination.strip():
        try:
            dest_folder = safe_resolve_folder(req.destination.strip(), ALLOWED_ROOT)
        except ValueError:
            try:
                dest_candidate = Path(req.destination.strip()).expanduser().resolve()
                if ALLOWED_ROOT:
                    allowed_resolved = ALLOWED_ROOT.resolve()
                    if dest_candidate != allowed_resolved and allowed_resolved not in dest_candidate.parents:
                        raise ValueError(f"Destination path is outside allowed root '{allowed_resolved}'.")
                dest_candidate.mkdir(parents=True, exist_ok=True)
                dest_folder = dest_candidate
            except Exception as e:
                raise HTTPException(400, f"Destination folder error: {e}")

    # Exclude custom destination folder if nested inside source to avoid re-scanning organized output
    exclude_sub = dest_folder if dest_folder != src_folder else None
    scanned = scan_files(src_folder, req.excluded_extensions, exclude_dir=exclude_sub)
    if not scanned:
        return {
            "preview_id": "",
            "source": str(src_folder),
            "destination": str(dest_folder),
            "file_count": 0,
            "folder_count": 0,
            "duplicate_count": 0,
            "duplicate_groups": {},
            "files": [],
        }

    # Fast size-grouped duplicate hashing
    hashes = compute_duplicate_hashes(scanned, src_folder) if req.detect_duplicates else {}
    rel_to_hash: Dict[str, str] = {}
    for digest, rels in hashes.items():
        for rp in rels:
            rel_to_hash[rp] = digest

    ollama_url = get_setting("ollama_url", DEFAULT_OLLAMA_URL)
    ollama_model = get_setting("ollama_model", DEFAULT_OLLAMA_MODEL)
    ollama_status_info = check_ollama_status(ollama_url, ollama_model)
    ollama_ready = ollama_status_info.get("model_ready", False)

    all_subjects = list_subjects()
    if req.selected_subjects:
        selected_set = set(req.selected_subjects)
        active_subjects = [s for s in all_subjects if s["id"] in selected_set or s["name"] in selected_set]
    else:
        active_subjects = [s for s in all_subjects if s["is_active"]]
    if not active_subjects:
        active_subjects = all_subjects

    known_subject_names = [s["name"] for s in active_subjects]

    # Parallel text extraction (skipped for 'type' mode to keep type-mode instantaneous)
    extracted_results: Dict[int, Tuple[str, str, str]] = {}
    if req.mode != "type":
        seen_hash_text: Dict[str, Tuple[str, str, str]] = {}
        to_extract: List[Tuple[int, Path]] = []
        idx_to_hash: Dict[int, Optional[str]] = {}

        for idx, (p, _st) in enumerate(scanned):
            rp = str(p.relative_to(src_folder))
            h = rel_to_hash.get(rp)
            idx_to_hash[idx] = h
            to_extract.append((idx, p))

        max_workers = min(4, max(1, len(to_extract)))
        if max_workers == 1:
            for item in to_extract:
                idx, text, method, status = _extract_single(item)
                extracted_results[idx] = (text, method, status)
        else:
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                futures = [pool.submit(_extract_single, item) for item in to_extract]
                for fut in as_completed(futures):
                    idx, text, method, status = fut.result()
                    extracted_results[idx] = (text, method, status)
                    h = idx_to_hash.get(idx)
                    if h and text and h not in seen_hash_text:
                        seen_hash_text[h] = (text, method, status)

    classified_files: List[Dict[str, Any]] = []
    batch_client = OllamaBatchClient(ollama_url, ollama_model) if (req.mode != "type" and ollama_ready) else None

    try:
        for idx, (p, st) in enumerate(scanned):
            rel_path = str(p.relative_to(src_folder))
            file_hash = rel_to_hash.get(rel_path)

            if req.mode == "type":
                ext = p.suffix.lower()
                cat = EXTENSION_TYPE_MAP.get(ext, "Others")
                subcat = ext.lstrip(".").upper() or "General"
                conf = 1.0
                method = "file_type"
                ext_status = "skipped"
                is_doc_content = False
                needs_review = False
            else:
                text, _ext_method, ext_status = extracted_results.get(idx, ("", "none", "unsupported"))

                if not ollama_ready:
                    res = classify_with_heuristics(p.name, text, active_subjects)
                else:
                    res = classify_document(
                        filename=p.name,
                        extracted_text=text,
                        subjects=active_subjects,
                        endpoint=ollama_url,
                        model=ollama_model,
                        batch_client=batch_client,
                        content_hash=file_hash,
                        ollama_ready=ollama_ready,
                    )
                cat = res["subject"]
                subcat = res["subcategory"]
                conf = res["confidence"]
                method = res.get("method", "heuristic")
                needs_review = bool(res.get("needs_review", False))
                is_doc_content = bool(
                    text and len(text.strip()) >= 15 and cat not in ("Media", "Archives", "Installers", "Needs Review")
                )

            target_folder = build_clean_target_folder(
                file_path=p,
                subject=cat,
                subcategory=subcat,
                mode=req.mode,
                is_document_content=is_doc_content,
                known_subjects=known_subject_names,
            )
            new_name = generate_smart_rename(p, cat, subcat) if req.smart_rename else p.name

            classified_files.append({
                "relative_path": rel_path,
                "old_name": p.name,
                "new_name": new_name,
                "category": cat,
                "subcategory": subcat,
                "subject": cat,
                "target_folder": target_folder,
                "size": st.st_size,
                "confidence": conf,
                "method": method,
                "classification_method": method,
                "needs_review": needs_review,
                "extraction_status": ext_status,
                "duplicate": False,
                "duplicate_group": None,
                "excluded": False,
            })
    finally:
        if batch_client is not None:
            batch_client.close()

    # Flag and group duplicates
    duplicate_groups: Dict[str, List[str]] = {}
    dup_group_id = 1
    for digest, dupes in hashes.items():
        if len(dupes) > 1:
            group_key = f"group_{dup_group_id}"
            duplicate_groups[group_key] = dupes
            primary_file = dupes[0]
            for f in classified_files:
                if f["relative_path"] in dupes:
                    f["duplicate"] = True
                    f["duplicate_group"] = group_key
                    f["content_hash"] = digest
                    if f["relative_path"] != primary_file:
                        f["duplicate_of"] = primary_file
            dup_group_id += 1

    preview_id = str(uuid4())
    PREVIEWS[preview_id] = {
        "source": str(src_folder),
        "destination": str(dest_folder),
        "mode": req.mode,
        "files": classified_files,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _prune_old_previews()

    folders_set = {f["target_folder"] for f in classified_files}
    dup_count = sum(1 for f in classified_files if f["duplicate"])

    return {
        "preview_id": preview_id,
        "source": str(src_folder),
        "destination": str(dest_folder),
        "file_count": len(classified_files),
        "folder_count": len(folders_set),
        "duplicate_count": dup_count,
        "duplicate_groups": duplicate_groups,
        "files": classified_files,
    }


# Apply Organization
@app.post("/api/organize/apply")
def apply_organization(req: ApplyRequest):
    if not req.confirm:
        raise HTTPException(400, "Please confirm the preview before applying file operations.")

    plan = PREVIEWS.get(req.preview_id)
    if not plan:
        raise HTTPException(404, "Preview plan expired or not found. Please scan again.")

    try:
        src_root = safe_resolve_folder(plan["source"], ALLOWED_ROOT)
        dest_root = safe_resolve_folder(plan["destination"], ALLOWED_ROOT)
    except ValueError as e:
        raise HTTPException(400, f"Path security validation error: {e}")

    overrides_map = {}
    if req.overrides:
        for o in req.overrides:
            overrides_map[o.relative_path] = o

    # Pre-validate all planned moves before mutating filesystem
    planned_ops: List[Dict[str, Any]] = []
    for item in plan["files"]:
        rel_path = item["relative_path"]
        override = overrides_map.get(rel_path)

        if override and override.excluded:
            continue
        if not override and item.get("excluded", False):
            continue

        raw_target_folder = override.target_folder if (override and override.target_folder) else item["target_folder"]
        try:
            target_dir = validate_target_folder(dest_root, raw_target_folder)
            raw_new_name = override.new_name if (override and override.new_name) else item["new_name"]
            safe_new_name = ensure_preserved_extension(raw_new_name, item["old_name"])
        except ValueError as e:
            raise HTTPException(400, f"Invalid target or filename for '{item['old_name']}': {e}")

        src_file = (src_root / rel_path).resolve()
        if src_file != src_root and src_root not in src_file.parents:
            raise HTTPException(400, f"Source file '{rel_path}' attempts to escape source root.")

        if not src_file.exists() or not src_file.is_file():
            continue

        dest_file = target_dir / safe_new_name
        if target_dir != dest_root and dest_root not in target_dir.parents:
            raise HTTPException(400, "Destination directory escapes destination root.")

        if normalize_path_key(src_file) == normalize_path_key(dest_file):
            continue

        cat = override.category if (override and override.category) else item.get("category", "Others")
        subcat = override.subcategory if (override and override.subcategory) else item.get("subcategory", "")

        planned_ops.append({
            "src_file": src_file,
            "dest_file": dest_file,
            "filename": safe_new_name,
            "category": cat,
            "subcategory": subcat,
        })

    PREVIEWS.pop(req.preview_id, None)
    session_id = str(uuid4())
    moves: List[Dict[str, Any]] = []
    completed_moves: List[Dict[str, str]] = []
    created_dirs: List[str] = []

    try:
        for op in planned_ops:
            src_file: Path = op["src_file"]
            dest_file: Path = op["dest_file"]
            if not src_file.exists():
                continue

            final_dest = perform_safe_move(
                src_file,
                dest_file,
                created_dirs=created_dirs,
                dest_root=dest_root,
            )
            completed_moves.append({"from": str(src_file), "to": str(final_dest)})

            moves.append({
                "from": str(src_file),
                "to": str(final_dest),
                "filename": final_dest.name,
                "file_type": src_file.suffix.lower(),
                "category": op["category"],
                "subcategory": op["subcategory"],
                "status": "moved",
            })

        record_history_session(
            session_id=session_id,
            source=str(src_root),
            destination=str(dest_root),
            mode=plan.get("mode", "subject"),
            moves=moves,
            status="completed",
            created_dirs=created_dirs,
        )

        return {
            "session_id": session_id,
            "moved": len(moves),
            "moves": moves,
        }

    except Exception as e:
        logger.error(f"Organization failure during moves: {e}", exc_info=True)
        restored_count, rollback_errors = rollback_moves(
            completed_moves, created_dirs=created_dirs, dest_root=dest_root
        )

        error_msg = f"Failed during organization: {e}."
        if rollback_errors:
            error_msg += f" Rollback restored {restored_count} files, with {len(rollback_errors)} errors."
            session_status = "partially_failed"
        else:
            error_msg += f" Rollback successfully restored all {restored_count} files."
            session_status = "failed"

        record_history_session(
            session_id=session_id,
            source=str(src_root),
            destination=str(dest_root),
            mode=plan.get("mode", "subject"),
            moves=[],
            status=session_status,
            error_detail=error_msg,
            created_dirs=[],
        )

        raise HTTPException(status_code=500, detail=error_msg)


# History & Undo
@app.get("/api/history")
def get_history():
    return list_history_sessions(limit=100)


@app.get("/api/history/{session_id}")
def get_history_detail(session_id: str):
    moves = get_session_moves(session_id)
    if not moves:
        raise HTTPException(404, "Session not found.")
    return {"session_id": session_id, "moves": moves}


@app.post("/api/history/undo")
def undo_history(req: UndoRequest):
    moves = get_session_moves(req.session_id)
    if not moves:
        raise HTTPException(404, "No history moves found for this session ID.")

    session_meta = get_history_session(req.session_id)
    if session_meta and session_meta["status"] == "undone":
        raise HTTPException(400, "This session has already been completely undone.")

    restored = 0
    failed = 0
    conflicts = 0
    errors: List[str] = []

    for m in reversed(moves):
        if m["status"] in ("restored", "restored_suffix"):
            continue

        src = Path(m["new_path"])
        orig = Path(m["original_path"])
        move_id = m["id"]

        try:
            if not src.exists():
                err_text = f"File missing at organized location: '{src}'"
                errors.append(err_text)
                update_move_undo_status(move_id, "missing", error=err_text)
                failed += 1
                continue

            orig.parent.mkdir(parents=True, exist_ok=True)

            final_dest = orig
            if orig.exists() and normalize_path_key(orig) != normalize_path_key(src):
                final_dest = generate_unique_destination(orig.parent, f"{orig.stem}_restored{orig.suffix}")
                conflicts += 1
                status = "restored_suffix"
            else:
                status = "restored"

            shutil.move(str(src), str(final_dest))
            update_move_undo_status(move_id, status, restored_path=str(final_dest))
            restored += 1

        except Exception as e:
            err_text = f"Could not restore {src.name}: {e}"
            errors.append(err_text)
            update_move_undo_status(move_id, "restore_failed", error=err_text)
            failed += 1

    # Safely remove ONLY empty folders created by this sorting session
    removed_dirs = 0
    if session_meta:
        created_dirs = session_meta.get("created_dirs") or []
        dest_root_str = session_meta.get("destination")
        dest_root = Path(dest_root_str) if dest_root_str else None
        if created_dirs:
            removed_dirs = cleanup_created_empty_dirs(created_dirs, allowed_root=dest_root)

    error_summary = "; ".join(errors) if errors else None
    mark_session_undone(req.session_id, restored, failed, error_summary)

    return {
        "restored": restored,
        "failed": failed,
        "conflicts": conflicts,
        "removed_dirs": removed_dirs,
        "errors": errors,
        "status": "undone" if failed == 0 and restored > 0 else "partially_undone" if restored > 0 else "undo_failed",
    }


# File Search
@app.get("/api/search")
def search_files(q: str, source: str):
    try:
        root = safe_resolve_folder(source, ALLOWED_ROOT)
    except ValueError as e:
        raise HTTPException(400, str(e))

    needle = q.lower().strip()
    out = []
    for p, st in scan_files(root, []):
        if needle in p.name.lower():
            out.append({
                "name": p.name,
                "relative_path": str(p.relative_to(root)),
                "size": st.st_size,
                "extension": p.suffix.lower(),
                "modified": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(),
            })
        if len(out) >= 100:
            break
    return {"results": out}
