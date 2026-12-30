"""Public no-key scholarly/encyclopedia fetchers + parallel fetch orchestration.
Web indexes live in websearch.py, company registries in companies.py.
Every source carries a real URL citation. Failures are recorded, never invented."""
import json, urllib.parse, urllib.request
from dataclasses import dataclass, asdict

UA = {"User-Agent": "MithaqResearchEngine/1.0 (demo; contact via GitHub mithaq-protocol)"}

@dataclass
class Source:
    title: str; url: str; snippet: str; publisher: str; kind: str
    date: str = ""; authors: str = ""
    index: str = ""   # which index/API returned it (provenance)
    score: float = 0.0  # heuristic rank score, set by websearch.rank_sources
    def to_dict(self): return asdict(self)

def _get_json(url, timeout=8):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))

def fetch_wikipedia(query, lang="en", limit=3, getter=_get_json):
    host = "ar.wikipedia.org" if lang == "ar" else "en.wikipedia.org"
    url = f"https://{host}/w/api.php?" + urllib.parse.urlencode(
        {"action": "query", "list": "search", "srsearch": query, "format": "json", "srlimit": limit})
    out = []
    for item in getter(url).get("query", {}).get("search", []):
        title = item.get("title", "")
        snippet = __import__("re").sub(r"<[^>]+>", "", item.get("snippet", ""))
        out.append(Source(title, f"https://{host}/wiki/" + urllib.parse.quote(title.replace(" ", "_")),
                          snippet, "Wikipedia", "encyclopedia", (item.get("timestamp") or "")[:10]))
    return out

def fetch_duckduckgo(query, limit=3, getter=_get_json):
    url = "https://api.duckduckgo.com/?" + urllib.parse.urlencode(
        {"q": query, "format": "json", "no_html": 1, "skip_disambig": 1})
    d = getter(url); out = []
    if d.get("AbstractText"):
        out.append(Source(d.get("Heading") or query, d.get("AbstractURL") or "https://duckduckgo.com",
                          d["AbstractText"], d.get("AbstractSource") or "DuckDuckGo", "instant_answer"))
    for topic in (d.get("RelatedTopics") or [])[:limit]:
        if isinstance(topic, dict) and topic.get("Text") and topic.get("FirstURL"):
            out.append(Source(topic["Text"][:80], topic["FirstURL"], topic["Text"],
                              "DuckDuckGo", "related_topic"))
    return out[:limit]

def fetch_crossref(query, limit=3, getter=_get_json):
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode(
        {"query": query, "rows": limit, "select": "title,URL,abstract,published,author,container-title"})
    out = []
    for it in getter(url).get("message", {}).get("items", []):
        title = (it.get("title") or [""])[0]
        if not title: continue
        abstract = __import__("re").sub(r"<[^>]+>", "", it.get("abstract") or "")
        date = ""
        try: date = "-".join(str(x) for x in it["published"]["date-parts"][0])
        except Exception: pass
        authors = ", ".join((a.get("given", "") + " " + a.get("family", "")).strip()
                            for a in (it.get("author") or [])[:3])
        out.append(Source(title, it.get("URL", ""), abstract[:600] or title,
                          (it.get("container-title") or ["Crossref"])[0], "scholarly", date, authors))
    return out

def fetch_openalex(query, limit=3, getter=_get_json):
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(
        {"search": query, "per-page": limit})
    out = []
    for it in getter(url).get("results", []):
        inv = it.get("abstract_inverted_index") or {}
        words = sorted(((pos, w) for w, poss in inv.items() for pos in poss))
        abstract = " ".join(w for _, w in words)[:600]
        authors = ", ".join(a.get("author", {}).get("display_name", "")
                            for a in (it.get("authorships") or [])[:3])
        out.append(Source(it.get("display_name") or "", it.get("doi") or it.get("id", ""),
                          abstract or (it.get("display_name") or ""), "OpenAlex",
                          "scholarly", str(it.get("publication_year") or ""), authors))
    return [s for s in out if s.title]

FETCHERS = {"wikipedia": fetch_wikipedia, "duckduckgo": fetch_duckduckgo,
            "crossref": fetch_crossref, "openalex": fetch_openalex}

import threading, time
from concurrent.futures import ThreadPoolExecutor
_throttle_lock = threading.Lock()
_last_call = {}
MIN_INTERVAL = 0.35  # seconds between calls to the same index (rate respect)
def _throttle(name):
    while True:
        with _throttle_lock:
            now = time.monotonic()
            wait = MIN_INTERVAL - (now - _last_call.get(name, 0))
            if wait <= 0:
                _last_call[name] = now
                return
        time.sleep(min(wait, 0.1))

def fetch_all(query, lang="en", per_source=3, fetchers=None, parallel=True):
    """Query every fetcher (in parallel across indexes, throttled per index).
    Returns (sources, audit_events). Dedupes by normalized URL + title.
    Every index outcome — ok, empty, blocked, error — is audit-recorded."""
    from .websearch import dedupe_sources
    fetchers = fetchers or FETCHERS
    def run(name, fn):
        _throttle(name)
        started = time.monotonic()
        try:
            got = fn(query, lang, per_source) if name == "wikipedia" else fn(query, per_source)
            for s in got:
                if not s.index:
                    s.index = name
            return name, got, {"step": "fetch", "source_api": name, "query": query,
                               "found": len(got), "status": "ok",
                               "ms": round((time.monotonic() - started) * 1000)}
        except Exception as e:
            return name, [], {"step": "fetch", "source_api": name, "query": query,
                              "found": 0, "status": "error", "error": type(e).__name__,
                              "detail": str(e)[:160],
                              "ms": round((time.monotonic() - started) * 1000)}
    if parallel and len(fetchers) > 1:
        with ThreadPoolExecutor(max_workers=min(10, len(fetchers))) as pool:
            results = list(pool.map(lambda kv: run(*kv), fetchers.items()))
    else:
        results = [run(name, fn) for name, fn in fetchers.items()]
    sources, audit = [], []
    for name, got, event in results:
        sources.extend(got)
        audit.append(event)
    deduped = dedupe_sources(sources)
    for event in audit:
        event["kept_after_dedupe"] = sum(
            1 for s in deduped if event["source_api"] in s.index.split("+"))
    return deduped, audit

# --- v2 sources: arXiv, Semantic Scholar, GitHub (public, no key) + cache ---
import xml.etree.ElementTree as ET
def _get_text(url, timeout=10):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")
def fetch_arxiv(query, limit=3, getter=None):
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
        {"search_query": "all:" + query, "start": 0, "max_results": limit,
         "sortBy": "relevance"})
    root = ET.fromstring((getter or _get_text)(url))
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in root.findall("a:entry", ns):
        title = " ".join((e.findtext("a:title", "", ns) or "").split())
        link = e.findtext("a:id", "", ns) or ""
        summary = " ".join((e.findtext("a:summary", "", ns) or "").split())[:600]
        date = (e.findtext("a:published", "", ns) or "")[:10]
        authors = ", ".join(a.findtext("a:name", "", ns) or ""
                            for a in e.findall("a:author", ns)[:3])
        if title and link:
            out.append(Source(title, link, summary or title, "arXiv", "preprint", date, authors))
    return out
def fetch_semantic_scholar(query, limit=3, getter=_get_json):
    url = "https://api.semanticscholar.org/graph/v1/paper/search?" + urllib.parse.urlencode(
        {"query": query, "limit": limit,
         "fields": "title,abstract,year,authors,externalIds,url,venue,citationCount"})
    out = []
    for it in getter(url).get("data", []) or []:
        title = it.get("title") or ""
        if not title: continue
        doi = (it.get("externalIds") or {}).get("DOI")
        link = f"https://doi.org/{doi}" if doi else (it.get("url") or "")
        authors = ", ".join(a.get("name","") for a in (it.get("authors") or [])[:3])
        out.append(Source(title, link, (it.get("abstract") or title)[:600],
                          "Semantic Scholar", "scholarly", str(it.get("year") or ""), authors))
    return [s for s in out if s.url]
def fetch_github(query, limit=3, getter=_get_json):
    url = "https://api.github.com/search/repositories?" + urllib.parse.urlencode(
        {"q": query, "sort": "stars", "order": "desc", "per_page": limit})
    out = []
    for it in getter(url).get("items", []) or []:
        desc = it.get("description") or it.get("full_name","")
        out.append(Source(it.get("full_name",""), it.get("html_url",""),
                          f"{desc} (stars: {it.get('stargazers_count',0)}, "
                          f"language: {it.get('language') or 'n/a'})"[:600],
                          "GitHub", "code_repository",
                          (it.get("pushed_at") or "")[:10],
                          (it.get("owner") or {}).get("login","")))
    return [s for s in out if s.title and s.url]
FETCHERS.update({"arxiv": fetch_arxiv, "semantic_scholar": fetch_semantic_scholar,
                 "github": fetch_github})
