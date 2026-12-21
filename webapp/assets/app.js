'use strict';
const $=id=>document.getElementById(id);
const esc=x=>String(x).replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
const inr=v=>v==null?'—':'₹'+Number(v).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
const day=(v,form='full')=>new Date(v+'T12:00:00Z').toLocaleDateString('en-GB',{timeZone:'UTC',day:'numeric',month:'short',...(form=='full'?{year:'numeric'}:form=='week'?{weekday:'short'}:{})});
const pct=v=>Math.abs(v)<.005?'0.00%':(v>0?'+':'')+v.toFixed(2)+'%';
const fmt=s=>inr(s.estimate);
const movement=(s,i)=>diff(s.estimate,i?data.steps[i-1].estimate:data.base);
const diff=(a,b)=>Math.round(a*100)-Math.round(b*100);
const direction=n=>n>0?'↑ Up':n<0?'↓ Down':'→ Flat';
const ink=n=>n>0?'#087456':n<0?'#b33d34':'#546681';
const cash=n=>n===0?'Unchanged':direction(n)+' '+inr(Math.abs(n)/100);

function drawPath(el,w,h){
 const prices=[data.base,...data.steps.map(s=>s.estimate)];
 const dates=[data.origin,...data.planned];
 const changes=prices.map((v,i)=>i?diff(v,prices[i-1]):0);
 const net=diff(prices[3],prices[0]);
 $('pathTitle').textContent='Projected close · '+day(dates[3],'short');
 $('pathNet').textContent=cash(net)+' from last close';
 $('pathNet').style.color=ink(net);
 const cell=w/4, size=Math.min(15,(cell-4)/(Math.max(...prices.map(v=>inr(v).length))*.62));
 const x=i=>(i+.5)*cell;
 const lo=Math.min(...prices,data.base*.9975),hi=Math.max(...prices,data.base*1.0025);
 const y=v=>38+(hi-v)/(hi-lo)*(h-105);
 const labels=prices.map((p,i)=>day(dates[i])+', '+inr(p)+', '+(i?cash(changes[i]):'last close'));
 let svg='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="'+esc(labels.join('. '))+'">';
 const line=(a,b,c,d,color,width,dash='')=>'<line x1="'+a+'" y1="'+b+'" x2="'+c+'" y2="'+d+'" stroke="'+color+'" stroke-width="'+width+'" stroke-dasharray="'+dash+'" stroke-linecap="round"/>';
 const label=(i,yy,str,color,sz,weight)=>'<text text-anchor="middle" x="'+x(i)+'" y="'+yy+'" fill="'+color+'" font-size="'+sz+'" font-weight="'+weight+'">'+esc(str)+'</text>';
 prices.forEach((p,i)=>svg+=line(x(i),20,x(i),h-48,'#e5ebf4',1));
 svg+=line(5,y(data.base),w-5,y(data.base),'#8a9cb7',1.3,'4 5');
 prices.forEach((p,i)=>{if(i)svg+=line(x(i-1),y(prices[i-1]),x(i),y(p),ink(changes[i]),3.3)});
 prices.forEach((p,i)=>{
   const color=i?ink(changes[i]):'#2853db';
   const yy=y(p);
   svg+='<circle cx="'+x(i)+'" cy="'+yy+'" r="6" fill="'+color+'" stroke="white" stroke-width="2"/>';
   const tagY=yy-19;
   svg+='<rect x="'+(x(i)-cell*.48)+'" y="'+(tagY-13)+'" width="'+(cell*.96)+'" height="19" rx="5" fill="white" opacity=".96"/>';
   svg+=label(i,tagY+1,inr(p),color,size,700);
   svg+=label(i,h-28,day(dates[i],'short'),'#52627a',Math.min(12,cell/5),500);
   svg+=label(i,h-8,i?direction(changes[i]):'Last close',color,Math.min(13,cell/5.7),700);
 });
 el.innerHTML=svg+'</svg>';
}

let latestRank='',names={},last='',sym=localStorage.getItem('cb_ticker')||'RELIANCE',data=null,range=0,tab='replay',hits=[],active=0,version=0;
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
 const rankChanged=latestRank!==r.rankLast&&!!last;
 latestRank=r.rankLast;
 last=r.last;
 $('asof').textContent=(r.due?'Cached · ':'NSE close · ')+day(last);
 $('source').textContent='NSE · '+Object.keys(names).length.toLocaleString('en-IN')+' symbols · '+day(last);
 $('count').textContent=r.count;
 $('sync').disabled=!r.online||r.state.working;
 $('sync').title=r.online?'Check for new NSE end-of-day files':'Offline mode';
 if(!r.due&&$('notice').textContent.startsWith('Data through '))note('');
 if(r.due)note('Data through '+day(last)+'. '+(r.online?r.state.message:'Offline mode. Start without --offline or import a CSV.'));
 if(r.state.context_error)note(r.state.context_error);
 if(r.state.ranking_error)note('Ranking update failed. '+r.state.ranking_error);
 if(location.hash==='#rankings'){
  if((changed||rankChanged)&&(!boardState||boardState.source==='daily'))await showRanks('daily');
 }else if(changed){if(location.hash=='#tracked')await tracked();else await load(sym)}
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
function eventSummary(rec,showNext=false){
 const e=rec.events;
 if(!e)return '';
 if(!e.active.length){
   if(!showNext)return '';
   return '<div class="eventLine"><b>Event calendar</b> · '+(e.upcoming?
     'Next listed event · '+esc(e.upcoming.label)+' · '+day(e.upcoming.date):
     'No upcoming dates on file. Update the local calendar.')+'</div>';
 }
 const names=e.active.map(r=>esc(r.label)+' · '+day(r.date)).join('<br>');
 let detail='';
 if(e.shift)detail+='<div>Diwali adjustment · '+(e.shift*100).toFixed(1)+' percentage points to the chance of a rise. Included in the market adjustment. Based on a limited history.</div>';
 if(e.risk)detail+='<div>Policy stress scenario · '+(100*e.risk).toFixed(1)+'% wider than the main range. No directional assumption.</div><div>'+
   rec.steps.filter(s=>s.scenarioMargin!=null).map(s=>s.step+'D '+inr(s.estimate-s.scenarioMargin)+' – '+inr(s.estimate+s.scenarioMargin)).join(' · ')+'</div>';
 return '<div class="eventLine"><b>'+names+'</b>'+detail+'</div>';
}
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
  $('steps').innerHTML=data.steps.map((s,i)=>{
    const change=movement(s,i);
    return `<div class="step">
      <div><b>${day(data.planned[i],'week')}</b>
        <div style="color:${ink(change)}">${cash(change)}</div>
      </div>
      <strong>${fmt(s)}</strong>
    </div>`;
  }).join('');

  $('context').textContent=(data.sector?data.sector+' basket':'Sector unavailable')+' · 20-session market trend '+data.trend+' · Volatility '+data.risk+' than 60-day level';
  if(data.indexDay!=null)$('context').textContent+=' · '+(data.indexAvailable?'NIFTY 50':'NIFTYBEES proxy')+' 1D '+pct(data.indexDay)+(data.indexWeek==null?'':' · 5D '+pct(data.indexWeek));
  $('events').innerHTML=eventSummary(data,true);
  const chance=x=>x==null?'—':(100*x).toFixed(1)+'%';
  $('consensus').innerHTML=table(['Sessions','Base up','Peer score','Market adjustment','Final up','Beat NIFTY 500','Recent direction hits','Always flat/down'],
    data.steps.map(s=>[s.step,chance(s.baseUp),chance(s.peerUp),(s.sessionShift>0?'+':'')+(s.sessionShift*100).toFixed(1)+' pp',chance(s.up),chance(s.beat500),
      chance(s.recentHit)+' <small>('+s.samples+')</small>',chance(s.recentDown)]))+

      '<p class="note">The peer score averages the estimated chances of a rise and of beating the index. The model averages this score with the base probability, then adjusts for expected market breadth. The adjustment is in percentage points (pp). Beat NIFTY 500 estimates the chance of a higher return than the index over the same period. Both can fall. Recent hits compare the combined direction forecast with always predicting flat or down on up to 250 settled forecasts. At least 30 are required.</p>';
  $('drivers').innerHTML=table(['Session','Market','Sector excess','Stock','Skew adjustment','Probability effect','Net move','Signal check'],data.steps.map(s=>[
    s.step,pct(s.market),data.sector?pct(s.sector):'—',pct(s.stock-s.skew-s.probMove),pct(s.skew),pct(s.probMove),pct(s.move),esc(s.reason)+(s.high==null?'':'<br><small>Up probability · bullish ≥ '+(s.high*100).toFixed(2)+'% · bearish ≤ '+(s.low*100).toFixed(2)+'%</small>')]))+
    '<p class="note">The skew adjustment accounts for the gap between typical and average returns in training. It can change the sign of a small move. The market column includes breadth and any active festival adjustment. The probability effect converts the pre-adjustment chance of a rise into a price change using the stock’s volatility and historical return distribution. All contributions include their blend weights.</p>'+
    '<p class="note">Model effective '+day(data.fold)+' · '+(data.rankAvailable?'Five-day score available':'No matching five-day score')+' · '+(data.indexAvailable?'NIFTY 50':data.proxy?'NIFTYBEES proxy':'Index unavailable')+' · '+(data.flowAvailable?'Volume and delivery available':'Incomplete volume or delivery')+'</p>'+
    '<p class="note">Last 252 sessions · '+data.actions+' share adjustments · '+data.flags+' flagged observations. The chart uses current share units. After 26 Oct 2026 the app relies on local entries for verified actions.</p>';
  showContext();
  $('save').disabled=data.tracked||!data.canSave;
  $('save').textContent=data.tracked?'✓ Forecast tracked':'Track this forecast';
  $('savehelp').textContent=data.tracked?'Saved locally. Check Tracked for actual closes.':data.canSave?'Saves all three estimates before the next open.':'Latest forecast is historical. Refresh before tracking.';
  $('selectDay').innerHTML=data.origins.map(d=>'<option value="'+d+'">'+day(d)+'</option>').join('');
  chart();analysis();
 }catch(e){if(v===version){data=null;$('error').hidden=false;$('error').textContent=k+' · '+e.message}}finally{if(v===version)$("loading").hidden=true}
}
function featureName(k){
 const names={ranker5:'Five-session ranking',rank_change5:'Five-session rank change',rank_trend5:'Average rank percentile',
 rank_stress:'Rank during market stress',rank1:'One-day return rank',stock1:'One-day return',delivery:'Delivery share',
 turnover_rank:'Turnover percentile',delivery_rank:'Delivery percentile',earnings_yield:'Earnings yield',log_turnover:'Log turnover',
 body:'Open to close',gap:'Overnight gap',location:'Close within daily range',range:'Daily range',beta:'Market sensitivity',
 promoter_change:'Promoter holding change',fii_change:'FII holding change',dii_change:'DII holding change',
 fii:'FII ownership',dii:'DII ownership',promoter:'Promoter ownership',macd:'MACD',macd_hist:'MACD histogram'};
 if(names[k])return names[k];
 const bases={rank:'Return rank',rsi:'RSI',vol:'Volatility',move:'Return',rel_volume:'Relative volume',ma:'Moving average gap',bb_position:'Bollinger position',bb_width:'Bollinger width',stochastic:'Stochastic',signed_volume:'Signed volume',drawdown:'Drawdown',delivery_gap:'Delivery gap'};
 const match=k.match(/^([a-z_]+)(\d+)$/);
 if(match&&bases[match[1]])return bases[match[1]]+' · '+match[2]+'D';
 return k.replaceAll('_',' ');
}
function drivers(k){
 const a=data.context.explanations[k];
 const max=Math.max(.00001,...a.terms.map(t=>Math.abs(t.value)));
 const signed=x=>(x>0?'+':'')+x.toFixed(3);
 $('horizon').querySelectorAll('button').forEach((btn,i)=>{btn.classList.toggle('active',i===k);btn.setAttribute('aria-pressed',i===k)});
 $('causes').innerHTML='<div class="causehead"><span>Lower chance of a rise</span><span>Higher chance</span></div>'+
 a.terms.map(t=>{
   const len=Math.round(99*Math.abs(t.value)/max),x=t.value<0?100-len:100;
   return '<div class="cause"><span>'+esc(featureName(t.key))+(t.observed?'':' · missing')+'</span><svg viewBox="0 0 200 16" preserveAspectRatio="none" aria-hidden="true"><rect x="'+x+'" y="4" width="'+len+'" height="8" rx="2" fill="'+(t.value<0?'#bb5144':'#0a8673')+'"/><path d="M100 0v16" stroke="#8494ac"/></svg><b>'+signed(t.value)+'</b></div>';
 }).join('')+
 '<div class="causeEnd">Base '+signed(a.base)+' · Remaining effects '+signed(a.other+a.clipping-(a.peerEffect||0)-(a.sessionEffect||0))+' · Peer adjustment '+signed(a.peerEffect||0)+' · Market adjustment '+signed(a.sessionEffect||0)+' · <b>'+(a.probability*100).toFixed(1)+'% up</b></div>'+
 '<p class="note">'+(a.source==='ensemble'?'Bars explain the base model. Peer and market adjustments show how each step changes the log-odds. ':a.source==='prior'?'The earlier direction model passed the validation checks. ':'The tuned direction model is active. ')+'These values explain the model’s log-odds of a rise. They combine TreeSHAP and the linear model. A missing input can influence the prediction. They describe model behaviour and cannot establish causality.</p>';
}
function showContext(){
 const c=data.context;
 const val=(x,units='',precision=2)=>x==null?'—':x.toFixed(precision)+units;
 const delta=x=>x==null?'—':(x>0?'+':'')+x.toFixed(2)+' pp';
 const serial=c.ranker5==null?'Unranked':val((c.ranker5+.5)*100,'%',1);
 $('context').textContent+=' · '+c.state+' market · India VIX '+val(c.india_vix)+' · '+(c.ranker5==null?'Five-session rank unavailable':'Five-session rank percentile '+serial);
 const pe=c.earnings_yield>0?100/c.earnings_yield:null;
 const fields=[['Company P/E',val(pe,'×')],['NIFTY 50 P/E',val(c.n50_pe,'×')],['RBI repo',val(c.repo_pct,'%')],['INR per USD',val(c.inr_per_usd)],['Volatility percentile',val(c.vol_percentile==null?null:100*c.vol_percentile,'%',1)],['10-session breadth',val(c.breadth10==null?null:100*c.breadth10,'%',1)],['Five-session percentile',serial],['Change over 5 sessions',delta(c.rank_change5==null?null:100*c.rank_change5)]];
 if(c.sectorName)fields.push(['NIFTY '+c.sectorName,c.sector_index==null?'—':pct(c.sector_index*100)]);
 $('funds').innerHTML='<div class="facts">'+fields.map(([n,v])=>'<div><span>'+esc(n)+'</span><b>'+v+'</b></div>').join('')+'</div>'+
 table(['Holding','Share','Quarterly change'],[['Promoter','promoter'],['FII','fii'],['DII','dii']].map(([n,key])=>[n,val(c[key],'%'),delta(c[key+'_change'])]))+
 '<p class="note">Ownership first available '+(c.filing?day(c.filing):'—')+' · P/E snapshot '+(c.valuation?day(c.valuation):'—')+'. Changes use percentage points. A dash means unavailable or expired. The five-session rank compares stocks and can differ from the absolute price outlook.</p>';
 drivers(0);
}
$('horizon').onclick=e=>{if(e.target.dataset.h)drivers(+e.target.dataset.h-1)};

function chart(){
 if(!data||$('detail').hidden||$('forecast').hidden)return;
 const el=$('chart'),w=el.clientWidth,h=el.clientHeight;if(!w)return;
 $('pathSummary').hidden=range!==0;
 $('historyKey').hidden=range===0;
 if(!range)return drawPath(el,w,h);
 const seq=data.series.slice(-range);
 const a=seq.map(x=>x[1]).filter(v=>v!=null).concat(data.steps.map(s=>s.estimate));
 const lo=Math.min(...a),hi=Math.max(...a),pad=Math.max(.05,(hi-lo)*.12);
 const l=w<440?58:72,r=w-16,c=l+(r-l)*.70,top=19,b=h-32;
 const y=n=>top+(hi+pad-n)/(hi-lo+2*pad)*(b-top),x=i=>l+i*(c-l)/(seq.length-1),u=i=>c+i*(r-c)/3;
 const f=data.steps;
 const point=(xx,yy)=>xx.toFixed(2)+','+yy.toFixed(2);

 let svg='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="Daily closes and three forecast prices"><defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#3663e4" stop-opacity=".15"/><stop offset="1" stop-color="#3663e4" stop-opacity="0"/></linearGradient></defs>';
 const text=(a,b,t,align='middle',color='#667890',size=11)=>'<text x="'+a+'" y="'+b+'" fill="'+color+'" font-size="'+size+'" text-anchor="'+align+'">'+esc(t)+'</text>';
 for(let j=0;j<=4;j++){
   let n=hi+pad-j*(hi-lo+pad*2)/4,yy=y(n);
   svg+='<path d="M'+l+' '+yy+'H'+r+'" stroke="#e8edf4"/>'+text(l-9,yy+4,'₹'+n.toLocaleString('en-IN',{maximumFractionDigits:hi-lo<10?2:0}),'end');
 }
 const anchor=point(c,y(data.base));
 const points=seq.map(([d,v],i)=>v===null?null:point(x(i),y(v)));
 if(points.every(Boolean))svg+='<polygon points="'+points.join(' ')+' '+point(c,b)+' '+point(l,b)+'" fill="url(#fill)"/>';

 svg+='<path d="M'+c+' '+top+'V'+b+'" stroke="#8a9bab" stroke-dasharray="4 4"/>'+text((c+r)/2,12,'FORECAST','middle','#526281',10);
 svg+='<path d="'+points.map((p,i)=>p?((i&&points[i-1]?'L':'M')+p):'').join(' ')+'" stroke="#2856d9" fill="none" stroke-linejoin="round" stroke-width="2.5"/>';
 const mid=[anchor,...f.map((s,i)=>point(u(i+1),y(s.estimate)))];
 f.forEach((s,i)=>svg+='<polyline points="'+mid[i]+' '+mid[i+1]+'" stroke="'+ink(movement(s,i))+'" fill="none" stroke-width="2.3" stroke-dasharray="5 4"/>');
 const dot=(a,t,v,col,radius)=>'<circle cx="'+a+'" cy="'+y(v)+'" r="'+radius+'" fill="'+col+'" stroke="white" stroke-width="1.8"><title>'+esc(t)+'</title></circle>';
 svg+=dot(c,day(data.origin)+' · '+inr(data.base),data.base,'#2856d9',5);
 f.forEach((s,i)=>svg+=dot(u(i+1),day(data.planned[i])+' · '+fmt(s),s.estimate,ink(movement(s,i)),4.6));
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
 const rows=rec.steps.map(s=>[day(s.day,'week'),fmt(s),cash(diff(s.estimate,rec.base)),
    s.actual==null?'Pending':inr(s.actual)+(s.adjusted?'<br><small>Adjusted · raw '+inr(s.raw)+'</small>':''),
    s.actual==null?'—':cash(diff(s.actual,rec.base))]);
 return eventSummary(rec)+table(['Session','Forecast','Forecast vs last close','Actual close','Actual vs last close'],rows);

}
function analysis(){
 document.querySelectorAll('[data-tab]').forEach(e=>e.classList.toggle('current',e.dataset.tab===tab));
 $('from').hidden=tab!='replay'||!data.origins.length;
 if(tab==='replay'){
  const r=data.replay;
  $('comparison').innerHTML=r?results(r)+'<p class="note">Reconstructed from the '+day(r.origin)+' close of '+inr(r.base)+'. The actual closes are used for comparison only.</p>':'<p class="note">Three completed sessions are needed for a replay.</p>';
 }else{
  const comparison=data.stats.length?'<h3>Did the market adjustment help?</h3>'+table(
    ['Sessions','Previous model','With market adjustment','Always flat/down','60% or higher · count','Hit rate in that subset'],
    data.stats.map(s=>[s.h,s.priorHit+'%',s.hit+'%',s.flatDown+'%',s.strongN+' of '+s.n,s.strongHit==null?'—':s.strongHit+'%']))+
    '<p class="note">All three comparisons use the same settled forecasts. The last two columns show only forecasts with at least 60% estimated probability of either a rise or a flat or lower close. A dash means fewer than ten qualifying forecasts.</p>':'';
  const balance=data.stats.length?'<h3>Direction and signal balance</h3>'+table(
    ['Horizon','Positive projections','Mean up probability','Actual rises','Bullish','Bearish','No clear signal','Call hit rate'],
    data.stats.map(s=>[s.h+' session'+(s.h>1?'s':''),s.upMoves+'%',s.upProb+'%',s.upActual+'%',s.bulls,s.bears,s.n-s.calls,s.callHit==null?'—':s.callHit+'%']))+
    '<p class="note">Compare the average probability of a rise with how often this stock rose. A positive projection can fall short of a bullish signal. Call hit rate counts only labelled forecasts and requires a strict rise or fall. Small samples can be misleading.</p>':'';
  $('comparison').innerHTML=(data.stats.length?table(['Horizon','Completed','Model MAE','Unchanged close MAE','Up vs other accuracy','Avg. 95% width','Inside 95% range'],data.stats.map(s=>[s.h+' session'+(s.h>1?'s':''),s.n,inr(s.mae),inr(s.flat),s.hit+'%',s.width+'%',s.cover+'%'])):'<p>Insufficient completed forecasts.</p>')+'<p class="note">MAE is the average absolute error in rupees. Direction uses a 50% cutoff, counting flat closes with declines. Width is the full range as a percentage of the starting price. Each row uses up to 60 recent historical predictions. '+(data.steps.some(s=>s.samples<60)?'At least one margin uses pooled calibration.':'Margins use up to 250 earlier errors for this stock.')+'</p>'+comparison+balance;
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
 const [d,removed]=await Promise.all([api('saved'),api('removed')]);
 $('count').textContent=d.length;
 $('history').innerHTML=d.map(r=>'<article><div class="row"><h2><button data-view="'+esc(r.sym)+'">'+esc(r.sym)+'</button> · '+day(r.origin)+'</h2><span class="tag">'+r.steps.filter(s=>s.actual!=null).length+' / 3 closes</span><button class="outline" data-remove="'+esc(r.sym)+'">Remove '+esc(r.sym)+'</button></div><p class="note">Base close '+inr(r.base)+' · Saved '+esc(r.logged.slice(0,16).replace('T',' '))+' IST</p>'+results(r)+'</article>').join('')||'<article><h2>No active forecasts</h2><p class="light">Choose a stock and select Track this forecast to keep the estimates fixed.</p></article>';
 if(removed.length){
   $('history').insertAdjacentHTML('beforeend','<article><details><summary>Removed stocks ('+removed.length+')</summary><p class="note">Restore a stock to show all its saved forecasts.</p>'+
     removed.map(k=>'<button class="outline" data-restore="'+esc(k)+'">Restore '+esc(k)+'</button>').join(' ')+'</details></article>');
 }
}
$('history').onclick=async e=>{
 const button=e.target.closest('button');
 if(!button)return;
 const {view,remove,restore}=button.dataset;
 if(view){sym=view;location.hash='forecast';return}
 if(!remove&&!restore)return;
 if(remove&&!confirm('Remove '+remove+' from Tracked? All saved forecasts for this stock will be hidden. You can restore them later.'))return;
 button.disabled=true;
 try{
   await api(remove?'untrack':'restore',{sym:remove||restore},'');
   await tracked();
 }catch(err){warn(err);button.disabled=false}
};
$('save').onclick=async()=>{
 $('save').disabled=true;
 try{await api('save',{sym,origin:data.origin},'');data.tracked=true;location.hash='tracked'}catch(e){warn(e);$('save').disabled=false}
};
let boardState=null,rankPage=0,rankRequest=0;
function rankReview(d){
 const el=$('rankReview');
 if(d.source!=='daily'){el.hidden=true;return}
 const stats=d.stats;
 const fmtRet=v=>v==null?'—':pct(v);
 const items=stats?[
  ['Top 20 · gross',fmtRet(stats.top)],['Universe · gross',fmtRet(stats.universe)],
  ['Rank IC',stats.ic==null?'—':stats.ic.toFixed(3)],
  ['Observed',stats.observed+' / '+stats.total]
 ]:[];
 const head=stats?'Five-session results · '+day(stats.entry)+' to '+day(stats.exit):'Waiting for the sixth opening price';
 const jump=stats?['Latest ranking',d.days[0]]:['Latest completed result',d.recent];
 el.innerHTML='<div class="row"><b>'+head+'</b>'+(jump[1]?'<button class="outline" data-jump="'+esc(jump[1])+'">'+jump[0]+' →</button>':'')+'</div>'+
 (stats?'<div class="rankMetrics">'+items.map(([k,v])=>'<div><span>'+k+'</span><strong>'+v+'</strong></div>').join('')+'</div>':'');
 el.hidden=false;
}
$('rankReview').onclick=e=>{const d=e.target.dataset.jump;if(d)showRanks('daily',d)};
function drawBoard(){
 if(!boardState)return;
 const needle=$('findRank').value.toLowerCase().trim();
 const rows=boardState.rows.filter(r=>(r.symbol+' '+r.asset+' '+(names[r.asset]||names[r.symbol]||'')).toLowerCase().includes(needle));
 const first=rankPage*20,shown=rows.slice(first,first+20);
 const daily=boardState.source==='daily';
 const headers=daily?['Rank','Stock','Rank change','Score','5-session return','3-session view']:['Rank','Stock','Score','3-session view'];
 $('rankTable').innerHTML=shown.length?table(headers,shown.map(r=>{
 const s=Object.hasOwn(names,r.asset)?r.asset:r.symbol;
 const link=Object.hasOwn(names,s)?'<button data-stock="'+esc(s)+'">Forecast →</button>'+(daily?'<button class="compare" data-compare="'+esc(s)+'">At this close</button>':''):'—';
 const cells=['#'+r.rank,'<b>'+esc(r.symbol)+'</b><span>'+esc(names[s]||'')+'</span>'];
 if(daily)cells.push(r.change==null?'—':r.change===0?'0':'<span class="'+(r.change>0?'positive':'negative')+'">'+(r.change>0?'↑ ':'↓ ')+Math.abs(r.change)+'</span>');
 cells.push(Number(r.score).toFixed(5));
 if(daily)cells.push(!boardState.stats?'Pending':r.realized==null?'Excluded':pct(r.realized));
 return [...cells,link];
 })):'<p>No matching stocks.</p>';
 $('prevRanks').disabled=first===0;$('nextRanks').disabled=first+20>=rows.length;
 $('pageInfo').textContent=rows.length?(first+1)+'–'+(first+shown.length)+' of '+rows.length:'0 matches';
}
async function showRanks(source,origin){
 const serial=++rankRequest;
 const opts={};if(source)opts.source=source;if(origin)opts.day=origin;
 $('rankTable').textContent='';$('rankPages').hidden=true;
 $('rankReview').hidden=true;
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
  $('rankLabel').textContent=d.model+(d.kind?' · '+d.kind+' · Computed '+d.created.slice(0,16).replace('T',' ')+' IST':'');
  rankReview(d);
  const stale=d.source==='daily'&&d.days[0]!==last?'Latest board '+day(d.days[0])+', prices through '+day(last)+'. ':'';
  const detail=d.source==='daily'?(d.stats?'Gross open-to-open returns, before costs. Flagged or missing prices are excluded. ':'Rank change compares the previous available board. Returns appear after five sessions from the next open. '):d.source==='live'?'Prepared daily features. ':d.source==='validation'?'Historical validation replay. ':'Historical scores saved during evaluation. ';
  $('rankNote').textContent=(d.warning?d.warning+' ':'')+stale+detail+'Forecast uses the latest close ('+day(last)+').';
  $('rankPages').hidden=false;drawBoard()
 }catch(e){if(serial!==rankRequest)return;$('rankTitle').textContent='Rankings unavailable';$('rankNote').textContent=e.message}
}
$('rankSource').onchange=()=>showRanks($('rankSource').value);
$('rankDate').onchange=()=>showRanks($('rankSource').value,$('rankDate').value);
$('prevRanks').onclick=()=>{rankPage--;drawBoard()};
$('nextRanks').onclick=()=>{rankPage++;drawBoard()};
$('findRank').oninput=()=>{rankPage=0;drawBoard()};
$('rankTable').onclick=async e=>{
 const btn=e.target;
 if(btn.dataset.stock){sym=btn.dataset.stock;location.hash='forecast';return}
 if(!btn.dataset.compare)return;
 const cell=btn.parentElement;
 if(cell.querySelector('.compareResult')){cell.querySelector('.compareResult').remove();btn.textContent='At this close';return}
 const origin=boardState.day;
 btn.disabled=true;btn.textContent='Loading…';
 const block=document.createElement('div');block.className='compareResult';
 try{
  const r=await api('ranklink',{sym:btn.dataset.compare,origin});
  block.innerHTML='<b>'+day(origin)+'</b><br>'+r.steps.map(s=>s.step+'D · '+pct(s.move)+' · '+esc(s.signal)).join('<br>');
 }catch(e){block.textContent=e.message}
 cell.appendChild(block);btn.disabled=false;btn.textContent='Hide estimates';
};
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
