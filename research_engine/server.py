"""API + premium dashboard for «ميثاق للبحث Mithaq Research AI». Stdlib only.
Run: python3 -m research_engine.server"""
import json, os, sqlite3, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .engine import ResearchEngine
from . import __version__
from . import cache as cachemod
from .exporters import to_pdf, to_docx
from .visuals import card_svg_charts
from .brain import brain_status, BRAIN_IDENTITY
from . import learning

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

from .ui import DASHBOARD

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
                "brain": brain_status(), "learning": learning.learning_stats(),"sources": ["wikipedia","duckduckgo","crossref","openalex","arxiv","semantic_scholar","github","duckduckgo_html","bing_rss","brave_html","common_crawl","internet_archive"],"company_sources": ["gleif","wikidata","sec_edgar","github_orgs"],"cache": cachemod.cache_stats(), "watchers": len(cachemod.list_watchers())}))
        if self.path == "/api/brain":
            st = brain_status()
            return self._send(200, json.dumps(
                {**st, "learning": learning.learning_stats()}, ensure_ascii=False))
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
                         "companies","company_query","search_coverage","strategies_used","learning","brain")
                         if k in card}
                rc = ResearchCard(card["id"], card["question"], card["language"], card["created_at"],
                                  card["plan"], card["sources"], card["claims"], card["confidence"],
                                  card["summary"], card["audit_trail"], card.get("mode","research"), extra)
                return self._send(200, rc.to_html(), "text/html; charset=utf-8")
            return self._send(200, json.dumps(card, ensure_ascii=False, indent=2))
        return self._send(404, json.dumps({"error": "not found"}))
    def do_POST(self):
        if self.path in ("/api/keys", "/api/watchers", "/api/watchers/run",
                         "/api/feedback") or \
           self.path.startswith("/api/watchers/"):
            try:
                n = int(self.headers.get("Content-Length") or 0)
                d = json.loads(self.rfile.read(n) or b"{}") if n else {}
                if self.path == "/api/feedback":
                    vote = int(d.get("vote", 0))
                    if vote not in (1, -1) or not str(d.get("card_id", "")).strip():
                        return self._send(400, json.dumps(
                            {"error": "card_id and vote (+1/-1) required"}))
                    return self._send(200, json.dumps(
                        learning.record_feedback(str(d["card_id"]), vote,
                                                 str(d.get("note", ""))),
                        ensure_ascii=False))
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
    print(f"ميثاق للبحث Mithaq Research AI v{__version__} on http://0.0.0.0:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
if __name__ == "__main__": main()
