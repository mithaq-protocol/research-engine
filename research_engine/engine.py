"""Orchestrator v4 — «ميثاق للبحث Mithaq Research AI»: plan (MSA Arabic/English) -> broad parallel search across
web + scholarly + archive + company indexes (cached) -> dedupe/rank ->
claims -> contradictions/credibility/timeline/entities/graph -> card.
Modes: research | compare | factcheck | companies (sector/country)."""
import hashlib, html, json, time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from .planner import plan, detect_intent, split_comparison
from .sources import fetch_all, Source, FETCHERS
from .websearch import WEB_FETCHERS, dedupe_sources, rank_sources
from . import companies as compmod
from .validation import extract_claims, validate_claims, overall_confidence
from .brain import summarize, expand_queries, rank_evidence, brain_status
from .analysis import (credibility, detect_contradictions, extract_timeline,
                       extract_entities, build_graph, calibrate, factcheck_verdict)
from . import cache as cachemod
from . import learning

ALL_FETCHERS = {**FETCHERS, **WEB_FETCHERS}
COVERAGE_NOTE = ("No search engine live-crawls millions of sites per query. "
                 "The indexes queried here (web, scholarly, archive, crawl and "
                 "company registries) already cover billions of pages/entities; "
                 "this engine queries them in parallel and keeps the top-ranked, "
                 "deduplicated results with provenance.")

@dataclass
class ResearchCard:
    id: str; question: str; language: str; created_at: str
    plan: dict; sources: list; claims: list; confidence: float
    summary: dict; audit_trail: list = field(default_factory=list)
    mode: str = "research"; extra: dict = field(default_factory=dict)
    def to_dict(self):
        d = {"id": self.id, "question": self.question, "language": self.language,
             "created_at": self.created_at, "mode": self.mode, "plan": self.plan,
             "sources": self.sources, "claims": self.claims,
             "confidence": self.confidence, "summary": self.summary,
             "audit_trail": self.audit_trail,
             "honesty": "All sources are real public URLs fetched live; no source is invented. "
                        "Confidence/credibility/rank are heuristic scores, not guarantees of truth. "
                        + COVERAGE_NOTE}
        d.update(self.extra); return d
    def to_json(self): return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
    def to_html(self):
        from .visuals import card_svg_charts, CARD_CSS
        e = html.escape; d = self.to_dict()
        src = "".join(
            f'<li class="src"><span class="num">{i+1}</span><div>'
            f'<a href="{e(s["url"])}">{e(s["title"])}</a>'
            f'<div class="meta">{e(s["publisher"])} · {e(s.get("date",""))} · '
            f'{e(s.get("index",""))} · rank {s.get("score","")} · credibility '
            f'{(s.get("credibility") or {}).get("score","")}</div>'
            f'<p>{e(s["snippet"][:300])}</p></div></li>'
            for i, s in enumerate(self.sources))
        cl = "".join(
            f'<li class="claim"><p>{e(c["text"])}</p><div class="meta">'
            f'<span class="chip {e(c["verdict"])}">{e(c["verdict"])}</span> '
            f'{c["confidence"]} · support {c["support_count"]} · '
            f'<a href="{e(c["source_url"])}">source</a></div></li>'
            for c in self.claims)
        comp = "".join(f'<li class="claim"><a href="{e(c["url"])}">{e(c["name"])}</a> '
                       f'<div class="meta">via {e(", ".join(c["found_via"]))} · '
                       f'{e(c["detail"][:200])}</div></li>'
                       for c in d.get("companies", []))
        contra = "".join(f'<li>claims {k["claim_a"]+1} vs {k["claim_b"]+1}: '
                         f'{e(", ".join(k["reasons"]))} ({e(k["severity"])})</li>'
                         for k in d.get("contradictions", []))
        tl = "".join(f'<li>{e(t["date"])} — {e(t["event"])}</li>'
                     for t in d.get("timeline", [])[:15])
        cov = d.get("search_coverage", {})
        rtl = 'dir="rtl" lang="ar"' if self.language == "ar" else 'lang="en"'
        pct = round(float(self.confidence or 0) * 100)
        return (f'<!DOCTYPE html><html {rtl}><meta charset="utf-8">'
                f'<meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>ميثاق للبحث — {e(self.question[:60])}</title>'
                f'<style>{CARD_CSS}</style><body><main>'
                f'<header class="brand"><div class="mark">م</div><div>'
                f'<div class="bname">ميثاق للبحث</div>'
                f'<div class="bsub">Mithaq Research AI · بطاقة بحث موثقة بالمصادر</div>'
                f'</div></header>'
                f'<section class="hero"><h1>{e(self.question)}</h1>'
                f'<div class="ring" style="--p:{pct}"><span>{pct}%</span></div>'
                f'<div class="meta">{e(self.mode)} · {e(self.created_at)} · '
                f'indexes {e(", ".join(cov.get("indexes_queried", [])))} · '
                f'found {cov.get("results_found", 0)} · kept {cov.get("results_kept", 0)}'
                f'<br>{e(COVERAGE_NOTE)}</div></section>'
                f'{card_svg_charts(d)}'
                f'<section class="card gold"><h2>الخلاصة · Summary</h2>'
                f'<p class="summary">{e(self.summary.get("text",""))}</p>'
                f'<div class="meta">{e(self.summary.get("label",""))}</div></section>'
                + (f'<section class="card"><h2>الشركات · Companies</h2><ol class="plain">{comp}</ol></section>' if comp else "")
                + f'<section class="card"><h2>ادعاءات مُتحقق منها · Validated claims</h2><ol class="plain">{cl}</ol></section>'
                + (f'<section class="card"><h2>تناقضات · Contradictions</h2><ul>{contra}</ul></section>' if contra else "")
                + (f'<section class="card"><h2>الخط الزمني · Timeline</h2><ul>{tl}</ul></section>' if tl else "")
                + f'<section class="card"><h2>المصادر · Sources</h2><ol class="plain">{src}</ol></section>'
                f'<footer>ميثاق للبحث Mithaq Research AI — عقل مفتوح المصدر، '
                f'يتعلم من كل بطاقة ولا يخترع مصدراً.</footer>'
                f'</main></body></html>')

class ResearchEngine:
    def __init__(self, fetchers=None, use_cache=True):
        # fetchers=None -> full v3 index set; a dict overrides (tests/fakes)
        self.fetchers = fetchers
        self.use_cache = use_cache and fetchers is None
    @property
    def active_fetchers(self):
        return self.fetchers if self.fetchers is not None else ALL_FETCHERS
    def _fetch(self, query, lang, per_source, audit):
        key = hashlib.sha256(f"v3|{query}|{lang}|{per_source}".encode()).hexdigest()
        if self.use_cache:
            hit = cachemod.cache_get(key)
            if hit is not None:
                audit.append({"step": "fetch_cache_hit", "query": query, "found": len(hit)})
                return [Source(**{k: v for k, v in s.items()
                                  if k in Source.__dataclass_fields__}) for s in hit]
        got, events = fetch_all(query, lang=lang, per_source=per_source,
                                fetchers=self.active_fetchers)
        audit.extend(events)
        if self.use_cache and got:
            cachemod.cache_put(key, [s.to_dict() for s in got])
        return got
    def _company_sources(self, parsed, audit, limit=8):
        """Parallel company-registry lookups; failures audit-recorded."""
        jobs = {
            "gleif": lambda: compmod.fetch_gleif(parsed["sector_text"], parsed["iso2"], limit),
            "wikidata": lambda: compmod.fetch_wikidata_companies(
                parsed["country_qid"], parsed["industry_qid"], limit + 2),
            "sec_edgar": lambda: compmod.fetch_sec_edgar(parsed["sector_text"], 6),
            "github_orgs": lambda: compmod.fetch_github_orgs(parsed["sector_text"], 6),
        }
        if self.fetchers is not None:
            jobs = {k: v for k, v in jobs.items() if k in self.fetchers}
            for k in jobs:
                jobs[k] = (lambda fn: lambda: fn(parsed["sector_text"], limit))(self.fetchers[k])
        def run(name, fn):
            started = time.monotonic()
            try:
                got = fn()
                for s in got:
                    if not s.index:
                        s.index = name
                return got, {"step": "fetch", "source_api": name,
                             "query": parsed["sector_text"], "found": len(got),
                             "status": "ok",
                             "ms": round((time.monotonic() - started) * 1000)}
            except Exception as e:
                return [], {"step": "fetch", "source_api": name,
                            "query": parsed["sector_text"], "found": 0,
                            "status": "error", "error": type(e).__name__,
                            "detail": str(e)[:160],
                            "ms": round((time.monotonic() - started) * 1000)}
        if not jobs:
            return []
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            results = list(pool.map(lambda kv: run(*kv), jobs.items()))
        sources = []
        for got, event in results:
            sources.extend(got); audit.append(event)
        return sources
    def research(self, question, per_source=5, mode="auto", hops=2):
        q = (question or "").strip()
        if len(q) < 5: raise ValueError("question too short")
        intent = detect_intent(q)
        if mode == "auto":
            mode = ("compare" if split_comparison(q) else
                    "companies" if intent == "companies" else
                    "factcheck" if intent == "factcheck" else "research")
        audit = [{"step": "intent", "intent": intent, "mode": mode}]
        p = plan(q); p["intent"] = intent
        audit.append({"step": "planned", "subquestions": len(p["subquestions"]),
                      "keywords": p["keywords"]})
        queries = [q, p["core"]]
        comparison = None
        parsed_company = None
        if mode == "compare":
            pair = split_comparison(q)
            if pair:
                comparison = {"a": pair[0], "b": pair[1]}
                queries = [pair[0], pair[1], f"{pair[0]} vs {pair[1]}"]
        if mode == "companies":
            parsed_company = compmod.parse_company_query(q)
            sector, country = parsed_company["sector_text"], parsed_company["country"] or ""
            queries = [f"{sector} companies {country}".strip(),
                       f"شركات {sector} {country}".strip()]
            audit.append({"step": "company_parse", **{k: parsed_company[k] for k in
                          ("sector_text", "country", "iso2", "industry_qid")}})
        expanded, expand_event = expand_queries(q, p, n=3)
        audit.append(expand_event)
        if mode == "research":
            queries = list(dict.fromkeys(queries + expanded))[:5]
        # query rounds in parallel too; per-index throttle still applies
        sources = []
        if len(queries) > 1:
            with ThreadPoolExecutor(max_workers=len(queries)) as pool:
                rounds = list(pool.map(
                    lambda query: self._fetch(query, p["language"], per_source, audit),
                    queries))
            for got in rounds:
                sources.extend(got)
        else:
            sources.extend(self._fetch(queries[0], p["language"], per_source, audit))
        if mode == "companies":
            sources.extend(self._company_sources(parsed_company, audit))
        # multi-hop: follow top entities from hop-1 sources
        hop_entities = []
        if hops >= 2 and sources and mode != "companies":
            ents = extract_entities(sources, limit=6)
            hop_entities = [e["name"] for e in ents
                            if e["kind"] in ("organization", "concept_or_name")][:2]
            for name in hop_entities:
                if name.lower() in q.lower(): continue
                audit.append({"step": "hop2", "entity": name})
                sources.extend(self._fetch(name, p["language"], 3, audit))
        found_total = sum(a.get("found", 0) for a in audit if a.get("step") == "fetch")
        sources = rank_sources(q, dedupe_sources(sources))[:60]
        audit.append(learning.apply_source_memory(sources))
        audit.append(rank_evidence(q, sources))
        sources = sources[:60]
        claims = validate_claims(extract_claims(sources, limit=16), sources)
        contradictions = detect_contradictions(claims, sources)
        for c in claims:
            c["contradicted"] = any(c is claims[k["claim_a"]] or c is claims[k["claim_b"]]
                                    for k in contradictions)
        timeline = extract_timeline(sources, claims)
        entities = extract_entities(sources)
        graph = build_graph(q, sources, claims, entities, contradictions)
        src_dicts = []
        for s in sources:
            d = s.to_dict(); d["credibility"] = credibility(d); src_dicts.append(d)
        raw = overall_confidence(claims, sources)
        calib = calibrate(raw, claims, contradictions, sources)
        indexes = sorted({a["source_api"] for a in audit if a.get("step") == "fetch"})
        audit.append({"step": "validate", "claims": len(claims),
                      "contradictions": len(contradictions), "sources": len(sources),
                      "publishers": len({s.publisher for s in sources}),
                      "indexes_queried": indexes})
        companies = (compmod.companies_from_sources(sources, parsed_company)
                     if mode == "companies" else None)
        summary = summarize(q, claims, sources, contradictions,
                            p["language"], companies)
        audit.append({"step": "brain_synthesize", "mode": summary.get("mode"),
                      "provider": summary.get("provider"),
                      "model": summary.get("model")})
        extra = {"contradictions": contradictions, "timeline": timeline,
                 "entities": entities, "graph": graph, "calibration": calib,
                 "hop_entities": hop_entities, "brain": brain_status(),
                 "search_coverage": {
                     "indexes_queried": indexes,
                     "indexes_ok": sorted({a["source_api"] for a in audit
                                           if a.get("step") == "fetch"
                                           and a.get("status") == "ok"}),
                     "indexes_failed": sorted({a["source_api"] for a in audit
                                               if a.get("step") == "fetch"
                                               and a.get("status") == "error"}),
                     "results_found": found_total,
                     "results_kept": len(sources),
                     "note": COVERAGE_NOTE},
                 "strategies_used": expand_event.get("strategies_used", []),
                 "learning": learning.learning_stats(),
                 "source_credibility_avg": round(
                     sum(s["credibility"]["score"] for s in src_dicts)/len(src_dicts),3)
                     if src_dicts else 0}
        if mode == "companies":
            extra["companies"] = companies
            extra["company_query"] = parsed_company
        if comparison:
            def side(name):
                toks = set(name.lower().split())
                rel = [c for c in claims if toks & set(c["text"].lower().split())]
                return {"name": name, "claims": len(rel),
                        "avg_confidence": round(sum(c["confidence"] for c in rel)/len(rel),3) if rel else 0,
                        "top_claims": [c["text"] for c in rel[:3]]}
            extra["comparison"] = {"a": side(comparison["a"]), "b": side(comparison["b"]),
                "note": "Sides scored from fetched evidence mentioning each; not a product ranking guarantee."}
        if mode == "factcheck":
            extra["factcheck"] = factcheck_verdict(q, claims, contradictions)
        cid = hashlib.sha256((q + str(time.time())).encode()).hexdigest()[:12]
        extra["id"] = cid
        audit.append(learning.record_card(
            {"id": cid, "sources": src_dicts, "claims": claims,
             "contradictions": contradictions, "confidence": calib["calibrated"],
             "strategies_used": expand_event.get("strategies_used", [])}))
        extra["learning"] = learning.learning_stats()
        return ResearchCard(cid, q, p["language"],
                            time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            p, src_dicts, claims, calib["calibrated"], summary, audit,
                            mode, extra)
