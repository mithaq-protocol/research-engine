import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["RESEARCH_DB"] = "/tmp/research_test4.db"
if os.path.exists("/tmp/research_test4.db"):
    os.remove("/tmp/research_test4.db")
for var in list(os.environ):
    if var.startswith(("RESEARCH_BRAIN", "OLLAMA", "LLAMACPP")):
        del os.environ[var]
from research_engine import brain, learning, prompts
from research_engine.sources import Source
from research_engine.engine import ResearchEngine
from research_engine.ui import DASHBOARD
from research_engine import __version__

def card(cid="c1", publisher="Crossref", verdict="corroborated",
         strategies=("statistics",)):
    return {"id": cid, "confidence": 0.8, "strategies_used": list(strategies),
            "sources": [{"url": "https://doi.org/10.1/a", "publisher": publisher,
                         "index": "crossref"}],
            "claims": [{"text": "x", "verdict": verdict,
                        "source_url": "https://doi.org/10.1/a"}],
            "contradictions": []}

def test_brand_identity():
    assert __version__ == "4.0.0"
    assert prompts.BRAIN_NAME_AR == "ميثاق للبحث"
    assert "ميثاق للبحث Mithaq Research AI" in prompts.SYSTEM_PROMPT
    st = brain.brain_status()
    assert st["brain"]["open_source_only"] is True
    assert "Qwen" in str(st["brain"]["models"])

def test_learning_records_and_boosts():
    for i in range(3):
        ev = learning.record_card(card(f"c{i}"))
        assert ev["status"] == "ok"
    assert learning.source_boost("Crossref", "crossref") > 1.0
    assert learning.source_boost("Unknown", "bing_rss") == 1.0
    stats = learning.learning_stats()
    assert stats["cards_learned"] >= 3
    assert stats["top_sources"][0]["publisher"] == "Crossref"

def test_feedback_folds_into_memory():
    for i in range(3):
        learning.record_card(card(f"c{i}"))
    before = learning.source_boost("Crossref", "crossref")
    out = learning.record_feedback("c0", 1)
    assert out["known_card"] and out["applied"]["sources"] == 1
    assert learning.source_boost("Crossref", "crossref") >= before
    out = learning.record_feedback("nope", -1)
    assert out["known_card"] is False
    assert learning.learning_stats()["feedback"]["positive"] >= 1

def test_strategy_order_learns():
    for i in range(4):
        learning.record_card(card(f"s{i}", strategies=("criticism",),
                                  verdict="single_source"))
    order, scores = learning.strategy_order()
    assert order[0] == "statistics"  # corroborated yield beats single-source
    assert scores["statistics"] > scores["criticism"]
    queries, event = brain.expand_queries("agent trust",
                                          {"keywords": ["agent", "trust"]}, n=2)
    assert event["strategies_used"][0] == "statistics"
    assert "statistics" in queries[0]

def test_engine_learns_and_brands_card():
    def fake(q, limit=5):
        return [Source("Agent Trust Study", "https://doi.org/10.1/a",
                       "Autonomous agents verify identity and mandates before "
                       "transactions with counterparties in most deployments.",
                       "Crossref", "scholarly", "2026", index="crossref"),
                Source("Agent trust", "https://en.wikipedia.org/wiki/Agent_trust",
                       "Agent trust systems check identity before autonomous "
                       "agents execute transactions with counterparties.",
                       "Wikipedia", "encyclopedia", index="wikipedia")]
    eng = ResearchEngine(fetchers={"crossref": fake})
    d = eng.research("How do autonomous agents establish trust?").to_dict()
    assert d["brain"]["brain"]["name_en"] == "Mithaq Research AI"
    assert d["strategies_used"]
    assert d["learning"]["cards_learned"] >= 1
    steps = [a["step"] for a in d["audit_trail"]]
    assert "brain_source_memory" in steps and "brain_learn" in steps
    html = eng.research("How do autonomous agents establish trust?").to_html()
    assert "ميثاق للبحث" in html and "ring" in html and "#d4af37" in html

def test_dashboard_premium_rtl():
    assert 'dir="rtl"' in DASHBOARD and "ميثاق للبحث" in DASHBOARD
    assert "Mithaq Research AI" in DASHBOARD
    assert "/api/feedback" in DASHBOARD and "/api/brain" in DASHBOARD
    assert "--gold:#d4af37" in DASHBOARD and "viewport" in DASHBOARD
    assert "بلا مزود مغلق" in DASHBOARD

if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t(); print("PASS", t.__name__)
    print(f"{len(tests)}/{len(tests)} v4 tests pass")
