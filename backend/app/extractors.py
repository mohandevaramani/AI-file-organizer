import os
import io
import logging
from pathlib import Path
from typing import Tuple, List, Optional

logger = logging.getLogger("sortwise.extractors")

MAX_EXTRACT_CHARS = 8000
MAX_PDF_PAGES = 5
MAX_PPTX_SLIDES = 20

def is_tesseract_available() -> bool:
    """Check if pytesseract and tesseract binary are available."""
    try:
        import pytesseract
        # Try getting version to confirm tesseract executable exists
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False

def extract_pdf_text_with_ocr(path: Path) -> Tuple[str, str, str]:
    """
    Extract text from PDF. If normal text extraction is empty or below threshold,
    attempts multi-page OCR extraction.
    Returns (extracted_text, method, status).
    """
    text_chunks: List[str] = []
    is_encrypted = False

    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))

        if reader.is_encrypted:
            is_encrypted = True
            try:
                decrypted = reader.decrypt("")
                if not decrypted:
                    return "", "none", "encrypted"
            except Exception:
                return "", "none", "encrypted"

        num_pages = min(len(reader.pages), MAX_PDF_PAGES)
        if num_pages == 0:
            return "", "none", "empty"

        for i in range(num_pages):
            page = reader.pages[i]
            extracted = page.extract_text()
            if extracted and extracted.strip():
                text_chunks.append(extracted.strip())
                if sum(len(c) for c in text_chunks) >= MAX_EXTRACT_CHARS:
                    break

        full_text = "\n".join(text_chunks).strip()

        # If substantial text extracted, return success
        if len(full_text) >= 50:
            return full_text[:MAX_EXTRACT_CHARS], "pdf_text", "success"

        # If text is minimal or zero, try OCR on page images
        ocr_chunks: List[str] = []
        has_tesseract = is_tesseract_available()

        if has_tesseract:
            try:
                import pytesseract
                from PIL import Image

                ocr_pages = min(len(reader.pages), 3)
                for i in range(ocr_pages):
                    page = reader.pages[i]
                    # Extract raster images from the PDF page
                    for img_file in page.images:
                        try:
                            pil_img = Image.open(io.BytesIO(img_file.data))
                            ocr_res = pytesseract.image_to_string(pil_img, timeout=5)
                            if ocr_res and len(ocr_res.strip()) > 10:
                                ocr_chunks.append(ocr_res.strip())
                                if sum(len(c) for c in ocr_chunks) >= MAX_EXTRACT_CHARS:
                                    break
                        except Exception as img_err:
                            logger.debug(f"OCR page image error on {path.name}: {img_err}")
                            continue

                if ocr_chunks:
                    combined_ocr = "\n".join(ocr_chunks).strip()
                    return combined_ocr[:MAX_EXTRACT_CHARS], "pdf_ocr", "ocr_success"
                else:
                    # OCR was attempted but no text was recognizable
                    return full_text[:MAX_EXTRACT_CHARS], "pdf_text", "empty" if not full_text else "success"
            except Exception as ocr_err:
                logger.warning(f"OCR failure on {path.name}: {ocr_err}")
                return full_text[:MAX_EXTRACT_CHARS], "pdf_text", "ocr_failed"
        else:
            # Tesseract is not installed
            if full_text:
                return full_text[:MAX_EXTRACT_CHARS], "pdf_text", "success"
            return "", "none", "ocr_unavailable"

    except Exception as e:
        logger.warning(f"Error reading PDF {path.name}: {e}")
        return "", "none", "corrupted"

def extract_docx_text(path: Path) -> Tuple[str, str, str]:
    """
    Extract text from Word .docx file (paragraphs, headings, tables).
    Returns (extracted_text, method, status).
    """
    try:
        from docx import Document
        doc = Document(str(path))
        lines: List[str] = []

        for p in doc.paragraphs:
            t = p.text.strip()
            if t:
                lines.append(t)
                if sum(len(l) for l in lines) >= MAX_EXTRACT_CHARS:
                    break

        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    lines.append(row_text)
            if sum(len(l) for l in lines) >= MAX_EXTRACT_CHARS:
                break

        full_text = "\n".join(lines).strip()
        if not full_text:
            return "", "docx_parser", "empty"
        return full_text[:MAX_EXTRACT_CHARS], "docx_parser", "success"

    except Exception as e:
        logger.warning(f"Error reading DOCX {path.name}: {e}")
        return "", "none", "corrupted"

def extract_pptx_text(path: Path) -> Tuple[str, str, str]:
    """
    Extract text from PowerPoint .pptx file (slide shapes, bullet points, speaker notes).
    Returns (extracted_text, method, status).
    """
    try:
        from pptx import Presentation
        prs = Presentation(str(path))
        lines: List[str] = []

        num_slides = min(len(prs.slides), MAX_PPTX_SLIDES)
        if num_slides == 0:
            return "", "pptx_parser", "empty"

        for idx in range(num_slides):
            slide = prs.slides[idx]
            # Slide shapes & text frames
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    lines.append(shape.text.strip())

            # Speaker notes
            if hasattr(slide, "has_notes_slide") and slide.has_notes_slide and slide.notes_slide:
                notes_frame = slide.notes_slide.notes_text_frame
                if notes_frame and notes_frame.text.strip():
                    lines.append(f"[Speaker Notes]: {notes_frame.text.strip()}")

            if sum(len(l) for l in lines) >= MAX_EXTRACT_CHARS:
                break

        full_text = "\n".join(lines).strip()
        if not full_text:
            return "", "pptx_parser", "empty"
        return full_text[:MAX_EXTRACT_CHARS], "pptx_parser", "success"

    except Exception as e:
        logger.warning(f"Error reading PPTX {path.name}: {e}")
        return "", "none", "corrupted"

def extract_image_ocr(path: Path) -> Tuple[str, str, str]:
    """
    Extract text from images using Tesseract OCR.
    Returns (extracted_text, method, status).
    """
    if not is_tesseract_available():
        return "", "none", "ocr_unavailable"

    try:
        import pytesseract
        from PIL import Image

        img = Image.open(str(path))
        text = pytesseract.image_to_string(img, timeout=6)
        clean = text.strip()
        if not clean:
            return "", "image_ocr", "empty"
        return clean[:MAX_EXTRACT_CHARS], "image_ocr", "ocr_success"

    except Exception as e:
        logger.warning(f"OCR error on image {path.name}: {e}")
        return "", "image_ocr", "ocr_failed"

def extract_plain_text(path: Path) -> Tuple[str, str, str]:
    """
    Safely decode plain text and code files with multiple encoding fallbacks.
    Returns (extracted_text, method, status).
    """
    for encoding in ("utf-8", "utf-8-sig", "latin-1", "cp1252"):
        try:
            with open(path, "r", encoding=encoding, errors="replace") as f:
                content = f.read(MAX_EXTRACT_CHARS)
                if not content.strip():
                    return "", "text_decoder", "empty"
                return content.strip(), "text_decoder", "success"
        except Exception:
            continue
    return "", "none", "corrupted"

def extract_document_text(path: Path) -> Tuple[str, str, str]:
    """
    Universal document text extraction coordinator.
    Returns (extracted_text, method, extraction_status).
    """
    if not path.is_file():
        return "", "none", "unsupported"

    try:
        if path.stat().st_size == 0:
            return "", "none", "empty"
    except OSError:
        return "", "none", "corrupted"

    ext = path.suffix.lower()

    if ext == ".pdf":
        return extract_pdf_text_with_ocr(path)

    if ext in (".docx", ".doc"):
        if ext == ".docx":
            return extract_docx_text(path)
        return "", "none", "unsupported"

    if ext in (".pptx", ".ppt"):
        if ext == ".pptx":
            return extract_pptx_text(path)
        return "", "none", "unsupported"

    if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"):
        return extract_image_ocr(path)

    text_extensions = {
        ".txt", ".md", ".markdown", ".rtf", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml",
        ".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".htm", ".css", ".java", ".c", ".cpp",
        ".h", ".cs", ".go", ".rs", ".sql", ".sh", ".bash", ".bat", ".cmd", ".ps1", ".log",
        ".ini", ".cfg", ".toml", ".env", ".r", ".swift", ".kt"
    }

    if ext in text_extensions:
        return extract_plain_text(path)

    return "", "none", "unsupported"
