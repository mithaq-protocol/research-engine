"""PDF + Word (.docx) export, stdlib only. DOCX supports Arabic RTL text;
PDF uses standard Helvetica (Latin) — Arabic lines are noted, use DOCX/HTML for Arabic."""
import io, re, zipfile
from xml.sax.saxutils import escape as xesc

def _lines(card):
    d = card if isinstance(card, dict) else card.to_dict()
    out = [d["question"], f"Confidence: {d['confidence']}  ·  {d['created_at']}", "",
           "Summary", d["summary"].get("text",""), f"({d['summary'].get('label','')})", "",
           "Validated claims"]
    for i, c in enumerate(d["claims"], 1):
        out.append(f"{i}. {c['text']}  [{c['verdict']} · {c['confidence']} · support {c['support_count']}]")
        out.append(f"   Source: {c['source_url']}")
    if d.get("contradictions"):
        out += ["", "Contradictions detected"]
        for k in d["contradictions"]:
            out.append(f"- claims {k['claim_a']+1} vs {k['claim_b']+1}: {', '.join(k['reasons'])}")
    if d.get("timeline"):
        out += ["", "Timeline"]
        for e in d["timeline"][:15]: out.append(f"- {e['date']}: {e['event']}")
    out += ["", "Sources"]
    for i, s in enumerate(d["sources"], 1):
        cred = (s.get("credibility") or {}).get("score","")
        out.append(f"[{i}] {s['title']} — {s['publisher']} {s.get('date','')} credibility {cred}")
        out.append(f"    {s['url']}")
    out += ["", d.get("honesty","")]
    return out

def to_docx(card):
    rtl = (card.get("language") if isinstance(card, dict) else card.language) == "ar"
    paras = []
    for i, line in enumerate(_lines(card)):
        style = ' w:val="Heading1"' if i == 0 else ""
        rtl_xml = "<w:bidi/>" if rtl else ""
        paras.append(f'<w:p><w:pPr>{rtl_xml}{("<w:pStyle"+style+"/>" if style else "")}</w:pPr>'
                     f'<w:r><w:t xml:space="preserve">{xesc(line)}</w:t></w:r></w:p>')
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
      '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
      f'<w:body>{"".join(paras)}</w:body></w:document>')
    ct = ('<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
      '<Default Extension="xml" ContentType="application/xml"/>'
      '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
    rels = ('<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct); z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)
    return buf.getvalue()

def _pdf_escape(t):
    t = re.sub(r"[^\x20-\x7E]", "?", t)  # Helvetica latin only; Arabic -> use DOCX/HTML
    return t.replace("\\","\\\\").replace("(","\\(").replace(")","\\)")
def to_pdf(card):
    lines = []
    for line in _lines(card):
        while len(line) > 95: lines.append(line[:95]); line = "  " + line[95:]
        lines.append(line)
    pages = [lines[i:i+48] for i in range(0, max(1,len(lines)), 48)]
    objs, offsets = [], []
    def obj(body): objs.append(body if isinstance(body, bytes) else body.encode()); return len(objs)
    font = obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids = []
    for page in pages:
        content = ["BT /F1 10 Tf 50 790 Td 13 TL"]
        for line in page:
            content.append(f"({_pdf_escape(line)}) Tj T*")
        content.append("ET")
        stream = "\n".join(content).encode()
        cid = obj(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
        page_ids.append((cid, None))
    kids = []
    pages_id_placeholder = len(objs) + len(page_ids) + 1
    for cid, _ in page_ids:
        pid = obj(f"<< /Type /Page /Parent {pages_id_placeholder} 0 R /MediaBox [0 0 595 842] "
                  f"/Contents {cid} 0 R /Resources << /Font << /F1 {font} 0 R >> >> >>")
        kids.append(pid)
    pages_id = obj(f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>")
    assert pages_id == pages_id_placeholder
    catalog = obj(f"<< /Type /Catalog /Pages {pages_id} 0 R >>")
    out = io.BytesIO(); out.write(b"%PDF-1.4\n")
    for i, body in enumerate(objs, 1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n".encode()); out.write(body); out.write(b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode())
    for o in offsets: out.write(f"{o:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objs)+1} /Root {catalog} 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
    return out.getvalue()
