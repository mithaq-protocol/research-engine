"""Self-improving memory for «ميثاق للبحث Mithaq Research AI».

The brain learns from every card it produces and from user feedback:
- source reliability memory: per publisher/index, how often its claims were
  corroborated vs contradicted, plus thumbs up/down on cards citing it.
  Future ranking multiplies a source score by a bounded boost (0.8–1.2).
- query-strategy memory: which expansion angles (statistics / companies /
  criticism / recent / definition) yielded corroborated claims; future
  expansion orders angles by learned yield.
- feedback: thumbs up/down per card, folded into both memories.

All state lives in SQLite (same RESEARCH_DB file). Learning is heuristic
and bounded: it re-orders evidence, it never invents or suppresses sources,
and every application is recorded in the card audit trail.
"""
import json, os, sqlite3, threading, time

DB = os.environ.get("RESEARCH_DB",
                    os.path.join(os.path.dirname(__file__), "..", "cards.db"))
_lock = threading.Lock()

STRATEGIES = ("statistics", "companies", "criticism", "recent", "definition")

def _db():
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS brain_source_memory("
              "key TEXT PRIMARY KEY, publisher TEXT, idx TEXT, seen INTEGER DEFAULT 0,"
              "corroborated INTEGER DEFAULT 0, contradicted INTEGER DEFAULT 0,"
              "single_source INTEGER DEFAULT 0, pos INTEGER DEFAULT 0,"
              "neg INTEGER DEFAULT 0, updated REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS brain_strategy_memory("
              "strategy TEXT PRIMARY KEY, runs INTEGER DEFAULT 0,"
              "claims INTEGER DEFAULT 0, corroborated INTEGER DEFAULT 0,"
              "confidence_sum REAL DEFAULT 0, pos INTEGER DEFAULT 0,"
              "neg INTEGER DEFAULT 0, updated REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS brain_feedback("
              "id INTEGER PRIMARY KEY AUTOINCREMENT, card_id TEXT, vote INTEGER,"
              "note TEXT, created REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS brain_cards("
              "card_id TEXT PRIMARY KEY, strategies TEXT, publishers TEXT,"
              "confidence REAL, created REAL)")
    return c

def _key(publisher, idx):
    return f"{(publisher or '').strip().lower()}|{(idx or '').split('+')[0]}"

# ---------- recording ----------
def record_card(card):
    """Learn from a finished card dict. Returns a summary event."""
    try:
        sources = card.get("sources", [])
        claims = card.get("claims", [])
        strategies = card.get("strategies_used", []) or []
        contradicted_urls = set()
        for k in card.get("contradictions", []):
            for side in ("claim_a", "claim_b"):
                i = k.get(side)
                if isinstance(i, int) and 0 <= i < len(claims):
                    contradicted_urls.add(claims[i].get("source_url", ""))
        by_url = {s.get("url", ""): s for s in sources}
        with _lock, _db() as c:
            for s in sources:
                key = _key(s.get("publisher"), s.get("index"))
                c.execute("INSERT INTO brain_source_memory(key,publisher,idx,seen,updated)"
                          " VALUES(?,?,?,1,?) ON CONFLICT(key) DO UPDATE SET"
                          " seen=seen+1, updated=excluded.updated",
                          (key, s.get("publisher", ""), s.get("index", ""), time.time()))
            for cl in claims:
                s = by_url.get(cl.get("source_url", ""))
                if not s:
                    continue
                key = _key(s.get("publisher"), s.get("index"))
                col = ("contradicted" if cl.get("source_url") in contradicted_urls
                       else "corroborated" if cl.get("verdict") == "corroborated"
                       else "single_source")
                c.execute(f"UPDATE brain_source_memory SET {col}={col}+1 WHERE key=?",
                          (key,))
            corr = sum(1 for cl in claims if cl.get("verdict") == "corroborated")
            for st in strategies:
                if st not in STRATEGIES:
                    continue
                c.execute("INSERT INTO brain_strategy_memory(strategy,runs,claims,"
                          "corroborated,confidence_sum,updated) VALUES(?,1,?,?,?,?)"
                          " ON CONFLICT(strategy) DO UPDATE SET runs=runs+1,"
                          " claims=claims+excluded.claims,"
                          " corroborated=corroborated+excluded.corroborated,"
                          " confidence_sum=confidence_sum+excluded.confidence_sum,"
                          " updated=excluded.updated",
                          (st, len(claims), corr, float(card.get("confidence") or 0),
                           time.time()))
            c.execute("INSERT OR REPLACE INTO brain_cards VALUES(?,?,?,?,?)",
                      (card.get("id", ""), json.dumps(strategies),
                       json.dumps(sorted({_key(s.get("publisher"), s.get("index"))
                                          for s in sources})),
                       float(card.get("confidence") or 0), time.time()))
        return {"step": "brain_learn", "sources_seen": len(sources),
                "claims": len(claims), "corroborated": corr,
                "strategies": strategies, "status": "ok"}
    except Exception as e:  # learning must never break research
        return {"step": "brain_learn", "status": "error", "error": type(e).__name__}

def record_feedback(card_id, vote, note=""):
    """Thumbs up (+1) / down (-1); folds into source + strategy memory."""
    vote = 1 if int(vote) > 0 else -1
    col = "pos" if vote > 0 else "neg"
    with _lock, _db() as c:
        c.execute("INSERT INTO brain_feedback(card_id,vote,note,created)"
                  " VALUES(?,?,?,?)", (card_id, vote, str(note)[:300], time.time()))
        row = c.execute("SELECT strategies,publishers FROM brain_cards"
                        " WHERE card_id=?", (card_id,)).fetchone()
        applied = {"sources": 0, "strategies": 0}
        if row:
            for key in json.loads(row[1] or "[]"):
                cur = c.execute(f"UPDATE brain_source_memory SET {col}={col}+1"
                                " WHERE key=?", (key,))
                applied["sources"] += cur.rowcount
            for st in json.loads(row[0] or "[]"):
                cur = c.execute(f"UPDATE brain_strategy_memory SET {col}={col}+1"
                                " WHERE strategy=?", (st,))
                applied["strategies"] += cur.rowcount
    return {"card_id": card_id, "vote": vote, "applied": applied,
            "known_card": bool(row)}

# ---------- applying ----------
def source_boost(publisher, idx):
    """Bounded ranking multiplier 0.8–1.2 from reliability memory."""
    try:
        with _db() as c:
            r = c.execute("SELECT corroborated,contradicted,pos,neg,seen"
                          " FROM brain_source_memory WHERE key=?",
                          (_key(publisher, idx),)).fetchone()
        if not r or (r[4] or 0) < 2:
            return 1.0
        corr, contra, pos, neg, _seen = [x or 0 for x in r]
        signal = (corr + 2 * pos) - (2 * contra + 2 * neg)
        return round(max(0.8, min(1.2, 1.0 + 0.04 * signal)), 3)
    except Exception:
        return 1.0

def apply_source_memory(sources):
    """Multiply source.score by learned boost; return audit event."""
    boosted = 0
    for s in sources:
        b = source_boost(s.publisher, s.index)
        if b != 1.0:
            s.score = round(max(0.0, min(1.0, s.score * b)), 4)
            boosted += 1
    if boosted:
        sources.sort(key=lambda s: s.score, reverse=True)
    return {"step": "brain_source_memory", "boosted": boosted,
            "status": "ok" if boosted else "no_memory_yet"}

def strategy_order():
    """Expansion angles ordered by learned corroboration yield."""
    scores = {s: 0.5 for s in STRATEGIES}  # neutral prior
    try:
        with _db() as c:
            rows = c.execute("SELECT strategy,runs,claims,corroborated,pos,neg"
                             " FROM brain_strategy_memory").fetchall()
        for st, runs, claims, corr, pos, neg in rows:
            if st in scores and runs:
                yield_rate = (corr or 0) / max(1, claims or 0)
                feedback = ((pos or 0) - (neg or 0)) / max(1, runs)
                scores[st] = round(0.65 * yield_rate + 0.35 * (0.5 + 0.5 * feedback), 4)
    except Exception:
        pass
    return sorted(STRATEGIES, key=lambda s: scores[s], reverse=True), scores

def learning_stats():
    try:
        with _db() as c:
            cards = c.execute("SELECT COUNT(*) FROM brain_cards").fetchone()[0]
            fb = c.execute("SELECT SUM(vote>0),SUM(vote<0) FROM brain_feedback").fetchone()
            top = c.execute("SELECT publisher,idx,seen,corroborated,contradicted,pos,neg"
                            " FROM brain_source_memory ORDER BY corroborated DESC,"
                            " seen DESC LIMIT 8").fetchall()
            strat = c.execute("SELECT strategy,runs,claims,corroborated,pos,neg"
                              " FROM brain_strategy_memory").fetchall()
        order, scores = strategy_order()
        return {"cards_learned": cards,
                "feedback": {"positive": int(fb[0] or 0), "negative": int(fb[1] or 0)},
                "strategy_order": order, "strategy_scores": scores,
                "strategies": [{"strategy": r[0], "runs": r[1], "claims": r[2],
                                "corroborated": r[3], "pos": r[4], "neg": r[5]}
                               for r in strat],
                "top_sources": [{"publisher": r[0], "index": r[1], "seen": r[2],
                                 "corroborated": r[3], "contradicted": r[4],
                                 "pos": r[5], "neg": r[6],
                                 "boost": source_boost(r[0], r[1])} for r in top],
                "note": "Bounded heuristic learning: re-orders evidence and query "
                        "angles; never invents or suppresses sources."}
    except Exception as e:
        return {"cards_learned": 0, "error": type(e).__name__}
