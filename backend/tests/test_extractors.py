import os
import shutil
import tempfile
from pathlib import Path
from app.extractors import extract_document_text

def test_extract_plain_text(tmp_path):
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("Hello SortWise Python Machine Learning", encoding="utf-8")
    text, method, status = extract_document_text(txt_file)
    assert "Machine Learning" in text
    assert method == "text_decoder"
    assert status == "success"

def test_extract_latin1_text(tmp_path):
    txt_file = tmp_path / "latin.txt"
    txt_file.write_bytes("Café and résumé notes".encode("latin-1"))
    text, method, status = extract_document_text(txt_file)
    assert "Caf" in text
    assert status == "success"

def test_extract_docx_paragraphs_and_tables(tmp_path):
    docx_file = tmp_path / "sample.docx"
    try:
        from docx import Document
        doc = Document()
        doc.add_heading("Deep Learning Syllabus", level=1)
        doc.add_paragraph("This course covers convolutional neural networks and transformers.")
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Topic"
        table.cell(0, 1).text = "Week"
        table.cell(1, 0).text = "Backprop"
        table.cell(1, 1).text = "Week 2"
        doc.save(str(docx_file))

        text, method, status = extract_document_text(docx_file)
        assert "Deep Learning Syllabus" in text
        assert "transformers" in text
        assert "Backprop" in text
        assert method == "docx_parser"
        assert status == "success"
    except ImportError:
        pass

def test_extract_pptx_with_speaker_notes(tmp_path):
    pptx_file = tmp_path / "presentation.pptx"
    try:
        from pptx import Presentation
        from pptx.util import Inches
        prs = Presentation()
        slide_layout = prs.slide_layouts[0]
        slide = prs.slides.add_slide(slide_layout)
        title = slide.shapes.title
        title.text = "Financial Quarterly Review Q3"
        subtitle = slide.placeholders[1]
        subtitle.text = "Revenue grew by 24% year over year"

        # Add speaker notes
        notes_slide = slide.notes_slide
        text_frame = notes_slide.notes_text_frame
        text_frame.text = "Confidential speaker note: verify EBITDA margins before board meeting."

        prs.save(str(pptx_file))

        text, method, status = extract_document_text(pptx_file)
        assert "Financial Quarterly Review" in text
        assert "Revenue grew" in text
        assert "EBITDA margins" in text
        assert method == "pptx_parser"
        assert status == "success"
    except ImportError:
        pass

def test_corrupted_document_handled_gracefully(tmp_path):
    corrupt_pdf = tmp_path / "corrupt.pdf"
    corrupt_pdf.write_bytes(b"%PDF-1.4 garbage binary header truncated")
    text, method, status = extract_document_text(corrupt_pdf)
    assert isinstance(text, str)
    assert status in ["warning", "error", "fallback", "corrupted"]

def test_empty_file_handled_gracefully(tmp_path):
    empty = tmp_path / "empty.txt"
    empty.write_bytes(b"")
    text, method, status = extract_document_text(empty)
    assert text == ""
    assert status == "empty"
