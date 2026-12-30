# ميثاق للبحث Mithaq Research AI v4 — عقل بحثي متخصص مفتوح المصدر

Multi-step research engine demo built for an institutional-intelligence platform:
**plan → fetch live public sources → extract claims → cross-source validation →
structured data card (JSON/HTML) with confidence + full audit trail.**

## Run
```bash
python3 -m research_engine.server        # dashboard + API on :8095 (PORT env)
python3 demo.py "How do autonomous AI agents establish trust before transactions?"
python3 tests/test_engine.py && python3 tests/test_v2.py && python3 tests/test_v3.py && python3 tests/test_brain.py && python3 tests/test_v4.py  # 43 tests
```
No dependencies (Python stdlib only), no API keys.

## Sources (real, public, no-key) — broad parallel search layer
12 indexes queried in parallel (per-index throttling, dedupe by normalized
URL/title, heuristic ranking with provenance):
- Web: DuckDuckGo HTML · Bing RSS · Brave HTML
- Scholarly/encyclopedia/code: Wikipedia · DuckDuckGo Instant · Crossref ·
  OpenAlex · arXiv · Semantic Scholar · GitHub
- Archive/crawl: Internet Archive (full-text/metadata) · Common Crawl CDX
  URL index (domain/coverage lookup — it indexes URLs, not page keywords)
- Company registries (companies mode): GLEIF LEI database · Wikidata SPARQL ·
  SEC EDGAR full-text · GitHub organizations

Every claim cites a real fetched URL. Fetch failures/blocks (e.g. a search
index returning a bot-check page) are recorded in the audit trail — sources
are never invented.

**Honest coverage note:** no search engine live-crawls millions of sites per
query — not Google, not this engine. The indexes above already cover
billions of pages and entities; we query them in parallel and keep the
top-ranked, deduplicated results. Each card reports `search_coverage`
(indexes queried/ok/failed, results found vs kept).

## Features
Broad parallel search across 12 public indexes + 4 company registries ·
**company search mode** (sector + country, Arabic MSA/English, e.g.
«شركات التقنية في ليبيا» / "fintech companies in Egypt") · dedupe + ranking
with per-source provenance (`index`, `score`) · multi-hop research graph
(question→entities→sources→claims, SVG visual) · contradiction detection
(polarity + conflicting numbers) · source credibility scoring · timeline
extraction · entity graph · comparison mode A vs B · fact-check mode ·
confidence calibration (shrinkage, honestly labelled heuristic) · PDF +
Word (.docx, Arabic RTL) export · scheduled topic watchers · API keys
(hashed, usage metering) · SQLite fetch cache · dashboard SVG charts/graph.
Arabic support is standard Arabic (MSA) + English.

## API
- `GET /` dashboard · `GET /health` · `GET /api/brain` (identity + learning) · `GET /api/usage`
- `POST /api/feedback` `{"card_id":"...","vote":1}` — thumbs up/down teaching the brain
- `POST /api/research` `{"question":"...","mode":"auto|research|compare|factcheck|companies","per_source":5,"hops":2}`
  (optional `X-API-Key`; set `RESEARCH_REQUIRE_KEY=1` to enforce)
- `POST /api/keys` `{"name":"..."}` → key shown once
- `POST /api/watchers` `{"topic":"...","interval_hours":24}` · `GET /api/watchers`
  · `POST /api/watchers/run` (runs due watchers) · `POST /api/watchers/<id>/delete`
- `GET /api/cards` · `/api/cards/<id>.json|.html|.pdf|.docx`
  (PDF is Latin/Helvetica; use DOCX/HTML for Arabic)

## Card structure
`id, question, language, plan{subquestions,keywords}, sources[{title,url,snippet,
publisher,kind,date,authors}], claims[{text,verdict,confidence,support[]}],
confidence, summary{mode,label,text}, audit_trail[]`

## «ميثاق للبحث Mithaq Research AI» — the named research brain (v4)

Our own branded, specialized research AI with its own identity/persona
prompts (`research_engine/prompts.py`) and a **self-improving loop**
(`research_engine/learning.py`, SQLite):
- **Source reliability memory** — per publisher/index, corroborated vs
  contradicted claims + user feedback; future ranking applies a bounded
  boost (0.8–1.2), audit-recorded.
- **Query-strategy memory** — which expansion angles (statistics /
  companies / criticism / recent / definition) yielded corroborated
  claims; future expansion orders angles by learned yield.
- **Feedback** — `POST /api/feedback {"card_id","vote":1|-1}` (thumbs in
  the dashboard) folds into both memories. `GET /api/brain` shows the
  identity, active model and learning stats.
Learning re-orders evidence only; it never invents or suppresses sources.

### Open-source only — no proprietary provider
The brain runs **open-weights models (Qwen / DeepSeek)** on open-source
local runtimes. No API key, no cloud account, and proprietary providers
are deliberately not wired in (any other `RESEARCH_BRAIN_PROVIDER` value
falls back to the labelled extractive brain).

Ollama:
```bash
ollama pull qwen3:8b          # or deepseek-r1:8b, qwen3:14b on bigger RAM
ollama serve                  # http://127.0.0.1:11434
RESEARCH_BRAIN_PROVIDER=ollama OLLAMA_MODEL=qwen3:8b \
  python3 -m research_engine.server
```
llama.cpp:
```bash
llama-server -m qwen3-14b-q4_k_m.gguf --port 8080
RESEARCH_BRAIN_PROVIDER=llamacpp LLAMACPP_URL=http://127.0.0.1:8080 \
  python3 -m research_engine.server
```
Check each model's license for your use. `GET /health` and `GET /api/brain`
report the active model (never keys — there are none).

### No local model configured
The same branded brain runs extractive synthesis: direct answer + key
findings from validated claims with [n] citations, contradictions and
gaps, labelled `mode: "extractive"`. Nothing is invented. The learning
loop still runs in extractive mode.

### Premium design (v4)
Material 3 dark emerald + gold dashboard, Arabic RTL, mobile-first:
brand mark, mode chips, brain learning stats, confidence ring, beautiful
claim/source cards, feedback buttons. HTML card export shares the design.

## Honesty
Confidence is a heuristic cross-source validation score, not a guarantee of truth.
Demo scope: foundation layer — dashboards, financial simulation and decision
engines are later phases, exactly as the job describes.

---

## Proposal text for the Upwork job ($1,000 — AI Agent Developer for Research Engine)

Hi — I built a working demo of exactly this engine so you can judge the
architecture, not promises.

**What it does today:** decomposes a question into sub-questions, searches in
parallel across 12 public indexes (DuckDuckGo/Bing/Brave web results,
Wikipedia, Crossref, OpenAlex, arXiv, Semantic Scholar, GitHub, Internet
Archive, Common Crawl — no keys needed) plus company registries (GLEIF,
Wikidata, SEC EDGAR) in company-search mode, dedupes and ranks results,
extracts claims, cross-validates each claim against the other sources, scores
confidence, and emits a structured data card (JSON + HTML) with citations and a
full audit trail of every fetch — including failures, which are recorded, never
hidden. Arabic/English dashboard + REST API, Python stdlib, zero dependencies,
tested.

**Architecture for your platform:** planner → source adapters (pluggable: add
your institutional feeds/APIs behind the same interface) → claim extraction →
validation scoring → card store (SQLite now, Postgres-ready) → API. An LLM
summarization hook is already wired via environment config.

**Phase plan within your scope:** (1) harden adapters + add your priority
sources, (2) deeper claim validation (entailment checks, contradiction flags),
(3) card schema tailored to your institutional model + export formats.
Dashboards/simulations stay out of scope as you specified.

Happy to walk through the demo live and adapt the card schema to your data model.
— Mohammed (Mithaq — trust infrastructure for the agent economy;
live proof: mithaq-protocol.netlify.app · mithaq-verify.onrender.com)
