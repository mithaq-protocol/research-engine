"""Premium Material 3 visuals for «ميثاق للبحث Mithaq Research AI».

Dark emerald + gold, Arabic RTL friendly, mobile-first. Server-side SVG
charts/graph (no JS libs) + shared card CSS used by HTML export.
"""
import html, math

EMERALD = "#10b981"; EMERALD_D = "#064e3b"; GOLD = "#d4af37"
GOLD_L = "#f0d98c"; INK = "#071410"; SURFACE = "#0c1f18"; LINE = "#1d3a2e"
TEXT = "#e9f5ee"; MUTED = "#9db8a9"; SKY = "#5eead4"; ROSE = "#fb7185"

CARD_CSS = """
:root{--emerald:#10b981;--gold:#d4af37;--gold-l:#f0d98c;--ink:#071410;
--surface:#0c1f18;--surface2:#10291f;--line:#1d3a2e;--text:#e9f5ee;--muted:#9db8a9}
*{box-sizing:border-box}body{margin:0;background:
radial-gradient(900px 500px at 85% -10%,rgba(16,185,129,.22),transparent 60%),
radial-gradient(700px 420px at 0% 0%,rgba(212,175,55,.14),transparent 55%),var(--ink);
color:var(--text);font-family:"Segoe UI",system-ui,-apple-system,"Noto Kufi Arabic",Tahoma,sans-serif;
line-height:1.75}
main{max-width:920px;margin:auto;padding:20px 16px 48px}
.brand{display:flex;gap:14px;align-items:center;margin:10px 0 22px}
.mark{width:54px;height:54px;border-radius:16px;display:grid;place-items:center;
font-size:28px;font-weight:800;color:#071410;background:linear-gradient(135deg,var(--gold-l),var(--gold) 55%,#9a7b24);
box-shadow:0 10px 30px rgba(212,175,55,.35)}
.bname{font-size:26px;font-weight:800;letter-spacing:.2px}
.bsub{color:var(--muted);font-size:13px}
.hero{background:linear-gradient(160deg,var(--surface2),var(--surface));
border:1px solid var(--line);border-radius:28px;padding:26px;margin-bottom:16px;
box-shadow:0 24px 60px rgba(0,0,0,.45)}
.hero h1{margin:0 0 14px;font-size:clamp(22px,5vw,34px);line-height:1.45}
.ring{--p:0;width:104px;height:104px;border-radius:50%;display:grid;place-items:center;
background:conic-gradient(var(--gold) calc(var(--p)*1%),#173528 0);margin:8px 0 14px}
.ring span{width:82px;height:82px;border-radius:50%;background:var(--ink);
display:grid;place-items:center;font-weight:800;font-size:20px;color:var(--gold-l)}
.card{background:var(--surface);border:1px solid var(--line);border-radius:24px;
padding:20px 22px;margin:14px 0;box-shadow:0 16px 40px rgba(0,0,0,.35)}
.card.gold{border-color:rgba(212,175,55,.45);
background:linear-gradient(160deg,rgba(212,175,55,.08),var(--surface) 55%)}
h2{margin:0 0 14px;font-size:19px;color:var(--gold-l)}
a{color:#6ee7b7;text-decoration:none}a:hover{text-decoration:underline}
.meta{color:var(--muted);font-size:13px}
.summary{white-space:pre-wrap;font-size:16px}
ol.plain{list-style:none;margin:0;padding:0}
.claim{padding:12px 0;border-bottom:1px solid var(--line)}
.claim:last-child{border-bottom:0}.claim p{margin:0 0 6px}
.chip{display:inline-block;padding:1px 10px;border-radius:99px;font-size:12px;
background:#173528;color:#6ee7b7;border:1px solid var(--line)}
.chip.corroborated{background:rgba(16,185,129,.18);color:#34d399}
.chip.single_source{background:rgba(212,175,55,.15);color:var(--gold-l)}
.src{display:flex;gap:12px;padding:12px 0;border-bottom:1px solid var(--line)}
.src:last-child{border-bottom:0}.src p{margin:4px 0 0;color:#cfe6d8;font-size:14px}
.num{flex:0 0 30px;height:30px;border-radius:10px;display:grid;place-items:center;
background:linear-gradient(135deg,var(--emerald),#047857);color:#fff;font-weight:700;font-size:13px}
footer{text-align:center;color:var(--muted);font-size:13px;margin-top:26px}
.bar{margin:8px 0}.bar small{color:var(--muted)}
"""

def _bar(label, value, color=GOLD):
    v = max(0.0, min(1.0, float(value or 0)))
    return (f'<div class="bar"><small>{html.escape(str(label))} — {v:.2f}</small>'
            f'<svg width="100%" height="14" preserveAspectRatio="none" '
            f'viewBox="0 0 320 14"><rect width="320" height="14" rx="7" fill="#173528"/>'
            f'<rect width="{int(320*v)}" height="14" rx="7" fill="{color}"/></svg></div>')

def card_svg_charts(d):
    parts = ['<section class="card"><h2>مؤشرات البحث · Research signals</h2>']
    parts.append(_bar("الثقة المعايرة · Calibrated confidence", d.get("confidence", 0)))
    parts.append(_bar("متوسط مصداقية المصادر · Avg source credibility",
                      d.get("source_credibility_avg", 0), SKY))
    verdicts = {}
    for c in d.get("claims", []):
        verdicts[c["verdict"]] = verdicts.get(c["verdict"], 0) + 1
    total = max(1, sum(verdicts.values()))
    for k, v in sorted(verdicts.items()):
        parts.append(_bar(f"Claims: {k} ({v})", v / total, EMERALD))
    parts.append(graph_svg(d.get("graph") or {}))
    parts.append("</section>")
    return "".join(parts)

def graph_svg(graph, size=520):
    nodes = (graph.get("nodes") or [])[:28]; edges = graph.get("edges") or []
    if not nodes:
        return ""
    pos, cx, cy, r = {}, size // 2, size // 2, size // 2 - 60
    for i, n in enumerate(nodes):
        if n["kind"] == "question":
            pos[n["id"]] = (cx, cy)
        else:
            a = 2 * math.pi * i / max(1, len(nodes) - 1)
            pos[n["id"]] = (int(cx + r * math.cos(a)), int(cy + r * math.sin(a)))
    colors = {"question": GOLD, "entity": SKY, "source": EMERALD, "claim": ROSE}
    out = [f'<svg viewBox="0 0 {size} {size}" width="100%" '
           f'style="max-width:{size}px;background:{INK};border:1px solid {LINE};'
           f'border-radius:20px">']
    for e in edges:
        if e["from"] in pos and e["to"] in pos:
            x1, y1 = pos[e["from"]]; x2, y2 = pos[e["to"]]
            col = "#ef4444" if e["relation"] == "contradicts" else "#24503c"
            out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
                       f'stroke="{col}" stroke-width="1"/>')
    for n in nodes:
        x, y = pos[n["id"]]
        out.append(f'<circle cx="{x}" cy="{y}" r="7" '
                   f'fill="{colors.get(n["kind"], "#fff")}">'
                   f'<title>{html.escape(n["label"])}</title></circle>')
        out.append(f'<text x="{x+9}" y="{y+3}" fill="{TEXT}" font-size="9">'
                   f'{html.escape(n["label"][:26])}</text>')
    out.append("</svg>")
    stats = graph.get("stats") or {}
    return (f'<h3 style="color:{GOLD_L}">رسم البحث · Research graph '
            f'({stats.get("nodes", 0)} nodes · {stats.get("edges", 0)} edges)</h3>'
            + "".join(out))
