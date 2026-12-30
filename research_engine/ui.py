"""Premium Material 3 dashboard for «ميثاق للبحث Mithaq Research AI».

Dark emerald + gold, Arabic RTL, mobile-first, no external assets.
"""
from .visuals import CARD_CSS

DASHBOARD = """<!DOCTYPE html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ميثاق للبحث | Mithaq Research AI</title>
<style>""" + CARD_CSS + """
.search{background:linear-gradient(160deg,var(--surface2),var(--surface));
border:1px solid rgba(212,175,55,.4);border-radius:28px;padding:22px;
box-shadow:0 24px 60px rgba(0,0,0,.5);margin-bottom:16px}
textarea{width:100%;min-height:74px;resize:vertical;padding:16px;border-radius:18px;
border:1px solid var(--line);background:#08170f;color:var(--text);font:inherit;
font-size:17px;box-sizing:border-box;outline:none}
textarea:focus{border-color:var(--emerald);box-shadow:0 0 0 3px rgba(16,185,129,.25)}
.modes{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}
.mode{padding:9px 16px;border-radius:99px;border:1px solid var(--line);
background:#0a1c13;color:var(--muted);cursor:pointer;font:inherit;font-size:14px}
.mode.on{background:linear-gradient(135deg,var(--emerald),#047857);color:#fff;
border-color:transparent;font-weight:700}
.go{width:100%;padding:16px;border:0;border-radius:18px;cursor:pointer;font:inherit;
font-size:17px;font-weight:800;color:#071410;
background:linear-gradient(135deg,var(--gold-l),var(--gold) 60%,#9a7b24);
box-shadow:0 14px 34px rgba(212,175,55,.35)}
.go:disabled{opacity:.55}
.examples{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}
.ex{font-size:13px;color:#6ee7b7;border:1px dashed #24503c;border-radius:99px;
padding:6px 12px;cursor:pointer;background:transparent;font-family:inherit}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin:14px 0}
.stat{background:var(--surface);border:1px solid var(--line);border-radius:20px;
padding:14px;text-align:center}
.stat b{display:block;font-size:22px;color:var(--gold-l)}
.stat span{color:var(--muted);font-size:12px}
.fb{display:flex;gap:10px;align-items:center;margin-top:14px}
.fb button{padding:10px 18px;border-radius:14px;border:1px solid var(--line);
background:#0a1c13;color:var(--text);cursor:pointer;font:inherit}
.fb button:hover{border-color:var(--gold)}
.spin{display:none;text-align:center;color:var(--gold-l);padding:22px}
.spin i{display:inline-block;width:34px;height:34px;border-radius:50%;
border:4px solid #173528;border-top-color:var(--gold);animation:sp 1s linear infinite}
@keyframes sp{to{transform:rotate(360deg)}}
.exports a{margin-inline-end:10px}
</style>
<main>
<header class="brand"><div class="mark">م</div><div>
<div class="bname">ميثاق للبحث</div>
<div class="bsub">Mithaq Research AI · عقل بحثي متخصص مفتوح المصدر، يتعلم من كل بطاقة ولا يخترع مصدراً</div>
</div></header>

<section class="search">
<textarea id="q" placeholder="اسأل سؤالاً بحثياً… مثال: شركات التقنية المالية في ليبيا"></textarea>
<div class="modes" id="modes">
<button class="mode on" data-m="auto">بحث عميق</button>
<button class="mode" data-m="compare">مقارنة A و B</button>
<button class="mode" data-m="factcheck">تحقق من ادعاء</button>
<button class="mode" data-m="companies">شركات حسب القطاع والدولة</button>
</div>
<button class="go" id="go" onclick="go()">ابحث الآن</button>
<div class="examples">
<button class="ex" onclick="ask(this)">كيف تثق الوكلاء قبل الصفقات؟</button>
<button class="ex" onclick="ask(this)">شركات التقنية في ليبيا</button>
<button class="ex" onclick="ask(this)">What is the agent economy?</button>
</div>
<p class="meta" style="margin-top:14px">بحث متوازٍ في فهارس الويب والبحث العلمي والأرشيف وسجلات الشركات،
تحقق متقاطع بين المصادر، وبطاقة بيانات موثقة. ملاحظة صادقة: لا محرك يزحف إلى ملايين المواقع عند كل سؤال؛
الفهارس التي نستعلمها تغطي مليارات الصفحات، ونحتفظ بأعلى النتائج مرتبة وبدون تكرار.</p>
</section>

<div class="stats" id="brainStats"></div>
<div class="spin" id="spin"><i></i><div>ميثاق للبحث يجمع الأدلة ويتحقق منها…</div></div>
<div id="out"></div>
<footer>ميثاق للبحث Mithaq Research AI — Qwen / DeepSeek مفتوحا الأوزان عبر Ollama أو llama.cpp ·
بلا مفاتيح وبلا مزود مغلق</footer>
</main>
<script>
let mode='auto', cardId=null;
document.querySelectorAll('.mode').forEach(b=>b.onclick=()=>{
 document.querySelectorAll('.mode').forEach(x=>x.classList.remove('on'));
 b.classList.add('on');mode=b.dataset.m;});
function ask(el){document.getElementById('q').value=el.textContent.trim();go();}
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function brain(){
 try{const d=await (await fetch('/api/brain')).json();const L=d.learning||{};
 document.getElementById('brainStats').innerHTML=
  '<div class="stat"><b>'+esc(d.brain.name_ar)+'</b><span>'+esc(d.label||'')+'</span></div>'+
  '<div class="stat"><b>'+(L.cards_learned||0)+'</b><span>بطاقة تعلم منها العقل</span></div>'+
  '<div class="stat"><b>'+((L.feedback||{}).positive||0)+' / '+((L.feedback||{}).negative||0)+'</b><span>تقييم إيجابي / سلبي</span></div>'+
  '<div class="stat"><b>'+esc((L.strategy_order||[])[0]||'—')+'</b><span>أقوى زاوية بحث متعلمة</span></div>';
 }catch(e){}}
async function feedback(v){
 if(!cardId)return;
 await fetch('/api/feedback',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({card_id:cardId,vote:v})});
 document.getElementById('fbmsg').textContent=v>0?'شكراً — تعلم العقل أن هذه البطاقة جيدة.':'شكراً — سيتعلم العقل من هذا التقييم.';
 brain();}
async function go(){
 const q=document.getElementById('q').value.trim();if(!q)return;
 const btn=document.getElementById('go');btn.disabled=true;
 document.getElementById('spin').style.display='block';
 try{
  const r=await fetch('/api/research',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({question:q,mode})});
  const d=await r.json();cardId=d.id;
  const pct=Math.round((d.confidence||0)*100);
  document.getElementById('out').innerHTML=
  '<section class="hero"><h1>'+esc(d.question)+'</h1>'+
  '<div class="ring" style="--p:'+pct+'"><span>'+pct+'%</span></div>'+
  '<div class="meta">الثقة المعايرة · '+esc(d.mode)+' · '+
  ((d.search_coverage)?'فهارس: '+esc((d.search_coverage.indexes_queried||[]).join(', '))+
   ' · وُجد '+d.search_coverage.results_found+' · احتُفظ '+d.search_coverage.results_kept:'')+'</div>'+
  '<p class="exports"><a href="/api/cards/'+d.id+'.json">JSON</a>'+
  '<a href="/api/cards/'+d.id+'.html">HTML</a><a href="/api/cards/'+d.id+'.pdf">PDF</a>'+
  '<a href="/api/cards/'+d.id+'.docx">Word</a></p>'+
  '<div class="fb"><span>هل أفادتك البطاقة؟</span>'+
  '<button onclick="feedback(1)">👍 نعم</button><button onclick="feedback(-1)">👎 لا</button>'+
  '<span class="meta" id="fbmsg"></span></div></section>'+
  (d.charts_svg||'')+
  '<section class="card gold"><h2>الخلاصة</h2><p class="summary">'+esc(d.summary.text)+'</p>'+
  '<div class="meta">'+esc(d.summary.label||'')+'</div></section>'+
  ((d.companies&&d.companies.length)?'<section class="card"><h2>الشركات</h2><ol class="plain">'+
   d.companies.map(c=>'<li class="claim"><a href="'+esc(c.url)+'" target="_blank" rel="noopener">'+
   esc(c.name)+'</a><div class="meta">'+esc((c.found_via||[]).join(', '))+' · '+
   esc(c.detail)+'</div></li>').join('')+'</ol></section>':'')+
  '<section class="card"><h2>ادعاءات مُتحقق منها</h2><ol class="plain">'+
  d.claims.map(c=>'<li class="claim"><p>'+esc(c.text)+'</p><div class="meta">'+
   '<span class="chip '+esc(c.verdict)+'">'+esc(c.verdict)+'</span> '+c.confidence+
   ' · دعم '+c.support_count+'</div></li>').join('')+'</ol></section>'+
  '<section class="card"><h2>المصادر</h2><ol class="plain">'+
  d.sources.map((s,i)=>'<li class="src"><span class="num">'+(i+1)+'</span><div>'+
   '<a href="'+esc(s.url)+'" target="_blank" rel="noopener">'+esc(s.title)+'</a>'+
   '<div class="meta">'+esc(s.publisher)+' · '+esc(s.index||'')+'</div>'+
   '<p>'+esc((s.snippet||'').slice(0,240))+'</p></div></li>').join('')+'</ol></section>';
  brain();
 }catch(e){document.getElementById('out').innerHTML=
  '<section class="card">حدث خطأ أثناء البحث، حاول مجدداً.</section>';}
 btn.disabled=false;document.getElementById('spin').style.display='none';}
brain();
</script></html>"""
