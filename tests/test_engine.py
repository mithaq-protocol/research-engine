import json, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from research_engine.planner import plan, is_arabic
from research_engine.sources import Source, fetch_wikipedia, fetch_crossref
from research_engine.validation import extract_claims, validate_claims, overall_confidence
from research_engine.engine import ResearchEngine

def fake_fetchers():
    def wiki(q, lang="en", limit=3):
        return [Source("Agent trust", "https://en.wikipedia.org/wiki/Agent_trust",
                       "Agent trust systems verify identity and mandates before autonomous "
                       "agents execute transactions with counterparties.", "Wikipedia", "encyclopedia")]
    def cross(q, limit=3):
        return [Source("Trust in autonomous agents", "https://doi.org/10.1/x",
                       "Autonomous agents need identity verification and mandates before "
                       "executing transactions, studies of agent trust show.", "Journal", "scholarly", "2026")]
    def ddg(q, limit=3): raise RuntimeError("down")
    return {"wikipedia": wiki, "crossref": cross, "duckduckgo": ddg}

def test_plan_en():
    p = plan("How do autonomous agents verify trust before transactions?")
    assert p["language"] == "en" and len(p["subquestions"]) == 4 and p["keywords"]
def test_plan_ar():
    p = plan("كيف تتحقق الوكلاء المستقلة من الثقة قبل الصفقات؟")
    assert p["language"] == "ar" and is_arabic(p["subquestions"][0]["text"])
def test_wikipedia_parser():
    getter = lambda url: {"query": {"search": [{"title": "Trust", "snippet": "a <b>trust</b> text",
                                                 "timestamp": "2026-01-01T00:00:00Z"}]}}
    s = fetch_wikipedia("trust", getter=getter)
    assert s[0].url.endswith("/wiki/Trust") and "<b>" not in s[0].snippet
def test_crossref_parser():
    getter = lambda url: {"message": {"items": [{"title": ["Paper"], "URL": "https://doi.org/10.1/y",
        "abstract": "<jats:p>Findings here.</jats:p>", "published": {"date-parts": [[2026, 5]]},
        "author": [{"given": "A", "family": "B"}], "container-title": ["J"]}]}}
    s = fetch_crossref("x", getter=getter)
    assert s[0].date == "2026-5" and s[0].authors == "A B" and "jats" not in s[0].snippet
def test_claims_validation():
    srcs = [Source("A", "https://a", "Agents verify identity and mandates before transactions "
                   "with unknown counterparties every day.", "P1", "encyclopedia"),
            Source("B", "https://b", "Identity and mandates verification protects agents "
                   "during transactions with counterparties.", "P2", "scholarly")]
    claims = validate_claims(extract_claims(srcs), srcs)
    assert claims and claims[0]["support_count"] >= 1 and claims[0]["confidence"] > 0.5
    assert 0 < overall_confidence(claims, srcs) <= 0.95
def test_engine_card_and_audit():
    card = ResearchEngine(fetchers=fake_fetchers()).research(
        "How do autonomous agents verify trust before transactions?")
    d = json.loads(card.to_json())
    assert d["sources"] and d["claims"] and d["confidence"] > 0
    assert any(a.get("status") == "error" for a in d["audit_trail"])  # failure recorded honestly
    assert d["summary"]["mode"] == "extractive"  # honest, no brain configured
    assert "wikipedia.org" in card.to_html()
def test_short_question_rejected():
    try:
        ResearchEngine(fetchers=fake_fetchers()).research("hi"); assert False
    except ValueError: pass
def test_no_sources_honest_zero():
    def empty(q, *a): return []
    card = ResearchEngine(fetchers={"wikipedia": empty}).research("A question with no sources at all?")
    assert card.sources == [] and card.confidence == 0.0 and card.claims == []

if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests: t(); print("PASS", t.__name__)
    print(f"{len(tests)}/{len(tests)} tests pass")
