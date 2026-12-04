import os
import shutil
import logging
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
from collections import defaultdict
from typing import Dict, Any, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .config import ALLOWED_ROOT, DEFAULT_OLLAMA_URL, DEFAULT_OLLAMA_MODEL
from .schemas import (
    PreviewRequest, ApplyRequest, UndoRequest,
    SubjectCreate, SubjectUpdate, SubcategoryAdd, SubcategoryRename, SettingsUpdate
)
from .db import (
    init_db, get_setting, set_setting, get_all_settings,
    list_subjects, get_active_subjects, create_subject, update_subject, delete_subject,
    add_subcategory, rename_subcategory, delete_subcategory,
    record_history_session, list_history_sessions, get_session_moves,
    update_move_undo_status, mark_session_undone
)
from .extractors import extract_document_text
from .ollama_client import check_ollama_status, classify_document
from .clustering import auto_discover_clusters
from .organizer import (
    safe_resolve_folder, validate_safe_filename, validate_target_folder,
    scan_files, sha256_file, build_nested_target_folder, generate_smart_rename,
    generate_unique_destination, perform_safe_move, rollback_moves
)

# Configure logging correctly
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sortwise.api")

# Initialize DB on startup
init_db()

app = FastAPI(
    title="SortWise AI Organizer API",
    version="2.1.0",
    description="Offline AI-powered file and document organizer desktop API"
)

# Allow local frontend requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# In-memory store for active preview sessions
PREVIEWS: Dict[str, Dict[str, Any]] = {}

@app.get("/")
def root():
    return {
        "name": "SortWise Local Backend Service",
        "version": "2.1.0",
        "status": "online",
        "docs": "/docs"
    }

@app.get("/api/health")
def health():
    ollama_url = get_setting("ollama_url", DEFAULT_OLLAMA_URL)
    ollama_model = get_setting("ollama_model", DEFAULT_OLLAMA_MODEL)
    ollama_info = check_ollama_status(ollama_url, ollama_model)
    return {
        "ok": True,
        "allowed_root": str(ALLOWED_ROOT) if ALLOWED_ROOT else "Unrestricted (Local Filesystem)",
        "ollama": ollama_info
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
        new_subj = create_subject(req.name, req.subcategories)
        return new_subj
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
            "modified": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat()
        })
    return {"source": str(folder), "count": len(files), "files": files}

# Organize Preview
@app.post("/api/organize/preview")
def create_preview(req: PreviewRequest):
    try:
        src_folder = safe_resolve_folder(req.source, ALLOWED_ROOT)
    except ValueError as e:
        raise HTTPException(400, f"Source folder error: {e}")

    # Destination folder can be user-specified, or defaults to source folder
    dest_folder = src_folder
    if req.destination and req.destination.strip():
        try:
            dest_folder = safe_resolve_folder(req.destination.strip(), ALLOWED_ROOT)
        except ValueError:
            # If destination folder doesn't exist yet, attempt to create it safely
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

    scanned = scan_files(src_folder, req.excluded_extensions)
    if not scanned:
        return {
            "preview_id": "",
            "source": str(src_folder),
            "destination": str(dest_folder),
            "file_count": 0,
            "folder_count": 0,
            "duplicate_count": 0,
            "duplicate_groups": {},
            "files": []
        }

    ollama_url = get_setting("ollama_url", DEFAULT_OLLAMA_URL)
    ollama_model = get_setting("ollama_model", DEFAULT_OLLAMA_MODEL)
    ollama_status_info = check_ollama_status(ollama_url, ollama_model)
    ollama_ready = ollama_status_info.get("model_ready", False)

    # Load subjects for classification
    all_subjects = list_subjects()
    if req.selected_subjects:
        selected_set = set(req.selected_subjects)
        active_subjects = [s for s in all_subjects if s["id"] in selected_set or s["name"] in selected_set]
    else:
        active_subjects = [s for s in all_subjects if s["is_active"]]

    if not active_subjects:
        active_subjects = all_subjects

    hashes = defaultdict(list)
    classified_files = []

    # If custom reviewed clusters were provided from Auto-Discover, use them directly
    if req.custom_clusters:
        scanned_map = {str(p.relative_to(src_folder)): (p, st) for p, st in scanned}
        for cluster in req.custom_clusters:
            cat = cluster.get("category", "General")
            subcat = cluster.get("subcategory", "General")
            conf = float(cluster.get("confidence", 0.85))
            target_folder = f"{cat}/{subcat}" if subcat and subcat != "General" else cat

            for doc in cluster.get("files", []):
                rel_path = doc.get("relative_path")
                if rel_path in scanned_map:
                    p, st = scanned_map[rel_path]
                    digest = sha256_file(p) if req.detect_duplicates else None
                    if digest:
                        hashes[digest].append(rel_path)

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
                        "method": "auto_discover",
                        "extraction_status": "success",
                        "duplicate": False,
                        "duplicate_group": None,
                        "excluded": False
                    })

    # Auto-Discover Mode (generate new clusters)
    elif req.mode == "autodiscover":
        doc_payloads = []
        for p, st in scanned:
            text, method, ext_status = extract_document_text(p)
            digest = sha256_file(p) if req.detect_duplicates else None
            rel_path = str(p.relative_to(src_folder))
            if digest:
                hashes[digest].append(rel_path)
            doc_payloads.append({
                "path": p,
                "name": p.name,
                "relative_path": rel_path,
                "size": st.st_size,
                "extension": p.suffix.lower(),
                "text": text,
                "digest": digest,
                "extraction_status": ext_status
            })

        clusters = auto_discover_clusters(doc_payloads, ollama_url, ollama_model, ollama_ready=ollama_ready)
        for cluster in clusters:
            cat = cluster["category"]
            subcat = cluster["subcategory"]
            conf = cluster["confidence"]
            target_folder = f"{cat}/{subcat}" if subcat and subcat != "General" else cat

            for doc in cluster["files"]:
                p = doc["path"]
                new_name = generate_smart_rename(p, cat, subcat) if req.smart_rename else doc["name"]
                classified_files.append({
                    "relative_path": doc["relative_path"],
                    "old_name": doc["name"],
                    "new_name": new_name,
                    "category": cat,
                    "subcategory": subcat,
                    "subject": cat,
                    "target_folder": target_folder,
                    "size": doc["size"],
                    "confidence": conf,
                    "method": "auto_discover",
                    "extraction_status": doc.get("extraction_status", "success"),
                    "duplicate": False,
                    "duplicate_group": None,
                    "excluded": False
                })

    else:
        # Subject Mode or Type Mode
        for p, st in scanned:
            rel_path = str(p.relative_to(src_folder))
            digest = sha256_file(p) if req.detect_duplicates else None
            if digest:
                hashes[digest].append(rel_path)

            text, method, ext_status = extract_document_text(p)

            if req.mode == "type":
                ext = p.suffix.lower()
                from .organizer import EXTENSION_TYPE_MAP
                cat = EXTENSION_TYPE_MAP.get(ext, "Other")
                subcat = ext.lstrip(".").upper() or "General"
                conf = 1.0
                method = "file_type"
            elif not ollama_ready:
                from .ollama_client import classify_with_heuristics
                res = classify_with_heuristics(p.name, text, active_subjects)
                cat = res["subject"]
                subcat = res["subcategory"]
                conf = res["confidence"]
                method = res.get("method", "heuristic")
            else:
                res = classify_document(p.name, text, active_subjects, ollama_url, ollama_model)
                cat = res["subject"]
                subcat = res["subcategory"]
                conf = res["confidence"]
                method = res.get("method", "ollama_ai")

            target_folder = build_nested_target_folder(p, cat, subcat, req.mode)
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
                "extraction_status": ext_status,
                "duplicate": False,
                "duplicate_group": None,
                "excluded": False
            })

    # Flag and group duplicates
    duplicate_groups = {}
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

    for f in classified_files:
        f["classification_method"] = f.get("method", "heuristic")

    preview_id = str(uuid4())
    PREVIEWS[preview_id] = {
        "source": str(src_folder),
        "destination": str(dest_folder),
        "mode": req.mode,
        "files": classified_files,
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    folders_set = set(f["target_folder"] for f in classified_files)
    dup_count = sum(1 for f in classified_files if f["duplicate"])

    return {
        "preview_id": preview_id,
        "source": str(src_folder),
        "destination": str(dest_folder),
        "file_count": len(classified_files),
        "folder_count": len(folders_set),
        "duplicate_count": dup_count,
        "duplicate_groups": duplicate_groups,
        "files": classified_files
    }

# Apply Organization
@app.post("/api/organize/apply")
def apply_organization(req: ApplyRequest):
    if not req.confirm:
        raise HTTPException(400, "Please confirm the preview before applying file operations.")

    plan = PREVIEWS.pop(req.preview_id, None)
    if not plan:
        raise HTTPException(404, "Preview plan expired or not found. Please scan again.")

    try:
        src_root = safe_resolve_folder(plan["source"], ALLOWED_ROOT)
        dest_root = safe_resolve_folder(plan["destination"], ALLOWED_ROOT)
    except ValueError as e:
        raise HTTPException(400, f"Path security validation error: {e}")

    session_id = str(uuid4())

    # Build overrides map indexed by stable relative_path
    overrides_map = {}
    if req.overrides:
        for o in req.overrides:
            overrides_map[o.relative_path] = o

    moves = []
    completed_moves = []

    try:
        for item in plan["files"]:
            rel_path = item["relative_path"]
            override = overrides_map.get(rel_path)

            # Skip user-excluded files
            if override and override.excluded:
                continue
            if item.get("excluded", False):
                continue

            # Determine and strictly validate target folder
            raw_target_folder = override.target_folder if override and override.target_folder else item["target_folder"]
            target_dir = validate_target_folder(dest_root, raw_target_folder)

            # Determine and strictly validate new filename
            raw_new_name = override.new_name if override and override.new_name else item["new_name"]
            safe_new_name = validate_safe_filename(raw_new_name)

            src_file = (src_root / rel_path).resolve()
            # Security verification on source file
            if src_file != src_root and src_root not in src_file.parents:
                raise ValueError(f"Source file '{rel_path}' attempts to escape source root.")

            if not src_file.exists() or not src_file.is_file():
                continue

            dest_file = target_dir / safe_new_name
            # Security verification on destination file
            if target_dir != dest_root and dest_root not in target_dir.parents:
                raise ValueError("Destination directory escapes destination root.")

            # Skip if source and destination are already identical
            if src_file == dest_file:
                continue

            final_dest = perform_safe_move(src_file, dest_file)
            completed_moves.append({"from": str(src_file), "to": str(final_dest)})

            cat = override.category if override and override.category else item.get("category", "General")
            subcat = override.subcategory if override and override.subcategory else item.get("subcategory", "")

            moves.append({
                "from": str(src_file),
                "to": str(final_dest),
                "filename": safe_new_name,
                "file_type": src_file.suffix.lower(),
                "category": cat,
                "subcategory": subcat,
                "status": "moved"
            })

        # Record in SQLite history
        record_history_session(
            session_id=session_id,
            source=str(src_root),
            destination=str(dest_root),
            mode=plan.get("mode", "subject"),
            moves=moves,
            status="completed"
        )

        return {
            "session_id": session_id,
            "moved": len(moves),
            "moves": moves
        }

    except Exception as e:
        logger.error(f"Organization failure during moves: {e}", exc_info=True)
        # Execute safe rollback
        restored_count, rollback_errors = rollback_moves(completed_moves)

        # Record failed session in SQLite so user has an audit trail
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
            error_detail=error_msg
        )

        raise HTTPException(
            status_code=500,
            detail=error_msg
        )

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

    # Check if already undone
    history_sessions = list_history_sessions(limit=100)
    matched_session = next((s for s in history_sessions if s["session_id"] == req.session_id), None)
    if matched_session and matched_session["status"] == "undone":
        raise HTTPException(400, "This session has already been completely undone.")

    restored = 0
    failed = 0
    conflicts = 0
    errors = []

    for m in reversed(moves):
        # Skip if already marked restored
        if m["status"] in ("restored", "restored_suffix"):
            continue

        src = Path(m["new_path"])
        orig = Path(m["original_path"])
        move_id = m["id"]

        try:
            # Treat missing moved file as a failed restoration
            if not src.exists():
                err_text = f"File missing at organized location: '{src}'"
                errors.append(err_text)
                update_move_undo_status(move_id, "missing", error=err_text)
                failed += 1
                continue

            orig.parent.mkdir(parents=True, exist_ok=True)

            # Never overwrite existing file if a new file sits at original path
            final_dest = orig
            if orig.exists() and orig != src:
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

    error_summary = "; ".join(errors) if errors else None
    mark_session_undone(req.session_id, restored, failed, error_summary)

    return {
        "restored": restored,
        "failed": failed,
        "conflicts": conflicts,
        "errors": errors,
        "status": "undone" if failed == 0 and restored > 0 else "partially_undone" if restored > 0 else "undo_failed"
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
                "modified": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat()
            })
        if len(out) >= 100:
            break
    return {"results": out}
