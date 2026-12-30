"""Deep analysis: credibility, contradictions, timeline, entities, graph, calibration."""
import re, math, time
from collections import Counter, defaultdict
from .planner import keywords

PUBLISHER_TRUST = {"Wikipedia":0.75,"Crossref":0.85,"OpenAlex":0.85,"arXiv":0.8,
 "Semantic Scholar":0.85,"GitHub":0.55,"DuckDuckGo":0.5,"GLEIF":0.9,
 "Wikidata":0.7,"SEC EDGAR":0.9,"Internet Archive":0.65,"Common Crawl":0.5}
KIND_TRUST = {"scholarly":0.9,"preprint":0.78,"encyclopedia":0.75,"code_repository":0.6,
 "instant_answer":0.55,"related_topic":0.45,"web_result":0.55,"archive_item":0.6,
 "crawl_record":0.4,"company_record":0.8}
def credibility(source):
    """0..1 heuristic: publisher, kind, recency, authors, DOI, snippet depth. Labelled heuristic."""
    s = source if isinstance(source, dict) else source.to_dict()
    score = 0.35*PUBLISHER_TRUST.get(s.get("publisher",""), 0.5) + 0.35*KIND_TRUST.get(s.get("kind",""), 0.5)
    year = None
    m = re.search(r"(19|20)\d{2}", s.get("date","") or "")
    if m:
        year = int(m.group(0)); age = max(0, time.gmtime().tm_year - year)
        score += 0.12 * math.exp(-age/8)
    if s.get("authors"): score += 0.06
    if "doi.org" in (s.get("url") or ""): score += 0.06
    if len(s.get("snippet") or "") > 250: score += 0.06
    score = round(max(0.05, min(0.98, score)), 3)
    band = "high" if score>=0.75 else "medium" if score>=0.55 else "low"
    return {"score": score, "band": band, "year": year,
            "basis": "publisher+kind+recency+authors+doi+depth (heuristic)"}
NEG = re.compile(r"\b(not|no|never|none|fails?|cannot|doesn't|isn't|aren't|without)\b|"
                 r"\b(لا|لم|لن|ليس|ليست|غير|بدون|يفشل|مستحيل)\b", re.I)
def _nums(t): return [float(x.replace(",","")) for x in re.findall(r"\d[\d,]*\.?\d*", t or "")]
def _tok(t): return set(w.lower() for w in keywords(t, limit=40))
def detect_contradictions(claims, sources):
    """Pairs of claims on same topic with opposite polarity or conflicting numbers."""
    out = []
    for i in range(len(claims)):
        for j in range(i+1, len(claims)):
            a, b = claims[i], claims[j]
            if a.get("source_index") == b.get("source_index"): continue
            overlap = len(_tok(a["text"]) & _tok(b["text"]))
            if overlap < 3: continue
            reasons = []
            if bool(NEG.search(a["text"])) != bool(NEG.search(b["text"])):
                reasons.append("opposite_polarity")
            na, nb = _nums(a["text"]), _nums(b["text"])
            if na and nb and not set(na) & set(nb):
                # conflict only if magnitudes comparable (same order-ish)
                if any(0.2 <= x/y <= 5 for x in na for y in nb if y):
                    reasons.append("conflicting_numbers")
            if reasons:
                out.append({"claim_a": i, "claim_b": j, "overlap_tokens": overlap,
                            "reasons": reasons,
                            "source_a": a.get("source_url",""), "source_b": b.get("source_url",""),
                            "severity": "high" if len(reasons)>1 else "medium"})
    return out
DATE_RE = re.compile(r"\b((?:19|20)\d{2})(?:-(\d{1,2}))?(?:-(\d{1,2}))?\b")
def extract_timeline(sources, claims):
    events = []
    for s in sources:
        sd = s if isinstance(s, dict) else s.to_dict()
        m = DATE_RE.search(sd.get("date","") or "")
        if m:
            events.append({"date": sd["date"][:10], "year": int(m.group(1)),
                           "event": sd["title"][:160], "url": sd["url"],
                           "publisher": sd["publisher"], "kind": "publication"})
        for mm in DATE_RE.finditer(sd.get("snippet","") or ""):
            y = int(mm.group(1))
            if 1900 <= y <= time.gmtime().tm_year+1:
                ctx = (sd["snippet"][max(0,mm.start()-70):mm.end()+70]).strip()
                events.append({"date": mm.group(0), "year": y, "event": ctx[:180],
                               "url": sd["url"], "publisher": sd["publisher"], "kind": "mentioned"})
    seen, uniq = set(), []
    for e in sorted(events, key=lambda x:(x["year"], x["date"])):
        k = (e["date"], e["event"][:60])
        if k not in seen: seen.add(k); uniq.append(e)
    return uniq[:30]
ORG_SUFFIX = r"(?:University|Institute|Labs?|AI|Inc\.?|Corp\.?|Foundation|جامعة|معهد|مؤسسة|شركة)"
def extract_entities(sources, limit=25):
    counts, kinds, contexts = Counter(), {}, defaultdict(set)
    for s in sources:
        sd = s if isinstance(s, dict) else s.to_dict()
        text = sd["title"] + ". " + (sd.get("snippet") or "")
        for m in re.finditer(r"\b([A-Z][a-zA-Z0-9&.-]+(?:\s+[A-Z][a-zA-Z0-9&.-]+){0,3})\b", text):
            name = m.group(1).strip(" .")
            if len(name) < 3 or name.lower() in ("the","this","that"): continue
            counts[name] += 1; contexts[name].add(sd["url"])
            kinds[name] = "organization" if re.search(ORG_SUFFIX, name) else "concept_or_name"
        for m in re.finditer(r"[\"«]([^\"»]{3,50})[\"»]", text):
            counts[m.group(1)] += 1; contexts[m.group(1)].add(sd["url"]); kinds[m.group(1)] = "quoted_term"
        for a in (sd.get("authors") or "").split(","):
            a = a.strip()
            if len(a) > 3: counts[a] += 1; contexts[a].add(sd["url"]); kinds[a] = "person"
    return [{"name": n, "mentions": c, "kind": kinds.get(n,"concept_or_name"),
             "sources": sorted(contexts[n])[:5]}
            for n, c in counts.most_common(limit)]
def build_graph(question, sources, claims, entities, contradictions):
    """Multi-hop research graph: question -> subtopics/entities -> sources -> claims."""
    nodes, edges, seen = [], [], set()
    def node(nid, label, kind, **kw):
        if nid not in seen:
            seen.add(nid); nodes.append({"id": nid, "label": label[:90], "kind": kind, **kw})
    def edge(a, b, rel): edges.append({"from": a, "to": b, "relation": rel})
    node("q", question, "question")
    for i, e in enumerate(entities[:12]):
        node(f"e{i}", e["name"], "entity", mentions=e["mentions"])
        edge("q", f"e{i}", "mentions")
    for i, s in enumerate(sources):
        sd = s if isinstance(s, dict) else s.to_dict()
        node(f"s{i}", sd["title"], "source", publisher=sd["publisher"], url=sd["url"])
        edge("q", f"s{i}", "researched_in")
        for j, e in enumerate(entities[:12]):
            if sd["url"] in e["sources"]: edge(f"e{j}", f"s{i}", "appears_in")
    for i, c in enumerate(claims):
        node(f"c{i}", c["text"], "claim", verdict=c.get("verdict",""), confidence=c.get("confidence",0))
        edge(f"s{c.get('source_index',0)}", f"c{i}", "states")
    for k in contradictions:
        edge(f"c{k['claim_a']}", f"c{k['claim_b']}", "contradicts")
    return {"nodes": nodes, "edges": edges,
            "stats": {"nodes": len(nodes), "edges": len(edges),
                      "contradictions": len(contradictions)}}
def calibrate(raw_confidence, claims, contradictions, sources):
    """Shrink heuristic confidence toward 0.5 when evidence is thin/contradicted.
    Returns calibrated value + explanation (honest: not empirical calibration)."""
    if not claims: return {"raw": raw_confidence, "calibrated": 0.0, "evidence_strength": 0.0, "contradiction_penalty": 0.0, "method": "no evidence -> zero confidence"}
    n = len(claims); pubs = len({(s if isinstance(s,dict) else s.to_dict())["publisher"] for s in sources})
    strength = min(1.0, 0.25 + 0.12*n + 0.1*pubs)
    penalty = min(0.25, 0.06*len(contradictions))
    calibrated = 0.5 + (raw_confidence - 0.5) * strength - penalty
    calibrated = round(max(0.02, min(0.97, calibrated)), 3)
    return {"raw": raw_confidence, "calibrated": calibrated,
            "evidence_strength": round(strength,3), "contradiction_penalty": round(penalty,3),
            "method": "shrinkage by evidence volume/diversity minus contradiction penalty; "
                      "heuristic, not empirically calibrated on labelled outcomes"}
def factcheck_verdict(claim_text, claims, contradictions):
    """Supported / refuted-leaning / insufficient from fetched evidence only."""
    ct = _tok(claim_text)
    scored = []
    for c in claims:
        ov = len(ct & _tok(c["text"]))
        if ov >= 2:
            scored.append((ov, bool(NEG.search(c["text"])) == bool(NEG.search(claim_text)), c))
    support = [s for s in scored if s[1]]; oppose = [s for s in scored if not s[1]]
    if not scored:
        verdict, conf = "insufficient_evidence", 0.1
    elif len(support) >= 2 and len(support) > len(oppose):
        verdict, conf = "supported", min(0.9, 0.55 + 0.1*len(support))
    elif len(oppose) > len(support):
        verdict, conf = "contradicted_by_sources", min(0.85, 0.5 + 0.1*len(oppose))
    else:
        verdict, conf = "mixed_evidence", 0.45
    return {"claim": claim_text, "verdict": verdict, "confidence": round(conf,2),
            "supporting": [{"text": s[2]["text"], "url": s[2].get("source_url","")} for s in support[:5]],
            "opposing": [{"text": s[2]["text"], "url": s[2].get("source_url","")} for s in oppose[:5]],
            "note": "Verdict from fetched public sources only; not a guarantee of truth."}
