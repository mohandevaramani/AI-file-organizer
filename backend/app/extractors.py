import os
import io
import re
import sys
import json
import zipfile
import tempfile
import subprocess
import logging
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Tuple, List, Dict, Any, Optional

logger = logging.getLogger("sortwise.extractors")

MAX_EXTRACT_CHARS = 8000
MAX_PDF_PAGES = 8
MAX_PPTX_SLIDES = 20
MAX_XLSX_UNCOMPRESSED_BYTES = 25 * 1024 * 1024

_TESSERACT_PATH_CACHE: Optional[str] = None
_TESSERACT_CHECKED = False
_WIN_OCR_AVAILABLE: Optional[bool] = None

_WINRT_OCR_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]
[void][Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('en-US'))
}
if (-not $engine) {
    Write-Output '{}'
    exit 0
}

$paths = $env:SORTWISE_OCR_PATHS -split '\|' | Where-Object { $_ -and (Test-Path -LiteralPath $_) }
$results = @{}
foreach ($p in $paths) {
    try {
        $full = [System.IO.Path]::GetFullPath($p)
        $fs = [System.IO.File]::OpenRead($full)
        try {
            $stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($fs)
            $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
            $bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
            $ocrRes = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
            $results[$p] = $ocrRes.Text
        } finally {
            $fs.Dispose()
        }
    } catch {
        $results[$p] = ''
    }
}
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$results | ConvertTo-Json -Compress
"""


def _find_tesseract_exe() -> Optional[str]:
    global _TESSERACT_PATH_CACHE, _TESSERACT_CHECKED
    if _TESSERACT_CHECKED:
        return _TESSERACT_PATH_CACHE

    _TESSERACT_CHECKED = True
    import shutil
    on_path = shutil.which("tesseract")
    if on_path:
        _TESSERACT_PATH_CACHE = on_path
        return on_path

    candidates = [
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ]
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        candidates.append(Path(local_app) / "Programs" / "Tesseract-OCR" / "tesseract.exe")

    for cand in candidates:
        if cand.is_file():
            _TESSERACT_PATH_CACHE = str(cand)
            return _TESSERACT_PATH_CACHE

    return None


def is_tesseract_available() -> bool:
    """Check if pytesseract and tesseract binary are available."""
    try:
        import pytesseract
        exe = _find_tesseract_exe()
        if exe:
            pytesseract.pytesseract.tesseract_cmd = exe
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def is_windows_ocr_available() -> bool:
    """Check if native Windows 10/11 WinRT OCR is available."""
    global _WIN_OCR_AVAILABLE
    if _WIN_OCR_AVAILABLE is not None:
        return _WIN_OCR_AVAILABLE
    if sys.platform != "win32":
        _WIN_OCR_AVAILABLE = False
        return False
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(
            [
                "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                "[void][Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]; "
                "$e = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages(); "
                "if ($e) { Write-Output 'OK' }"
            ],
            capture_output=True, text=True, timeout=6, creationflags=flags
        )
        _WIN_OCR_AVAILABLE = (res.returncode == 0 and "OK" in res.stdout)
    except Exception:
        _WIN_OCR_AVAILABLE = False
    return _WIN_OCR_AVAILABLE


def _run_windows_ocr(image_paths: List[Path], timeout_sec: int = 15) -> Dict[str, str]:
    """Run Windows built-in offline WinRT OCR across one or more image paths."""
    if sys.platform != "win32" or not image_paths:
        return {}
    try:
        env = os.environ.copy()
        env["SORTWISE_OCR_PATHS"] = "|".join(str(p) for p in image_paths)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", _WINRT_OCR_SCRIPT],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=timeout_sec, creationflags=flags
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {}
        data = json.loads(proc.stdout.strip())
        if isinstance(data, dict):
            return {k: (v or "").strip() for k, v in data.items()}
    except Exception as e:
        logger.debug(f"Windows WinRT OCR error: {e}")
    return {}


def _preprocess_image_for_ocr(img: Any) -> Any:
    """Normalize orientation, color mode, and scale small images for better OCR accuracy."""
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    w, h = img.size
    if w > 0 and h > 0 and max(w, h) < 900:
        scale = min(2.5, 1200.0 / max(w, h))
        new_size = (max(1, int(w * scale)), max(1, int(h * scale)))
        img = img.resize(new_size, Image.Resampling.LANCZOS)
    elif max(w, h) > 3200:
        scale = 2400.0 / max(w, h)
        new_size = (max(1, int(w * scale)), max(1, int(h * scale)))
        img = img.resize(new_size, Image.Resampling.LANCZOS)
    return img


def _ocr_pil_images(pil_images: List[Any]) -> Tuple[str, str]:
    """
    Run OCR on a list of PIL Images using Tesseract if available,
    otherwise falling back to Windows native WinRT OCR.
    Returns (combined_text, engine_used).
    """
    if not pil_images:
        return "", "none"

    processed = []
    for img in pil_images:
        try:
            processed.append(_preprocess_image_for_ocr(img))
        except Exception:
            continue

    if not processed:
        return "", "none"

    if is_tesseract_available():
        import pytesseract
        chunks: List[str] = []
        for img in processed:
            try:
                res = pytesseract.image_to_string(img, timeout=6)
                if res and len(res.strip()) > 3:
                    chunks.append(res.strip())
                    if sum(len(c) for c in chunks) >= MAX_EXTRACT_CHARS:
                        break
            except Exception as e:
                logger.debug(f"Tesseract OCR error: {e}")
        if chunks:
            return "\n".join(chunks).strip()[:MAX_EXTRACT_CHARS], "tesseract"

    # Automatic fallback to Windows 10/11 built-in offline WinRT OCR
    if sys.platform == "win32":
        temp_paths: List[Path] = []
        try:
            with tempfile.TemporaryDirectory(prefix="sw_ocr_") as tmp_dir:
                for idx, img in enumerate(processed):
                    tmp_path = Path(tmp_dir) / f"page_{idx}.png"
                    img.save(tmp_path, format="PNG")
                    temp_paths.append(tmp_path)
                ocr_map = _run_windows_ocr(temp_paths)
                chunks = [ocr_map[str(tp)] for tp in temp_paths if ocr_map.get(str(tp))]
                combined = "\n".join(chunks).strip()
                if combined:
                    return combined[:MAX_EXTRACT_CHARS], "windows_ocr"
        except Exception as e:
            logger.debug(f"WinRT OCR batch error: {e}")

    return "", "none"


def extract_pdf_text_with_ocr(path: Path) -> Tuple[str, str, str]:
    """
    Extract text from PDF (metadata + text layer).
    If normal text extraction is empty or below threshold, attempts multi-page OCR extraction
    using Tesseract or Windows built-in WinRT OCR.
    Returns (extracted_text, method, status).
    """
    text_chunks: List[str] = []

    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))

        if reader.is_encrypted:
            try:
                decrypted = reader.decrypt("")
                if not decrypted:
                    return "", "none", "encrypted"
            except Exception:
                return "", "none", "encrypted"

        total_pages = len(reader.pages)
        if total_pages == 0:
            return "", "none", "empty"

        # Include useful PDF metadata if present
        meta_parts: List[str] = []
        try:
            meta = reader.metadata
            if meta:
                for key in ("/Title", "/Subject", "/Author", "/Keywords"):
                    val = meta.get(key)
                    if val and str(val).strip() and str(val).strip().lower() not in ("untitled", "none"):
                        meta_parts.append(str(val).strip())
        except Exception:
            pass

        num_pages = min(total_pages, MAX_PDF_PAGES)
        for i in range(num_pages):
            try:
                extracted = reader.pages[i].extract_text()
                if extracted and extracted.strip():
                    text_chunks.append(extracted.strip())
                    if sum(len(c) for c in text_chunks) >= MAX_EXTRACT_CHARS:
                        break
            except Exception:
                continue

        full_text = "\n".join(text_chunks).strip()

        # If substantial text extracted, prepend helpful metadata and return
        if len(full_text) >= 50:
            if meta_parts:
                meta_header = " | ".join(meta_parts)
                if meta_header.lower() not in full_text.lower():
                    full_text = f"{meta_header}\n{full_text}"
            return full_text[:MAX_EXTRACT_CHARS], "pdf_text", "success"

        # Scanned PDF fallback: extract embedded images from first 3 pages and run OCR
        pil_images: List[Any] = []
        try:
            from PIL import Image
            for i in range(min(total_pages, 3)):
                page = reader.pages[i]
                for img_file in getattr(page, "images", []):
                    try:
                        pil_img = Image.open(io.BytesIO(img_file.data))
                        pil_img.load()
                        pil_images.append(pil_img)
                        if len(pil_images) >= 5:
                            break
                    except Exception:
                        continue
                if len(pil_images) >= 5:
                    break
        except Exception as img_err:
            logger.debug(f"PDF image extraction error on {path.name}: {img_err}")

        if pil_images:
            ocr_text, engine = _ocr_pil_images(pil_images)
            if ocr_text:
                combined = f"{' | '.join(meta_parts)}\n{ocr_text}".strip() if meta_parts else ocr_text
                return combined[:MAX_EXTRACT_CHARS], f"pdf_ocr_{engine}", "ocr_success"

        if full_text:
            return full_text[:MAX_EXTRACT_CHARS], "pdf_text", "success"
        if meta_parts:
            return " | ".join(meta_parts)[:MAX_EXTRACT_CHARS], "pdf_metadata", "success"

        if not is_tesseract_available() and not is_windows_ocr_available():
            return "", "none", "ocr_unavailable"
        return "", "none", "empty"

    except Exception as e:
        logger.warning(f"Error reading PDF {path.name}: {e}")
        return "", "none", "corrupted"


def extract_docx_text(path: Path) -> Tuple[str, str, str]:
    """
    Extract text from Word .docx file (headers, footers, paragraphs, tables).
    Returns (extracted_text, method, status).
    """
    try:
        from docx import Document
        doc = Document(str(path))
        lines: List[str] = []
        char_count = 0

        def _append_line(text_val: str) -> bool:
            nonlocal char_count
            t = text_val.strip()
            if not t:
                return False
            lines.append(t)
            char_count += len(t) + 1
            return char_count >= MAX_EXTRACT_CHARS

        # Extract headers/footers first (often contain institution/company/document titles)
        for section in doc.sections[:2]:
            for hdr_ftr in (section.header, section.footer):
                for p in hdr_ftr.paragraphs:
                    if p.text.strip() and p.text.strip() not in lines:
                        if _append_line(p.text):
                            break

        for p in doc.paragraphs:
            if _append_line(p.text):
                break

        if char_count < MAX_EXTRACT_CHARS:
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_text and _append_line(row_text):
                        break
                if char_count >= MAX_EXTRACT_CHARS:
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
    Extract text from PowerPoint .pptx file (slide shapes, tables, speaker notes).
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
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    lines.append(shape.text.strip())
                elif getattr(shape, "has_table", False):
                    for row in shape.table.rows:
                        row_txt = " | ".join(c.text.strip() for c in row.cells if c.text.strip())
                        if row_txt:
                            lines.append(row_txt)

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


def extract_xlsx_text(path: Path) -> Tuple[str, str, str]:
    """
    Safely extract text from .xlsx spreadsheets using stdlib zipfile + XML parser
    with uncompressed size guard against zip bombs.
    """
    try:
        with zipfile.ZipFile(str(path), "r") as zf:
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > MAX_XLSX_UNCOMPRESSED_BYTES:
                logger.warning(f"Skipping oversized XLSX XML payload in {path.name}")
                return "", "xlsx_parser", "corrupted"

            shared_strings: List[str] = []
            if "xl/sharedStrings.xml" in zf.namelist():
                with zf.open("xl/sharedStrings.xml") as ssf:
                    tree = ET.parse(ssf)
                    for si in tree.getroot():
                        parts = [t.text for t in si.iter() if t.tag.endswith("}t") and t.text]
                        shared_strings.append("".join(parts))

            sheet_names = sorted(
                n for n in zf.namelist()
                if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
            )[:5]

            rows_text: List[str] = []
            char_count = 0
            for sname in sheet_names:
                with zf.open(sname) as sf:
                    tree = ET.parse(sf)
                    for row in tree.getroot().iter():
                        if not row.tag.endswith("}row"):
                            continue
                        cell_vals: List[str] = []
                        for cell in row:
                            if not cell.tag.endswith("}c"):
                                continue
                            ctype = cell.attrib.get("t", "")
                            val_el = next((c for c in cell if c.tag.endswith("}v")), None)
                            is_el = next((c for c in cell if c.tag.endswith("}is")), None)
                            if ctype == "s" and val_el is not None and val_el.text:
                                try:
                                    idx = int(val_el.text)
                                    if 0 <= idx < len(shared_strings):
                                        cell_vals.append(shared_strings[idx].strip())
                                except ValueError:
                                    pass
                            elif ctype == "inlineStr" and is_el is not None:
                                inline = "".join(t.text for t in is_el.iter() if t.tag.endswith("}t") and t.text)
                                if inline.strip():
                                    cell_vals.append(inline.strip())
                            elif val_el is not None and val_el.text:
                                cell_vals.append(val_el.text.strip())

                        line = " | ".join(v for v in cell_vals if v)
                        if line:
                            rows_text.append(line)
                            char_count += len(line) + 1
                            if char_count >= MAX_EXTRACT_CHARS:
                                break
                if char_count >= MAX_EXTRACT_CHARS:
                    break

            full_text = "\n".join(rows_text).strip()
            if not full_text:
                return "", "xlsx_parser", "empty"
            return full_text[:MAX_EXTRACT_CHARS], "xlsx_parser", "success"

    except Exception as e:
        logger.warning(f"Error reading XLSX {path.name}: {e}")
        return "", "none", "corrupted"


def extract_image_ocr(path: Path) -> Tuple[str, str, str]:
    """
    Extract text from images using Tesseract OCR or Windows native WinRT OCR.
    Handles EXIF rotation and resolution normalization automatically.
    """
    try:
        from PIL import Image
        with Image.open(str(path)) as raw_img:
            raw_img.load()
            img_copy = raw_img.copy()

        text, engine = _ocr_pil_images([img_copy])
        if text:
            return text[:MAX_EXTRACT_CHARS], f"image_ocr_{engine}", "ocr_success"

        if not is_tesseract_available() and not is_windows_ocr_available():
            return "", "none", "ocr_unavailable"
        return "", "image_ocr", "empty"

    except Exception as e:
        logger.warning(f"OCR error on image {path.name}: {e}")
        return "", "image_ocr", "ocr_failed"


def extract_plain_text(path: Path) -> Tuple[str, str, str]:
    """
    Safely decode plain text and code files with strict encoding checks before fallback.
    Returns (extracted_text, method, status).
    """
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=encoding, errors="strict") as f:
                content = f.read(MAX_EXTRACT_CHARS)
                if not content.strip():
                    return "", "text_decoder", "empty"
                return content.strip(), "text_decoder", "success"
        except UnicodeDecodeError:
            continue
        except Exception:
            break

    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read(MAX_EXTRACT_CHARS)
            if not content.strip():
                return "", "text_decoder", "empty"
            return content.strip(), "text_decoder", "success"
    except Exception:
        return "", "none", "corrupted"


def extract_document_signals(filename: str, text: str) -> Dict[str, Any]:
    """
    Detect structured document clues (document IDs, marks tables, banking codes,
    invoice numbers, resume sections) to aid semantic classification.
    """
    combined = f"{filename}\n{text or ''}"
    lower = combined.lower()
    signals: List[str] = []

    if re.search(r'\b[A-Z]{5}[0-9]{4}[A-Z]\b', combined):
        signals.append("pan_number_pattern")
    if re.search(r'\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b', combined) and any(
        k in lower for k in ("aadhaar", "aadhar", "uidai", "unique identification", "enrolment", "mera aadhaar")
    ):
        signals.append("aadhaar_number_pattern")
    if re.search(r'\b[A-Z]{4}0[A-Z0-9]{6}\b', combined):
        signals.append("ifsc_code_pattern")
    if re.search(r'\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b', combined):
        signals.append("gstin_pattern")
    if any(k in lower for k in ("sslc", "secondary school leaving", "kseeb", "kseab", "10th marks")):
        signals.append("sslc_marks_card")
    if any(k in lower for k in ("puc", "pre-university", "dpue", "ii pu", "i pu", "12th marks", "hsc")):
        signals.append("puc_marks_card")
    if any(k in lower for k in ("curriculum vitae", "resume", "work experience", "technical skills")):
        signals.append("resume_cv")
    if any(k in lower for k in ("bank statement", "opening balance", "closing balance", "statement of account")):
        signals.append("bank_statement")
    if any(k in lower for k in ("tax invoice", "invoice no", "invoice number", "bill to", "amount due")):
        signals.append("invoice_bill")
    if any(k in lower for k in ("this is to certify", "certificate of", "awarded to", "degree certificate", "provisional certificate")):
        signals.append("certificate")

    return {"signals": signals}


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

    if ext == ".docx":
        return extract_docx_text(path)
    if ext == ".doc":
        return "", "none", "unsupported"

    if ext == ".pptx":
        return extract_pptx_text(path)
    if ext == ".ppt":
        return "", "none", "unsupported"

    if ext == ".xlsx":
        return extract_xlsx_text(path)

    if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"):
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
