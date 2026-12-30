"""API + Arabic/English dashboard. Stdlib only. Run: python3 -m research_engine.server"""
import json, os, sqlite3, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .engine import ResearchEngine
from . import __version__
from . import cache as cachemod
from .exporters import to_pdf, to_docx
from .visuals import card_svg_charts
from .brain import brain_status

DB = os.environ.get("RESEARCH_DB", os.path.join(os.path.dirname(__file__), "..", "cards.db"))
_lock = threading.Lock()
def _db():
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS cards(id TEXT PRIMARY KEY, question TEXT, "
              "confidence REAL, created_at TEXT, payload TEXT)")
    return c
def save(card):
    with _lock, _db() as c:
        c.execute("INSERT OR REPLACE INTO cards VALUES(?,?,?,?,?)",
                  (card.id, card.question, card.confidence, card.created_at, card.to_json()))
def get_card(cid):
    with _db() as c:
        r = c.execute("SELECT payload FROM cards WHERE id=?", (cid,)).fetchone()
    return json.loads(r[0]) if r else None
def list_cards():
    with _db() as c:
        rows = c.execute("SELECT id,question,confidence,created_at FROM cards "
                         "ORDER BY created_at DESC LIMIT 50").fetchall()
    return [{"id": r[0], "question": r[1], "confidence": r[2], "created_at": r[3]} for r in rows]

DASHBOARD = """<!DOCTYPE html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>محرك البحث المؤسسي | Research Engine</title>
<style>body{font-family:system-ui;background:#0b1220;color:#e8eef7;margin:0}
main{max-width:900px;margin:auto;padding:24px}h1{color:#d4af37}
.card{background:#131c30;border:1px solid #263453;border-radius:16px;padding:18px;margin:14px 0}
input{width:100%;padding:14px;border-radius:12px;border:1px solid #33477a;background:#0e1628;color:#fff;box-sizing:border-box}
button{background:#d4af37;border:0;padding:12px 22px;border-radius:12px;font-weight:700;cursor:pointer;margin-top:10px}
a{color:#7cc4ff}small{color:#9fb2cc}.badge{background:#1d2c4d;padding:2px 10px;border-radius:99px}</style>
<main><h1>🔎 محرك البحث المؤسسي</h1>
<p>بحث واسع متوازٍ في فهارس الويب والبحث العلمي والأرشيف وسجلات الشركات، تحقق متقاطع، وبطاقات بيانات منظمة.
<br><small>Broad parallel search across web, scholarly, archive and company-registry indexes · real cited sources · cross-source validation · structured cards</small>
<br><small>ملاحظة صادقة: لا يوجد محرك يزحف مباشرة إلى ملايين المواقع عند كل سؤال؛ الفهارس التي نستعلمها تغطي مليارات الصفحات والكيانات، ونحتفظ بأعلى النتائج مرتبة وبدون تكرار. / Honest note: no engine live-crawls millions of sites per query; the indexes we query already cover billions of pages/entities, and we keep the top-ranked deduplicated results.</small></p>
<div class="card"><input id="q" placeholder="اسأل سؤالاً بحثياً… / Ask a research question…">
<select id="mode" style="padding:12px;border-radius:12px"><option value="auto">بحث / Research</option><option value="compare">مقارنة A vs B</option><option value="factcheck">تحقق من ادعاء / Fact-check</option><option value="companies">شركات حسب القطاع والدولة / Companies by sector &amp; country</option></select> <button onclick="go()">ابحث / Research</button> <span id="st"></span></div>
<div id="out"></div></main>
<script>
async function go(){const q=document.getElementById('q').value.trim();if(!q)return;
document.getElementById('st').textContent='…جارٍ البحث من المصادر الحية';
const r=await fetch('/api/research',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({question:q,mode:document.getElementById('mode').value})});const d=await r.json();
document.getElementById('st').textContent='';
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
document.getElementById('out').innerHTML='<div class="card"><h2>'+esc(d.question)+'</h2>'+
'<p><span class="badge">الثقة / Confidence: '+d.confidence+'</span> '+
'<a href="/api/cards/'+d.id+'.json">JSON</a> · <a href="/api/cards/'+d.id+'.html">HTML</a> · <a href="/api/cards/'+d.id+'.pdf">PDF</a> · <a href="/api/cards/'+d.id+'.docx">Word</a></p>'+(d.charts_svg||'')+
((d.search_coverage)?'<p><small>فهارس / Indexes: '+esc((d.search_coverage.indexes_queried||[]).join(', '))+' · وُجد / found '+d.search_coverage.results_found+' · احتُفظ / kept '+d.search_coverage.results_kept+'</small></p>':'')+
'<p>'+esc(d.summary.text)+'</p>'+((d.companies&&d.companies.length)?'<h3>الشركات / Companies</h3><ol>'+d.companies.map(c=>'<li><a href="'+esc(c.url)+'" target="_blank" rel="noopener">'+esc(c.name)+'</a><br><small>'+esc((c.found_via||[]).join(', '))+' · '+esc(c.detail)+'</small></li>').join('')+'</ol>':'')+'<h3>ادعاءات مُتحقق منها / Claims</h3><ol>'+
d.claims.map(c=>'<li>'+esc(c.text)+'<br><small>'+esc(c.verdict)+' · '+c.confidence+
' · دعم '+c.support_count+'</small></li>').join('')+'</ol><h3>المصادر / Sources</h3><ol>'+
d.sources.map(s=>'<li><a href="'+esc(s.url)+'" target="_blank" rel="noopener">'+esc(s.title)+
'</a> — '+esc(s.publisher)+'</li>').join('')+'</ol></div>';}
</script></html>"""

class Handler(BaseHTTPRequestHandler):
    engine = ResearchEngine()
    def log_message(self, *a): pass
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path in ("/", "/index.html"): return self._send(200, DASHBOARD, "text/html; charset=utf-8")
        if self.path == "/health":
            return self._send(200, json.dumps({"status": "ok", "version": __version__,
                "brain": brain_status(),"sources": ["wikipedia","duckduckgo","crossref","openalex","arxiv","semantic_scholar","github","duckduckgo_html","bing_rss","brave_html","common_crawl","internet_archive"],"company_sources": ["gleif","wikidata","sec_edgar","github_orgs"],"cache": cachemod.cache_stats(), "watchers": len(cachemod.list_watchers())}))
        if self.path == "/api/usage":
            return self._send(200, json.dumps({"keys": cachemod.usage(),
                                               "cache": cachemod.cache_stats()}, ensure_ascii=False))
        if self.path == "/api/watchers":
            return self._send(200, json.dumps(cachemod.list_watchers(), ensure_ascii=False))
        if self.path == "/api/cards": return self._send(200, json.dumps(list_cards(), ensure_ascii=False))
        if self.path.startswith("/api/cards/"):
            tail = self.path[len("/api/cards/"):]
            cid, _, ext = tail.partition(".")
            card = get_card(cid)
            if not card: return self._send(404, json.dumps({"error": "not found"}))
            if ext == "pdf": return self._send(200, to_pdf(card), "application/pdf")
            if ext == "docx":
                return self._send(200, to_docx(card),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
            if ext == "html":
                from .engine import ResearchCard
                extra = {k: card[k] for k in ("contradictions","timeline","entities","graph",
                         "calibration","comparison","factcheck","source_credibility_avg","hop_entities",
                         "companies","company_query","search_coverage")
                         if k in card}
                rc = ResearchCard(card["id"], card["question"], card["language"], card["created_at"],
                                  card["plan"], card["sources"], card["claims"], card["confidence"],
                                  card["summary"], card["audit_trail"], card.get("mode","research"), extra)
                return self._send(200, rc.to_html(), "text/html; charset=utf-8")
            return self._send(200, json.dumps(card, ensure_ascii=False, indent=2))
        return self._send(404, json.dumps({"error": "not found"}))
    def do_POST(self):
        if self.path in ("/api/keys", "/api/watchers", "/api/watchers/run") or \
           self.path.startswith("/api/watchers/"):
            try:
                n = int(self.headers.get("Content-Length") or 0)
                d = json.loads(self.rfile.read(n) or b"{}") if n else {}
                if self.path == "/api/keys":
                    key = cachemod.create_api_key(str(d.get("name","default")))
                    return self._send(201, json.dumps({"api_key": key,
                        "note": "Shown once; only its hash is stored."}))
                if self.path == "/api/watchers":
                    w = cachemod.add_watcher(str(d.get("topic","")),
                                             float(d.get("interval_hours", 24)))
                    return self._send(201, json.dumps(w, ensure_ascii=False))
                if self.path == "/api/watchers/run":
                    ran = []
                    for w in cachemod.due_watchers():
                        card = self.engine.research(w["topic"])
                        save(card); cachemod.mark_watcher(w["id"], card.id)
                        ran.append({"watcher": w["id"], "topic": w["topic"], "card": card.id})
                    return self._send(200, json.dumps({"ran": ran}, ensure_ascii=False))
                wid = self.path[len("/api/watchers/"):].removesuffix("/delete")
                return self._send(200, json.dumps({"deleted": cachemod.delete_watcher(wid)}))
            except Exception as e:
                return self._send(400, json.dumps({"error": type(e).__name__}))
        if self.path != "/api/research": return self._send(404, json.dumps({"error": "not found"}))
        key = self.headers.get("X-API-Key","")
        if key:
            if not cachemod.check_api_key(key):
                return self._send(401, json.dumps({"error": "invalid api key"}))
        elif os.environ.get("RESEARCH_REQUIRE_KEY") == "1":
            return self._send(401, json.dumps({"error": "X-API-Key required"}))
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 65536: return self._send(413, json.dumps({"error": "too large"}))
            d = json.loads(self.rfile.read(n) or b"{}")
            mode = str(d.get("mode","auto"))
            if mode not in ("auto","research","compare","factcheck","companies"): mode = "auto"
            card = self.engine.research(str(d.get("question", "")),
                                        per_source=max(1, min(10, int(d.get("per_source", 5)))),
                                        mode=mode,
                                        hops=max(1, min(2, int(d.get("hops", 2)))))
            save(card)
            payload = card.to_dict(); payload["charts_svg"] = card_svg_charts(payload)
            return self._send(200, json.dumps(payload, ensure_ascii=False))
        except ValueError as e:
            return self._send(400, json.dumps({"error": str(e)}))
        except Exception as e:
            return self._send(500, json.dumps({"error": type(e).__name__}))

def main():
    port = int(os.environ.get("PORT", "8095"))
    print(f"Research Engine v{__version__} on http://0.0.0.0:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
if __name__ == "__main__": main()
