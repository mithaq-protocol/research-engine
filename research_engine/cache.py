"""SQLite TTL cache for source fetches + API keys & usage metering."""
import hashlib, json, os, secrets, sqlite3, threading, time
DB = os.environ.get("RESEARCH_DB", os.path.join(os.path.dirname(__file__), "..", "cards.db"))
_lock = threading.Lock()
def _db():
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS fetch_cache(k TEXT PRIMARY KEY, payload TEXT, expires REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS api_keys(khash TEXT PRIMARY KEY, name TEXT, created REAL, calls INTEGER DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS watchers(id TEXT PRIMARY KEY, topic TEXT, interval_hours REAL, "
              "last_run REAL, next_run REAL, last_card TEXT, created REAL)")
    return c
def cache_get(key):
    try:
        with _lock, _db() as c:
            r = c.execute("SELECT payload,expires FROM fetch_cache WHERE k=?", (key,)).fetchone()
        if r and r[1] > time.time(): return json.loads(r[0])
    except Exception: pass
    return None
def cache_put(key, payload, ttl=3600):
    try:
        with _lock, _db() as c:
            c.execute("INSERT OR REPLACE INTO fetch_cache VALUES(?,?,?)",
                      (key, json.dumps(payload, ensure_ascii=False), time.time()+ttl))
    except Exception: pass
def cache_stats():
    try:
        with _db() as c:
            n, alive = c.execute("SELECT COUNT(*), SUM(expires>?) FROM fetch_cache", (time.time(),)).fetchone()
        return {"entries": n or 0, "alive": int(alive or 0)}
    except Exception: return {"entries": 0, "alive": 0}
def create_api_key(name="default"):
    key = "re_" + secrets.token_urlsafe(24)
    kh = hashlib.sha256(key.encode()).hexdigest()
    with _lock, _db() as c:
        c.execute("INSERT INTO api_keys VALUES(?,?,?,0)", (kh, name[:80], time.time()))
    return key  # shown once; only hash stored
def check_api_key(key):
    if not key: return None
    kh = hashlib.sha256(key.encode()).hexdigest()
    with _lock, _db() as c:
        r = c.execute("SELECT name,calls FROM api_keys WHERE khash=?", (kh,)).fetchone()
        if not r: return None
        c.execute("UPDATE api_keys SET calls=calls+1 WHERE khash=?", (kh,))
    return {"name": r[0], "calls": r[1]+1}
def usage():
    with _db() as c:
        rows = c.execute("SELECT name,calls,created FROM api_keys ORDER BY calls DESC").fetchall()
    return [{"name": r[0], "calls": r[1], "created": r[2]} for r in rows]
# watchers
def add_watcher(topic, interval_hours=24):
    wid = hashlib.sha256((topic+str(time.time())).encode()).hexdigest()[:12]
    now = time.time()
    with _lock, _db() as c:
        c.execute("INSERT INTO watchers VALUES(?,?,?,?,?,?,?)",
                  (wid, topic[:300], max(0.01, float(interval_hours)), 0, now, "", now))
    return {"id": wid, "topic": topic, "interval_hours": interval_hours, "next_run": now}
def list_watchers():
    with _db() as c:
        rows = c.execute("SELECT id,topic,interval_hours,last_run,next_run,last_card FROM watchers").fetchall()
    return [{"id":r[0],"topic":r[1],"interval_hours":r[2],"last_run":r[3],"next_run":r[4],"last_card":r[5]} for r in rows]
def due_watchers(now=None):
    now = now or time.time()
    return [w for w in list_watchers() if w["next_run"] <= now]
def mark_watcher(wid, card_id):
    now = time.time()
    with _lock, _db() as c:
        r = c.execute("SELECT interval_hours FROM watchers WHERE id=?", (wid,)).fetchone()
        if r: c.execute("UPDATE watchers SET last_run=?,next_run=?,last_card=? WHERE id=?",
                        (now, now + r[0]*3600, card_id, wid))
def delete_watcher(wid):
    with _lock, _db() as c:
        cur = c.execute("DELETE FROM watchers WHERE id=?", (wid,))
    return cur.rowcount > 0
