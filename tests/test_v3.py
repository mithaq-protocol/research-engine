import json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["RESEARCH_DB"] = "/tmp/research_test3.db"
from research_engine.sources import Source, fetch_all
from research_engine.websearch import (fetch_ddg_html, fetch_bing_rss, fetch_brave_html,
    fetch_commoncrawl, fetch_internet_archive, dedupe_sources, rank_sources,
    normalize_url, IndexBlocked, WEB_FETCHERS)
from research_engine.companies import (parse_company_query, fetch_gleif,
    fetch_wikidata_companies, fetch_sec_edgar, fetch_github_orgs,
    companies_from_sources)
from research_engine.engine import ResearchEngine, ALL_FETCHERS

DDG_HTML = """<html><body>
<div class="result results_links"><h2><a class="result__a"
 href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Ftrust&amp;rut=x">Agent <b>Trust</b> Guide</a></h2>
<a class="result__snippet" href="#">How agents verify <b>trust</b> before deals.</a></div>
<div class="result"><h2><a class="result__a" href="https://other.org/page">Other Page</a></h2>
<a class="result__snippet" href="#">Another snippet here.</a></div></body></html>"""

BING_RSS = """<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>Bing Result One</title><link>https://site.example/a</link>
<description>Snippet &lt;b&gt;one&lt;/b&gt; about agent trust</description>
<pubDate>Mon, 01 Dec 2026 00:00:00 GMT</pubDate></item></channel></rss>"""

BRAVE_HTML = """<html><body><div class="snippet" data-pos="0" data-type="web">
<a href="/go/v1/cloaked"><div>Bigeye</div><div>https:// bigeye.com › blog › agent-trust</div>
<div class="search-snippet-title">What is an agent trust platform?</div></a>
<div class="generic-snippet"><span>June 7, 2026 -</span>
<span>AI trust platforms compared in depth.</span></div></div></body></html>"""

def test_ddg_html_parser_and_block():
    out = fetch_ddg_html("agent trust", getter=lambda u: DDG_HTML)
    assert out[0].url == "https://example.com/trust" and out[0].index == "duckduckgo_html"
    assert "Trust" in out[0].title and "<b>" not in out[0].snippet
    try:
        fetch_ddg_html("x", getter=lambda u: "<html>anomaly captcha</html>")
        assert False
    except IndexBlocked:
        pass

def test_bing_rss_parser():
    out = fetch_bing_rss("agent trust", getter=lambda u: BING_RSS)
    assert out[0].url == "https://site.example/a" and out[0].publisher == "site.example"
    assert out[0].index == "bing_rss" and "one" in out[0].snippet

def test_brave_html_parser():
    out = fetch_brave_html("agent trust", getter=lambda u: BRAVE_HTML)
    assert out[0].url == "https://bigeye.com/blog/agent-trust"
    assert "agent trust platform" in out[0].title.lower()
    assert out[0].index == "brave_html"

def test_commoncrawl_parser():
    def getter(url):
        if "collinfo" in url:
            return json.dumps([{"id": "CC-MAIN-2026-51"}])
        assert "matchType=domain" in url
        return json.dumps({"url": "https://example.com/trust", "timestamp": "20261201000000",
                           "status": "200", "mime": "text/html"})
    out = fetch_commoncrawl("example.com trust", getter=getter)
    assert out[0].kind == "crawl_record" and out[0].date == "2026-12-01"
    assert "not a keyword" in out[0].snippet

def test_internet_archive_parser():
    payload = {"response": {"docs": [{"identifier": "agent-trust-2026",
        "title": "Agent Trust Report", "description": ["A <b>report</b> on trust."],
        "date": "2026-01-01T00:00:00Z", "creator": ["A. Author"]}]}}
    out = fetch_internet_archive("agent trust", getter=lambda u: payload)
    assert out[0].url == "https://archive.org/details/agent-trust-2026"
    assert out[0].authors == "A. Author" and "<b>" not in out[0].snippet

def test_dedupe_and_rank():
    a = Source("Agent Trust Guide", "https://www.example.com/trust/?utm_source=x",
               "short", "example.com", "web_result", index="bing_rss")
    b = Source("Agent Trust Guide", "https://example.com/trust",
               "a much longer snippet about agent trust verification",
               "example.com", "web_result", index="brave_html")
    c = Source("Unrelated Cooking", "https://food.example/x",
               "recipes and cooking tips for dinner", "food.example", "web_result",
               index="bing_rss")
    deduped = dedupe_sources([a, b, c])
    assert len(deduped) == 2
    merged = [s for s in deduped if "example.com/trust" in s.url][0]
    assert set(merged.index.split("+")) == {"bing_rss", "brave_html"}
    assert "longer snippet" in merged.snippet
    ranked = rank_sources("agent trust verification", deduped)
    assert ranked[0].url.endswith("/trust") and ranked[0].score > ranked[1].score
    assert normalize_url("https://www.Example.com/a/?utm_medium=m&x=1") == "example.com/a?x=1"

def test_parallel_fetch_all_records_failures():
    def slow(q, limit=3):
        time.sleep(0.25)
        return [Source("T " + q, "https://a.example/" + q, "snippet text here ok",
                       "a.example", "web_result")]
    def boom(q, limit=3):
        raise IndexBlocked("blocked")
    started = time.monotonic()
    sources, audit = fetch_all("q", fetchers={"one": slow, "two": slow, "bad": boom})
    elapsed = time.monotonic() - started
    assert elapsed < 0.45, f"not parallel: {elapsed:.2f}s"
    assert len(sources) == 1  # same URL deduped, indexes merged
    assert set(sources[0].index.split("+")) == {"one", "two"}
    bad = [a for a in audit if a["source_api"] == "bad"][0]
    assert bad["status"] == "error" and bad["error"] == "IndexBlocked"

def test_parse_company_query_ar_en():
    ar = parse_company_query("شركات التقنية في ليبيا")
    assert ar["iso2"] == "LY" and ar["country_qid"] == "Q1016"
    assert ar["industry_qid"] == "Q1058914"
    en = parse_company_query("fintech companies in Egypt")
    assert en["iso2"] == "EG" and "fintech" in en["sector_text"]

def test_company_registry_parsers():
    gleif = {"data": [{"attributes": {"lei": "549300EXAMPLE123456",
        "entity": {"legalName": {"name": "Example Fintech Ltd"}, "status": "ACTIVE",
                   "legalAddress": {"city": "Tripoli", "country": "LY"}},
        "registration": {"initialRegistrationDate": "2024-01-01"}}}]}
    out = fetch_gleif("fintech", "LY", getter=lambda u: gleif)
    assert out[0].title == "Example Fintech Ltd" and "549300" in out[0].url
    wiki = {"results": {"bindings": [{"company": {"value": "https://www.wikidata.org/entity/Q1"},
        "companyLabel": {"value": "Libya Tech Co"},
        "countryLabel": {"value": "Libya"}, "industryLabel": {"value": "software"},
        "website": {"value": "https://libyatech.example"}}]}}
    out = fetch_wikidata_companies("Q1016", "Q1058914", getter=lambda u: wiki)
    assert out[0].url == "https://libyatech.example" and out[0].publisher == "Wikidata"
    sec = {"hits": {"hits": [{"_source": {"display_names": ["EXAMPLE CORP (CIK 000123)"],
        "ciks": ["0000000123"], "form": "10-K", "file_date": "2026-02-01"}}]}}
    out = fetch_sec_edgar("fintech", getter=lambda u: sec)
    assert out[0].title == "Example Corp" and "CIK=123" in out[0].url
    gh = {"items": [{"login": "example-org", "html_url": "https://github.com/example-org",
                     "score": 9.5}]}
    out = fetch_github_orgs("fintech", getter=lambda u: gh)
    assert out[0].kind == "company_record" and out[0].index == "github_orgs"

def test_companies_mode_end_to_end():
    def web(q, limit=5):
        return [Source("Fintech Libya overview", "https://news.example/fintech-libya",
                       "Fintech companies in Libya are growing with mobile payments "
                       "and digital banking services across the country.",
                       "news.example", "web_result", index="bing_rss")]
    def gleif(sector, limit=8):
        return [Source("Example Fintech Ltd", "https://search.gleif.org/#/record/LEI1",
                       "Legal entity registered in Tripoli, LY.", "GLEIF",
                       "company_record", index="gleif")]
    eng = ResearchEngine(fetchers={"bing_rss": web, "gleif": gleif})
    d = eng.research("شركات التقنية المالية في ليبيا", mode="companies").to_dict()
    assert d["mode"] == "companies" and d["companies"]
    assert d["companies"][0]["name"] == "Example Fintech Ltd"
    assert d["company_query"]["iso2"] == "LY"
    assert "bing_rss" in d["search_coverage"]["indexes_queried"]
    assert "millions of sites" in d["search_coverage"]["note"]
    assert "Example Fintech" in eng.research(
        "شركات التقنية المالية في ليبيا", mode="companies").to_html()

def test_all_fetchers_registered():
    expected = {"wikipedia", "duckduckgo", "crossref", "openalex", "arxiv",
                "semantic_scholar", "github", "duckduckgo_html", "bing_rss",
                "brave_html", "common_crawl", "internet_archive"}
    assert expected <= set(ALL_FETCHERS)
    assert set(WEB_FETCHERS) == {"duckduckgo_html", "bing_rss", "brave_html",
                                 "common_crawl", "internet_archive"}

if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t(); print("PASS", t.__name__)
    print(f"{len(tests)}/{len(tests)} v3 tests pass")
