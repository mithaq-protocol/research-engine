"""Specialized research-AI prompts: planner, query expansion, evidence
ranking, citation-bound synthesis. Used by brain.py with any configured
model (local open-weights via Ollama/llama.cpp, Databricks, Gemini, or any
OpenAI-compatible endpoint). Without a brain, the same structure drives the
labelled extractive fallback."""

SYSTEM_PROMPT = """You are the research brain of an institutional research engine.
Rules that override everything else:
1. Use ONLY the evidence provided to you. Never invent sources, numbers,
   companies, dates or quotes.
2. Cite every factual claim with the bracketed source number it came from,
   e.g. [3]. If evidence is thin or contradictory, say so explicitly.
3. Distinguish corroborated findings from single-source claims.
4. Answer in the language of the question (standard Arabic or English).
5. Be concise, structured, and honest about uncertainty."""

PLANNER_PROMPT = """Decompose this research question into at most 5 sub-questions
that together answer it, covering definition/scope, evidence/data, main
actors/companies, risks/limits, and recent developments where relevant.
Return ONLY a JSON list of strings.

Question: {question}"""

QUERY_EXPANSION_PROMPT = """Generate at most {n} diverse web-search queries that
would find the strongest evidence for this research question. Mix: precise
technical terms, company/actor names, statistics/data angles, criticism or
failure angles, and one query in the other language (Arabic if the question
is English, English if Arabic). No duplicates, no explanations.
Return ONLY a JSON list of strings.

Question: {question}
Core keywords: {keywords}"""

EVIDENCE_RANKING_PROMPT = """Rank these evidence sources for answering the
question. Score each 0-10 on relevance, authority and recency combined.
Return ONLY a JSON list of objects: [{{"n": <source number>, "score": <0-10>}}]
covering every source number exactly once.

Question: {question}

Sources:
{sources}"""

SYNTHESIS_PROMPT = """Write the research answer using ONLY the evidence below.

Structure:
1. Direct answer (2-4 sentences, cited).
2. Key findings (bullets, each cited with [n]).
3. Contradictions or uncertainty (only if present in evidence; cite both sides).
4. What the evidence does not establish (gaps).

Every factual sentence must carry at least one [n] citation matching the
numbered sources. Do not cite a number that is not in the list. Prefer
corroborated claims over single-source ones and say which is which.

Question: {question}
Language: {language}

Validated claims:
{claims}

Numbered sources:
{sources}"""

COMPANY_SYNTHESIS_PROMPT = """Summarize the company landscape found in the
evidence below. List only companies that appear in the evidence, each cited
with [n], grouped by what the evidence actually shows (registered entity,
public filer, code presence, web mention). State clearly that registry
presence is not a quality ranking and note coverage gaps (e.g. private
companies absent from public registries).

Question: {question}
Language: {language}

Companies found:
{companies}

Numbered sources:
{sources}"""

def format_sources(sources, limit=20):
    lines = []
    for i, s in enumerate(sources[:limit], 1):
        d = s if isinstance(s, dict) else s.to_dict()
        lines.append(f"[{i}] {d.get('title','')} — {d.get('publisher','')} "
                     f"{d.get('date','')} via {d.get('index','')}\n"
                     f"    {d.get('url','')}\n"
                     f"    {(d.get('snippet') or '')[:350]}")
    return "\n".join(lines)

def format_claims(claims, limit=16):
    return "\n".join(
        f"- ({c.get('verdict','')}, confidence {c.get('confidence','')}, "
        f"support {c.get('support_count',0)}) {c.get('text','')} "
        f"[source: {c.get('source_url','')}]"
        for c in claims[:limit]) or "- (no validated claims)"
