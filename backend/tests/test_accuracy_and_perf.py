import json
import shutil
import tempfile
import time
from pathlib import Path
from unittest.mock import patch, MagicMock

import httpx
import pytest
from PIL import Image, ImageDraw, ImageFont

from app.db import DEFAULT_SUBJECTS
from app.extractors import extract_document_text
from app.ollama_client import (
    classify_document,
    classify_with_heuristics,
    OllamaBatchClient,
    _extract_json_object,
)
from app.organizer import (
    build_clean_target_folder,
    ensure_preserved_extension,
)
from app.main import create_preview, apply_organization, undo_history
from app.schemas import PreviewRequest, ApplyRequest, UndoRequest


def _make_subjects():
    return [
        {"id": s["id"], "name": s["name"], "subcategories": list(s["subcategories"])}
        for s in DEFAULT_SUBJECTS
    ]


def test_phase6_document_classification_and_cross_category_guards():
    subjects = _make_subjects()
    cases = [
        # Banking documents
        (
            "stmt_mar.pdf",
            "HDFC BANK STATEMENT OF ACCOUNT Account Number: 501002349811 IFSC: HDFC0000123 "
            "Opening Balance: 45,200.00 Closing Balance: 62,150.00 NEFT Credit UPI Withdrawal",
            "Banking",
        ),
        # Financial presentations & invoices
        (
            "q3_review.pptx",
            "Quarterly Financial Review FY2026 Revenue Growth 24% EBITDA Margin Cash Flow Statement Balance Sheet",
            "Financial",
        ),
        (
            "bill_77.pdf",
            "TAX INVOICE Invoice Number: INV-2026-889 Bill To: Acme Tech GSTIN: 29ABCDE1234F1Z5 "
            "Subtotal: 10,000 CGST 9% SGST 9% Total Amount Due: 11,800",
            "Financial",
        ),
        # Python programming files & tutorials (must NOT become Banking or Financial)
        (
            "01_input.py",
            'a = input("Enter a number")\nprint(a)\nb = input("Enter your name: ")\nprint(b)',
            "Programming",
        ),
        (
            "05_dunder.py",
            'class Employee:\n    company = "HP"\n    def __init__(self, name, salary):\n        self.name = name\n        self.salary = salary',
            "Programming",
        ),
        (
            "python_tutorial.pdf",
            "Python Programming Tutorial: Functions, List Comprehension, pip install numpy, def main():",
            "Programming",
        ),
        (
            "html.txt",
            "<!DOCTYPE html>\n<html>\n<body>\n<h1>Heading 1</h1>\n</body>\n</html>",
            "Programming",
        ),
        # Educational PDFs & SSLC/PUC marks cards
        (
            "scan_001.pdf",
            "KARNATAKA SECONDARY EDUCATION EXAMINATION BOARD (KSEEB) SSLC MARKS CARD "
            "Register Number: 2020045123 Candidate Name: Rahul K Total Marks: 568/625 Result: PASS",
            "Education",
        ),
        (
            "doc_12.pdf",
            "DEPARTMENT OF PRE-UNIVERSITY EDUCATION (DPUE) II PUC MARKS CARD "
            "Physics 92 Chemistry 95 Mathematics 98 Total 574/600",
            "Education",
        ),
        (
            "M3_Microcontroller.pdf",
            "Microcontroller Module 3 - VTU Pointer Aliasing Embedded System Registers Timer",
            "Education",
        ),
        (
            "REPORT.pdf",
            "VISVESVARAYA TECHNOLOGICAL UNIVERSITY BELAGAVI Mini Project Synopsis on Farming Management Assistant academic credit",
            "Education",
        ),
        (
            "fee.jpeg",
            "Candidate Copy Karnataka Grameen Bank PAY IN SLIP FOR FEES Cash PhonePe Tuition Fee",
            "Financial",
        ),
        # Identity documents (Aadhaar & PAN)
        (
            "id_front.jpg",
            "Government of India Unique Identification Authority of India UIDAI "
            "Mera Aadhaar Meri Pehchan Aadhaar No: 4512 8890 3312 DOB: 15/08/2001",
            "Identity",
        ),
        (
            "tax_doc_scan.png",
            "INCOME TAX DEPARTMENT GOVT OF INDIA Permanent Account Number Card "
            "ABCDE1234F Name: PRIYA SHARMA Date of Birth: 10/04/1999",
            "Identity",
        ),
        # Office documents & Resume mentioning SSLC/PUC
        (
            "notes_sync.txt",
            "Meeting Minutes Q3 Sprint Review Attendees: Alice, Bob, Priya. "
            "Agenda: Release readiness. Action Items: Finalize packaging by Friday.",
            "Office",
        ),
        (
            "Mohan_Resume_v3.docx",
            "CAREER OBJECTIVE Second-year Engineering student. Education: SSLC 94%, PUC 91%. "
            "Work Experience: Backend Intern. Technical Skills: Python, FastAPI, SQL. GitHub LinkedIn",
            "Office",
        ),
        # Certificates
        (
            "award_scan.pdf",
            "VISVESVARAYA TECHNOLOGICAL UNIVERSITY PROVISIONAL DEGREE CERTIFICATE "
            "This is to certify that Anand M has been awarded the Degree of Bachelor of Engineering.",
            "Certificates",
        ),
        # Personal medical
        (
            "clinic_visit.pdf",
            "Apollo Hospital Outpatient Prescription Patient Name: Kiran R "
            "Diagnosis: Seasonal allergic rhinitis. Dosage: Cetirizine 10mg once daily.",
            "Personal",
        ),
        # Non-document GPS watermark photo & installer & unclear doc
        (
            "food.jpeg",
            "Google GPS Map Camera Belagavi, Karnataka, India Nidasoshi, Belagavi, Karnataka 591236, India Lat 16.2957770 Long 74.52520",
            "Media",
        ),
        (
            "python-3.13.2-amd64.exe",
            "",
            "Installers",
        ),
        (
            "unclear_12345.txt",
            "xyzzy qwerty foo bar 998877",
            "Needs Review",
        ),
    ]

    for fname, content, expected_subj in cases:
        res = classify_with_heuristics(fname, content, subjects)
        assert res["subject"] == expected_subj, (
            f"Failed for {fname}: expected {expected_subj}, got {res['subject']} ({res['reasoning']})"
        )


def test_cross_category_validation_guards_llm_mistakes():
    subjects = _make_subjects()

    # Even if Ollama misclassifies a Python employee tutorial as Financial or Banking, validator corrects it
    bad_llm_resp = MagicMock()
    bad_llm_resp.status_code = 200
    bad_llm_resp.json.return_value = {
        "message": {
            "content": json.dumps({
                "subject": "Financial",
                "subcategory": "Budgets & Salary",
                "confidence": 0.85,
                "reasoning": "Contains salary",
            })
        }
    }

    with patch("app.ollama_client.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.post.return_value = bad_llm_resp
        res = classify_document(
            "05_dunder.py",
            "class Employee:\n    def __init__(self, name, salary):\n        self.salary = salary",
            subjects,
            ollama_ready=True,
        )
        assert res["subject"] == "Programming"

    # Even if Ollama misclassifies an Aadhaar card as Office (due to personal info), validator forces Identity
    bad_id_resp = MagicMock()
    bad_id_resp.status_code = 200
    bad_id_resp.json.return_value = {
        "message": {
            "content": json.dumps({
                "subject": "Office",
                "subcategory": "HR & Employment",
                "confidence": 0.80,
                "reasoning": "Personal details",
            })
        }
    }

    with patch("app.ollama_client.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.post.return_value = bad_id_resp
        res = classify_document(
            "doc_scan.pdf",
            "Unique Identification Authority of India UIDAI Aadhaar No 1234 5678 9012 DOB 01/01/2000",
            subjects,
            ollama_ready=True,
        )
        assert res["subject"] == "Identity"


def test_circuit_breaker_only_opens_on_transport_errors():
    subjects = _make_subjects()

    # HTTP 200 with unmapped subject must NOT trip the circuit breaker
    unmapped_resp = MagicMock()
    unmapped_resp.status_code = 200
    unmapped_resp.json.return_value = {
        "message": {"content": json.dumps({"subject": "RandomUnknownCat", "confidence": 0.9})}
    }

    with patch("app.ollama_client.httpx.Client") as mock_client_cls:
        inst = mock_client_cls.return_value
        inst.post.return_value = unmapped_resp
        with OllamaBatchClient() as batch:
            batch.classify("a.txt", "some long text here for testing", subjects)
            batch.classify("b.txt", "another long text here for testing", subjects)
            batch.classify("c.txt", "third long text here for testing", subjects)
            assert batch._circuit_open is False
            assert inst.post.call_count == 3

    # Real httpx.ConnectError MUST trip circuit breaker after 2 failures
    with patch("app.ollama_client.httpx.Client") as mock_client_cls:
        inst = mock_client_cls.return_value
        inst.post.side_effect = httpx.ConnectError("Connection refused")
        with OllamaBatchClient() as batch:
            r1 = classify_document("sslc.txt", "SSLC Marks Card KSEEB Register No 112233", subjects, batch_client=batch, ollama_ready=True)
            r2 = classify_document("pan.txt", "Permanent Account Number Income Tax Department ABCDE1234F", subjects, batch_client=batch, ollama_ready=True)
            r3 = classify_document("bank.txt", "Bank Statement Opening Balance IFSC HDFC0000123", subjects, batch_client=batch, ollama_ready=True)
            assert batch._circuit_open is True
            assert r1["subject"] == "Education"
            assert r2["subject"] == "Identity"
            assert r3["subject"] == "Banking"
            assert inst.post.call_count == 2


def test_xlsx_extraction_and_classification(tmp_path):
    import zipfile

    xlsx_path = tmp_path / "march_statement.xlsx"
    with zipfile.ZipFile(xlsx_path, "w") as zf:
        zf.writestr(
            "xl/sharedStrings.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            "<si><t>Bank Statement</t></si>"
            "<si><t>Opening Balance</t></si>"
            "<si><t>Closing Balance</t></si>"
            "<si><t>IFSC SBIN0001234</t></si>"
            "</sst>",
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            "<sheetData><row>"
            '<c t="s"><v>0</v></c>'
            '<c t="s"><v>1</v></c>'
            '<c t="s"><v>2</v></c>'
            '<c t="s"><v>3</v></c>'
            "</row></sheetData></worksheet>",
        )

    text, method, status = extract_document_text(xlsx_path)
    assert status == "success"
    assert method == "xlsx_parser"

    res = classify_with_heuristics(xlsx_path.name, text, _make_subjects())
    assert res["subject"] == "Banking"


def test_image_ocr_extraction_and_document_routing(tmp_path):
    img_path = tmp_path / "scanned_aadhaar.png"
    img = Image.new("RGB", (850, 260), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 28)
    except Exception:
        font = ImageFont.load_default()
    draw.text((25, 40), "GOVERNMENT OF INDIA", fill="black", font=font)
    draw.text((25, 100), "UNIQUE IDENTIFICATION AUTHORITY UIDAI", fill="black", font=font)
    draw.text((25, 160), "AADHAAR NO 1234 5678 9012", fill="black", font=font)
    img.save(img_path)

    text, method, status = extract_document_text(img_path)
    assert status == "ocr_success"

    res = classify_with_heuristics(img_path.name, text, _make_subjects())
    assert res["subject"] == "Identity"

    folder = build_clean_target_folder(img_path, res["subject"], res["subcategory"], is_document_content=True)
    assert folder == "Documents/Identity"


def test_ollama_json_parsing_and_batch_caching():
    subjects = _make_subjects()
    fenced = '```json\n{"subject": "Identity", "subcategory": "PAN Card", "confidence": 0.94, "reasoning": "PAN"}\n```'
    parsed = _extract_json_object(fenced)
    assert parsed is not None and parsed["subject"] == "Identity"

    good_resp = MagicMock()
    good_resp.status_code = 200
    good_resp.json.return_value = {
        "message": {
            "content": json.dumps({
                "subject": "Education",
                "subcategory": "Marks Cards",
                "confidence": 0.95,
                "reasoning": "SSLC marks card",
            })
        }
    }

    with patch("app.ollama_client.httpx.Client") as mock_client_cls:
        inst = mock_client_cls.return_value
        inst.post.return_value = good_resp
        unique_hash = f"test_hash_{time.time_ns()}"

        with OllamaBatchClient(model="llama3.2:3b") as batch:
            r1 = batch.classify("sslc_copy1.pdf", "SSLC Marks Card 2024", subjects, content_hash=unique_hash)
            r2 = batch.classify("sslc_copy2.pdf", "SSLC Marks Card 2024", subjects, content_hash=unique_hash)
            assert r1 is not None and r2 is not None
            assert r1["subject"] == "Education"
            assert r2.get("cached") is True
            assert inst.post.call_count == 1


def test_extension_preservation_on_rename():
    assert ensure_preserved_extension("Renamed_Invoice", "bill_01.pdf") == "Renamed_Invoice.pdf"
    assert ensure_preserved_extension("Renamed_Invoice.pdf", "bill_01.pdf") == "Renamed_Invoice.pdf"


def test_undo_removes_only_created_empty_folders_and_preserves_existing():
    temp_dir = Path(tempfile.mkdtemp(prefix="sortwise_undo_dirs_"))
    try:
        src = temp_dir / "source"
        dest = temp_dir / "dest"
        src.mkdir()
        dest.mkdir()

        preexisting_dir = dest / "Documents"
        preexisting_dir.mkdir()
        preexisting_user_dir = dest / "KeepExistingEmpty"
        preexisting_user_dir.mkdir()

        f1 = src / "sslc_markscard.txt"
        f1.write_text("SSLC Marks Card KSEEB Register No 12345 Total Marks 580", encoding="utf-8")

        prev = create_preview(PreviewRequest(source=str(src), destination=str(dest), mode="subject"))
        assert prev["file_count"] == 1
        assert prev["files"][0]["target_folder"] == "Documents/Education"

        applied = apply_organization(ApplyRequest(preview_id=prev["preview_id"], confirm=True))
        assert applied["moved"] == 1
        created_edu_dir = dest / "Documents" / "Education"
        assert created_edu_dir.exists()

        undone = undo_history(UndoRequest(session_id=applied["session_id"]))
        assert undone["restored"] == 1
        assert undone["removed_dirs"] == 1
        assert f1.exists()
        assert not created_edu_dir.exists()
        assert preexisting_dir.exists()
        assert preexisting_user_dir.exists()
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def test_duplicate_filename_collision_handling():
    temp_dir = Path(tempfile.mkdtemp(prefix="sortwise_dup_names_"))
    try:
        src = temp_dir / "src"
        dest = temp_dir / "dest"
        (src / "a").mkdir(parents=True)
        (src / "b").mkdir(parents=True)
        dest.mkdir()

        (src / "a" / "invoice.txt").write_text("Tax Invoice INV-001 Amount Due 100", encoding="utf-8")
        (src / "b" / "invoice.txt").write_text("Tax Invoice INV-002 Amount Due 200", encoding="utf-8")

        prev = create_preview(PreviewRequest(source=str(src), destination=str(dest), mode="subject"))
        applied = apply_organization(ApplyRequest(preview_id=prev["preview_id"], confirm=True))
        assert applied["moved"] == 2

        fin_dir = dest / "Documents" / "Financial"
        assert (fin_dir / "invoice.txt").exists()
        assert (fin_dir / "invoice_1.txt").exists()

        undone = undo_history(UndoRequest(session_id=applied["session_id"]))
        assert undone["restored"] == 2
        assert (src / "a" / "invoice.txt").exists()
        assert (src / "b" / "invoice.txt").exists()
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def test_large_folder_performance_and_scaling():
    temp_dir = Path(tempfile.mkdtemp(prefix="sortwise_perf_"))
    try:
        for i in range(120):
            if i % 4 == 0:
                (temp_dir / f"invoice_{i}.txt").write_text(f"Tax Invoice INV-{i} Bill To Total Amount Due 500", encoding="utf-8")
            elif i % 4 == 1:
                (temp_dir / f"marks_{i}.txt").write_text(f"SSLC Marks Card Register No {i} Total Marks 550", encoding="utf-8")
            elif i % 4 == 2:
                (temp_dir / f"bank_{i}.txt").write_text(f"Bank Statement Account Opening Balance Closing Balance IFSC HDFC0000123 #{i}", encoding="utf-8")
            else:
                (temp_dir / f"resume_{i}.txt").write_text(f"Curriculum Vitae Resume Work Experience Technical Skills Python #{i}", encoding="utf-8")

        t0 = time.perf_counter()
        with patch("app.main.check_ollama_status", return_value={"model_ready": False}):
            prev = create_preview(PreviewRequest(source=str(temp_dir), mode="subject", detect_duplicates=True))
        elapsed = time.perf_counter() - t0

        assert prev["file_count"] == 120
        assert elapsed < 5.0, f"120-file preview took too long: {elapsed:.2f}s"

        cats = {f["old_name"]: f["category"] for f in prev["files"]}
        assert cats["invoice_0.txt"] == "Financial"
        assert cats["marks_1.txt"] == "Education"
        assert cats["bank_2.txt"] == "Banking"
        assert cats["resume_3.txt"] == "Office"
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
