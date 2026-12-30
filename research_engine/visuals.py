"""SVG charts + research graph rendering (server-side, no JS libs)."""
import html, math
def _bar(label, value, color="#d4af37", w=320):
    v = max(0.0, min(1.0, float(value or 0)))
    return (f'<div style="margin:4px 0"><small>{html.escape(str(label))} — {v:.2f}</small>'
            f'<svg width="{w}" height="14"><rect width="{w}" height="14" rx="7" fill="#263453"/>'
            f'<rect width="{int(w*v)}" height="14" rx="7" fill="{color}"/></svg></div>')
def card_svg_charts(d):
    parts = ['<section><h2>Charts</h2>']
    parts.append(_bar("Calibrated confidence", d.get("confidence",0)))
    parts.append(_bar("Avg source credibility", d.get("source_credibility_avg",0), "#7cc4ff"))
    verdicts = {}
    for c in d.get("claims", []): verdicts[c["verdict"]] = verdicts.get(c["verdict"],0)+1
    total = max(1, sum(verdicts.values()))
    for k, v in sorted(verdicts.items()):
        parts.append(_bar(f"Claims: {k} ({v})", v/total, "#4ade80"))
    parts.append(graph_svg(d.get("graph") or {}))
    parts.append("</section>")
    return "".join(parts)
def graph_svg(graph, size=520):
    nodes = (graph.get("nodes") or [])[:28]; edges = graph.get("edges") or []
    if not nodes: return ""
    pos, cx, cy, r = {}, size//2, size//2, size//2 - 60
    for i, n in enumerate(nodes):
        if n["kind"] == "question": pos[n["id"]] = (cx, cy)
        else:
            a = 2*math.pi*i/max(1,len(nodes)-1)
            pos[n["id"]] = (int(cx + r*math.cos(a)), int(cy + r*math.sin(a)))
    colors = {"question":"#d4af37","entity":"#7cc4ff","source":"#4ade80","claim":"#f472b6"}
    out = [f'<svg width="{size}" height="{size}" style="max-width:100%;background:#0b1220;border-radius:16px">']
    for e in edges:
        if e["from"] in pos and e["to"] in pos:
            x1,y1 = pos[e["from"]]; x2,y2 = pos[e["to"]]
            col = "#ef4444" if e["relation"]=="contradicts" else "#33477a"
            out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" stroke-width="1"/>')
    for n in nodes:
        x,y = pos[n["id"]]
        out.append(f'<circle cx="{x}" cy="{y}" r="7" fill="{colors.get(n["kind"],"#fff")}">'
                   f'<title>{html.escape(n["label"])}</title></circle>')
        out.append(f'<text x="{x+9}" y="{y+3}" fill="#e8eef7" font-size="9">'
                   f'{html.escape(n["label"][:26])}</text>')
    out.append("</svg>")
    stats = graph.get("stats") or {}
    return (f'<h3>Research graph ({stats.get("nodes",0)} nodes · {stats.get("edges",0)} edges)</h3>'
            + "".join(out))
