// Monitoring view: plays the recorded weeks through the placed microphones, with the decisions the agent logged.
const INK='#1a201f',ORANGE='#eb4c16',GREEN='#146954',LINE='#cfd1cb',SOFT='#525957'
const text=s=>String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c])).replace(/\b(pump|fan)(\d)/gi,(_,a,n)=>a[0].toUpperCase()+a.slice(1).toLowerCase()+' '+n)
const KIND={commission:'Commissioned',update:'Twin updated',case:'Case opened',verdict:'Investigated',close:'Case closed',hold:'Person asked'}

function chart(data,week,W){
  const total=data.weeks.length,L=26,R=8,x=w=>L+(W-L-R)*(w-.5)/total,shown=data.weeks.slice(0,week)
  const panel=(top,h,high,title,limit,note,value,color)=>{
    const y=v=>top+h*(1-Math.max(0,Math.min(high,v))/high)
    let s=`<text x="0" y="${top-12}" font-weight="600" font-size="13" fill="${INK}">${title}</text>`
    for(const v of [0,high/2,high])s+=`<line x1="${L}" x2="${W-R}" y1="${y(v)}" y2="${y(v)}" stroke="${LINE}"/><text x="${L-6}" y="${y(v)+4}" text-anchor="end" fill="${SOFT}">${v}</text>`
    s+=`<line x1="${L}" x2="${W-R}" y1="${y(limit)}" y2="${y(limit)}" stroke="${SOFT}" stroke-width="1.5" stroke-dasharray="6 4"/><text x="${W-R}" y="${y(limit)-6}" text-anchor="end" fill="${SOFT}">${note}</text>`
    s+=`<path d="${shown.map((w,i)=>(i?'L':'M')+x(w.week).toFixed(1)+' '+y(value(w)).toFixed(1)).join('')}" fill="none" stroke="${color}" stroke-width="2.5" stroke-linejoin="round"/>`
    const last=shown.at(-1)
    return last?s+`<circle cx="${x(last.week)}" cy="${y(value(last))}" r="5" fill="${color}" stroke="#f8f8f5" stroke-width="2"/>`:s
  }
  let axis='';for(let w=2;w<=total;w+=4)axis+=`<text x="${x(w)}" y="268" text-anchor="middle" fill="${SOFT}">${w}</text>`
  return `<svg viewBox="0 0 ${W} 272" role="img" aria-label="Weekly mismatch and bearing line up to week ${week}">`+
    panel(26,86,4,'Mismatch between twin and site, dB',data.limit,'limit',w=>w.error,GREEN)+
    panel(160,90,28,'Loudest bearing line above normal, dB',5,'opens a case',w=>Math.max(0,...Object.values(w.rise)),ORANGE)+axis+'</svg>'
}

export async function watch(host,state,data,{hold,say}){
  const W=Math.max(280,Math.min(620,host.clientWidth-2*parseFloat(getComputedStyle(host).paddingLeft)))
  const send=detail=>document.dispatchEvent(new CustomEvent('twin',{detail}))
  const log=[]
  send({highlight:null});document.body.classList.add('watching')
  for(let week=1;week<=data.weeks.length;week++){
    const now=data.log.filter(e=>e.week===week)
    state.textContent='Week '+week;state.className='pill ok'
    const render=()=>{host.innerHTML='<h3 class="intro">On watch through '+data.mics+' microphones</h3><div class="refineCharts">'+chart(data,week,W)+'</div><ol class="theories">'+
      [...log].reverse().map(e=>'<li class="kept"><span>'+e.week+'</span><div><b>'+KIND[e.kind]+'</b><p>'+text(e.text)+'</p></div></li>').join('')+'</ol>'}
    render()
    for(const e of now){
      log.push(e);render()
      if(e.kind==='update')say('The pumps changed. The agent corrects its own twin and checks it before adopting it.')
      if(e.kind==='case')say('A bearing line rises. It freezes the twin, so a fault is never learned as normal.')
      if(e.kind==='verdict'){say('The alarm cannot tell similar pumps apart, so it investigates by itself: '+text(e.id)+'.');send({highlight:e.id})}
      if(e.kind==='close'){say('After the repair the line is gone. Case closed, and the watch goes on.');send({highlight:null})}
      await hold(5200)
    }
    if(!now.length)await hold(380)
  }
  document.body.classList.remove('watching')
}
