import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
for var in list(os.environ):
    if var.startswith(("RESEARCH_BRAIN", "OLLAMA", "LLAMACPP", "DATABRICKS",
                       "GEMINI", "OPENAI")):
        del os.environ[var]
from research_engine import brain
from research_engine.sources import Source
from research_engine import prompts

def srcs():
    return [Source("Agent Trust Study", "https://doi.org/10.1/a",
                   "Autonomous agents verify identity and mandates before "
                   "transactions with counterparties in most deployments.",
                   "Crossref", "scholarly", "2026", index="crossref"),
            Source("Agent trust", "https://en.wikipedia.org/wiki/Agent_trust",
                   "Agent trust systems check identity before autonomous agents "
                   "execute transactions.", "Wikipedia", "encyclopedia",
                   index="wikipedia")]
def claims():
    return [{"text": srcs()[0].snippet, "source_index": 0,
             "source_url": "https://doi.org/10.1/a", "verdict": "corroborated",
             "confidence": 0.85, "support_count": 1}]

def set_env(**kw):
    for var in list(os.environ):
        if var.startswith(("RESEARCH_BRAIN", "OLLAMA", "LLAMACPP", "DATABRICKS",
                           "GEMINI", "OPENAI")):
            del os.environ[var]
    os.environ.update(kw)

def test_no_brain_extractive_labelled():
    set_env()
    assert brain.brain_status()["mode"] == "extractive"
    out = brain.synthesize("How do agents establish trust?", claims(), srcs(), [])
    assert out["mode"] == "extractive" and "[1]" in out["text"]
    assert "no language model" in out["text"]
    queries, event = brain.expand_queries("agent trust", {"keywords": ["agent", "trust"]})
    assert queries and event["fallback"] == "heuristic"

def test_ollama_local_no_key():
    set_env(RESEARCH_BRAIN_PROVIDER="ollama", OLLAMA_MODEL="qwen3:8b")
    cfg = brain.brain_config()
    assert cfg["url"] == "http://127.0.0.1:11434/api/chat" and cfg["key"] == ""
    seen = {}
    def transport(url, headers, payload, timeout):
        seen.update(url=url, payload=payload, headers=headers)
        return {"message": {"content": "Agents verify identity first [1]."}}
    out = brain.synthesize("How do agents establish trust?", claims(), srcs(), [],
                           transport=transport)
    assert out["mode"] == "llm" and out["provider"] == "ollama"
    assert out["citation_check"]["ok"]
    assert seen["payload"]["model"] == "qwen3:8b"
    assert "Authorization" not in seen["headers"]
    assert brain.brain_status()["local_open_weights"] is True

def test_llamacpp_openai_compatible():
    set_env(RESEARCH_BRAIN_PROVIDER="llamacpp",
            LLAMACPP_URL="http://127.0.0.1:8080", LLAMACPP_MODEL="qwen3-14b-q4")
    cfg = brain.brain_config()
    assert cfg["url"].endswith("/v1/chat/completions") and cfg["key"] == ""
    def transport(url, headers, payload, timeout):
        return {"choices": [{"message": {"content": "Trust is verified [2]."}}]}
    out = brain.synthesize("q?", claims(), srcs(), [], transport=transport)
    assert out["mode"] == "llm" and out["provider"] == "llamacpp"

def test_databricks_and_gemini_config():
    set_env(DATABRICKS_HOST="ws.databricks.com", DATABRICKS_TOKEN="tok",
            DATABRICKS_MODEL="databricks-qwen3-next-80b-a3b-instruct")
    cfg = brain.brain_config()
    assert cfg["provider"] == "databricks"
    assert cfg["url"] == ("https://ws.databricks.com/ai-gateway/mlflow/v1"
                          "/chat/completions")
    assert cfg["model"] == "system.ai.qwen3-next-80b-a3b-instruct"
    set_env(GEMINI_API_KEY="k")
    cfg = brain.brain_config()
    assert cfg["provider"] == "gemini" and "generateContent" in cfg["url"]
    seen = {}
    def transport(url, headers, payload, timeout):
        seen.update(headers=headers)
        return {"candidates": [{"content": {"parts": [{"text": "Answer [1]."}]}}]}
    out = brain.synthesize("q?", claims(), srcs(), [], transport=transport)
    assert out["mode"] == "llm" and seen["headers"]["x-goog-api-key"] == "k"

def test_bad_citations_fall_back():
    set_env(RESEARCH_BRAIN_PROVIDER="ollama")
    def transport(url, headers, payload, timeout):
        return {"message": {"content": "Invented answer with fake cite [99]."}}
    out = brain.synthesize("q?", claims(), srcs(), [], transport=transport)
    assert out["mode"] == "extractive" and "brain_error" in out
    def boom(url, headers, payload, timeout):
        raise ConnectionError("down")
    out = brain.synthesize("q?", claims(), srcs(), [], transport=boom)
    assert out["mode"] == "extractive"

def test_expand_and_rank_with_brain():
    set_env(RESEARCH_BRAIN_PROVIDER="ollama", OLLAMA_MODEL="deepseek-r1:8b")
    def transport(url, headers, payload, timeout):
        prompt = payload["messages"][-1]["content"]
        if "search queries" in prompt:
            return {"message": {"content": '["agent trust statistics", "شركات ثقة الوكلاء"]'}}
        return {"message": {"content": '[{"n": 1, "score": 9}, {"n": 2, "score": 4}]'}}
    queries, event = brain.expand_queries("agent trust", {"keywords": ["agent"]},
                                          transport=transport)
    assert len(queries) == 2 and event["status"] == "ok"
    sources = srcs()
    for s in sources:
        s.score = 0.5
    event = brain.rank_evidence("agent trust", sources, transport=transport)
    assert event["status"] == "ok" and sources[0].score > sources[1].score

def test_prompts_citation_bound():
    assert "[n]" in prompts.SYNTHESIS_PROMPT
    assert "ONLY the evidence" in prompts.SYSTEM_PROMPT
    formatted = prompts.format_sources(srcs())
    assert formatted.startswith("[1]") and "[2]" in formatted
    set_env()

if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t(); print("PASS", t.__name__)
    print(f"{len(tests)}/{len(tests)} brain tests pass")
