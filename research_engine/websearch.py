"""Broad web-scale search layer v3: many public indexes, no API key.

Indexes queried in parallel (each failure/block is recorded in the audit
trail, never hidden): DuckDuckGo HTML, Bing RSS, Brave HTML, Common Crawl
URL index, Internet Archive full-text/metadata search. Scholarly/code
indexes live in sources.py (Wikipedia, Crossref, OpenAlex, arXiv,
Semantic Scholar, GitHub, DuckDuckGo Instant).

Honesty: no engine live-crawls millions of sites per query. These indexes
already cover billions of pages; we query them and keep the top-ranked,
deduplicated results. Common Crawl is a URL index (not keyword full-text),
so it is used for domain/coverage lookup, labelled as such.
"""
import html as htmlmod
import json, re, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from .sources import Source
from .planner import keywords

BROWSER_UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                            "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
              "Accept-Language": "en-US,en;q=0.9,ar;q=0.8"}
API_UA = {"User-Agent": "MithaqResearchEngine/3.0 (demo; contact via GitHub mithaq-protocol)"}

class IndexBlocked(RuntimeError):
    """Index returned a bot-check/anomaly page instead of results."""

def _get_text(url, timeout=9, headers=None):
    req = urllib.request.Request(url, headers=headers or BROWSER_UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")

def _get_json(url, timeout=9, headers=None):
    return json.loads(_get_text(url, timeout, headers or API_UA))

def _clean(fragment):
    text = re.sub(r"<[^>]+>", " ", fragment or "")
    return " ".join(htmlmod.unescape(text).split())

def _domain(url):
    try:
        return urllib.parse.urlparse(url).netloc.lower().removeprefix("www.")
    except Exception:
        return ""

# ---------------------------------------------------------------- DuckDuckGo
def fetch_ddg_html(query, limit=5, getter=None):
    """html.duckduckgo.com results. Raises IndexBlocked on anomaly page."""
    url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
    page = (getter or _get_text)(url)
    if "result__a" not in page:
        if "anomaly" in page.lower() or "captcha" in page.lower():
            raise IndexBlocked("duckduckgo anomaly/bot-check page")
        return []
    out = []
    blocks = re.split(r'class="result\b', page)[1:]
    for block in blocks:
        m = re.search(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not m:
            m = re.search(r'href="([^"]+)"[^>]*class="result__a"[^>]*>(.*?)</a>', block, re.S)
        if not m:
            continue
        href = htmlmod.unescape(m.group(1))
        if "uddg=" in href:  # DDG redirect wrapper carries the real URL
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
            href = (qs.get("uddg") or [href])[0]
        if href.startswith("//"):
            href = "https:" + href
        sn = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', block, re.S) or \
             re.search(r'class="result__snippet"[^>]*>(.*?)</td>', block, re.S)
        title = _clean(m.group(2))
        if title and href.startswith("http"):
            out.append(Source(title, href, _clean(sn.group(1))[:600] if sn else title,
                              _domain(href) or "DuckDuckGo", "web_result",
                              index="duckduckgo_html"))
        if len(out) >= limit:
            break
    return out

# ---------------------------------------------------------------------- Bing
def fetch_bing_rss(query, limit=5, getter=None):
    """Bing search RSS feed (public, no key)."""
    url = "https://www.bing.com/search?" + urllib.parse.urlencode(
        {"format": "rss", "q": query})
    root = ET.fromstring((getter or _get_text)(url))
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = _clean(item.findtext("description") or "")
        date = (item.findtext("pubDate") or "")[:16]
        if title and link.startswith("http"):
            out.append(Source(title, link, desc[:600] or title,
                              _domain(link) or "Bing", "web_result", date,
                              index="bing_rss"))
        if len(out) >= limit:
            break
    return out

# --------------------------------------------------------------------- Brave
def fetch_brave_html(query, limit=5, getter=None):
    """Brave Search HTML. Result URLs are cloaked (/go/v1/...), so the real
    URL is reconstructed from the displayed domain + breadcrumb path and
    labelled as such in the snippet basis via kind/index fields."""
    url = "https://search.brave.com/search?" + urllib.parse.urlencode(
        {"q": query, "source": "web"})
    page = (getter or _get_text)(url)
    if 'data-type="web"' not in page:
        if "captcha" in page.lower():
            raise IndexBlocked("brave captcha page")
        return []
    out = []
    for block in re.split(r'data-type="web"', page)[1:]:
        text = _clean(block[:9000])
        # displayed: "<Site> https:// domain › seg › seg <Title> <date> - <snippet>"
        m = re.search(r"https://\s*([a-z0-9.-]+\.[a-z]{2,})((?:\s*›\s*[^\s›]+)*)", text)
        if not m:
            continue
        domain = m.group(1)
        path = "/".join(s.strip() for s in m.group(2).split("›") if s.strip())
        link = f"https://{domain}" + (f"/{path}" if path else "")
        rest = text[m.end():].strip()
        # title runs until a date marker or a long sentence; keep it bounded
        title = re.split(r"\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d", rest)[0]
        title = title[:160].strip(" -–—·")
        snippet = rest[len(title):].strip(" -–—·")[:600] or title
        if title:
            out.append(Source(title, link, snippet, domain, "web_result",
                              index="brave_html"))
        if len(out) >= limit:
            break
    return out

# --------------------------------------------------------------- Common Crawl
_cc_index_cache = {}
def _latest_cc_index(getter):
    if "id" not in _cc_index_cache:
        data = getter("https://index.commoncrawl.org/collinfo.json")
        if isinstance(data, str):
            data = json.loads(data)
        _cc_index_cache["id"] = data[0]["id"]
    return _cc_index_cache["id"]

def fetch_commoncrawl(query, limit=5, getter=None):
    """Common Crawl CDX URL index. It indexes URLs, not page keywords, so:
    - if the query names a domain, look that domain up;
    - otherwise look up hosts containing the main keyword (url=*kw* style
      via matchType=host on candidate keyword domains is not possible, so
      we query the keyword as a host substring pattern).
    Results are coverage records (captured URL + timestamp), labelled
    kind='crawl_record' — evidence a page exists in the crawl, not a
    relevance-ranked web result."""
    get = getter or (lambda u: _get_text(u, timeout=8, headers=API_UA))
    index_id = _latest_cc_index(get)
    dom = re.search(r"\b([a-z0-9-]+\.[a-z]{2,}(?:\.[a-z]{2})?)\b", query.lower())
    if dom:
        pattern, match = dom.group(1), "domain"
    else:
        kw = [k.lower() for k in keywords(query, limit=3)
              if re.fullmatch(r"[a-z0-9-]{3,}", k.lower())]
        if not kw:
            return []
        pattern, match = f"*{kw[0]}*", "host"
    url = f"https://index.commoncrawl.org/{index_id}-index?" + urllib.parse.urlencode(
        {"url": pattern, "output": "json", "limit": limit, "matchType": match,
         "filter": "status:200"})
    body = get(url)
    if isinstance(body, (dict, list)):
        rows = body if isinstance(body, list) else [body]
    else:
        rows = [json.loads(line) for line in body.splitlines() if line.strip().startswith("{")]
    out = []
    for row in rows[:limit]:
        captured = row.get("url", "")
        if not captured.startswith("http"):
            continue
        ts = row.get("timestamp", "")
        date = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}" if len(ts) >= 8 else ""
        out.append(Source(f"Crawl record: {captured[:110]}", captured,
                          f"Captured by Common Crawl {index_id} on {date or 'unknown date'} "
                          f"(HTTP {row.get('status','?')}, {row.get('mime','')}). "
                          "URL-index coverage record, not a keyword search result.",
                          _domain(captured) or "Common Crawl", "crawl_record", date,
                          index="common_crawl"))
    return out

# ------------------------------------------------------------ Internet Archive
def fetch_internet_archive(query, limit=5, getter=None):
    """Internet Archive advancedsearch: full-text + metadata over its
    collections (books, web captures, papers). No key."""
    params = [("q", query), ("fl[]", "identifier"), ("fl[]", "title"),
              ("fl[]", "description"), ("fl[]", "date"), ("fl[]", "creator"),
              ("rows", limit), ("output", "json")]
    url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params)
    data = (getter or (lambda u: _get_json(u, timeout=10)))(url)
    if isinstance(data, str):
        data = json.loads(data)
    out = []
    for doc in (data.get("response", {}) or {}).get("docs", []) or []:
        ident = doc.get("identifier", "")
        title = doc.get("title") or ident
        if isinstance(title, list):
            title = title[0] if title else ident
        desc = doc.get("description") or ""
        if isinstance(desc, list):
            desc = " ".join(str(x) for x in desc)
        creator = doc.get("creator") or ""
        if isinstance(creator, list):
            creator = ", ".join(str(x) for x in creator[:3])
        if ident and title:
            out.append(Source(str(title)[:200], f"https://archive.org/details/{ident}",
                              _clean(str(desc))[:600] or str(title),
                              "Internet Archive", "archive_item",
                              str(doc.get("date") or "")[:10], str(creator)[:120],
                              index="internet_archive"))
    return out[:limit]

WEB_FETCHERS = {
    "duckduckgo_html": fetch_ddg_html,
    "bing_rss": fetch_bing_rss,
    "brave_html": fetch_brave_html,
    "common_crawl": fetch_commoncrawl,
    "internet_archive": fetch_internet_archive,
}

# ------------------------------------------------------------- dedupe + rank
_TRACKING = {"utm_source", "utm_medium", "utm_campaign", "utm_term",
             "utm_content", "fbclid", "gclid", "ref", "source"}
def normalize_url(url):
    try:
        p = urllib.parse.urlparse(url or "")
    except Exception:
        return (url or "").lower()
    host = p.netloc.lower().removeprefix("www.")
    path = re.sub(r"/+$", "", p.path or "")
    qs = [(k, v) for k, v in urllib.parse.parse_qsl(p.query)
          if k.lower() not in _TRACKING]
    return host + path + (("?" + urllib.parse.urlencode(sorted(qs))) if qs else "")

def _title_fingerprint(title):
    toks = sorted(set(re.findall(r"[a-z0-9\u0600-\u06ff]{3,}", (title or "").lower())))
    # short/generic titles collide too easily; only fingerprint distinctive ones
    return " ".join(toks) if len(toks) >= 3 else ""

def dedupe_sources(sources):
    """Drop duplicate normalized URLs and near-identical titles; when a
    duplicate appears, keep the copy with the longer snippet and merge the
    index names so provenance is not lost."""
    by_key, order = {}, []
    for s in sources:
        if not s.url:
            continue
        key = normalize_url(s.url)
        tkey = _title_fingerprint(s.title)
        existing = by_key.get(key) or (by_key.get("t:" + tkey) if tkey else None)
        if existing is None:
            by_key[key] = s
            if tkey:
                by_key["t:" + tkey] = s
            order.append(s)
        else:
            indexes = {x for x in (existing.index, s.index) if x}
            if len(s.snippet or "") > len(existing.snippet or ""):
                existing.snippet = s.snippet
            if len(s.url) < len(existing.url):  # prefer cleaner URL (no tracking)
                existing.url = s.url
            if not existing.date and s.date:
                existing.date = s.date
            existing.index = "+".join(sorted(indexes))
    return order

KIND_WEIGHT = {"scholarly": 1.0, "preprint": 0.9, "encyclopedia": 0.85,
               "web_result": 0.7, "archive_item": 0.6, "code_repository": 0.6,
               "instant_answer": 0.55, "related_topic": 0.45, "crawl_record": 0.3,
               "company_record": 0.8}
def rank_sources(query, sources):
    """Score = keyword relevance (title x2, snippet) + kind weight +
    multi-index corroboration + recency. Sets s.score, sorts descending.
    Heuristic ranking, labelled as such in the card."""
    kw = {k.lower() for k in keywords(query, limit=10)}
    import time as _time
    year_now = _time.gmtime().tm_year
    for s in sources:
        title_toks = set(re.findall(r"[a-z0-9\u0600-\u06ff]{3,}", s.title.lower()))
        snip_toks = set(re.findall(r"[a-z0-9\u0600-\u06ff]{3,}", (s.snippet or "").lower()))
        relevance = (2 * len(kw & title_toks) + len(kw & snip_toks)) / (3 * len(kw)) if kw else 0
        corroboration = 0.08 * max(0, len([i for i in s.index.split("+") if i]) - 1)
        recency = 0.0
        m = re.search(r"(19|20)\d{2}", s.date or "")
        if m:
            recency = 0.1 * max(0.0, 1 - (year_now - int(m.group(0))) / 15)
        s.score = round(0.62 * relevance + 0.28 * KIND_WEIGHT.get(s.kind, 0.5)
                        + corroboration + recency, 4)
    return sorted(sources, key=lambda s: s.score, reverse=True)
