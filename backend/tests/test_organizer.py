from pathlib import Path
from app.organizer import safe_resolve_folder, build_nested_target_folder, generate_unique_destination
from app.extractors import extract_document_text
from app.ollama_client import classify_with_heuristics
from app.db import init_db, list_subjects, create_subject

def test_safe_resolve_stays_under_root(tmp_path):
    root = tmp_path / "allowed"
    root.mkdir()
    child = root / "child"
    child.mkdir()
    assert safe_resolve_folder(str(child), root) == child.resolve()

def test_path_traversal_rejected(tmp_path):
    root = tmp_path / "allowed"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        safe_resolve_folder(str(outside), root)
    except ValueError:
        assert True
    else:
        assert False

def test_nested_target_folder():
    p = Path("python_notes.pdf")
    target = build_nested_target_folder(p, "Computer Science", "Python", mode="subject")
    assert target == "PDFs/Computer Science/Python"

def test_unique_destination_no_overwrite(tmp_path):
    dest_dir = tmp_path / "dest"
    dest_dir.mkdir()
    file1 = dest_dir / "report.pdf"
    file1.write_text("first")
    
    cand = generate_unique_destination(dest_dir, "report.pdf")
    assert cand.name == "report_1.pdf"

def test_offline_heuristic_classification():
    text = "import numpy as np\ndef train_model():\n  pass"
    subjects = [{"id": "1", "name": "Computer Science", "subcategories": ["Python", "Java"]}]
    res = classify_with_heuristics("train.py", text, subjects)
    assert res["subject"] == "Computer Science"
    assert res["subcategory"] == "Python"
    assert res["confidence"] > 0.5
