"""
Phase 8 — Optional cross-encoder reranker.

Supports ZeroEntropy zerank-2 (API) or a local reranker via sentence-transformers.
Disabled by default; enabled via config: knowledge.reranker.enabled = true.

This is a stub — wired into unified.py when enabled.
"""
from __future__ import annotations

import os


def rerank(
    query: str,
    documents: list[dict],
    model: str = "zerank-2",
    top_n: int = 10,
) -> list[dict]:
    """
    Rerank a list of {text, source, score} dicts using a cross-encoder.
    Returns the top_n results in new order.
    Falls back to original order if the reranker is unavailable.
    """
    api_key = os.environ.get("ZEROENTROPY_API_KEY")
    if api_key:
        return _zerank(query, documents, model, top_n, api_key)
    return _local_rerank(query, documents, top_n)


def _zerank(
    query: str,
    documents: list[dict],
    model: str,
    top_n: int,
    api_key: str,
) -> list[dict]:
    try:
        import urllib.request, json as _json
        payload = _json.dumps({
            "model": model,
            "query": query,
            "documents": [d.get("text", d.get("snippet", "")) for d in documents],
            "top_n": top_n,
        }).encode()
        req = urllib.request.Request(
            "https://api.zeroentropy.dev/v1/rerank",
            data=payload,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = _json.loads(resp.read())
        ranked = sorted(data.get("results", []), key=lambda x: -x.get("relevance_score", 0))
        return [documents[r["index"]] for r in ranked[:top_n] if r["index"] < len(documents)]
    except Exception:
        return documents[:top_n]


def _local_rerank(query: str, documents: list[dict], top_n: int) -> list[dict]:
    """Local reranker using sentence-transformers cross-encoder (if installed)."""
    try:
        from sentence_transformers import CrossEncoder
        model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
        texts = [d.get("text", d.get("snippet", "")) for d in documents]
        pairs = [(query, t) for t in texts]
        scores = model.predict(pairs)
        ranked = sorted(zip(scores, documents), key=lambda x: -x[0])
        return [d for _, d in ranked[:top_n]]
    except ImportError:
        return documents[:top_n]
