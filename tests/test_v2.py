import io, json, os, sys, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["RESEARCH_DB"] = "/tmp/research_test.db"
from research_engine.planner import detect_intent, split_comparison
from research_engine.analysis import (credibility, detect_contradictions, extract_timeline,
    extract_entities, build_graph, calibrate, factcheck_verdict)
from research_engine.sources import Source, fetch_arxiv, fetch_semantic_scholar, fetch_github
from research_engine.exporters import to_pdf, to_docx
from research_engine.visuals import card_svg_charts, graph_svg
from research_engine import cache as cachemod
from research_engine.engine import ResearchEngine

def srcs():
    return [Source("Agent Trust Institute study","https://doi.org/10.1/a",
        "In 2025 the Agent Trust Institute found 80 percent of autonomous agents "
        "verify identity and mandates before transactions with counterparties.",
        "Crossref","scholarly","2025-03-01","A B"),
        Source("Agent trust limits","https://en.wikipedia.org/wiki/Agent_trust",
        "Autonomous agents do not verify identity and mandates before transactions; "
        "only 20 percent check counterparties, updated in 2026.",
        "Wikipedia","encyclopedia","2026-01-01","")]
def claims():
    return [{"text":srcs()[0].snippet,"source_index":0,"source_url":"https://doi.org/10.1/a",
             "verdict":"corroborated","confidence":0.8,"support_count":1},
            {"text":srcs()[1].snippet,"source_index":1,"source_url":"https://en.wikipedia.org/wiki/Agent_trust",
             "verdict":"partially_supported","confidence":0.6,"support_count":1}]

def test_intent_msa():
    assert detect_intent("هل صحيح أن الوكلاء آمنون؟") == "factcheck"
    assert detect_intent("شركات التقنية في ليبيا") == "companies"
def test_split_comparison():
    assert split_comparison("الفرق بين ميثاق و OKX") == ("ميثاق","OKX")
    assert split_comparison("Qwen vs DeepSeek") == ("Qwen","DeepSeek")
    assert split_comparison("just a question") is None
def test_credibility_order():
    assert credibility(srcs()[0])["score"] > credibility(
        Source("x","https://x","short","DuckDuckGo","related_topic"))["score"]
def test_contradictions():
    k = detect_contradictions(claims(), srcs())
    assert k and "opposite_polarity" in k[0]["reasons"]
def test_timeline_entities_graph():
    tl = extract_timeline(srcs(), claims()); assert tl and tl[0]["year"] <= tl[-1]["year"]
    ents = extract_entities(srcs()); assert any("Agent Trust" in e["name"] for e in ents)
    g = build_graph("q?", srcs(), claims(), ents, detect_contradictions(claims(), srcs()))
    assert g["stats"]["nodes"] > 3 and any(e["relation"]=="contradicts" for e in g["edges"])
    assert "<svg" in graph_svg(g)
def test_calibration_shrinks():
    c = calibrate(0.9, claims()[:1], [{"x":1}], srcs()[:1])
    assert 0 < c["calibrated"] < 0.9
    assert calibrate(0.0, [], [], [])["calibrated"] == 0.0
def test_factcheck():
    v = factcheck_verdict("Autonomous agents verify identity and mandates before transactions",
                          claims(), [])
    assert v["verdict"] in ("supported","mixed_evidence","contradicted_by_sources")
    assert factcheck_verdict("Unrelated zebra topic entirely", claims(), [])["verdict"] == "insufficient_evidence"
def test_new_source_parsers():
    atom = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Paper T</title>'
            '<id>https://arxiv.org/abs/1</id><summary>Abstract here.</summary>'
            '<published>2026-01-02T00:00:00Z</published>'
            '<author><name>Jane Doe</name></author></entry></feed>')
    a = fetch_arxiv("x", getter=lambda u: atom)
    assert a[0].publisher == "arXiv" and a[0].authors == "Jane Doe"
    s = fetch_semantic_scholar("x", getter=lambda u: {"data":[{"title":"P","abstract":"Abs",
        "year":2026,"authors":[{"name":"J D"}],"externalIds":{"DOI":"10.1/z"},"url":"https://s"}]})
    assert s[0].url == "https://doi.org/10.1/z"
    g = fetch_github("x", getter=lambda u: {"items":[{"full_name":"a/b","html_url":"https://github.com/a/b",
        "description":"tool","stargazers_count":5,"language":"Python","pushed_at":"2026-01-01T00:00:00Z",
        "owner":{"login":"a"}}]})
    assert g[0].kind == "code_repository"
def test_exporters():
    card = {"question":"Q?","language":"ar","confidence":0.7,"created_at":"2026-01-01",
            "summary":{"text":"ملخص","label":"mock"},"claims":claims(),
            "sources":[s.to_dict() for s in srcs()],"contradictions":[],"timeline":[],
            "honesty":"honest"}
    pdf = to_pdf(card); assert pdf.startswith(b"%PDF") and b"%%EOF" in pdf
    docx = to_docx(card)
    z = zipfile.ZipFile(io.BytesIO(docx))
    assert "ملخص" in z.read("word/document.xml").decode()
def test_cache_keys_watchers():
    if os.path.exists("/tmp/research_test.db"): os.remove("/tmp/research_test.db")
    cachemod.cache_put("k1", [{"a":1}]); assert cachemod.cache_get("k1") == [{"a":1}]
    key = cachemod.create_api_key("tester")
    assert cachemod.check_api_key(key)["calls"] == 1
    assert cachemod.check_api_key("wrong") is None
    w = cachemod.add_watcher("agent trust", 1)
    assert cachemod.due_watchers() and cachemod.delete_watcher(w["id"])
def test_engine_modes_and_graph():
    def wiki(q, lang="en", limit=3): return srcs()[1:]
    def cross(q, limit=3): return srcs()[:1]
    eng = ResearchEngine(fetchers={"wikipedia": wiki, "crossref": cross})
    d = eng.research("ما أهمية ثقة الوكلاء قبل الصفقات؟").to_dict()
    assert d["graph"]["stats"]["nodes"] > 2 and d["entities"] and "calibration" in d
    assert d["sources"][0]["credibility"]["score"] > 0
    assert "<svg" in card_svg_charts(d)
    c = eng.research("Agent trust vs mandates", mode="compare").to_dict()
    assert c["mode"] == "compare" and "comparison" in c
    f = eng.research("هل صحيح أن الوكلاء يتحققون من الهوية؟", mode="factcheck").to_dict()
    assert "factcheck" in f and f["factcheck"]["verdict"]
if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests: t(); print("PASS", t.__name__)
    print(f"{len(tests)}/{len(tests)} v2 tests pass")
