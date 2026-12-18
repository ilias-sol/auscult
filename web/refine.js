// Twin refinement panel: the loop, the error per round, the sound of site and twin, and every theory tried.
const text=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const INK='#1a201f',ORANGE='#eb4c16',GREEN='#146954',LINE='#cfd1cb',SOFT='#525957',PAPER='#f8f8f5'
const el=(tag,attrs,body='')=>'<'+tag+Object.entries(attrs).map(([k,v])=>' '+k+'="'+v+'"').join('')+'>'+body+'</'+tag+'>'
const label=(x,y,s,more={})=>el('text',{x,y,fill:INK,...more},text(s))
const who=s=>s==='grok'?'Grok':'Local rules'
const name=id=>String(id).replace(/^([a-z]+)(\d+)$/,(_,a,n)=>a[0].toUpperCase()+a.slice(1)+' '+n)

// Where the loop stands, from the last answer the server gave.
function loop(data){
  const done=!!data.result,n=data.rounds.length
  const node=(title,sub,cls='')=>'<li class="'+cls+'"><b>'+title+'</b><span>'+sub+'</span></li>'
  return '<ol class="loop" aria-label="How the twin is built">'+node('Sheet','given','done')+
    '<li class="cycle '+(done?'done':'active')+'"><ol>'+node('Twin','simulate')+node('Compare','with the site')+node('Correct','one theory')+'</ol>'+
    '<em>'+(done?(n-1)+' rounds, then stopped':n?'Round '+n+' · keep only if better':'Recording beside each machine')+'</em></li>'+
    node('Sensors',done?'placed':'',done?'done':'')+node('Test',done?'next':'')+'</ol>'
}

// Error on validation clips. Rejected rounds stay visible as crosses.
function errors(data,W){
  const {rounds,meta}=data,H=150,L=30,R=12,T=26,B=24,total=Math.max(7,rounds.length+1)
  const max=Math.ceil(Math.max(...rounds.map(r=>r.error))*1.25),x=i=>L+(W-L-R)*(i+.5)/total,y=v=>T+(H-T-B)*(1-v/max)
  let out=label(0,13,'Mismatch between twin and site, dB',{'font-weight':600,'font-size':13})
  for(let v=0;v<=max;v++)out+=el('line',{x1:L,x2:W-R,y1:y(v),y2:y(v),stroke:LINE})+label(L-8,y(v)+4,v,{'text-anchor':'end',fill:SOFT})
  out+=el('line',{x1:L,x2:W-R,y1:y(meta.floor),y2:y(meta.floor),stroke:SOFT,'stroke-width':1.5,'stroke-dasharray':'6 4'})+
    label(W-R,y(meta.floor)+15,'site compared with itself '+meta.floor.toFixed(2),{'text-anchor':'end',fill:SOFT,stroke:PAPER,'stroke-width':4,'paint-order':'stroke'})
  const kept=rounds.filter(r=>r.kept)
  out+=el('path',{d:kept.map((r,i)=>(i?'L':'M')+x(r.round)+' '+y(r.error)).join(''),fill:'none',stroke:ORANGE,'stroke-width':2.5,'stroke-linejoin':'round'})
  for(const r of rounds){
    const tip=el('title',{},text('Round '+r.round+': '+r.change+'. '+r.error.toFixed(2)+' dB, '+(r.kept?'kept':'rejected'))),a=x(r.round),b=y(r.error)
    out+=r.kept?el('circle',{cx:a,cy:b,r:5,fill:ORANGE,stroke:PAPER,'stroke-width':2},tip):
      el('path',{d:`M${a-4} ${b-4}l8 8m0-8l-8 8`,stroke:SOFT,'stroke-width':2.5,fill:'none'},tip)
    out+=label(a,H-6,r.round||'sheet',{'text-anchor':'middle',fill:SOFT})
  }
  const first=kept[0],last=kept.at(-1)
  out+=label(x(first.round),y(first.error)-11,first.error.toFixed(2),{'font-weight':650,'text-anchor':'middle'})
  if(last!==first)out+=label(x(last.round),y(last.error)-11,last.error.toFixed(2),{'font-weight':650,'text-anchor':'middle'})
  return el('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':`Mismatch fell from ${first.error} to ${last.error} dB. The site differs from itself by ${meta.floor} dB.`},out)
}

// Spectrum beside one machine. The twin's lines slide onto the site's as theories are kept.
function sound(data,W){
  const {rounds,meta}=data,twin=rounds.at(-1).twin,H=132,L=4,R=4,T=34,B=20,n=meta.site.length
  const all=[...meta.site,...rounds[0].twin],lo=Math.min(...all),hi=Math.max(...all)
  const path=(v,color,width)=>el('path',{d:v.map((q,i)=>(i?'L':'M')+(L+(W-L-R)*i/(n-1)).toFixed(1)+' '+(T+(H-T-B)*(1-(Math.max(lo,Math.min(hi,q))-lo)/(hi-lo))).toFixed(1)).join(''),fill:'none',stroke:color,'stroke-width':width,'stroke-linejoin':'round'})
  let out=label(0,13,'Sound beside '+name(meta.machine),{'font-weight':600,'font-size':13})+
    el('line',{x1:0,x2:16,y1:26,y2:26,stroke:INK,'stroke-width':2})+label(21,30,'site')+el('line',{x1:58,x2:74,y1:26,y2:26,stroke:ORANGE,'stroke-width':2})+label(79,30,'twin')
  for(let f=100;f<=600;f+=100){const x=L+(W-L-R)*(f-meta.hz[0])/meta.hz[1]/(n-1);out+=el('line',{x1:x,x2:x,y1:T,y2:H-B,stroke:LINE})+label(x,H-5,f+(f===600?' Hz':''),{'text-anchor':'middle',fill:SOFT})}
  return el('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':'Measured and simulated spectrum, 60 to 700 Hz'},out+path(meta.site,INK,1.6)+path(twin,ORANGE,1.6))
}

const theories=rounds=>'<ol class="theories">'+rounds.slice(1).reverse().map(r=>'<li class="'+(r.kept?'kept':'')+'"><span>'+r.round+'</span><div><b>'+text(r.change)+'</b><p>'+
  text(who(r.source))+': '+text(r.reason)+'</p></div><em>'+(r.kept?'Kept':'Rejected')+'<small>'+r.error.toFixed(2)+' dB</small></em></li>').join('')+'</ol>'

function outcome(r){
  const wrong=r.table.filter(t=>t.fitted_count!==t.actual_count).length,off=Math.max(...r.table.map(t=>Math.abs(t.fitted-t.actual)))
  return '<div class="result '+(r.confident?'':'warn')+'"><h3>'+(r.confident?'The twin matches the site':'The twin is not close enough yet')+'</h3><p>On clips it never saw, the mismatch is '+r.error.toFixed(2)+
    ' dB. Two recordings of the site itself differ by '+r.floor.toFixed(2)+' dB. The limit for confidence is '+r.limit.toFixed(2)+' dB.</p></div>'+
    '<table class="truth"><thead><tr><th>Machine</th><th>Sheet</th><th>Twin found</th><th>True value</th></tr></thead><tbody>'+r.table.map(t=>'<tr><td>'+text(t.machine)+'</td><td>'+t.sheet+' · '+t.sheet_count+
    '</td><td><b>'+t.fitted+' · '+t.fitted_count+'</b></td><td>'+t.actual+' · '+t.actual_count+'</td></tr>').join('')+'</tbody></table>'+
    '<p class="probeNote">Speed in rpm and number of blades, vanes or teeth. True values were hidden until now. Largest speed error '+off+' rpm, '+(wrong?wrong+' counts wrong':'every count right')+'. The site is simulated.</p>'
}

export function refineView(host,data){
  const W=Math.max(280,Math.min(620,host.clientWidth-2*parseFloat(getComputedStyle(host).paddingLeft)))
  host.innerHTML=loop(data)+(data.result?outcome(data.result):'')+(data.rounds.length?'<div class="refineCharts">'+errors(data,W)+sound(data,W)+'</div>'+theories(data.rounds):'')+
    (data.result?'':'<p class="phase" style="margin-top:14px">'+(data.rounds.length?'Testing the next theory…':'Listening to the site…')+'</p>')
}
