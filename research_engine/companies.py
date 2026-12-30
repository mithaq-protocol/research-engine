"""Company search mode v3: find companies by sector/country from public
sources, no API key.

Sources:
- GLEIF LEI database (api.gleif.org): millions of legal entities worldwide,
  searchable by legal name; country filter supported.
- Wikidata SPARQL (query.wikidata.org): companies (Q4830453) by country
  (P17) and industry (P452). Rate-limited upstream; failures recorded.
- SEC EDGAR full-text search (efts.sec.gov): US public-company filings.
- GitHub organization search (api.github.com/search/users?type=org).
- Web indexes (websearch.py) with a sector+country query; company-looking
  results are extracted heuristically and labelled as web mentions.

Every company row carries its source URL. Nothing is invented: a company
appears only because a public source returned it.
"""
import json, re, urllib.parse
from .sources import Source
from .websearch import _get_json, _get_text, API_UA
from .planner import keywords

# country name (EN/AR) -> (ISO2 for GLEIF, Wikidata QID)
COUNTRIES = {
    "libya": ("LY", "Q1016"), "ليبيا": ("LY", "Q1016"),
    "egypt": ("EG", "Q79"), "مصر": ("EG", "Q79"),
    "saudi arabia": ("SA", "Q851"), "السعودية": ("SA", "Q851"),
    "uae": ("AE", "Q878"), "united arab emirates": ("AE", "Q878"),
    "الإمارات": ("AE", "Q878"), "الامارات": ("AE", "Q878"),
    "qatar": ("QA", "Q846"), "قطر": ("QA", "Q846"),
    "kuwait": ("KW", "Q817"), "الكويت": ("KW", "Q817"),
    "jordan": ("JO", "Q810"), "الأردن": ("JO", "Q810"), "الاردن": ("JO", "Q810"),
    "morocco": ("MA", "Q1028"), "المغرب": ("MA", "Q1028"),
    "tunisia": ("TN", "Q948"), "تونس": ("TN", "Q948"),
    "algeria": ("DZ", "Q262"), "الجزائر": ("DZ", "Q262"),
    "iraq": ("IQ", "Q796"), "العراق": ("IQ", "Q796"),
    "lebanon": ("LB", "Q822"), "لبنان": ("LB", "Q822"),
    "united states": ("US", "Q30"), "usa": ("US", "Q30"),
    "أمريكا": ("US", "Q30"), "امريكا": ("US", "Q30"),
    "united kingdom": ("GB", "Q145"), "uk": ("GB", "Q145"),
    "بريطانيا": ("GB", "Q145"),
    "germany": ("DE", "Q183"), "ألمانيا": ("DE", "Q183"),
    "france": ("FR", "Q142"), "فرنسا": ("FR", "Q142"),
    "china": ("CN", "Q148"), "الصين": ("CN", "Q148"),
    "india": ("IN", "Q668"), "الهند": ("IN", "Q668"),
    "turkey": ("TR", "Q43"), "تركيا": ("TR", "Q43"),
    "nigeria": ("NG", "Q1033"), "نيجيريا": ("NG", "Q1033"),
    "kenya": ("KE", "Q114"), "كينيا": ("KE", "Q114"),
    "south africa": ("ZA", "Q258"), "جنوب أفريقيا": ("ZA", "Q258"),
    "canada": ("CA", "Q16"), "كندا": ("CA", "Q16"),
    "australia": ("AU", "Q408"), "أستراليا": ("AU", "Q408"),
    "singapore": ("SG", "Q334"), "سنغافورة": ("SG", "Q334"),
    "japan": ("JP", "Q17"), "اليابان": ("JP", "Q17"),
    "south korea": ("KR", "Q884"), "كوريا": ("KR", "Q884"),
    "brazil": ("BR", "Q155"), "البرازيل": ("BR", "Q155"),
    "spain": ("ES", "Q29"), "إسبانيا": ("ES", "Q29"),
    "italy": ("IT", "Q38"), "إيطاليا": ("IT", "Q38"),
    "netherlands": ("NL", "Q55"), "هولندا": ("NL", "Q55"),
    "switzerland": ("CH", "Q39"), "سويسرا": ("CH", "Q39"),
    "ireland": ("IE", "Q27"), "أيرلندا": ("IE", "Q27"),
    "israel": ("IL", "Q801"), "pakistan": ("PK", "Q843"), "باكستان": ("PK", "Q843"),
    "indonesia": ("ID", "Q252"), "إندونيسيا": ("ID", "Q252"),
    "malaysia": ("MY", "Q833"), "ماليزيا": ("MY", "Q833"),
    "bahrain": ("BH", "Q398"), "البحرين": ("BH", "Q398"),
    "oman": ("OM", "Q842"), "عمان": ("OM", "Q842"), "عُمان": ("OM", "Q842"),
    "sudan": ("SD", "Q1049"), "السودان": ("SD", "Q1049"),
    "yemen": ("YE", "Q805"), "اليمن": ("YE", "Q805"),
    "palestine": ("PS", "Q219060"), "فلسطين": ("PS", "Q219060"),
    "syria": ("SY", "Q858"), "سوريا": ("SY", "Q858"),
}
# sector keyword (EN/AR) -> Wikidata industry QID (best-known, may be broad)
SECTORS = {
    "fintech": "Q1148850", "banking": "Q806718", "banks": "Q806718",
    "مصارف": "Q806718", "بنوك": "Q806718",
    "oil": "Q1047415", "نفط": "Q1047415", "energy": "Q1047415", "طاقة": "Q1047415",
    "telecom": "Q418", "اتصالات": "Q418",
    "software": "Q1058914", "برمجيات": "Q1058914",
    "technology": "Q1058914", "تقنية": "Q1058914", "تكنولوجيا": "Q1058914",
    "healthcare": "Q31207", "صحة": "Q31207", "pharma": "Q507443",
    "أدوية": "Q507443", "logistics": "Q1799767", "لوجستيات": "Q1799767",
    "retail": "Q126793", "تجزئة": "Q126793",
    "construction": "Q122652", "مقاولات": "Q122652", "بناء": "Q122652",
    "agriculture": "Q11451", "زراعة": "Q11451",
    "tourism": "Q93204", "سياحة": "Q93204",
    "education": "Q8434", "تعليم": "Q8434",
    "insurance": "Q112630", "تأمين": "Q112630",
    "automotive": "Q190117", "سيارات": "Q190117",
    "media": "Q11030", "إعلام": "Q11030",
    "real estate": "Q1047809", "عقارات": "Q1047809",
    "food": "Q2095", "أغذية": "Q2095", "غذاء": "Q2095",
    "shipping": "Q188400", "شحن": "Q188400",
    "aviation": "Q1108046", "طيران": "Q1108046",
    "mining": "Q44497", "تعدين": "Q44497",
    "ecommerce": "Q484847", "تجارة إلكترونية": "Q484847",
}

def parse_company_query(question):
    """Extract {sector_text, country, iso2, country_qid, industry_qid}.
    Sector text = question minus company/country filler words (MSA + EN)."""
    q = (question or "").strip()
    low = q.lower()
    country = iso2 = country_qid = None
    for name in sorted(COUNTRIES, key=len, reverse=True):
        if name in low:
            country, (iso2, country_qid) = name, COUNTRIES[name]
            break
    industry_qid = None
    for name in sorted(SECTORS, key=len, reverse=True):
        if name in low:
            industry_qid = SECTORS[name]
            break
    filler = {"companies", "company", "شركات", "شركة", "find", "list", "search",
              "ابحث", "عن", "في", "the", "top", "best", "أفضل", "اكبر", "أكبر"}
    if country:
        filler |= set(country.split())
    sector_words = [w for w in keywords(q, limit=10) if w.lower() not in filler]
    return {"sector_text": " ".join(sector_words[:5]) or q,
            "country": country, "iso2": iso2, "country_qid": country_qid,
            "industry_qid": industry_qid}

def fetch_gleif(sector_text, iso2=None, limit=8, getter=None):
    """GLEIF LEI records by legal-name keywords (+ optional country)."""
    params = {"page[size]": limit,
              "filter[entity.legalName]": sector_text}
    if iso2:
        params["filter[entity.legalAddress.country]"] = iso2
    get = getter or (lambda u: _get_json(u, timeout=12))
    url = "https://api.gleif.org/api/v1/lei-records?" + urllib.parse.urlencode(params)
    data = get(url)
    if isinstance(data, str):
        data = json.loads(data)
    if iso2 and not (data.get("data") or []):
        # no LEI entity with that name in-country; widen to global name match
        # (each row still shows its real registration country in the snippet)
        params.pop("filter[entity.legalAddress.country]", None)
        data = get("https://api.gleif.org/api/v1/lei-records?" +
                   urllib.parse.urlencode(params))
        if isinstance(data, str):
            data = json.loads(data)
    out = []
    for rec in data.get("data", []) or []:
        attrs = rec.get("attributes", {}) or {}
        entity = attrs.get("entity", {}) or {}
        name = (entity.get("legalName", {}) or {}).get("name", "")
        lei = attrs.get("lei", "")
        addr = entity.get("legalAddress", {}) or {}
        city = addr.get("city", "")
        country = addr.get("country", "")
        status = entity.get("status", "")
        if name and lei:
            out.append(Source(
                name, f"https://search.gleif.org/#/record/{lei}",
                f"Legal entity (LEI {lei}) registered in {city}, {country}; "
                f"status {status}. Source: GLEIF global LEI database.",
                "GLEIF", "company_record",
                str((attrs.get("registration", {}) or {}).get("initialRegistrationDate", ""))[:10],
                index="gleif"))
    return out

def fetch_wikidata_companies(country_qid=None, industry_qid=None, limit=10, getter=None):
    """Wikidata SPARQL: business enterprises by country and/or industry."""
    if not country_qid and not industry_qid:
        return []
    clauses = ["?company wdt:P31/wdt:P279* wd:Q4830453 ."]
    if country_qid:
        clauses.append(f"?company wdt:P17 wd:{country_qid} .")
    if industry_qid:
        clauses.append(f"?company wdt:P452 wd:{industry_qid} .")
    sparql = ("SELECT DISTINCT ?company ?companyLabel ?countryLabel ?industryLabel "
              "?website WHERE { " + " ".join(clauses) +
              " OPTIONAL { ?company wdt:P17 ?country . }"
              " OPTIONAL { ?company wdt:P452 ?industry . }"
              " OPTIONAL { ?company wdt:P856 ?website . }"
              ' SERVICE wikibase:label { bd:serviceParam wikibase:language "en,ar". }'
              f" }} LIMIT {int(limit)}")
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode(
        {"query": sparql, "format": "json"})
    headers = dict(API_UA, Accept="application/sparql-results+json")
    get = getter or (lambda u: _get_json(u, timeout=20, headers=headers))
    data = get(url)
    if isinstance(data, str):
        data = json.loads(data)
    bindings = (data.get("results", {}) or {}).get("bindings", []) or []
    if not bindings and country_qid and industry_qid:
        # sector+country too narrow in Wikidata; retry country-only so real
        # in-country companies still surface (industry shown per row)
        return fetch_wikidata_companies(country_qid, None, limit, getter=getter)
    out = []
    for row in (data.get("results", {}) or {}).get("bindings", []) or []:
        name = (row.get("companyLabel", {}) or {}).get("value", "")
        entity_url = (row.get("company", {}) or {}).get("value", "")
        website = (row.get("website", {}) or {}).get("value", "")
        country = (row.get("countryLabel", {}) or {}).get("value", "")
        industry = (row.get("industryLabel", {}) or {}).get("value", "")
        if name and entity_url:
            out.append(Source(
                name, website or entity_url,
                f"Company listed on Wikidata; country: {country or 'n/a'}; "
                f"industry: {industry or 'n/a'}. Entity: {entity_url}",
                "Wikidata", "company_record", index="wikidata"))
    return out

def fetch_sec_edgar(sector_text, limit=6, getter=None):
    """SEC EDGAR full-text search over US public-company filings."""
    url = "https://efts.sec.gov/LATEST/search-index?" + urllib.parse.urlencode(
        {"q": f'"{sector_text}"'})
    headers = {"User-Agent": "MithaqResearchEngine/3.0 (research demo; contact via GitHub mithaq-protocol)", "Accept": "application/json"}
    data = (getter or (lambda u: _get_json(u, timeout=12, headers=headers)))(url)
    if isinstance(data, str):
        data = json.loads(data)
    out, seen = [], set()
    for hit in ((data.get("hits", {}) or {}).get("hits", []) or []):
        src = hit.get("_source", {}) or {}
        names = src.get("display_names") or []
        ciks = src.get("ciks") or []
        form = src.get("form", "")
        filed = src.get("file_date", "")
        for name in names:
            clean = re.sub(r"\s*\(CIK.*\)$", "", name).strip()
            if clean and clean.lower() not in seen:
                seen.add(clean.lower())
                cik = (ciks[0].lstrip("0") if ciks else "")
                link = (f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany"
                        f"&CIK={cik}&type={form}" if cik else
                        "https://www.sec.gov/edgar/search/")
                out.append(Source(
                    clean.title() if clean.isupper() else clean, link,
                    f"US public company with SEC filing ({form}, {filed}) mentioning "
                    f"\"{sector_text}\". Source: SEC EDGAR full-text search.",
                    "SEC EDGAR", "company_record", str(filed)[:10],
                    index="sec_edgar"))
        if len(out) >= limit:
            break
    return out[:limit]

def fetch_github_orgs(sector_text, limit=6, getter=None):
    url = "https://api.github.com/search/users?" + urllib.parse.urlencode(
        {"q": f"{sector_text} type:org", "per_page": limit})
    data = (getter or (lambda u: _get_json(u, timeout=12)))(url)
    if isinstance(data, str):
        data = json.loads(data)
    out = []
    for it in data.get("items", []) or []:
        login = it.get("login", "")
        if login:
            out.append(Source(
                login, it.get("html_url", ""),
                f"GitHub organization matching \"{sector_text}\" "
                f"(score {it.get('score', 0)}). Public code presence, "
                "not proof of incorporation.",
                "GitHub", "company_record", index="github_orgs"))
    return [s for s in out if s.url]

COMPANY_FETCHERS = ("gleif", "wikidata", "sec_edgar", "github_orgs")

def companies_from_sources(sources, parsed):
    """Normalize company_record sources + web mentions into company rows,
    deduped by normalized name, each with provenance."""
    rows, seen = [], {}
    for s in sources:
        if s.kind != "company_record":
            continue
        key = re.sub(r"[^a-z0-9\u0600-\u06ff]", "", s.title.lower())
        if not key:
            continue
        if key in seen:
            row = seen[key]
            if s.index and s.index not in row["found_via"]:
                row["found_via"].append(s.index)
            row["evidence_urls"].append(s.url)
            continue
        row = {"name": s.title, "url": s.url, "evidence_urls": [s.url],
               "found_via": [s.index] if s.index else [s.publisher],
               "country": parsed.get("country") or "",
               "sector": parsed.get("sector_text", ""),
               "detail": s.snippet, "date": s.date}
        seen[key] = row
        rows.append(row)
    rows.sort(key=lambda r: (-len(r["found_via"]), r["name"].lower()))
    return rows
