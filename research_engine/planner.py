"""Research planner: decomposes a question into sub-questions and search queries."""
import re

STOP = set("the a an and or of to in for on is are was were what how why when where who which "
           "في من إلى على ما هو هي كيف لماذا متى أين من الذي التي هذا هذه هل".split())

def is_arabic(text): return bool(re.search(r"[\u0600-\u06FF]", text or ""))

def keywords(question, limit=8):
    words = re.findall(r"[A-Za-z0-9\u0600-\u06FF][A-Za-z0-9\u0600-\u06FF\-']+", question or "")
    seen, out = set(), []
    for w in words:
        lw = w.lower()
        if lw in STOP or lw in seen or len(w) < 3: continue
        seen.add(lw); out.append(w)
        if len(out) >= limit: break
    return out

def plan(question):
    """Return dict: language, keywords, subquestions[{id,text,queries}], steps."""
    q = (question or "").strip()
    ar = is_arabic(q)
    kw = keywords(q)
    core = " ".join(kw[:5]) or q
    if ar:
        subs = [
            ("تعريف ونطاق", f"ما تعريف {core} وما نطاقه؟"),
            ("أدلة وبيانات", f"ما أحدث الأدلة والبيانات عن {core}؟"),
            ("أطراف وسياق", f"من الأطراف الرئيسية وما السياق المؤسسي حول {core}؟"),
            ("مخاطر وقيود", f"ما المخاطر والقيود والخلافات حول {core}؟"),
        ]
        queries = [q, core, core + " دراسة", core + " تقرير"]
    else:
        subs = [
            ("Definition & scope", f"What is {core} and what is its scope?"),
            ("Evidence & data", f"What is the latest evidence and data on {core}?"),
            ("Actors & context", f"Who are the main actors and institutional context for {core}?"),
            ("Risks & limits", f"What are the risks, limitations and disagreements about {core}?"),
        ]
        queries = [q, core, core + " study", core + " report"]
    subquestions = []
    for i, (title, text) in enumerate(subs, 1):
        subquestions.append({"id": f"sq{i}", "title": title, "text": text,
                             "queries": [queries[0], queries[min(i, len(queries)-1)]]})
    return {"language": "ar" if ar else "en", "keywords": kw, "core": core,
            "subquestions": subquestions,
            "steps": ["plan", "fetch_sources", "extract_claims", "cross_validate",
                      "score_confidence", "build_card"]}

INTENTS = [
    ("comparison", r"مقارنة|الفرق بين|vs\.?|versus|compare|difference between"),
    ("factcheck", r"هل صحيح|صحيح أن|تحقق من ادعاء|fact.?check|is it true|verify.*claim"),
    ("companies", r"شركات|شركة في|companies|company in|find companies"),
    ("timeline", r"متى|تاريخ|تسلسل زمني|timeline|history|when did"),
    ("howto", r"كيف|طريقة|خطوات|how to|steps"),
    ("why", r"لماذا|why"),
    ("definition", r"ما هو|ما هي|تعريف|what is|define"),
]
def detect_intent(text):
    """Intent from standard Arabic (MSA) / English phrasing."""
    t = (text or "").lower()
    for name, pat in INTENTS:
        if re.search(pat, t):
            return name
    return "research"

def split_comparison(text):
    """'A vs B' / 'الفرق بين A و B' / 'compare A and B' -> (A, B) or None."""
    t = (text or "").strip().rstrip("؟?")
    for pat in [r"(.+?)\s+(?:vs\.?|versus|ضد|مقابل)\s+(.+)",
                r"(?:الفرق بين|مقارنة بين|قارن بين)\s+(.+?)\s+و\s+(.+)",
                r"(?:compare|comparison of)\s+(.+?)\s+(?:and|with)\s+(.+)"]:
        m = re.search(pat, t, re.I)
        if m:
            a, b = m.group(1).strip(" ؟?"), m.group(2).strip(" ؟?")
            if len(a) >= 2 and len(b) >= 2:
                return a, b
    return None
