"""Build a fully offline HTML report from aggregate output files. No data files or network needed."""
import csv,json,html,sys
from pathlib import Path
directory=Path(__file__).resolve().parent/('reference' if '--reference' in sys.argv else 'results')
summary=json.loads((directory/'test_metrics.json').read_text())
def rows(f):
    with (directory/f).open() as stream:
        return list(csv.DictReader(stream))
def fmt(x):
    return f'{float(x):.5f}'
table=''
for row in rows('finalists.csv'):
    label=html.escape(row['candidate'].replace('__',' / '))
    css=' class="selected"' if row['selected']=='True' else ''
    table+=f'<tr{css}><td>{label}</td><td>{fmt(row["mean_ic"])}</td><td>{float(row["top20_net20_bp"]):.1f}</td></tr>'
basket=[[float(r['gross_bp']),float(r['traded'])] for r in rows('test_baskets.csv')]
yearbars=''.join(f'<div class="year"><span>{year}</span><span class="track"><span style="width:{min(100,1000*max(0,ic))}%"></span></span><span>{ic:.4f}</span></div>' for year,ic in summary['year_ic'].items())
doc="""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>NSE stock ranking | Five sessions</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f2f5f7;color:#1a3043;font:16px/1.55 system-ui,sans-serif}
main{max-width:970px;margin:auto;padding:5vw 22px}h1{font-size:clamp(30px,5vw,52px);line-height:1.12;margin:8px 0 15px;letter-spacing:-.04em}
small,b{color:#166656}small{font-size:12px;letter-spacing:.13em;font-weight:750}
section{padding:24px;background:white;border:1px solid #dae1e5;border-radius:14px;margin:18px 0}
h2{font-size:21px;margin:0 0 14px}p{max-width:82ch}p:last-child{margin-bottom:0}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:20px}.grid section{margin:0}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:14px}
td,th{border-bottom:1px solid #e2eced;text-align:right;padding:10px 6px}td:first-child,th:first-child{text-align:left}
.selected{background:#e3f5ed;color:#165e4c;font-weight:650}
.year{display:flex;gap:12px;align-items:center;margin:14px 0;font-variant-numeric:tabular-nums}
.track{flex:1;background:#eef2f6}.track span{display:block;background:#168272;height:14px}
.range{display:flex;align-items:center;gap:12px;flex-wrap:wrap}input{accent-color:#116c60;flex:1;min-width:150px}
.num{font-size:34px;font-weight:750;letter-spacing:-.04em}.stats{display:flex;justify-content:space-between;gap:13px;flex-wrap:wrap;margin:18px 0}
.sub{font-size:14px;color:#445a6e}canvas{width:100%;height:235px}
@media(max-width:800px){.grid{grid-template-columns:1fr}section{padding:16px}td,th{font-size:12px}}
</style>
<main><small>INDIA &nbsp; / &nbsp; NSE CASH MARKET &nbsp; / &nbsp; FIVE SESSIONS</small>
<h1>Stock ranking results</h1>
<p>Rank IC measures how closely predicted stock order matches realised return order each day. A value of zero indicates no rank correlation. It is not a percentage return.</p>
<div class="grid">
<section><small>01 &nbsp; VALIDATION &nbsp; 2021–23</small><h2>Four finalists</h2>
<table><thead><tr><th>Candidate</th><th>Rank IC</th><th>Net bp¹</th></tr></thead><tbody>@TABLE</tbody></table>
<p class="sub">The highlighted model was selected for ranking. ¹ Average five-session change of the top 20 after an assumed 20 basis points per side. Portfolio returns were not the selection criterion.</p></section>
<section><small>02 &nbsp; HELD-OUT TEST &nbsp; 2024–26</small><h2>Frozen winner only</h2>
<div class="num">@IC</div><div class="sub">Mean daily Rank IC over @DAYS sessions</div>
@YEARS
<p class="sub">Last decision with an observed outcome was @END. The last year is partial. No losing candidate was evaluated on this period.</p></section></div>
<section><small>03 &nbsp; SENSITIVITY ANALYSIS</small><h2>How much does turnover cost?</h2>
<p>Move the slider to change the assumed one-way cost. Each point on the chart is a five-session rebalance of the same 20-stock strategy. The index starts at 100.</p>
<label class="range" for="cost">One-way cost <input id="cost" type="range" min="0" max="80" value="20"><b id="rate"></b></label>
<div class="stats"><div>Average net bp<div class="num" id="net"></div></div><div>End index<div class="num" id="end"></div></div><div>Max drawdown<div class="num" id="dd"></div></div></div>
<canvas aria-label="Hypothetical index for a top 20 equal-weight basket over the test period" id="chart"></canvas>
<p class="sub">These are historical scenarios using adjusted opening prices. They assume full fills, no dividends and a flat cost per rupee traded. Missing outcomes contribute zero. The chart omits intraperiod drawdowns. Repeated analysis of this period cannot provide a fresh independent test.</p></section>
</main><script>
const rows=@ROWS;
const by=id=>document.getElementById(id);
function update(){
 let cost=+by("cost").value,nav=[100],peak=100,worst=0,total=0;
 for(let [g,t] of rows){let r=g-cost*t;total+=r;let x=nav.at(-1)*(1+r/10000);peak=Math.max(peak,x);worst=Math.min(worst,x/peak-1);nav.push(x)}
 by('rate').textContent=cost+' bp';by('net').textContent=(total/rows.length).toFixed(2);
 by('end').textContent=nav.at(-1).toFixed(1);by('dd').textContent=(100*worst).toFixed(1)+'%';
 let c=by('chart'),s=devicePixelRatio||1,w=c.clientWidth,h=c.clientHeight;c.width=w*s;c.height=h*s;
 let ctx=c.getContext('2d');ctx.scale(s,s);let lo=Math.floor(Math.min(...nav)/10)*10,hi=Math.ceil(Math.max(...nav)/10)*10;
 let Y=x=>12+(hi-x)*(h-44)/(hi-lo||1);
 ctx.fillStyle='#445a6e';ctx.font='12px system-ui';
 for(let x=lo;x<=hi;x+=10){ctx.strokeStyle=x===100?'#8294a0':'#e4e9ed';ctx.beginPath();ctx.moveTo(37,Y(x));ctx.lineTo(w-8,Y(x));ctx.stroke();ctx.fillText(x,4,Y(x)+4)}
 ctx.fillText('Jan 2024',37,h-5);ctx.fillText('Oct 2026',w-62,h-5);
 ctx.beginPath();nav.forEach((x,i)=>ctx.lineTo(37+(w-45)*i/rows.length,Y(x)));ctx.strokeStyle='#127767';ctx.lineWidth=2.3;ctx.stroke();
}
by('cost').oninput=update;window.onresize=update;update();
</script></html>"""
for key,val in [('TABLE',table),('IC',fmt(summary['mean_ic'])),('DAYS',str(summary['ic_days'])),('YEARS',yearbars),('END',summary['last']),('ROWS',json.dumps(basket))]:
    doc=doc.replace('@'+key,val)
(directory/'report.html').write_text(doc,encoding='utf-8')
print(directory/'report.html')
