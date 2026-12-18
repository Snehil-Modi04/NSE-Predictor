'use strict';
const $=id=>document.getElementById(id);
const esc=x=>String(x).replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
const inr=v=>v==null?'—':'₹'+Number(v).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
const day=(v,form='full')=>new Date(v+'T12:00:00Z').toLocaleDateString('en-GB',{timeZone:'UTC',day:'numeric',month:'short',...(form=='full'?{year:'numeric'}:form=='week'?{weekday:'short'}:{})});
const pct=v=>(v>0?'+':'')+v.toFixed(2)+'%';
const probability=s=>s.up>=.5?(100*s.up).toFixed(1)+'% up':(100*(1-s.up)).toFixed(1)+'% flat or down';
const tone=s=>s.move>.005?'#087665':s.move<-.005?'#b13c39':'#64748b';
const fmt=s=>inr(s.estimate)+' ± '+inr(s.margin);
let names={},last='',sym=localStorage.getItem('cb_ticker')||'RELIANCE',data=null,range=20,tab='replay',hits=[],active=0,version=0;
async function api(route,params={},body=null){
 const response=await fetch('/api/'+route+'?'+new URLSearchParams(params),body===null?{}:{method:'POST',headers:{'X-Local':'1'},body});
 const d=await response.json();
 if(!response.ok)throw Error(d.error||'Unable to retrieve prices.');
 return d;
}
function note(msg){$('notice').hidden=!msg;$('notice').textContent=msg}
const warn=e=>note(e.message||'Could not connect to the local server.');
async function info(init=false){
 const r=await api('info',init?{names:1}:{});
 if(init)names=r.names;
 const changed=last&&last!==r.last;
 last=r.last;
 $('asof').textContent=(r.due?'Cached · ':'NSE close · ')+day(last);
 $('source').textContent='NSE · '+Object.keys(names).length.toLocaleString('en-IN')+' symbols · '+day(last);
 $('count').textContent=r.count;
 $('sync').disabled=!r.online||r.state.working;
 $('sync').title=r.online?'Check for new NSE end-of-day files':'Offline mode';
 if(r.due)note('Data through '+day(last)+'. '+(r.online?r.state.message:'Offline mode. Start without --offline or import a CSV.'));
 if(changed){await load(sym);if(location.hash=='#tracked')await tracked()}
 return r;
}
function search(){
 let text=$('q').value.toLowerCase().trim();
 const norm=s=>s.toLowerCase().replace(/[^a-z0-9]/g,'');
 const query=norm(text);
 hits=text?Object.keys(names).map(k=>{
  const key=norm(k),name=norm(names[k]);
  let weight=k.toLowerCase()===text?0:key===query?1:key.startsWith(query)?2:name.startsWith(query)?3:key.includes(query)?4:name.includes(query)?5:10;
  return [k,weight];
 }).filter(x=>x[1]<9).sort((a,b)=>a[1]-b[1]||a[0].length-b[0].length).slice(0,7).map(x=>x[0]):['RELIANCE','TCS','HDFCBANK','INFY','SBIN'].filter(s=>names[s]);
 active=0;showHits();
}
function showHits(){
 $('hits').hidden=false;
 $('hits').innerHTML=hits.map((k,i)=>'<button data-i="'+i+'" class="'+(active===i?'focus':'')+'">'+esc(k)+'<span>'+esc(names[k])+'</span></button>').join('')||'<div>No match in the NSE snapshot.</div>';
}
function choose(i){
 if(!hits[i])return;
 $('q').value='';$('q').blur();$('hits').hidden=true;
 load(hits[i]);
}
$('q').onfocus=search;$('q').oninput=search;
$('hits').onclick=e=>{const b=e.target.closest('button');if(b)choose(+b.dataset.i)};
document.addEventListener('click',e=>{if(!$('picker').contains(e.target))$('hits').hidden=true});
document.addEventListener('keydown',e=>{
 if(e.key=='/'&&document.activeElement!==$('q')&&!$('forecast').hidden&&!$('method').open){e.preventDefault();$('q').focus()}
 if(e.key=='Escape')$('hits').hidden=true;
});
$('q').onkeydown=e=>{
 if(e.key=='Enter'){choose(active);return}
 if(hits.length&&['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();active=(active+(e.key=='ArrowDown'?1:-1)+hits.length)%hits.length;showHits()}
};
async function load(k){
 const v=++version;sym=k;$('loading').hidden=false;
 $('error').hidden=true;$('detail').hidden=true;
 try{
  const next=await api('outlook',{sym:k});
  if(v!==version)return;
  data=next;localStorage.setItem('cb_ticker',k);
  $('detail').hidden=false;
  $('company').innerHTML='<h2>'+esc(data.name)+'</h2><span class="tag">'+esc(k)+'</span>';
  const move=data.base-data.prev;
  $('headline').innerHTML='<b>'+inr(data.base)+'</b><span class="'+(move>=0?'positive':'negative')+'">'+(move>=0?'+':'−')+inr(Math.abs(move))+' ('+(100*move/data.prev).toFixed(2)+'%)</span><span class="small">1D</span>';
  $('steps').innerHTML=data.steps.map((s,i)=>`
    <div class="step">
      <div><b>${day(data.planned[i],'week')}</b>
        <div class="small" title="${esc(s.reason)}">${esc(s.signal)}</div>
        <div class="small">${probability(s)}</div>
      </div>
      <div style="text-align:right">
        <strong class="${s.move>0?'positive':s.move<0?'negative':''}">${pct(s.move)}</strong>
        <div>${inr(s.estimate)}</div>
        <div class="small">${inr(s.estimate-s.margin)} – ${inr(s.estimate+s.margin)}</div>
      </div>
    </div>`).join('');
  $('context').textContent=(data.sector?data.sector+' basket':'Sector unavailable')+' · 20-session market trend '+data.trend+' · Volatility '+data.risk+' than 60-day level';
  $('drivers').innerHTML=table(['Session','Market','Sector excess','Stock incl. adjustment','Net move','Signal check'],data.steps.map(s=>[
    s.step,pct(s.market),data.sector?pct(s.sector):'—',pct(s.stock),pct(s.move),esc(s.reason)]))+
    '<p class="note">Model effective '+day(data.fold)+' · '+(data.rankAvailable?'Five-day score available':'No matching five-day score')+' · '+(data.indexAvailable?'NIFTY 50':data.proxy?'NIFTYBEES proxy':'Index unavailable')+' · '+(data.flowAvailable?'Volume and delivery available':'Incomplete volume or delivery')+'</p>';
  $('save').disabled=data.tracked||!data.canSave;
  $('save').textContent=data.tracked?'✓ Forecast tracked':'Track this forecast';
  $('savehelp').textContent=data.tracked?'Saved locally. Check Tracked for actual closes.':data.canSave?'Saves all three estimates before the next open.':'Latest forecast is historical. Refresh before tracking.';
  $('selectDay').innerHTML=data.origins.map(d=>'<option value="'+d+'">'+day(d)+'</option>').join('');
  chart();analysis();
 }catch(e){if(v===version){data=null;$('error').hidden=false;$('error').textContent=k+' · '+e.message}}finally{if(v===version)$("loading").hidden=true}
}
function chart(){
 if(!data||$('detail').hidden||$('forecast').hidden)return;
 const el=$('chart'),w=el.clientWidth,h=el.clientHeight;if(!w)return;
 const seq=data.series.slice(-range);
 const a=seq.map(x=>x[1]).filter(v=>v!=null).concat(data.steps.flatMap(s=>[s.estimate+s.margin,s.estimate-s.margin]));
 const lo=Math.min(...a),hi=Math.max(...a),pad=Math.max(.05,(hi-lo)*.12);
 const l=w<440?58:72,r=w-16,c=l+(r-l)*.70,top=19,b=h-32;
 const y=n=>top+(hi+pad-n)/(hi-lo+2*pad)*(b-top),x=i=>l+i*(c-l)/(seq.length-1),u=i=>c+i*(r-c)/3;
 const f=data.steps;
 const point=(xx,yy)=>xx.toFixed(2)+','+yy.toFixed(2);
 const poly=sign=>f.map((s,i)=>point(u(i+1),y(s.estimate+sign*s.margin)));
 let svg='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="Daily closes and three forecast prices"><defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#3663e4" stop-opacity=".15"/><stop offset="1" stop-color="#3663e4" stop-opacity="0"/></linearGradient></defs>';
 const text=(a,b,t,align='middle',color='#667890',size=11)=>'<text x="'+a+'" y="'+b+'" fill="'+color+'" font-size="'+size+'" text-anchor="'+align+'">'+esc(t)+'</text>';
 for(let j=0;j<=4;j++){
   let n=hi+pad-j*(hi-lo+pad*2)/4,yy=y(n);
   svg+='<path d="M'+l+' '+yy+'H'+r+'" stroke="#e8edf4"/>'+text(l-9,yy+4,'₹'+n.toLocaleString('en-IN',{maximumFractionDigits:hi-lo<10?2:0}),'end');
 }
 const anchor=point(c,y(data.base));
 const points=seq.map(([d,v],i)=>v===null?null:point(x(i),y(v)));
 if(points.every(Boolean))svg+='<polygon points="'+points.join(' ')+' '+point(c,b)+' '+point(l,b)+'" fill="url(#fill)"/>';
 svg+='<polygon points="'+[anchor,...poly(1),...poly(-1).reverse()].join(' ')+'" fill="#e3e9f4"/>';
 svg+='<path d="M'+c+' '+top+'V'+b+'" stroke="#8a9bab" stroke-dasharray="4 4"/>'+text((c+r)/2,12,'FORECAST','middle','#526281',10);
 svg+='<path d="'+points.map((p,i)=>p?((i&&points[i-1]?'L':'M')+p):'').join(' ')+'" stroke="#2856d9" fill="none" stroke-linejoin="round" stroke-width="2.5"/>';
 const mid=[anchor,...poly(0)];
 f.forEach((s,i)=>svg+='<polyline points="'+mid[i]+' '+mid[i+1]+'" stroke="'+tone(s)+'" fill="none" stroke-width="2.3" stroke-dasharray="5 4"/>');
 const dot=(a,t,v,col,radius)=>'<circle cx="'+a+'" cy="'+y(v)+'" r="'+radius+'" fill="'+col+'" stroke="white" stroke-width="1.8"><title>'+esc(t)+'</title></circle>';
 svg+=dot(c,day(data.origin)+' · '+inr(data.base),data.base,'#2856d9',5);
 f.forEach((s,i)=>svg+=dot(u(i+1),day(data.planned[i])+' · '+fmt(s),s.estimate,tone(s),4.6));
 seq.forEach(([d,v],i)=>{if(v)svg+='<circle cx="'+x(i)+'" cy="'+y(v)+'" r="6" fill="transparent"><title>'+day(d)+' · '+inr(v)+'</title></circle>'});
 const segments=w<480?2:4;
 for(let j=0;j<=segments;j++){
  const i=Math.round((seq.length-1)*j/segments);svg+=text(x(i),h-8,day(seq[i][0],'short'),j===0?'start':'middle')
 }
 svg+=text(r,h-8,day(data.planned[2],'short'),'end','#526281');
 el.innerHTML=svg+'</svg>';
}
window.addEventListener('resize',chart);
$('ranges').onclick=e=>{if(e.target.dataset.n){range=+e.target.dataset.n;document.querySelectorAll('#ranges button').forEach(b=>b.classList.toggle('active',b===e.target));chart()}};
function table(headers,rows){
 return '<div class="scroll"><table><thead><tr>'+headers.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(cell=>'<td>'+cell+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
}
function results(rec){
 let rows=rec.steps.map(s=>[day(s.day,'week'),s.up==null?'—':pct(s.move)+' · '+probability(s)+'<br>'+esc(s.signal),s.actual==null?'—':pct(100*(s.actual/rec.base-1)),'<b>'+fmt(s)+'</b>',inr(s.actual),inr(s.error),s.actual==null?'—':(100*s.error/s.actual).toFixed(2)+'%','<span class="'+(s.inside==null?'pending':s.inside?'positive':'negative')+'">'+s.status+'</span>']);
 return table(['Session','Projected move','Actual move','Forecast ± margin','Actual close','Absolute error','Error %','80% interval'],rows);
}
function analysis(){
 document.querySelectorAll('[data-tab]').forEach(e=>e.classList.toggle('current',e.dataset.tab===tab));
 $('from').hidden=tab!='replay'||!data.origins.length;
 if(tab==='replay'){
  const r=data.replay;
  $('comparison').innerHTML=r?results(r)+'<p class="note">Reconstructed from the '+day(r.origin)+' close of '+inr(r.base)+'. The actual closes are used for comparison only.</p>':'<p class="note">Three completed sessions are needed for a replay.</p>';
 }else{
  $('comparison').innerHTML=(data.stats.length?table(['Horizon','Completed','Model MAE','Unchanged close MAE','Up vs other accuracy','Avg. range width','Inside interval'],data.stats.map(s=>[s.h+' session'+(s.h>1?'s':''),s.n,inr(s.mae),inr(s.flat),s.hit+'%',s.width+'%',s.cover+'%'])):'<p>Insufficient completed forecasts.</p>')+'<p class="note">MAE is the average absolute error in rupees. Direction uses a 50% cutoff, counting flat closes with declines. Width is the full range as a percentage of the starting price. Each row uses up to 60 recent historical predictions. '+(data.steps.some(s=>s.samples<60)?'At least one margin uses pooled calibration.':'Margins use up to 250 earlier errors for this stock.')+'</p>';
 }
}
$('analysis').onclick=e=>{if(e.target.dataset.tab){tab=e.target.dataset.tab;analysis()}};
$('selectDay').onchange=async e=>{
 const orig=e.target.value,v=version;
 try{
 const rec=await api('replay',{sym,origin:orig});
 if(v===version&&orig===$('selectDay').value){data.replay=rec;analysis()}
 }catch(e){warn(e)}
};
async function tracked(){
 const d=await api('saved');
 $('count').textContent=d.length;
 $('history').innerHTML=d.map(r=>'<article><div class="row"><h2><button data-view="'+esc(r.sym)+'">'+esc(r.sym)+'</button> · '+day(r.origin)+'</h2><span class="tag">'+r.steps.filter(s=>s.actual!=null).length+' / 3 closes</span></div><p class="note">Base close '+inr(r.base)+' · Saved '+esc(r.logged.slice(0,16).replace('T',' '))+' IST</p>'+results(r)+'</article>').join('')||'<article><h2>No forecasts saved</h2><p class="light">Choose a stock and select Track this forecast to keep the estimates fixed.</p></article>';
}
$('history').onclick=e=>{if(e.target.dataset.view){sym=e.target.dataset.view;location.hash='forecast'}};
$('save').onclick=async()=>{
 $('save').disabled=true;
 try{await api('save',{sym,origin:data.origin},'');data.tracked=true;location.hash='tracked'}catch(e){warn(e);$('save').disabled=false}
};
let boardState=null,rankPage=0,rankRequest=0;
function drawBoard(){
 if(!boardState)return;
 const needle=$('findRank').value.toLowerCase().trim();
 const rows=boardState.rows.filter(r=>(r.symbol+' '+r.asset+' '+(names[r.asset]||names[r.symbol]||'')).toLowerCase().includes(needle));
 const first=rankPage*20,shown=rows.slice(first,first+20);
 $('rankTable').innerHTML=shown.length?table(['Rank','Stock','Score','3-session view'],shown.map(r=>{
 const s=Object.hasOwn(names,r.asset)?r.asset:r.symbol;
 const link=Object.hasOwn(names,s)?'<button data-stock="'+esc(s)+'">Forecast →</button>':'—';
 return ['#'+r.rank,'<b>'+esc(r.symbol)+'</b><span>'+esc(names[s]||'')+'</span>',Number(r.score).toFixed(5),link];
 })):'<p>No matching stocks.</p>';
 $('prevRanks').disabled=first===0;$('nextRanks').disabled=first+20>=rows.length;
 $('pageInfo').textContent=rows.length?(first+1)+'–'+(first+shown.length)+' of '+rows.length:'0 matches';
}
async function showRanks(source,origin){
 const serial=++rankRequest;
 const opts={};if(source)opts.source=source;if(origin)opts.day=origin;
 $('rankTable').textContent='';$('rankPages').hidden=true;
 $('rankTitle').textContent='Loading five-session scores…';
 $('rankLabel').textContent='';$('rankNote').textContent='Reading your local ranker project.';
 boardState=null;
 try{
  const d=await api('board',opts);if(serial!==rankRequest)return;
  boardState=d;rankPage=0;
  $('rankSource').innerHTML=Object.entries(d.options).map(([v,label])=>'<option value="'+esc(v)+'">'+esc(label)+'</option>').join('');
  $('rankSource').value=d.source;
  $('rankDate').innerHTML=d.days.map(v=>'<option value="'+esc(v)+'">'+day(v)+'</option>').join('');
  $('rankDate').value=d.day;
  $('rankTitle').textContent=day(d.day)+' · '+d.rows.length.toLocaleString('en-IN')+' stocks';
  $('rankLabel').textContent=d.model;
  $('rankNote').textContent=(d.source==='live'?'Prepared daily features. ':d.source==='validation'?'Historical validation replay. ':'Historical scores saved during evaluation. ')+'Higher scores rank first. Forecast opens a separate three-session estimate using the '+day(last)+' close. Refresh updates price data only.';
  $('rankPages').hidden=false;drawBoard()
 }catch(e){$('rankTitle').textContent='Rankings unavailable';$('rankNote').textContent=e.message}
}
$('rankSource').onchange=()=>showRanks($('rankSource').value);
$('rankDate').onchange=()=>showRanks($('rankSource').value,$('rankDate').value);
$('prevRanks').onclick=()=>{rankPage--;drawBoard()};
$('nextRanks').onclick=()=>{rankPage++;drawBoard()};
$('findRank').oninput=()=>{rankPage=0;drawBoard()};
$('rankTable').onclick=e=>{if(e.target.dataset.stock){sym=e.target.dataset.stock;location.hash='forecast'}};
async function navigate(){
 const t=location.hash=='#tracked',r=location.hash=='#rankings';
 $('tracked').hidden=!t;$('rankings').hidden=!r;$('forecast').hidden=t||r;
 $('navForecast').classList.toggle('on',!t&&!r);$('navTracked').classList.toggle('on',t);
 $('navRanks').classList.toggle('on',r);
 if(t)await tracked();else if(r)await showRanks();else await load(sym);
}
window.addEventListener('hashchange',()=>navigate().catch(warn));
$('how').onclick=()=>$('method').showModal();$('close').onclick=()=>$('method').close();
$('sync').onclick=async()=>{
 $('sync').disabled=true;note('Checking NSE daily files…');
 try{const state=await api('sync',{},'');note(state.message);await info();await navigate()}catch(e){warn(e);$('sync').disabled=false}
};
$('import').onclick=()=>$('upload').click();
$('upload').onchange=async e=>{
 const file=e.target.files[0];if(!file)return;
 try{const r=await api('upload',{},file);note('Imported '+day(r.day));await info();await navigate()}catch(e){warn(e)}
 e.target.value='';
};
(async()=>{await info(true);if(!names[sym])sym='RELIANCE';await navigate();setInterval(()=>info().catch(warn),30000)})().catch(warn);

