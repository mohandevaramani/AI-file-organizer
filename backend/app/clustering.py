import os
import re
import json
import logging
from typing import List, Dict, Any, Optional
import httpx

logger = logging.getLogger("sortwise.clustering")

def generate_cluster_name_with_ollama(
    keywords: List[str],
    sample_files: List[str],
    endpoint: str = "http://127.0.0.1:11434",
    model: str = "llama3.2:3b"
) -> Optional[Dict[str, str]]:
    """Use Ollama to generate a natural, concise Category and Subcategory name for a cluster."""
    clean_endpoint = endpoint.rstrip("/")
    prompt = (
        "Given the following group of related document filenames and their top content keywords, "
        "generate a concise, professional Category name and Subcategory name.\n"
        f"Keywords: {', '.join(keywords)}\n"
        f"Sample Filenames: {', '.join(sample_files[:6])}\n\n"
        "Return valid JSON ONLY with keys 'category' and 'subcategory'. "
        "Example: {\"category\": \"Machine Learning\", \"subcategory\": \"Research Papers\"}\n"
        "Keep each name 1-3 words maximum."
    )
    try:
        timeout = httpx.Timeout(5.0, connect=0.5)
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(
                f"{clean_endpoint}/api/chat",
                json={
                    "model": model,
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0.2, "num_predict": 100},
                    "messages": [
                        {"role": "user", "content": prompt}
                    ]
                }
            )
            if resp.status_code == 200:
                content = resp.json().get("message", {}).get("content", "{}")
                data = json.loads(content)
                cat = data.get("category", "").strip().title()
                subcat = data.get("subcategory", "").strip().title()
                if cat:
                    return {"category": cat, "subcategory": subcat or "General"}
    except Exception as e:
        logger.debug(f"Ollama cluster naming failed: {e}")
    return None

def auto_discover_clusters(
    documents: List[Dict[str, Any]],
    endpoint: str = "http://127.0.0.1:11434",
    model: str = "llama3.2:3b",
    ollama_ready: bool = False
) -> List[Dict[str, Any]]:
    """
    Cluster documents using TF-IDF vectorization and KMeans / keyword grouping.
    Refines category names with Ollama when available, with clean offline heuristic fallbacks.
    """
    if not documents:
        return []

    # If only 1 document, return simple single cluster
    if len(documents) == 1:
        doc = documents[0]
        ext = os.path.splitext(doc["name"])[1].lower()
        cat = "Documents" if ext in (".pdf", ".docx", ".txt") else "Files"
        return [{
            "category": cat,
            "subcategory": ext.lstrip(".").upper() or "General",
            "confidence": 0.80,
            "files": [doc]
        }]

    # Prepare text corpus: combined filename words + extracted content
    corpus = []
    for doc in documents:
        text = doc.get("text", "")
        clean_name = re.sub(r"[^a-zA-Z0-9]+", " ", doc["name"])
        combined = f"{clean_name} {clean_name} {text[:3000]}"
        corpus.append(combined.strip())

    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.cluster import KMeans

        # Determine optimal number of clusters
        num_docs = len(documents)
        n_clusters = max(2, min(num_docs // 2, 6))

        vectorizer = TfidfVectorizer(
            stop_words="english",
            max_features=400,
            ngram_range=(1, 2),
            token_pattern=r"(?u)\b[a-zA-Z]{3,}\b"
        )
        tfidf_matrix = vectorizer.fit_transform(corpus)
        feature_names = vectorizer.get_feature_names_out()

        kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=5)
        labels = kmeans.fit_predict(tfidf_matrix)

        # Group documents by cluster
        clusters_dict: Dict[int, List[Dict[str, Any]]] = {}
        for idx, label in enumerate(labels):
            clusters_dict.setdefault(label, []).append(documents[idx])

        # For each cluster, find top keywords
        results = []
        for cluster_idx, cluster_docs in clusters_dict.items():
            center = kmeans.cluster_centers_[cluster_idx]
            top_keyword_indices = center.argsort()[::-1][:5]
            top_keywords = [feature_names[i] for i in top_keyword_indices if i < len(feature_names)]
            sample_names = [d["name"] for d in cluster_docs]

            # Try naming with Ollama if ready
            ollama_names = generate_cluster_name_with_ollama(top_keywords, sample_names, endpoint, model) if ollama_ready else None
            if ollama_names:
                category = ollama_names["category"]
                subcategory = ollama_names["subcategory"]
                confidence = 0.88
            else:
                # Offline naming fallback using top TF-IDF keywords
                if top_keywords:
                    category = top_keywords[0].title()
                    subcategory = top_keywords[1].title() if len(top_keywords) > 1 else "General"
                else:
                    ext = os.path.splitext(sample_names[0])[1].lstrip(".").upper()
                    category = f"Group {cluster_idx + 1}"
                    subcategory = ext or "General"
                confidence = 0.72

            results.append({
                "category": category,
                "subcategory": subcategory,
                "confidence": confidence,
                "top_keywords": top_keywords,
                "files": cluster_docs
            })

        return results

    except Exception as e:
        logger.warning(f"TF-IDF clustering error, using extension grouping: {e}")
        # Group by file extension as fallback
        ext_groups: Dict[str, List[Dict[str, Any]]] = {}
        for doc in documents:
            ext = os.path.splitext(doc["name"])[1].lower() or ".other"
            ext_groups.setdefault(ext, []).append(doc)

        results = []
        for ext, group in ext_groups.items():
            clean_ext = ext.lstrip(".").upper()
            results.append({
                "category": f"{clean_ext} Files",
                "subcategory": "General",
                "confidence": 0.65,
                "top_keywords": [clean_ext],
                "files": group
            })
        return results
