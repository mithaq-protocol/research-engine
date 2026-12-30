"""«ميثاق للبحث Mithaq Research AI» — specialized research brain.

OPEN-SOURCE ONLY. The brain runs open-weights models (Qwen / DeepSeek)
served locally by open-source runtimes; no proprietary provider, no API
key, no cloud account:
- Ollama:    RESEARCH_BRAIN_PROVIDER=ollama
             OLLAMA_HOST=http://127.0.0.1:11434  OLLAMA_MODEL=qwen3:8b
             (or deepseek-r1:8b / qwen3:14b on bigger RAM)
- llama.cpp: RESEARCH_BRAIN_PROVIDER=llamacpp
             LLAMACPP_URL=http://127.0.0.1:8080  LLAMACPP_MODEL=qwen3-14b-q4
             (llama-server serving a Qwen/DeepSeek GGUF)

Auto-detection: ollama (if OLLAMA_HOST/OLLAMA_MODEL set) -> llamacpp (if
LLAMACPP_URL set). Local endpoints are only contacted when explicitly
configured, so the engine never stalls probing localhost in production.
Any other RESEARCH_BRAIN_PROVIDER value is ignored (extractive mode) —
proprietary providers are deliberately not supported.

Self-improving loop (learning.py): every card teaches the brain which
sources corroborate and which query angles yield validated claims; user
feedback (thumbs up/down) folds into the same memory. Learning re-orders
evidence within bounded boosts and is audit-recorded.

Without a local model, a strong extractive fallback runs under the same
brand and is labelled honestly (mode="extractive"). LLM output is
citation-checked: [n] markers must exist and be within the numbered
source list, otherwise the extractive answer is used instead.
"""
import json, os, re, urllib.request
from . import prompts
from .planner import keywords

BRAIN_IDENTITY = {"name_ar": prompts.BRAIN_NAME_AR, "name_en": prompts.BRAIN_NAME_EN,
                  "tagline_ar": prompts.BRAIN_TAGLINE_AR,
                  "tagline_en": prompts.BRAIN_TAGLINE_EN,
                  "open_source_only": True,
                  "models": ["Qwen (open weights)", "DeepSeek (open weights)"],
                  "runtimes": ["Ollama", "llama.cpp"]}

def _env(*names, default=""):
    for n in names:
        v = os.environ.get(n, "").strip()
        if v:
            return v
    return default

def brain_config():
    """Resolve provider/model/endpoint from env (open-source runtimes only)."""
    provider = _env("RESEARCH_BRAIN_PROVIDER").lower()
    cfg = {"provider": "", "model": "", "url": "", "kind": ""}
    if provider not in ("ollama", "llamacpp", "llama.cpp", "llama_cpp", ""):
        provider = ""  # proprietary providers deliberately unsupported
    if not provider:
        if _env("OLLAMA_HOST", "OLLAMA_MODEL"):
            provider = "ollama"
        elif _env("LLAMACPP_URL"):
            provider = "llamacpp"
    if provider == "ollama":
        host = _env("OLLAMA_HOST", default="http://127.0.0.1:11434").rstrip("/")
        cfg.update(provider="ollama", kind="ollama", url=host + "/api/chat",
                   model=_env("OLLAMA_MODEL", "RESEARCH_BRAIN_MODEL", default="qwen3:8b"))
    elif provider in ("llamacpp", "llama.cpp", "llama_cpp"):
        base = _env("LLAMACPP_URL", default="http://127.0.0.1:8080").rstrip("/")
        url = base if base.endswith("/chat/completions") else base + "/v1/chat/completions"
        cfg.update(provider="llamacpp", kind="chat", url=url,
                   model=_env("LLAMACPP_MODEL", "RESEARCH_BRAIN_MODEL", default="local"))
    return cfg

def brain_status():
    cfg = brain_config()
    base = {"brain": BRAIN_IDENTITY}
    if not cfg["provider"]:
        return {**base, "mode": "extractive", "provider": None, "model": None,
                "label": "ميثاق للبحث · توليف استخلاصي (لا نموذج محلي مهيأ) / "
                         "Mithaq Research AI · extractive fallback (no local "
                         "open-weights model configured)"}
    return {**base, "mode": "llm", "provider": cfg["provider"], "model": cfg["model"],
            "local_open_weights": True,
            "label": (f"ميثاق للبحث Mithaq Research AI · {cfg['provider']} · "
                      f"{cfg['model']} · open-weights, no API key")}

def _http_transport(url, headers, payload, timeout=45):
    body = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))

def chat(messages, cfg=None, transport=None, timeout=45):
    """Send chat messages to the local open-weights brain; return reply text.
    Raises on transport/parse errors — callers fall back honestly."""
    cfg = cfg or brain_config()
    if not cfg["provider"]:
        raise RuntimeError("no local open-weights brain configured")
    send = transport or _http_transport
    if cfg["kind"] == "ollama":
        payload = {"model": cfg["model"], "messages": messages, "stream": False,
                   "options": {"temperature": 0.2}}
        data = send(cfg["url"], {"Content-Type": "application/json"}, payload, timeout)
        return (data.get("message", {}) or {}).get("content", "").strip()
    # llama.cpp llama-server chat endpoint (open-source runtime, no key)
    payload = {"model": cfg["model"], "messages": messages, "temperature": 0.2}
    data = send(cfg["url"], {"Content-Type": "application/json"}, payload, timeout)
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("brain returned no choices")
    return (choices[0].get("message", {}) or {}).get("content", "").strip()

def _parse_json_list(text):
    m = re.search(r"\[.*\]", text or "", re.S)
    if not m:
        return None
    try:
        value = json.loads(m.group(0))
        return value if isinstance(value, list) else None
    except Exception:
        return None

STRATEGY_TEMPLATES = {
    "statistics": "{kw} statistics data report",
    "companies": "{kw} companies market",
    "criticism": "{kw} criticism risks limitations",
    "recent": "{kw} latest developments 2026",
    "definition": "{kw} definition explained",
}

def expand_queries(question, plan_dict, n=4, transport=None):
    """Query expansion via the brain, else learned heuristic angles.
    Returns (queries, audit_event); event carries strategies_used so the
    learning loop can credit the angles that produced this card."""
    from . import learning
    kw = " ".join(plan_dict.get("keywords", [])[:5])
    order, scores = learning.strategy_order()
    chosen = order[:max(1, n)]
    heuristic = [STRATEGY_TEMPLATES[s].format(kw=kw) for s in chosen]
    cfg = brain_config()
    if cfg["provider"]:
        try:
            text = chat([{"role": "system", "content": prompts.SYSTEM_PROMPT},
                         {"role": "user", "content": prompts.QUERY_EXPANSION_PROMPT.format(
                             n=n, question=question, keywords=kw)}],
                        cfg=cfg, transport=transport, timeout=30)
            queries = [str(q).strip() for q in (_parse_json_list(text) or [])
                       if str(q).strip()]
            if queries:
                return queries[:n], {"step": "brain_expand", "provider": cfg["provider"],
                                      "model": cfg["model"], "queries": len(queries),
                                      "strategies_used": chosen, "status": "ok"}
            raise RuntimeError("brain returned no usable queries")
        except Exception as e:
            return heuristic[:n], {"step": "brain_expand", "provider": cfg["provider"],
                                    "status": "error", "error": type(e).__name__,
                                    "strategies_used": chosen,
                                    "strategy_scores": scores,
                                    "fallback": "learned_heuristic"}
    return heuristic[:n], {"step": "brain_expand", "provider": None,
                            "status": "extractive", "strategies_used": chosen,
                            "strategy_scores": scores,
                            "fallback": "learned_heuristic"}

def rank_evidence(question, sources, transport=None):
    """Blend heuristic rank score with brain evidence ranking when available.
    Returns audit_event; mutates source.score. No brain = heuristic only."""
    cfg = brain_config()
    if not cfg["provider"] or not sources:
        return {"step": "brain_rank", "provider": cfg["provider"] or None,
                "status": "extractive" if not cfg["provider"] else "skipped"}
    try:
        text = chat([{"role": "system", "content": prompts.SYSTEM_PROMPT},
                     {"role": "user", "content": prompts.EVIDENCE_RANKING_PROMPT.format(
                         question=question,
                         sources=prompts.format_sources(sources, limit=25))}],
                    cfg=cfg, transport=transport, timeout=40)
        scores = {}
        for row in _parse_json_list(text) or []:
            if isinstance(row, dict) and "n" in row:
                scores[int(row["n"])] = max(0.0, min(10.0, float(row.get("score", 0)))) / 10
        if not scores:
            raise RuntimeError("brain returned no usable scores")
        for i, s in enumerate(sources, 1):
            if i in scores:
                s.score = round(0.55 * s.score + 0.45 * scores[i], 4)
        sources.sort(key=lambda s: s.score, reverse=True)
        return {"step": "brain_rank", "provider": cfg["provider"],
                "model": cfg["model"], "scored": len(scores), "status": "ok"}
    except Exception as e:
        return {"step": "brain_rank", "provider": cfg["provider"],
                "status": "error", "error": type(e).__name__,
                "fallback": "heuristic_rank"}

def _citation_check(text, n_sources):
    cited = [int(x) for x in re.findall(r"\[(\d{1,3})\]", text or "")]
    valid = [c for c in cited if 1 <= c <= n_sources]
    return {"citations": len(cited), "valid": len(valid),
            "invalid": sorted({c for c in cited if not 1 <= c <= n_sources}),
            "ok": bool(valid) and len(valid) == len(cited)}

def extractive_answer(question, claims, sources, contradictions, language="en",
                      companies=None):
    """Strong structured extractive synthesis with [n] citations mapped to
    the numbered source list. Labelled honestly; invents nothing."""
    ar = language == "ar"
    index_of = {}
    for i, s in enumerate(sources, 1):
        d = s if isinstance(s, dict) else s.to_dict()
        index_of.setdefault(d.get("url", ""), i)
    def cite(claim):
        n = index_of.get(claim.get("source_url", ""))
        return f" [{n}]" if n else ""
    ranked = sorted(claims, key=lambda c: (-c.get("support_count", 0),
                                           -c.get("confidence", 0)))
    lines = []
    if companies:
        lines.append("الشركات الموجودة في الأدلة:" if ar else "Companies found in the evidence:")
        for c in companies[:12]:
            lines.append(f"- {c['name']} ({', '.join(c['found_via'])}) {c['url']}")
        lines.append("وجود الشركة في سجل علني ليس ترتيب جودة؛ الشركات الخاصة "
                     "غير المسجلة قد لا تظهر." if ar else
                     "Registry presence is not a quality ranking; unregistered "
                     "private companies may not appear.")
    if ranked:
        lines.append("الإجابة المباشرة:" if ar else "Direct answer:")
        for c in ranked[:2]:
            lines.append(f"{c['text']}{cite(c)}")
        lines.append("أهم النتائج:" if ar else "Key findings:")
        for c in ranked[:6]:
            tag = ("مؤكد من مصادر متعددة" if c.get("verdict") == "corroborated"
                   else "مصدر واحد" if c.get("verdict") == "single_source"
                   else "دعم جزئي") if ar else c.get("verdict", "")
            lines.append(f"- {c['text']}{cite(c)} ({tag})")
    else:
        lines.append("لا توجد ادعاءات مُتحقق منها بعد من المصادر المسترجعة."
                     if ar else
                     "No validated claims yet from the retrieved sources.")
    if contradictions:
        lines.append(("تناقضات في الأدلة: " if ar else "Contradictions in evidence: ")
                     + f"{len(contradictions)}")
    lines.append(("ملاحظة: توليف استخلاصي من المصادر المرقمة أعلاه؛ "
                  "لا يوجد نموذج لغوي مهيأ." if ar else
                  "Note: extractive synthesis from the numbered sources above; "
                  "no language model is configured."))
    return "\n".join(lines)

def synthesize(question, claims, sources, contradictions, language="en",
               companies=None, transport=None):
    """Citation-bound answer synthesis. LLM when a brain is configured and
    its citations validate; otherwise the labelled extractive answer."""
    cfg = brain_config()
    status = brain_status()
    if cfg["provider"] and sources:
        try:
            if companies:
                comp_lines = "\n".join(
                    f"- {c['name']} via {', '.join(c['found_via'])} — {c['url']}"
                    for c in companies[:15]) or "- (none)"
                prompt = prompts.COMPANY_SYNTHESIS_PROMPT.format(
                    question=question, language=language, companies=comp_lines,
                    sources=prompts.format_sources(sources))
            else:
                prompt = prompts.SYNTHESIS_PROMPT.format(
                    question=question, language=language,
                    claims=prompts.format_claims(claims),
                    sources=prompts.format_sources(sources))
            text = chat([{"role": "system", "content": prompts.SYSTEM_PROMPT},
                         {"role": "user", "content": prompt}],
                        cfg=cfg, transport=transport, timeout=60)
            check = _citation_check(text, min(len(sources), 20))
            if text and check["ok"]:
                return {"mode": "llm", "provider": cfg["provider"],
                        "model": cfg["model"], "label": status["label"],
                        "text": text, "citation_check": check}
            raise RuntimeError(f"citation check failed: {check}")
        except Exception as e:
            return {"mode": "extractive", "provider": cfg["provider"],
                    "model": cfg["model"],
                    "label": f"Extractive fallback (brain {cfg['provider']} failed: "
                             f"{type(e).__name__})",
                    "text": extractive_answer(question, claims, sources,
                                              contradictions, language, companies),
                    "brain_error": type(e).__name__}
    return {"mode": "extractive", "provider": None, "model": None,
            "label": "ميثاق للبحث · توليف استخلاصي / Mithaq Research AI · "
                     "extractive synthesis (set RESEARCH_BRAIN_PROVIDER=ollama "
                     "for the local open-weights brain)",
            "text": extractive_answer(question, claims, sources, contradictions,
                                      language, companies)}

def summarize(question, claims, sources=None, contradictions=None,
              language="en", companies=None, transport=None):
    """Back-compatible entry point used by the engine."""
    return synthesize(question, claims, sources or [], contradictions or [],
                      language, companies, transport)
