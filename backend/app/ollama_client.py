import os
import shutil
import json
import logging
import httpx
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger("sortwise.ollama")

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "llama3.2:3b"

# Keyword indicators for robust offline fallback classification
OFFLINE_HEURISTICS: Dict[str, Dict[str, List[str]]] = {
    "Computer Science": {
        "Python": ["python", "def ", "import ", "django", "flask", "fastapi", "pandas", "numpy", "pip install", "pytest"],
        "Java": ["public class", "public static void main", "system.out.println", "import java.", "spring boot", "maven"],
        "Web Development": ["<!doctype html>", "<html", "javascript", "react", "typescript", "tailwind", "css", "vue", "node.js"],
        "Data Structures": ["binary tree", "linked list", "stack", "queue", "graph", "hash table", "big o", "time complexity"],
        "Machine Learning": ["neural network", "deep learning", "gradient descent", "tensorflow", "pytorch", "epoch", "loss function"]
    },
    "Mathematics": {
        "Calculus": ["derivative", "integral", "differentiation", "dx", "lim ", "limit", "theorem", "tangent", "calculus"],
        "Linear Algebra": ["matrix", "eigenvalue", "eigenvector", "vector space", "determinant", "transpose", "linear transformation"],
        "Statistics": ["probability", "variance", "standard deviation", "hypothesis testing", "p-value", "distribution", "regression"]
    },
    "Electronics": {
        "Circuits": ["resistor", "capacitor", "inductor", "transistor", "ohm's law", "kirchhoff", "voltage", "current", "impedance"],
        "Microcontrollers": ["arduino", "esp32", "raspberry pi", "gpio", "uart", "i2c", "spi", "pwm", "firmware", "sensor"],
        "Embedded Systems": ["rtos", "arm cortex", "interfacing", "assembly", "microprocessor", "registers", "timer"]
    },
    "Finance": {
        "Invoices": ["invoice", "tax invoice", "bill to", "invoice number", "amount due", "due date", "total amount", "gstin", "subtotal"],
        "Tax Documents": ["income tax", "form 16", "w-2", "tax return", "pan card", "deduction", "assessment year"],
        "Bank Statements": ["bank statement", "account balance", "debit", "credit", "transaction date", "withdrawal", "deposit"],
        "Receipts": ["receipt", "payment received", "cash receipt", "transaction id", "payment confirmation", "merchant"]
    },
    "Personal Documents": {
        "Medical Records": ["doctor", "prescription", "hospital", "patient", "diagnosis", "dosage", "clinic", "pathology"],
        "Identity & Passports": ["passport", "driving license", "identification", "date of birth", "nationality", "id card"],
        "Certificates": ["certificate of completion", "this is to certify", "awarded to", "degree", "diploma", "accreditation"]
    },
    "Office & Work": {
        "Meeting Minutes": ["meeting minutes", "attendees", "action items", "agenda", "discussion points", "next steps"],
        "Project Proposals": ["executive summary", "project scope", "deliverables", "milestones", "timeline", "budget estimate"],
        "Presentations": ["slide", "presentation", "overview", "agenda", "summary"]
    }
}

def is_local_endpoint(endpoint: str) -> bool:
    """Validate whether the endpoint is strictly local loopback to protect document privacy."""
    from urllib.parse import urlparse
    parsed = urlparse(endpoint.rstrip("/"))
    host = (parsed.hostname or "").lower()
    return host in ("127.0.0.1", "localhost", "::1", "0.0.0.0", "")

def is_ollama_installed() -> bool:
    """Check if ollama command exists on PATH or standard install paths."""
    if shutil.which("ollama"):
        return True
    user_appdata = os.environ.get("LOCALAPPDATA", "")
    if user_appdata and (os.path.exists(os.path.join(user_appdata, "Programs", "Ollama", "ollama.exe"))):
        return True
    return False

def is_port_open(host: str, port: int, timeout: float = 0.2) -> bool:
    """Quickly check if a TCP port is open to avoid socket timeouts when offline."""
    import socket
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False

def check_ollama_status(endpoint: str = DEFAULT_OLLAMA_URL, target_model: str = DEFAULT_MODEL) -> Dict[str, Any]:
    """
    Check if Ollama service is reachable and whether the target model is available.
    Never crashes; returns clear diagnostics and actionable instructions.
    """
    installed = is_ollama_installed()
    running = False
    model_ready = False
    available_models: List[str] = []
    status_message = ""
    error_detail = ""

    clean_endpoint = endpoint.rstrip("/")
    
    # Parse host and port from endpoint
    from urllib.parse import urlparse
    parsed = urlparse(clean_endpoint)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 11434

    # Fast socket probe: if port is closed, Ollama is definitely not running
    if not is_port_open(host, port, timeout=0.2):
        running = False
        error_detail = "Ollama port is closed."
    else:
        try:
            timeout = httpx.Timeout(1.5, connect=0.5)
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
        "warning": warning
    }

def classify_with_ollama(
    filename: str,
    extracted_text: str,
    subjects: List[Dict[str, Any]],
    endpoint: str = DEFAULT_OLLAMA_URL,
    model: str = DEFAULT_MODEL
) -> Optional[Dict[str, Any]]:
    """
    Classify document content using local Ollama model.
    Returns structured dict with subject, subcategory, confidence, and reasoning.
    """
    clean_endpoint = endpoint.rstrip("/")
    
    # Build schema of allowed subjects and their subcategories
    subject_names = [s["name"] for s in subjects]
    hierarchy_desc = []
    for s in subjects:
        subcats = ", ".join(s.get("subcategories", []))
        hierarchy_desc.append(f"- {s['name']}: [{subcats}]")
    hierarchy_str = "\n".join(hierarchy_desc)

    sample = extracted_text.strip()[:4000] if extracted_text else ""

    system_prompt = (
        "You are a local file classification engine. "
        "Analyze the provided document filename and actual extracted text content to identify the most accurate subject category and subcategory.\n"
        "Allowed Subject Categories:\n"
        f"{hierarchy_str}\n\n"
        "Instructions:\n"
        "1. Base your classification primarily on the document's actual text content, using the filename as supporting context.\n"
        "2. Choose the single best Subject from the allowed subjects list.\n"
        "3. Choose the most specific Subcategory from that Subject's list, or specify a concise subcategory if none match.\n"
        "4. Provide a confidence score between 0.0 and 1.0.\n"
        "5. Output valid JSON ONLY with keys: subject, subcategory, confidence, reasoning.\n"
        "Do not wrap in markdown or include any explanations outside the JSON."
    )

    user_prompt = (
        f"Filename: {filename}\n"
        f"Extracted Content Sample:\n'''\n{sample}\n'''"
    )

    try:
        timeout = httpx.Timeout(10.0, connect=0.5)
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(
                f"{clean_endpoint}/api/chat",
                json={
                    "model": model,
                    "stream": False,
                    "format": "json",
                    "options": {
                        "temperature": 0.1,
                        "num_predict": 150
                    },
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ]
                }
            )
            if resp.status_code == 200:
                payload = resp.json().get("message", {}).get("content", "{}")
                data = json.loads(payload)
                subj = data.get("subject", "").strip()
                subcat = data.get("subcategory", "").strip()
                confidence = float(data.get("confidence", 0.85))
                reasoning = data.get("reasoning", "Classified by local AI model.")

                # Validate that subject matches one of the allowed categories (case-insensitive)
                matched_subj = None
                for s in subjects:
                    if s["name"].lower() == subj.lower():
                        matched_subj = s["name"]
                        break

                if matched_subj:
                    return {
                        "subject": matched_subj,
                        "subcategory": subcat or "General",
                        "confidence": round(max(0.1, min(confidence, 1.0)), 2),
                        "reasoning": reasoning,
                        "method": "ollama_ai"
                    }
    except Exception as e:
        logger.warning(f"Ollama classification failed for {filename}: {e}")

    return None

def classify_with_heuristics(
    filename: str,
    extracted_text: str,
    subjects: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Fast, reliable offline heuristic classifier when Ollama is unavailable or document is short.
    Uses actual document text keywords, file extensions, and filename tokens.
    """
    text_lower = (extracted_text or "").lower()
    name_lower = filename.lower()
    combined = f"{name_lower}\n{text_lower}"

    active_subject_names = {s["name"].lower(): s for s in subjects}

    best_subject = None
    best_subcat = None
    best_score = 0

    # Match against heuristic keywords
    for subject, subcats in OFFLINE_HEURISTICS.items():
        if subject.lower() not in active_subject_names:
            continue
        for subcat, keywords in subcats.items():
            matches = sum(1 for kw in keywords if kw in combined)
            if matches > best_score:
                best_score = matches
                best_subject = subject
                best_subcat = subcat

    if best_subject and best_score >= 1:
        confidence = min(0.95, 0.60 + (best_score * 0.10))
        return {
            "subject": best_subject,
            "subcategory": best_subcat or "General",
            "confidence": round(confidence, 2),
            "reasoning": f"Matched {best_score} content keywords.",
            "method": "heuristic"
        }

    # Fallback based on file extensions
    ext = os.path.splitext(filename)[1].lower()
    ext_map = {
        ".pdf": ("Documents", "PDFs"),
        ".doc": ("Documents", "Word"),
        ".docx": ("Documents", "Word"),
        ".txt": ("Documents", "Text"),
        ".rtf": ("Documents", "Text"),
        ".xls": ("Finance", "Spreadsheets"),
        ".xlsx": ("Finance", "Spreadsheets"),
        ".csv": ("Finance", "Spreadsheets"),
        ".ppt": ("Office & Work", "Presentations"),
        ".pptx": ("Office & Work", "Presentations"),
        ".py": ("Computer Science", "Python"),
        ".js": ("Computer Science", "JavaScript"),
        ".ts": ("Computer Science", "TypeScript"),
        ".html": ("Computer Science", "Web Development"),
        ".css": ("Computer Science", "Web Development"),
        ".jpg": ("Media", "Images"),
        ".jpeg": ("Media", "Images"),
        ".png": ("Media", "Images"),
        ".gif": ("Media", "Images"),
        ".mp4": ("Media", "Videos"),
        ".mkv": ("Media", "Videos"),
        ".mp3": ("Media", "Audio"),
        ".zip": ("Archives", "ZIP"),
        ".rar": ("Archives", "RAR")
    }

    if ext in ext_map:
        mapped_subj, mapped_subcat = ext_map[ext]
        # If mapped subject exists in active subjects, use it
        for s in subjects:
            if s["name"].lower() == mapped_subj.lower():
                return {
                    "subject": s["name"],
                    "subcategory": mapped_subcat,
                    "confidence": 0.65,
                    "reasoning": f"Identified by file type ({ext}).",
                    "method": "extension"
                }

    # Ultimate fallback
    fallback_subj = subjects[0]["name"] if subjects else "Other"
    return {
        "subject": fallback_subj,
        "subcategory": "General",
        "confidence": 0.40,
        "reasoning": "Fallback classification based on file profile.",
        "method": "fallback"
    }

def classify_document(
    filename: str,
    extracted_text: str,
    subjects: List[Dict[str, Any]],
    endpoint: str = DEFAULT_OLLAMA_URL,
    model: str = DEFAULT_MODEL
) -> Dict[str, Any]:
    """
    Main classification coordinator.
    Attempts Ollama AI classification first; falls back smoothly to offline heuristics if Ollama is unreachable.
    """
    # If text is available and meaningful, try local Ollama first
    if extracted_text and len(extracted_text.strip()) > 20:
        ai_result = classify_with_ollama(filename, extracted_text, subjects, endpoint, model)
        if ai_result:
            return ai_result

    # Offline heuristic fallback
    return classify_with_heuristics(filename, extracted_text, subjects)
