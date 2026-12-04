import os
import shutil
import tempfile
from pathlib import Path

from app.main import (
    health, get_subjects, create_preview, apply_organization,
    get_history, get_history_detail, undo_history
)
from app.schemas import PreviewRequest, ApplyRequest, UndoRequest

def test_full_organize_and_undo_flow():
    # 1. Health check
    h = health()
    assert h["ok"] is True
    assert "ollama" in h

    # 2. Subjects check
    subjs = get_subjects()
    assert len(subjs) >= 5

    # 3. Create test files
    test_dir = Path(tempfile.mkdtemp(prefix="sortwise_e2e_"))
    try:
        f1 = test_dir / "script.py"
        f1.write_text("import numpy as np\ndef model(): pass", encoding="utf-8")
        f2 = test_dir / "calculus_notes.txt"
        f2.write_text("Differential calculus and integral derivative dx", encoding="utf-8")
        f3 = test_dir / "invoice_101.txt"
        f3.write_text("Tax Invoice Bill To Total Amount Due: $450.00", encoding="utf-8")

        # Test preview
        prev_req = PreviewRequest(
            source=str(test_dir),
            mode="subject",
            detect_duplicates=True
        )
        prev_data = create_preview(prev_req)
        assert prev_data["file_count"] == 3

        # Test apply
        apply_req = ApplyRequest(
            preview_id=prev_data["preview_id"],
            confirm=True
        )
        apply_data = apply_organization(apply_req)
        assert apply_data["moved"] == 3

        # Verify history
        hist = get_history()
        assert len(hist) > 0
        latest_session = hist[0]["session_id"]

        # Verify session moves detail
        detail = get_history_detail(latest_session)
        assert len(detail["moves"]) == 3

        # Test undo
        undo_req = UndoRequest(session_id=latest_session)
        undo_data = undo_history(undo_req)
        assert undo_data["restored"] == 3

        # Verify all 3 original files restored
        assert (test_dir / "script.py").exists()
        assert (test_dir / "calculus_notes.txt").exists()
        assert (test_dir / "invoice_101.txt").exists()

    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

def test_by_file_type_preview_and_apply():
    test_dir = Path(tempfile.mkdtemp(prefix="sortwise_type_"))
    try:
        (test_dir / "report.pdf").write_text("dummy pdf content", encoding="utf-8")
        (test_dir / "notes.docx").write_text("dummy docx content", encoding="utf-8")
        (test_dir / "script.py").write_text("print('hello')", encoding="utf-8")
        (test_dir / "photo.jpg").write_text("dummy image", encoding="utf-8")

        prev_req = PreviewRequest(
            source=str(test_dir),
            mode="type"
        )
        prev_data = create_preview(prev_req)
        assert prev_data["file_count"] == 4
        targets = {f["old_name"]: f["target_folder"] for f in prev_data["files"]}
        assert targets["report.pdf"] == "PDFs/PDF"
        assert targets["notes.docx"] == "Word/DOCX"
        assert targets["script.py"] == "Code/PY"
        assert targets["photo.jpg"] == "Images/JPG"
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)
