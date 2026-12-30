"""Claim extraction + cross-source validation scoring. No claim without a source."""
import re
from .planner import keywords

def extract_claims(sources, limit=12):
    claims = []
    for idx, s in enumerate(sources):
        text = (s.snippet or "").strip()
        sentences = re.split(r"(?<=[.!؟])\s+", text)
        for sent in sentences:
            sent = sent.strip()
            if len(sent) < 40: continue
            claims.append({"text": sent[:400], "source_index": idx,
                           "source_url": s.url, "publisher": s.publisher,
                           "has_number": bool(re.search(r"\d", sent))})
            break  # one lead claim per source keeps cards readable
    return claims[:limit]

def _tokens(text):
    return set(w.lower() for w in keywords(text, limit=30))

def validate_claims(claims, sources):
    """Support = other sources sharing >=3 content tokens with the claim."""
    src_tokens = [_tokens((s.title + " " + s.snippet)) for s in sources]
    for c in claims:
        ct = _tokens(c["text"])
        support = []
        for i, st in enumerate(src_tokens):
            if i == c["source_index"]: continue
            overlap = len(ct & st)
            if overlap >= 3:
                support.append({"source_index": i, "url": sources[i].url,
                                "publisher": sources[i].publisher, "overlap": overlap})
        c["support"] = support
        c["support_count"] = len(support)
        base = 0.45 + 0.15 * min(len(support), 3)
        if sources[c["source_index"]].kind == "scholarly": base += 0.1
        if c["has_number"] and not support: base -= 0.1
        c["confidence"] = round(max(0.05, min(0.95, base)), 2)
        c["verdict"] = ("corroborated" if len(support) >= 2 else
                        "single_source" if not support else "partially_supported")
    return claims

def overall_confidence(claims, sources):
    if not claims or not sources: return 0.0
    avg = sum(c["confidence"] for c in claims) / len(claims)
    diversity = min(len({s.publisher for s in sources}) / 4, 1.0)
    return round(min(0.95, avg * 0.7 + diversity * 0.3), 2)
