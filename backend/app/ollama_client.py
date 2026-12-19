import os
import re
import json
import hashlib
import shutil
import socket
import logging
import threading
from typing import Dict, Any, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .extractors import extract_document_signals
from .db import get_cached_classification, set_cached_classification

logger = logging.getLogger("sortwise.ollama")

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "llama3.2:3b"
CACHE_SCHEMA_VERSION = "v4"
UNCERTAIN_CONFIDENCE_THRESHOLD = 0.55

CODE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".htm", ".css",
    ".java", ".cpp", ".c", ".h", ".cs", ".go", ".rs", ".sql", ".sh", ".ps1",
}
MEDIA_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif", ".gif", ".svg"}
MEDIA_AV_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".mp3", ".wav", ".m4a", ".flac"}
ARCHIVE_EXTENSIONS = {".zip", ".rar", ".7z", ".tar", ".gz"}
INSTALLER_EXTENSIONS = {".exe", ".msi", ".msix", ".appx"}

# Recovered & enhanced keyword heuristics (from original SortWise + domain fixes)
OFFLINE_HEURISTICS: Dict[str, Dict[str, List[str]]] = {
    "Programming": {
        "Python": [
            "python programming", "python tutorial", "def __init__", "def ", "import numpy",
            "import pandas", "fastapi", "django", "flask", "pip install", "pytest",
            "list comprehension", "dunder", "lambda ", "__str__", "__repr__",
        ],
        "Java": ["public class", "public static void main", "system.out.println", "import java.", "spring boot", "maven"],
        "Web Development": ["<!doctype html>", "<html", "<h1>", "<body>", "javascript", "react", "typescript", "tailwind", "css", "node.js"],
        "C & C++": ["#include <stdio.h>", "#include <iostream>", "printf(", "scanf(", "int main(", "c programming tutorial"],
        "Data Structures & Algorithms": ["binary tree", "linked list", "queue can be represented", "stack and queue", "graph traversal", "hash table", "time complexity", "big o"],
        "Machine Learning": ["neural network", "deep learning", "gradient descent", "tensorflow", "pytorch", "scikit-learn", "tfidf"],
    },
    "Education": {
        "Marks Cards": [
            "sslc", "secondary school leaving certificate", "kseeb", "kseab",
            "pre-university examination", "dpue", "ii puc", "i puc", "marks card",
            "marks statement", "marksheet", "register number",
        ],
        "Study Notes": [
            "module 1", "module 2", "module 3", "lecture notes", "chapter ",
            "revision notes", "study guide", "formula", "sin ", "cos ", "tan ", "csc",
        ],
        "Mathematics": ["derivative", "integral", "differentiation", "linear algebra", "eigenvalue", "eigenvector", "calculus", "trigonometry", "matrix"],
        "Electronics": ["resistor", "capacitor", "inductor", "transistor", "ohm's law", "kirchhoff", "microcontroller", "arduino", "esp32", "embedded system", "digital logic"],
        "Assignments & Syllabus": ["syllabus", "mini project synopsis", "project synopsis", "mini project", "vtu", "belagavi", "lab manual", "assignment", "curriculum", "semester"],
    },
    "Identity": {
        "Aadhaar": ["aadhaar", "aadhar", "uidai", "unique identification authority", "enrolment no", "mera aadhaar"],
        "PAN Card": ["permanent account number", "income tax department", "e-pan", "nsdl", "utiitsl"],
        "Passport & License": ["passport no", "republic of india passport", "driving licence", "driving license", "dl no"],
        "Government IDs": ["voter id", "election commission of india", "epic no", "ration card", "domicile certificate"],
    },
    "Banking": {
        "Bank Statements": [
            "bank statement", "statement of account", "opening balance", "closing balance",
            "account balance", "state bank of india", "hdfc bank", "icici bank", "axis bank",
            "karnataka grameen bank", "canara bank", "kotak mahindra",
        ],
        "Account Details": ["ifsc", "micr", "passbook", "cancelled cheque", "pay in slip", "account number"],
        "Transactions": ["neft", "rtgs", "imps", "utr number", "fund transfer", "credit card statement", "bank transaction"],
    },
    "Financial": {
        "Financial Presentations": [
            "financial review", "quarterly financial", "revenue growth", "ebitda",
            "financial forecast", "annual financial", "profit and loss", "balance sheet",
            "cash flow statement", "fiscal year", "investor presentation",
        ],
        "Invoices & Bills": ["tax invoice", "invoice number", "invoice no", "bill to", "amount due", "gstin", "cgst", "sgst", "subtotal"],
        "Tax Documents": ["income tax return", "form 16", "form 26as", "assessment year", "tds", "tax deduction"],
        "Receipts": ["payment receipt", "cash receipt", "fee receipt", "pay in slip for fees", "payment confirmation", "tuition fee"],
        "Budgets & Salary": ["salary slip", "payslip", "net pay", "gross salary", "monthly budget", "expense report"],
    },
    "Certificates": {
        "Educational Certificates": ["degree certificate", "provisional degree", "provisional certificate", "convocation", "transfer certificate", "bonafide certificate"],
        "Course & Completion": ["certificate of completion", "certificate of achievement", "certificate of participation", "this is to certify", "awarded to"],
        "Official Certificates": ["accreditation certificate", "iso certificate", "no objection certificate", "clearance certificate"],
    },
    "Office": {
        "Resumes & CVs": ["curriculum vitae", "career objective", "work experience", "technical skills", "professional summary", "resume"],
        "Meeting Minutes": ["meeting minutes", "attendees", "action items", "agenda", "discussion points", "next steps"],
        "Reports & Proposals": ["executive summary", "project proposal", "deliverables", "milestones", "quarterly report", "status report"],
        "HR & Employment": ["offer letter", "appointment letter", "relieving letter", "experience letter", "joining letter"],
        "Presentations": ["slide deck", "speaker notes", "company overview", "team meeting"],
    },
    "Personal": {
        "Medical Records": ["doctor", "prescription", "hospital", "patient name", "diagnosis", "dosage", "pathology", "discharge summary"],
        "Travel & Bookings": ["boarding pass", "flight ticket", "train ticket", "irctc", "pnr", "hotel reservation"],
        "Correspondence": ["personal letter", "dear friend", "family", "invitation"],
    },
}

# Semantic prototypes for Scikit-learn TF-IDF fallback (high threshold prevents false matches)
SEMANTIC_PROTOTYPES: Dict[str, Dict[str, str]] = {
    subj: {subcat: " ".join(kws) for subcat, kws in subcats.items()}
    for subj, subcats in OFFLINE_HEURISTICS.items()
}

SUBJECT_SYNONYMS: Dict[str, List[str]] = {
    "Programming": ["code", "coding", "software", "computer science", "python", "java", "web development", "programming tutorial"],
    "Education": ["academic", "academics", "school", "college", "university", "marks", "marksheet", "study", "notes", "mathematics", "electronics"],
    "Identity": ["id", "identity card", "government id", "govt id", "aadhaar", "pan", "passport"],
    "Banking": ["bank", "bank statement", "banking & accounts", "accounts"],
    "Financial": ["finance", "invoices", "bills", "tax", "receipts", "accounting", "financial report", "financial presentation"],
    "Certificates": ["certificate", "certifications", "awards", "diploma"],
    "Office": ["office & work", "work", "career", "resume", "resumes", "cv", "hr", "employment", "business", "meeting"],
    "Personal": ["personal documents", "medical", "travel", "private", "home"],
    "Needs Review": ["review", "uncertain", "ambiguous", "unsure"],
    "Others": ["other", "general", "miscellaneous", "uncategorized", "unknown"],
}


def is_local_endpoint(endpoint: str) -> bool:
    """Validate whether the endpoint is strictly local loopback to protect document privacy."""
    parsed = urlparse(endpoint.rstrip("/"))
    host = (parsed.hostname or "").lower()
    return host in ("127.0.0.1", "localhost", "::1", "0.0.0.0", "")


def is_ollama_installed() -> bool:
    """Check if ollama command exists on PATH or standard install paths."""
    if shutil.which("ollama"):
        return True
    user_appdata = os.environ.get("LOCALAPPDATA", "")
    if user_appdata and os.path.exists(os.path.join(user_appdata, "Programs", "Ollama", "ollama.exe")):
        return True
    return False


def is_port_open(host: str, port: int, timeout: float = 0.25) -> bool:
    """Quickly check if a TCP port is open to avoid socket timeouts when offline."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def check_ollama_status(endpoint: str = DEFAULT_OLLAMA_URL, target_model: str = DEFAULT_MODEL) -> Dict[str, Any]:
    """Check if Ollama service is reachable and whether the target model is available."""
    installed = is_ollama_installed()
    running = False
    model_ready = False
    available_models: List[str] = []
    status_message = ""
    error_detail = ""

    clean_endpoint = endpoint.rstrip("/")
    parsed = urlparse(clean_endpoint)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 11434)

    if not is_port_open(host, port, timeout=0.25):
        running = False
        error_detail = "Ollama port is closed."
    else:
        try:
            timeout = httpx.Timeout(2.0, connect=0.5)
            with httpx.Client(timeout=timeout) as client:
                resp = client.get(f"{clean_endpoint}/api/tags")
                if resp.status_code == 200:
                    running = True
                    data = resp.json()
                    models = data.get("models", [])
                    available_models = [m.get("name", "") for m in models if m.get("name")]

                    target_clean = target_model.strip().lower()
                    for m in available_models:
                        m_lower = m.lower()
                        if m_lower == target_clean or m_lower.startswith(target_clean + ":") or target_clean in m_lower:
                            model_ready = True
                            break
        except Exception as e:
            running = False
            error_detail = str(e)

    if not installed and not running:
        status_message = "Ollama is not installed. Download from https://ollama.com and run 'ollama pull llama3.2:3b'."
    elif installed and not running:
        status_message = "Ollama is installed but not running. Open Ollama or run 'ollama serve' in your terminal."
    elif running and not model_ready:
        status_message = f"Ollama is running, but model '{target_model}' is not downloaded. Run 'ollama pull {target_model}'."
    elif running and model_ready:
        status_message = f"Ollama is ready and running with model '{target_model}'."
    else:
        status_message = "Ollama service unavailable."

    is_local = is_local_endpoint(clean_endpoint)
    warning = "" if is_local else "Warning: Non-local endpoint configured. Document contents will be transmitted over the network."

    return {
        "installed": installed,
        "running": running,
        "endpoint": clean_endpoint,
        "target_model": target_model,
        "model_ready": model_ready,
        "available_models": available_models,
        "status_message": status_message,
        "error_detail": error_detail,
        "is_local": is_local,
        "warning": warning,
    }


def _compute_subjects_signature(subjects: List[Dict[str, Any]]) -> str:
    payload = json.dumps(
        [{"name": s["name"], "subcategories": s.get("subcategories", [])} for s in subjects],
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _extract_json_object(raw: str) -> Optional[Dict[str, Any]]:
    """Safely parse JSON from LLM output even if wrapped in markdown fences or extra text."""
    if not raw or not isinstance(raw, str):
        return None
    cleaned = raw.strip()

    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass

    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        try:
            obj = json.loads(fence_match.group(1))
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(cleaned[start:end + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass

    return None


def _match_allowed_subject(raw_subject: str, subjects: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Match a subject name to an active subject using exact, synonym, or subcategory checks."""
    if not raw_subject:
        return None
    cand = raw_subject.strip().lower()

    for s in subjects:
        if s["name"].lower() == cand:
            return s

    for s in subjects:
        syns = SUBJECT_SYNONYMS.get(s["name"], [])
        if cand in syns or any(syn == cand for syn in syns):
            return s

    for s in subjects:
        if cand in s["name"].lower() or s["name"].lower() in cand:
            return s
        for sub in s.get("subcategories", []):
            if cand == sub.lower():
                return s

    return None


def _match_subcategory(raw_subcat: str, subject_obj: Dict[str, Any]) -> str:
    subcats = subject_obj.get("subcategories", [])
    clean = (raw_subcat or "").strip()
    if not clean:
        return subcats[0] if subcats else "General"
    for sc in subcats:
        if sc.lower() == clean.lower():
            return sc
    for sc in subcats:
        if clean.lower() in sc.lower() or sc.lower() in clean.lower():
            return sc
    return clean[:50]


def _prepare_text_sample(extracted_text: str, max_chars: int = 1500) -> str:
    text = re.sub(r"[ \t]+", " ", (extracted_text or "").strip())
    if len(text) <= max_chars:
        return text
    head_len = int(max_chars * 0.72)
    tail_len = max_chars - head_len - 20
    return f"{text[:head_len]}\n...[truncated]...\n{text[-tail_len:]}"


def _is_gps_camera_watermark(text: str) -> bool:
    lower = (text or "").lower()
    if "gps map camera" in lower or ("lat " in lower and "long " in lower):
        # Ensure it's not an actual ID card or bank slip that happens to mention latitude
        strong_doc = any(
            k in lower for k in (
                "aadhaar", "uidai", "permanent account number", "income tax department",
                "bank statement", "pay in slip", "tax invoice", "marks card", "passport no",
            )
        )
        return not strong_doc
    return False


def _is_non_document_binary(filename: str, extracted_text: str) -> Optional[Dict[str, Any]]:
    """Route installers, archives, audio/video, and non-document photos without AI misclassification."""
    ext = os.path.splitext(filename)[1].lower()
    clean_text = (extracted_text or "").strip()

    if ext in INSTALLER_EXTENSIONS:
        return {
            "subject": "Installers",
            "subcategory": "Executable",
            "confidence": 0.99,
            "reasoning": f"Installer/executable binary ({ext}).",
            "method": "file_type",
            "needs_review": False,
        }
    if ext in ARCHIVE_EXTENSIONS:
        return {
            "subject": "Archives",
            "subcategory": ext.lstrip(".").upper(),
            "confidence": 0.99,
            "reasoning": f"Compressed archive ({ext}).",
            "method": "file_type",
            "needs_review": False,
        }
    if ext in MEDIA_AV_EXTENSIONS:
        return {
            "subject": "Media",
            "subcategory": "Audio" if ext in (".mp3", ".wav", ".m4a", ".flac") else "Videos",
            "confidence": 0.99,
            "reasoning": f"Audio/Video media file ({ext}).",
            "method": "file_type",
            "needs_review": False,
        }
    if ext in MEDIA_IMAGE_EXTENSIONS:
        if _is_gps_camera_watermark(clean_text):
            return {
                "subject": "Media",
                "subcategory": "Images",
                "confidence": 0.95,
                "reasoning": "Camera photo with GPS location watermark (not a document).",
                "method": "non_doc_guard",
                "needs_review": False,
            }
        # If image has virtually no OCR text and filename has no strong document keywords, treat as plain image
        if len(clean_text) < 15:
            fname_lower = filename.lower()
            doc_hints = ("aadhaar", "aadhar", "pan", "sslc", "puc", "marks", "invoice", "receipt", "bank", "passport", "license", "certificate")
            if not any(h in fname_lower for h in doc_hints):
                return {
                    "subject": "Media",
                    "subcategory": "Images",
                    "confidence": 0.92,
                    "reasoning": "Image file without document text.",
                    "method": "file_type",
                    "needs_review": False,
                }
    return None


def _has_genuine_banking_domain(text: str) -> bool:
    lower = (text or "").lower()
    return any(
        k in lower for k in (
            "bank statement", "statement of account", "opening balance", "closing balance",
            "ifsc", "micr", "swift code", "iban", "passbook", "pay in slip",
            "state bank of india", "hdfc bank", "icici bank", "axis bank", "karnataka grameen bank",
        )
    )


def _has_genuine_identity_evidence(filename: str, text: str) -> bool:
    combined = f"{filename}\n{text or ''}"
    lower = combined.lower()
    if re.search(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", combined) and any(
        k in lower for k in ("pan", "permanent account", "income tax")
    ):
        return True
    return any(
        k in lower for k in (
            "aadhaar", "aadhar", "uidai", "unique identification authority", "mera aadhaar",
            "permanent account number", "income tax department", "e-pan", "pan card",
            "passport no", "republic of india", "driving licence", "driving license",
            "voter id", "election commission", "epic no", "ration card",
        )
    )


def _is_resume_document(filename: str, text: str) -> bool:
    lower = f"{filename}\n{text or ''}".lower()
    if any(k in lower for k in ("curriculum vitae", "career objective")):
        return True
    if "resume" in filename.lower() and any(
        k in lower for k in ("education", "skills", "experience", "objective", "project")
    ):
        return True
    resume_markers = sum(
        1 for k in ("work experience", "technical skills", "career objective", "github", "linkedin", "bachelor of engineering")
        if k in lower
    )
    return resume_markers >= 2


def _is_programming_content(filename: str, text: str) -> bool:
    ext = os.path.splitext(filename)[1].lower()
    lower = (text or "").lower()
    if ext in CODE_EXTENSIONS:
        return True
    if any(k in lower for k in ("<!doctype html>", "<html>", "def __init__", "public static void main", "import pandas", "import numpy", "pip install", "python tutorial")):
        return True
    return False


class TfidfDocumentClassifier:
    """Conservative TF-IDF semantic matcher used only when similarity and margin are strong."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cached_sig: Optional[str] = None
        self._vectorizer: Optional[TfidfVectorizer] = None
        self._matrix = None
        self._labels: List[Tuple[str, str]] = []

    def _build_corpus(self, subjects: List[Dict[str, Any]]) -> Tuple[List[str], List[Tuple[str, str]]]:
        docs: List[str] = []
        labels: List[Tuple[str, str]] = []
        for s in subjects:
            subj_name = s["name"]
            subcats = s.get("subcategories", []) or ["General"]
            proto_map = SEMANTIC_PROTOTYPES.get(subj_name, {})
            for sc in subcats:
                proto_text = proto_map.get(sc, "")
                docs.append(f"{subj_name} {sc} {proto_text}".strip())
                labels.append((subj_name, sc))
        return docs, labels

    def _ensure_fitted(self, subjects: List[Dict[str, Any]]) -> None:
        sig = _compute_subjects_signature(subjects)
        if self._cached_sig == sig and self._vectorizer is not None and self._matrix is not None:
            return
        docs, labels = self._build_corpus(subjects)
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            stop_words="english",
            sublinear_tf=True,
            lowercase=True,
            max_features=8000,
        )
        self._matrix = vectorizer.fit_transform(docs)
        self._vectorizer = vectorizer
        self._labels = labels
        self._cached_sig = sig

    def predict(
        self,
        filename: str,
        extracted_text: str,
        subjects: List[Dict[str, Any]],
    ) -> Tuple[Optional[str], Optional[str], float, str]:
        if not subjects:
            return None, None, 0.0, ""

        clean_name = re.sub(r"[_\-.]+", " ", os.path.splitext(filename)[0])
        query_text = f"{clean_name} {(extracted_text or '')[:5000]}".strip()
        if len(query_text) < 12:
            return None, None, 0.0, "insufficient_text"

        with self._lock:
            self._ensure_fitted(subjects)
            assert self._vectorizer is not None and self._matrix is not None
            q_vec = self._vectorizer.transform([query_text])
            sims = cosine_similarity(q_vec, self._matrix).ravel()

        if sims.size == 0:
            return None, None, 0.0, ""

        best_idx = int(np.argmax(sims))
        best_score = float(sims[best_idx])
        best_subj, best_subcat = self._labels[best_idx]

        sorted_indices = np.argsort(sims)[::-1]
        second_score = 0.0
        for idx in sorted_indices[1:]:
            if self._labels[idx][0] != best_subj:
                second_score = float(sims[idx])
                break

        margin = best_score - second_score
        # Require strong cosine similarity & clear margin to avoid cross-category pollution
        if best_score < 0.22 or margin < 0.04:
            return None, None, best_score, "uncertain_tfidf"

        confidence = min(0.90, max(0.58, 0.50 + best_score * 0.9 + min(margin, 0.20) * 0.5))
        return best_subj, best_subcat, round(confidence, 2), f"TF-IDF match ({best_score:.2f}, margin {margin:.2f})."


_TFIDF_CLASSIFIER = TfidfDocumentClassifier()


class OllamaBatchClient:
    """
    Batch-scoped Ollama client with HTTP keep-alive connection pooling,
    SQLite/in-memory caching, and a transport-only circuit breaker.
    """

    def __init__(self, endpoint: str = DEFAULT_OLLAMA_URL, model: str = DEFAULT_MODEL) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self._consecutive_transport_errors = 0
        self._circuit_open = False
        self._mem_cache: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        timeout = httpx.Timeout(60.0, connect=1.0)
        self._client = httpx.Client(timeout=timeout)

    def close(self) -> None:
        try:
            self._client.close()
        except Exception:
            pass

    def __enter__(self) -> "OllamaBatchClient":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def classify(
        self,
        filename: str,
        extracted_text: str,
        subjects: List[Dict[str, Any]],
        content_hash: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        if self._circuit_open:
            return None

        subjects_sig = _compute_subjects_signature(subjects)
        text_sig_input = content_hash or hashlib.sha256(
            f"{filename}\n{(extracted_text or '')[:4000]}".encode("utf-8", errors="ignore")
        ).hexdigest()
        cache_key = hashlib.sha256(
            f"{CACHE_SCHEMA_VERSION}|{text_sig_input}|{self.model}|{subjects_sig}".encode("utf-8")
        ).hexdigest()

        with self._lock:
            if cache_key in self._mem_cache:
                cached = dict(self._mem_cache[cache_key])
                cached["cached"] = True
                return cached

        db_cached = get_cached_classification(cache_key)
        if db_cached:
            matched = _match_allowed_subject(db_cached.get("subject", ""), subjects)
            if matched or db_cached.get("subject") == "Needs Review":
                with self._lock:
                    self._mem_cache[cache_key] = db_cached
                res = dict(db_cached)
                res["cached"] = True
                return res

        res, is_transport_err = _call_ollama_chat(
            client=self._client,
            endpoint=self.endpoint,
            model=self.model,
            filename=filename,
            extracted_text=extracted_text,
            subjects=subjects,
        )

        if is_transport_err:
            with self._lock:
                self._consecutive_transport_errors += 1
                if self._consecutive_transport_errors >= 2:
                    self._circuit_open = True
                    logger.warning("Ollama circuit breaker opened after consecutive transport errors; using fallback.")
            return None

        with self._lock:
            self._consecutive_transport_errors = 0
            if res is not None:
                self._mem_cache[cache_key] = res

        if res is not None:
            try:
                set_cached_classification(cache_key, text_sig_input, self.model, subjects_sig, res)
            except Exception as e:
                logger.debug(f"Could not write classification cache: {e}")

        return res


def _call_ollama_chat(
    client: httpx.Client,
    endpoint: str,
    model: str,
    filename: str,
    extracted_text: str,
    subjects: List[Dict[str, Any]],
) -> Tuple[Optional[Dict[str, Any]], bool]:
    """
    Call Ollama /api/chat.
    Returns (classification_dict_or_none, is_transport_error).
    """
    hierarchy_desc = []
    for s in subjects:
        subcats = ", ".join(s.get("subcategories", []))
        hierarchy_desc.append(f"- {s['name']}: [{subcats}]")
    hierarchy_str = "\n".join(hierarchy_desc)

    sample = _prepare_text_sample(extracted_text, max_chars=1500)
    signals = extract_document_signals(filename, sample).get("signals", [])
    signals_str = ", ".join(signals) if signals else "none"

    subj_list = ", ".join(s["name"] for s in subjects)
    system_prompt = (
        "Classify the document by actual text, title, purpose, and context into ONE category from: "
        f"[{subj_list}, Needs Review].\n"
        "Rules: "
        "Code/tutorials (.py,.js,.html) -> Programming (never Banking/Financial unless genuine banking code). "
        "Financial PPTs/reports/invoices/tax/fee receipts -> Financial. "
        "Bank statements/passbooks/IFSC -> Banking. "
        "Aadhaar/PAN/Passport/VoterID -> Identity (never Office). "
        "Resumes/CVs/meeting minutes/HR -> Office (even if resume mentions SSLC/PUC). "
        "SSLC/PUC marks cards, lecture notes, modules, project synopses -> Education. "
        "Degree/completion certificates -> Certificates. "
        "If unclear -> Needs Review with confidence < 0.5. "
        'JSON ONLY: {"subject": str, "subcategory": str, "confidence": float, "reasoning": str}.'
    )

    user_prompt = (
        f"Document Title/Filename: {filename}\n"
        f"Detected Signals: {signals_str}\n"
        f"Actual Extracted Text:\n'''\n{sample if sample else '(no extractable text)'}\n'''"
    )

    try:
        resp = client.post(
            f"{endpoint.rstrip('/')}/api/chat",
            json={
                "model": model,
                "stream": False,
                "format": "json",
                "keep_alive": "5m",
                "options": {
                    "temperature": 0.05,
                    "num_ctx": 1024,
                    "num_predict": 120,
                },
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
        )
        if resp.status_code >= 500:
            logger.warning(f"Ollama server HTTP {resp.status_code} for {filename}")
            return None, True
        if resp.status_code != 200:
            logger.warning(f"Ollama HTTP {resp.status_code} for {filename}")
            return None, False

        payload = resp.json().get("message", {}).get("content", "")
        data = _extract_json_object(payload)
        if not data:
            logger.warning(f"Ollama returned non-JSON response for {filename}: {payload[:120]}")
            return None, False

        raw_subj = str(data.get("subject") or data.get("category") or "").strip()
        raw_subcat = str(data.get("subcategory") or "").strip()
        doc_type = str(data.get("document_type") or "").strip()
        keywords = data.get("keywords") if isinstance(data.get("keywords"), list) else []
        reasoning = str(data.get("reasoning") or "Classified by local Ollama AI.").strip()

        try:
            confidence = float(data.get("confidence", 0.8))
        except (TypeError, ValueError):
            confidence = 0.70
        confidence = round(max(0.05, min(confidence, 1.0)), 2)

        if raw_subj.lower() in ("needs review", "review", "uncertain", "ambiguous", "unknown"):
            return {
                "subject": "Needs Review",
                "subcategory": "Uncertain",
                "document_type": doc_type or "Uncertain",
                "keywords": [str(k) for k in keywords[:5]],
                "confidence": min(confidence, 0.45),
                "reasoning": reasoning,
                "method": "ollama_ai",
                "needs_review": True,
            }, False

        matched_subj = _match_allowed_subject(raw_subj, subjects)
        if not matched_subj:
            logger.debug(f"Ollama returned unmapped subject '{raw_subj}' for {filename}")
            return None, False

        matched_subcat = _match_subcategory(raw_subcat, matched_subj)
        needs_review = confidence < UNCERTAIN_CONFIDENCE_THRESHOLD
        return {
            "subject": "Needs Review" if needs_review else matched_subj["name"],
            "subcategory": "Uncertain" if needs_review else matched_subcat,
            "document_type": doc_type or matched_subcat,
            "keywords": [str(k) for k in keywords[:5]],
            "confidence": confidence,
            "reasoning": reasoning,
            "method": "ollama_ai",
            "needs_review": needs_review,
        }, False

    except (httpx.RequestError, httpx.TimeoutException, OSError) as e:
        logger.warning(f"Ollama transport error for {filename}: {e}")
        return None, True
    except Exception as e:
        logger.warning(f"Ollama classification error for {filename}: {e}")
        return None, False


def classify_with_ollama(
    filename: str,
    extracted_text: str,
    subjects: List[Dict[str, Any]],
    endpoint: str = DEFAULT_OLLAMA_URL,
    model: str = DEFAULT_MODEL,
) -> Optional[Dict[str, Any]]:
    """Classify a single document using local Ollama model."""
    timeout = httpx.Timeout(60.0, connect=1.0)
    with httpx.Client(timeout=timeout) as client:
        res, _ = _call_ollama_chat(client, endpoint, model, filename, extracted_text, subjects)
        return res


def _score_keyword_heuristics(
    filename: str,
    extracted_text: str,
    subjects: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """
    Deterministic multi-keyword heuristic matching (recovered and hardened).
    Checks priority disambiguation (Resume vs Marks Card, Financial PPT vs Office, etc.).
    """
    text_lower = (extracted_text or "").lower()
    name_lower = filename.lower()
    combined = f"{name_lower}\n{text_lower}"

    # Priority check 1: Resume / CV before SSLC/PUC marks cards
    if _is_resume_document(filename, extracted_text):
        office = _match_allowed_subject("Office", subjects)
        if office:
            return {
                "subject": office["name"],
                "subcategory": _match_subcategory("Resumes & CVs", office),
                "confidence": 0.92,
                "reasoning": "Detected Resume/CV structure and sections.",
                "method": "heuristic",
                "needs_review": False,
            }

    # Priority check 1b: Academic project synopsis/report before generic Financial keyword matches
    if any(k in combined for k in ("mini project synopsis", "project synopsis", "mini project report")) and "financial" not in name_lower:
        edu = _match_allowed_subject("Education", subjects)
        if edu:
            return {
                "subject": edu["name"],
                "subcategory": _match_subcategory("Assignments & Syllabus", edu),
                "confidence": 0.88,
                "reasoning": "Detected academic project synopsis/report.",
                "method": "heuristic",
                "needs_review": False,
            }

    # Priority check 2: Programming source files / tutorials
    if _is_programming_content(filename, extracted_text) and not _has_genuine_banking_domain(extracted_text):
        prog = _match_allowed_subject("Programming", subjects) or _match_allowed_subject("Computer Science", subjects)
        if prog:
            ext = os.path.splitext(filename)[1].lower()
            sub = "Python" if ext == ".py" or "python" in combined else "Web Development" if ("<html" in combined or ext in (".html", ".css", ".js", ".ts")) else "General"
            return {
                "subject": prog["name"],
                "subcategory": _match_subcategory(sub, prog),
                "confidence": 0.90,
                "reasoning": "Identified programming source code or tutorial content.",
                "method": "heuristic",
                "needs_review": False,
            }

    # Score keyword matches across allowed subjects
    best_subject = None
    best_subcat = None
    best_score = 0
    second_score = 0

    for subject, subcats in OFFLINE_HEURISTICS.items():
        matched_subj = _match_allowed_subject(subject, subjects)
        if not matched_subj:
            continue

        # Skip Education when explicit degree/completion certificate phrasing is present (unless it's a marks card)
        if matched_subj["name"] == "Education" and any(
            k in combined for k in ("this is to certify", "provisional degree", "degree certificate", "certificate of completion", "certificate of achievement", "awarded the degree")
        ) and not any(m in combined for m in ("marks card", "marksheet", "marks statement", "sslc", "puc")):
            continue
        if matched_subj["name"] == "Identity" and not _has_genuine_identity_evidence(filename, extracted_text):
            continue

        for subcat, keywords in subcats.items():
            # Certificates should not match mere academic project reports
            if matched_subj["name"] == "Certificates" and any(
                k in combined for k in ("mini project", "project synopsis", "project report")
            ):
                continue

            hits = 0
            for kw in keywords:
                if len(kw) <= 4:
                    if re.search(rf"\b{re.escape(kw.strip())}\b", combined):
                        hits += 1
                else:
                    if kw in combined:
                        hits += 1

            if hits > best_score:
                second_score = best_score
                best_score = hits
                best_subject = matched_subj["name"]
                best_subcat = _match_subcategory(subcat, matched_subj)
            elif hits > second_score:
                second_score = hits

    if best_subject and best_score >= 2:
        conf = min(0.95, 0.65 + (best_score * 0.08))
        return {
            "subject": best_subject,
            "subcategory": best_subcat or "General",
            "confidence": round(conf, 2),
            "reasoning": f"Matched {best_score} domain content keywords.",
            "method": "heuristic",
            "needs_review": False,
        }

    if best_subject and best_score == 1:
        # Single-keyword match is only accepted for unambiguous high-signal phrases
        unambiguous = (
            "aadhaar", "aadhar", "uidai", "permanent account number", "income tax department",
            "bank statement", "statement of account", "ifsc", "pay in slip", "karnataka grameen bank",
            "sslc", "puc", "kseeb", "dpue", "marks card", "tax invoice", "meeting minutes",
            "prescription", "this is to certify", "provisional degree", "degree certificate",
            "mini project synopsis", "project synopsis", "microcontroller",
        )
        if best_subject in ("Identity", "Certificates", "Programming") or any(k in combined for k in unambiguous):
            return {
                "subject": best_subject,
                "subcategory": best_subcat or "General",
                "confidence": 0.78,
                "reasoning": f"Matched specific domain indicator for {best_subcat}.",
                "method": "heuristic",
                "needs_review": False,
            }

    return None


def validate_classification(
    result: Dict[str, Any],
    filename: str,
    extracted_text: str,
    subjects: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Phase 4 Cross-Category Validation Guard.
    Prevents known cross-category errors and routes uncertain documents to Needs Review.
    """
    subj = result.get("subject", "Needs Review")
    subcat = result.get("subcategory", "General")
    conf = float(result.get("confidence", 0.5))
    lower = f"{filename}\n{extracted_text or ''}".lower()

    # Non-document media/installers/archives pass straight through
    if subj in ("Media", "Archives", "Installers"):
        result["needs_review"] = False
        return result

    # 1. Programming files must not end up in Banking/Financial/Identity unless genuine banking/financial domain
    if _is_programming_content(filename, extracted_text):
        if subj in ("Banking", "Financial", "Identity", "Personal") and not _has_genuine_banking_domain(extracted_text):
            prog = _match_allowed_subject("Programming", subjects) or _match_allowed_subject("Computer Science", subjects)
            if prog:
                result["subject"] = prog["name"]
                result["subcategory"] = _match_subcategory("Python" if filename.lower().endswith(".py") else "Web Development", prog)
                result["confidence"] = max(conf, 0.85)
                result["reasoning"] = "Cross-category guard: programming code/tutorial routed to Programming."
                result["needs_review"] = False
                return result

    # 2. Resumes/CVs must not be misclassified as Education / Marks Cards
    if _is_resume_document(filename, extracted_text) and subj == "Education":
        office = _match_allowed_subject("Office", subjects)
        if office:
            result["subject"] = office["name"]
            result["subcategory"] = _match_subcategory("Resumes & CVs", office)
            result["confidence"] = max(conf, 0.88)
            result["reasoning"] = "Cross-category guard: Resume/CV routed to Office."
            result["needs_review"] = False
            return result

    # 3. Identity documents require genuine identity evidence (never classify random docs or GPS photos as Identity)
    if subj == "Identity" and not _has_genuine_identity_evidence(filename, extracted_text):
        result["subject"] = "Needs Review"
        result["subcategory"] = "Uncertain"
        result["confidence"] = min(conf, 0.40)
        result["reasoning"] = "Cross-category guard: insufficient identity document evidence; flagged for review."
        result["needs_review"] = True
        return result

    # 4. Identity documents must never be placed into Office
    if _has_genuine_identity_evidence(filename, extracted_text) and subj in ("Office", "Personal"):
        ident = _match_allowed_subject("Identity", subjects)
        if ident:
            result["subject"] = ident["name"]
            result["subcategory"] = _match_subcategory(subcat, ident)
            result["confidence"] = max(conf, 0.88)
            result["reasoning"] = "Cross-category guard: Identity document protected from Office/Personal."
            result["needs_review"] = False
            return result

    # 5. Financial PPTs / financial reports -> Financial (not Office)
    if subj == "Office" and any(
        k in lower for k in ("financial review", "quarterly financial", "ebitda", "balance sheet", "profit and loss", "revenue growth", "tax invoice")
    ):
        fin = _match_allowed_subject("Financial", subjects)
        if fin:
            result["subject"] = fin["name"]
            result["subcategory"] = _match_subcategory("Financial Presentations", fin)
            result["confidence"] = max(conf, 0.86)
            result["reasoning"] = "Cross-category guard: Financial presentation/report routed to Financial."
            result["needs_review"] = False
            return result

    # 6. Project synopses/reports -> Education (not Certificates)
    if subj == "Certificates" and any(
        k in lower for k in ("mini project", "project synopsis", "project report")
    ) and not any(k in lower for k in ("this is to certify", "provisional degree", "degree certificate", "completion certificate")):
        edu = _match_allowed_subject("Education", subjects)
        if edu:
            result["subject"] = edu["name"]
            result["subcategory"] = _match_subcategory("Assignments & Syllabus", edu)
            result["confidence"] = max(conf, 0.78)
            result["reasoning"] = "Cross-category guard: Academic project report routed to Education."
            result["needs_review"] = False
            return result

    # 7. Uncertain / low-confidence documents -> rescue via deterministic domain heuristics if unambiguous, else Needs Review
    if conf < UNCERTAIN_CONFIDENCE_THRESHOLD or subj == "Needs Review":
        heur_rescue = _score_keyword_heuristics(filename, extracted_text, subjects)
        if heur_rescue and float(heur_rescue.get("confidence", 0)) >= 0.75:
            return heur_rescue
        result["subject"] = "Needs Review"
        result["subcategory"] = "Uncertain"
        result["needs_review"] = True
        return result

    result["needs_review"] = False
    return result


def classify_with_heuristics(
    filename: str,
    extracted_text: str,
    subjects: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Offline fallback classifier:
    1. Non-document binary/media/GPS guard
    2. Deterministic multi-keyword heuristics
    3. Conservative Scikit-learn TF-IDF semantic similarity
    4. Needs Review fallback when uncertain (never dumps blindly into unrelated subjects).
    """
    non_doc = _is_non_document_binary(filename, extracted_text)
    if non_doc:
        return non_doc

    heur = _score_keyword_heuristics(filename, extracted_text, subjects)
    if heur:
        return validate_classification(heur, filename, extracted_text, subjects)

    tfidf_subj, tfidf_subcat, tfidf_conf, tfidf_reason = _TFIDF_CLASSIFIER.predict(
        filename, extracted_text, subjects
    )
    if tfidf_subj and tfidf_conf >= UNCERTAIN_CONFIDENCE_THRESHOLD:
        res = {
            "subject": tfidf_subj,
            "subcategory": tfidf_subcat or "General",
            "confidence": tfidf_conf,
            "reasoning": tfidf_reason,
            "method": "tfidf_ml",
            "needs_review": False,
        }
        return validate_classification(res, filename, extracted_text, subjects)

    # Extension hints for common non-text formats if subjects match
    ext = os.path.splitext(filename)[1].lower()
    if ext in (".xlsx", ".xls", ".csv"):
        fin = _match_allowed_subject("Financial", subjects)
        if fin and not _is_programming_content(filename, extracted_text):
            return {
                "subject": fin["name"],
                "subcategory": _match_subcategory("Budgets & Salary", fin),
                "confidence": 0.62,
                "reasoning": f"Identified spreadsheet file by extension ({ext}).",
                "method": "extension",
                "needs_review": False,
            }

    return {
        "subject": "Needs Review",
        "subcategory": "Uncertain",
        "confidence": 0.35,
        "reasoning": "Document content unclear or uncertain; flagged for review.",
        "method": "needs_review",
        "needs_review": True,
    }


def classify_document(
    filename: str,
    extracted_text: str,
    subjects: List[Dict[str, Any]],
    endpoint: str = DEFAULT_OLLAMA_URL,
    model: str = DEFAULT_MODEL,
    batch_client: Optional[OllamaBatchClient] = None,
    content_hash: Optional[str] = None,
    ollama_ready: Optional[bool] = None,
) -> Dict[str, Any]:
    """
    Main document classification coordinator:
    1. Separates non-document binaries/media/empty photos safely.
    2. Runs local Ollama AI as primary classifier whenever meaningful text exists.
    3. Falls back cleanly to deterministic heuristics + conservative TF-IDF.
    4. Applies cross-category validation to prevent misclassifications and flag uncertain docs.
    """
    non_doc = _is_non_document_binary(filename, extracted_text)
    if non_doc:
        return non_doc

    clean_text = (extracted_text or "").strip()
    has_meaningful_text = len(clean_text) > 15

    if has_meaningful_text and ollama_ready is not False:
        if batch_client is not None:
            ai_result = batch_client.classify(filename, clean_text, subjects, content_hash=content_hash)
        else:
            ai_result = classify_with_ollama(filename, clean_text, subjects, endpoint, model)

        if ai_result:
            return validate_classification(ai_result, filename, clean_text, subjects)

    return classify_with_heuristics(filename, clean_text, subjects)
