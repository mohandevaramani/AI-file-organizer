import pytest
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

from app.organizer import (
    validate_safe_filename,
    validate_target_folder,
    safe_resolve_folder,
    generate_unique_destination,
    perform_safe_move,
    rollback_moves
)
from app.main import (
    create_preview,
    apply_organization,
    undo_history,
    get_history_detail
)
from app.schemas import PreviewRequest, ApplyRequest, UndoRequest

def test_validate_safe_filename_rejections():
    # Dangerous filenames must be rejected
    dangerous = [
        "../bad.txt",
        "..\\bad.txt",
        "sub/folder.txt",
        "sub\\folder.txt",
        "CON",
        "con.txt",
        "prn.pdf",
        "aux.doc",
        "nul",
        "com1.txt",
        "lpt2.dat",
        "bad:name.txt",
        "bad*name.txt",
        "bad?name.txt",
        "bad\"name.txt",
        "bad<name.txt",
        "bad>name.txt",
        "bad|name.txt",
    ]
    for d in dangerous:
        with pytest.raises(ValueError):
            validate_safe_filename(d)

def test_validate_safe_filename_allowed():
    valid = [
        "document.pdf",
        "my_notes-2024.docx",
        "invoice_#101.txt",
        "calculus (notes) [final].pdf",
        "report.v1.0.tar.gz"
    ]
    for v in valid:
        assert validate_safe_filename(v) == v

def test_validate_target_folder_rejections(tmp_path):
    dest_root = tmp_path / "dest"
    dest_root.mkdir()
    dangerous = [
        "../escaped",
        "normal/../../escaped",
        "..\\windows_escape",
        "/absolute/root",
        "\\absolute\\unc",
        "C:\\Windows\\System32",
        "D:/Data",
        "//server/share"
    ]
    for d in dangerous:
        with pytest.raises(ValueError):
            validate_target_folder(dest_root, d)

def test_validate_target_folder_allowed(tmp_path):
    dest_root = tmp_path / "dest"
    dest_root.mkdir()
    valid = [
        "Computer Science/Python",
        "Finance\\Invoices\\2024",
        "Personal Documents",
        "Notes/Drafts"
    ]
    for v in valid:
        target_path = validate_target_folder(dest_root, v)
        assert dest_root in target_path.parents or target_path == dest_root

def test_rollback_on_batch_failure():
    temp_dir = Path(tempfile.mkdtemp(prefix="sortwise_rollback_"))
    try:
        src = temp_dir / "src"
        dest = temp_dir / "dest"
        src.mkdir()
        dest.mkdir()

        f1 = src / "f1.txt"
        f2 = src / "f2.txt"
        f3 = src / "f3.txt"
        f1.write_text("file 1 content", encoding="utf-8")
        f2.write_text("file 2 content", encoding="utf-8")
        f3.write_text("file 3 content", encoding="utf-8")

        # Simulate batch move where f1 and f2 move, then error occurs
        completed = [
            {"from": str(f1), "to": str(dest / "f1.txt")},
            {"from": str(f2), "to": str(dest / "f2.txt")},
        ]
        shutil.move(str(f1), str(dest / "f1.txt"))
        shutil.move(str(f2), str(dest / "f2.txt"))

        assert not f1.exists()
        assert not f2.exists()
        assert (dest / "f1.txt").exists()
        assert (dest / "f2.txt").exists()

        # Execute rollback
        restored_count, errors = rollback_moves(completed)
        assert restored_count == 2
        assert len(errors) == 0

        # Verify files restored to original source locations
        assert f1.exists()
        assert f2.exists()
        assert f1.read_text(encoding="utf-8") == "file 1 content"
        assert f2.read_text(encoding="utf-8") == "file 2 content"
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

def test_rollback_never_overwrites_recreated_file():
    temp_dir = Path(tempfile.mkdtemp(prefix="sortwise_rollback_no_ovw_"))
    try:
        src = temp_dir / "src"
        dest = temp_dir / "dest"
        src.mkdir()
        dest.mkdir()

        f1 = src / "doc.txt"
        f1.write_text("original content", encoding="utf-8")
        moved_file = dest / "doc.txt"
        shutil.move(str(f1), str(moved_file))

        # Recreate file at source
        f1.write_text("new content created by user", encoding="utf-8")

        completed = [{"from": str(f1), "to": str(moved_file)}]
        restored_count, errors = rollback_moves(completed)

        assert restored_count == 1
        # The original recreated file must be preserved
        assert f1.read_text(encoding="utf-8") == "new content created by user"
        # The restored file was saved collision-safely
        assert (src / "doc_restored.txt").exists()
        assert (src / "doc_restored.txt").read_text(encoding="utf-8") == "original content"
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

def test_undo_with_missing_moved_file():
    temp_dir = Path(tempfile.mkdtemp(prefix="sortwise_undo_missing_"))
    try:
        f1 = temp_dir / "keep.txt"
        f2 = temp_dir / "delete_me.txt"
        f1.write_text("keep this", encoding="utf-8")
        f2.write_text("delete this later", encoding="utf-8")

        prev_req = PreviewRequest(source=str(temp_dir), mode="subject")
        prev = create_preview(prev_req)
        apply_res = apply_organization(ApplyRequest(preview_id=prev["preview_id"]))
        assert apply_res["moved"] == 2

        session_id = apply_res["session_id"]
        detail = get_history_detail(session_id)

        # Manually delete one of the moved files before undoing
        for move in detail["moves"]:
            if "delete_me.txt" in move["new_path"]:
                Path(move["new_path"]).unlink()

        # Execute Undo
        undo_res = undo_history(UndoRequest(session_id=session_id))
        assert undo_res["restored"] == 1
        assert undo_res["failed"] == 1
        assert len(undo_res["errors"]) > 0

        # Detail must show the error on the missing file
        updated_detail = get_history_detail(session_id)
        for move in updated_detail["moves"]:
            if "delete_me.txt" in move["new_path"]:
                assert move["status"] == "missing"
                assert "missing" in (move["error_detail"] or "").lower()
            else:
                assert move["status"] == "restored"
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

def test_undo_collision_safe_restoration():
    temp_dir = Path(tempfile.mkdtemp(prefix="sortwise_undo_collision_"))
    try:
        f1 = temp_dir / "report.txt"
        f1.write_text("original report text", encoding="utf-8")

        prev = create_preview(PreviewRequest(source=str(temp_dir), mode="subject"))
        apply_res = apply_organization(ApplyRequest(preview_id=prev["preview_id"]))
        session_id = apply_res["session_id"]

        # User creates a new report.txt at the exact original location
        f1.write_text("newly created report after organizing", encoding="utf-8")

        undo_res = undo_history(UndoRequest(session_id=session_id))
        assert undo_res["restored"] == 1

        # Newly created file must NOT be destroyed
        assert f1.read_text(encoding="utf-8") == "newly created report after organizing"

        # Restored file is present with safe suffix
        restored_file = temp_dir / "report_restored.txt"
        assert restored_file.exists()
        assert restored_file.read_text(encoding="utf-8") == "original report text"
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
