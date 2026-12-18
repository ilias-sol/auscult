// Speed challenge panel. The prediction is on screen before any audio exists.
const NS='http://www.w3.org/2000/svg'
const INK='#1a201f',ORANGE='#eb4c16',GREEN='#146954',LINE='#cfd1cb',GREY='#68716d'
const title=id=>id.replace(/^([a-z]+)(\d+)$/,(_,a,n)=>a[0].toUpperCase()+a.slice(1)+' '+n)
const percent=m=>Math.round(m*100)+'%'
const change=m=>(m<1?'−':'+')+Math.abs(Math.round((m-1)*100))+'%'

function node(parent,tag,attrs,value){
  const el=document.createElementNS(NS,tag)
  for(const k in attrs)el.setAttribute(k,attrs[k])
  if(value!=null)el.textContent=value
  parent.append(el)
  return el
}

// Three lanes on one Hz axis: original speed, suspect changed, control changed.
function figure(host,{f0,f1,scan,names,verdict}){
  const W=Math.max(270,Math.min(600,host.clientWidth||320)),L=26,R=6,TOP=24,TITLE=17,LANE=50,GAP=8
  const bottom=TOP+3*(TITLE+LANE+GAP)-GAP,H=bottom+34,[lo,hi]=scan
  const x=f=>L+(W-L-R)*(f-lo)/(hi-lo)
  const svg=document.createElementNS(NS,'svg')
  const summary=verdict?`Measured strongest line ${verdict.measured_hz.shift} Hz, predicted ${f1.toFixed(1)} Hz, original ${f0.toFixed(1)} Hz`:
    `Predicted ${f1.toFixed(1)} Hz, original ${f0.toFixed(1)} Hz. Not yet measured`
  for(const [k,v] of Object.entries({viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':summary}))svg.setAttribute(k,v)
  const s=verdict?.spectrum
  const top=s?Math.max(10,Math.ceil(Math.max(...s.base,...s.shift,...s.control)/10)*10):0
  ;['base','shift','control'].forEach((key,i)=>{
    const y0=TOP+i*(TITLE+LANE+GAP)+TITLE,floor=y0+LANE,color=[INK,ORANGE,GREEN][i]
    const y=v=>floor-LANE*Math.max(0,v)/top
    node(svg,'text',{x:L,y:y0-4,fill:color},names[i])
    node(svg,'rect',{x:L,y:y0,width:W-L-R,height:LANE,fill:'#fff','fill-opacity':.55})
    node(svg,'line',{x1:L,x2:W-R,y1:floor,y2:floor,stroke:LINE})
    if(!s)return
    node(svg,'text',{x:L-4,y:y0+9,'text-anchor':'end',fill:GREY},top)
    node(svg,'text',{x:L-4,y:floor,'text-anchor':'end',fill:GREY},0)
    node(svg,'path',{d:s.hz.map((f,j)=>(j?'L':'M')+x(f).toFixed(1)+' '+y(s[key][j]).toFixed(1)).join(''),fill:'none',stroke:color,'stroke-width':2,'stroke-linejoin':'round'})
  })
  const cursors=[[f0,GREY,'original',''],[f1,ORANGE,'predicted','4 3']].sort((a,b)=>a[0]-b[0])
  cursors.forEach(([f,color,label,dash],i)=>{
    node(svg,'line',{x1:x(f),x2:x(f),y1:TOP-6,y2:bottom,stroke:color,'stroke-dasharray':dash})
    node(svg,'text',{x:x(f)+(i?-2:2),y:12,'text-anchor':i?'start':'end',fill:color},label+' '+f.toFixed(1))
  })
  if(s)['base','shift','control'].forEach((key,i)=>{
    const peak=verdict.measured_hz[key],y0=TOP+i*(TITLE+LANE+GAP)+TITLE
    const at=s.hz.reduce((best,f,j)=>Math.abs(f-peak)<Math.abs(s.hz[best]-peak)?j:best,0)
    const right=x(peak)>W-80
    node(svg,'circle',{cx:x(peak),cy:y0+LANE*(1-Math.max(0,s[key][at])/top),r:4.5,fill:[INK,ORANGE,GREEN][i],stroke:'#fff'})
    node(svg,'text',{x:x(peak)+(right?-8:8),y:y0+12,'text-anchor':right?'end':'start',fill:INK,class:'halo'},peak.toFixed(1)+' Hz')
  })
  else node(svg,'text',{x:(L+W-R)/2,y:bottom-LANE/2+4,'text-anchor':'middle',fill:GREY},'not measured yet')
  const step=hi-lo>160?50:hi-lo>70?20:10
  for(let f=Math.ceil(lo/step)*step;f<=hi;f+=step)node(svg,'text',{x:x(f),y:bottom+14,'text-anchor':'middle',fill:GREY},f)
  node(svg,'text',{x:(L+W-R)/2,y:H-4,'text-anchor':'middle',fill:GREY},'envelope modulation, Hz'+(s?' · dB above median':''))
  host.replaceChildren(svg)
}

let listening=0
// Use the main player, so the waveform, spectrum and STFT follow the comparison.
async function listen(name){
  const token=++listening,select=document.getElementById('clips'),play=document.getElementById('play')
  if(![...select.options].some(o=>o.value===name))return
  select.value=name
  select.dispatchEvent(new Event('change'))
  for(let i=0;i<60&&play.disabled;i++)await new Promise(r=>setTimeout(r,50))
  if(token===listening&&select.value===name&&!play.disabled)play.click()
}

export async function mountChallenge(host,{id,api,icon,text,clips}){
  const base='runs/'+id+'/challenge'
  host.innerHTML='<p>Loading speed options…</p>'
  let data
  try{data=await api(base)}catch(e){host.innerHTML='<p class="warn">'+text(e.message)+'</p>';return}
  if(!host.isConnected)return
  if(!data.eligible){host.innerHTML='<p>'+text(data.reason)+'</p>';return}
  const open=data.options.filter(o=>o.available)
  if(!open.length){
    host.innerHTML='<div class="phase">Speed challenge</div><p class="warn">No speed can be tested for this motor. '+
      text(data.options.map(o=>percent(o.multiplier)+': '+o.reason).join('. '))+'.</p>'
    return
  }
  const suspect=title(data.id),control=title(data.control)
  let chosen=data.attempts.at(-1)?.plan.multiplier??open[0].multiplier,shown=data.attempts.at(-1)||null,working=false
  host.innerHTML='<div class="phase">Speed challenge</div><h3>If '+text(suspect)+' is the source, its line must move with its speed.</h3>'+
    '<div class="chSpeeds" role="group" aria-label="New speed for '+text(suspect)+'">'+data.options.map(o=>
      '<button type="button" data-speed="'+o.multiplier+'"'+(o.available?'':' disabled')+' title="'+text(o.reason||'Run at '+percent(o.multiplier)+' of the original speed')+'"><b>'+change(o.multiplier)+'</b><span>'+o.rpm+' rpm</span></button>').join('')+'</div>'+
    data.options.filter(o=>!o.available).map(o=>'<p class="chNote">'+change(o.multiplier)+' unavailable: '+text(o.reason)+'.</p>').join('')+
    '<dl class="chClaims"><div><dt>Motor</dt><dd id="chMotor"></dd></div><div><dt>Background</dt><dd id="chFixed"></dd></div></dl>'+
    '<div id="chFigure"></div>'+
    '<button type="button" id="chRun" class="primary"></button><p id="chStatus" role="status"></p><div id="chResult"></div>'+
    '<details><summary>Decision rule and assumptions</summary><p>'+text(data.rule)+'</p><ul>'+data.assumptions.map(a=>'<li>'+text(a)+'</li>').join('')+'</ul></details>'
  const $=name=>host.querySelector('#'+name)

  function render(){
    const o=data.options.find(v=>v.multiplier===chosen),left=data.limit-data.attempts.length
    host.querySelectorAll('[data-speed]').forEach(b=>{
      const option=data.options.find(v=>v.multiplier===+b.dataset.speed)
      b.setAttribute('aria-pressed',option===o)
      b.disabled=working||!option.available
    })
    $('chMotor').textContent=o.hypotheses.motor.replace(data.id,suspect)
    $('chFixed').textContent=o.hypotheses.fixed
    figure($('chFigure'),{f0:o.original_hz,f1:o.predicted_hz,scan:o.scan,verdict:shown?.verdict,
      names:['Both at original speed',suspect+' at '+percent(chosen),'Control: '+control+' at '+percent(chosen)]})
    $('chRun').disabled=working||left<1
    $('chRun').hidden=!!shown&&!working
    $('chRun').innerHTML=(working?'Recording new pairs…':left<1?'No attempts left':'Lock prediction and measure')+icon(working?'loader-circle':'arrow-right')
    $('chRun').classList.toggle('busy',working)
    $('chResult').innerHTML=''
    if(shown)outcome()
  }

  function outcome(){
    const {verdict:v,number:n}=shown,url='/api/'+base+'/'+n
    const before='Before · original speed',after='After · '+suspect+' '+percent(chosen),other='Control · '+control+' '+percent(chosen)
    const earlier=data.attempts.filter(a=>a.number!==n).map(a=>change(a.plan.multiplier)+' '+a.verdict.status)
    $('chStatus').textContent=''
    $('chResult').innerHTML='<div class="result '+(v.status==='supported'?'':'warn')+'"><h3>'+text(v.subject)+'</h3><p>'+text(v.detail)+'</p></div>'+
      '<div class="actions"><button type="button" id="chBefore">'+icon('play')+' Before</button><button type="button" id="chAfter">'+icon('play')+' After</button></div>'+
      '<table><thead><tr>'+v.columns.map(c=>'<th>'+text(c)+'</th>').join('')+'</tr></thead><tbody>'+
      v.rows.map(r=>'<tr>'+r.map((c,i)=>'<td>'+(i&&typeof c==='number'?(c>0?'+':'')+c.toFixed(1):text(c))+'</td>').join('')+'</tr>').join('')+'</tbody></table>'+
      '<p class="chNote">Changes in dB against the original speed. Frequency resolution is '+v.resolution_hz+' Hz.'+
      (earlier.length?' Other attempts: '+text(earlier.join(', '))+'.':'')+'</p>'+
      '<div class="actions"><button type="button" id="chReplay">'+icon('refresh-cw')+' Replay</button><button type="button" id="chTamper">'+icon('shield-question')+' Alter a copy</button>'+
      '<a class="button" download href="'+url+'/evidence">'+icon('download')+' Export</a></div><p id="chCheck" role="status"></p>'+
      '<details><summary>Locked prediction and SHA-256</summary><pre>'+text(shown.commitment)+'\n'+text(JSON.stringify(shown.plan,null,2))+'</pre></details>'
    clips({[before]:url+'/clip/base_0',[after]:url+'/clip/shift_0',[other]:url+'/clip/control_0'})
    $('chBefore').onclick=()=>listen(before)
    $('chAfter').onclick=()=>listen(after)
    for(const [button,tamper] of [['chReplay',false],['chTamper',true]])$(button).onclick=async()=>{
      const el=$('chCheck')
      $('chReplay').disabled=$('chTamper').disabled=true
      el.textContent='Checking recordings…'
      try{
        const r=await api(base+'/'+n+'/replay?tamper='+tamper,{})
        el.className=r.ok?'':'warn'
        el.textContent=r.ok?'Reproduced · '+r.count+' audio hashes and the result match.':
          r.error==='PCM changed'?'Rejected · One sample in the copy changed. The original is intact.':(r.error||'Result mismatch')
      }catch(e){el.className='warn';el.textContent=e.message}
      finally{if(el.isConnected)$('chReplay').disabled=$('chTamper').disabled=false}
    }
  }

  host.querySelector('.chSpeeds').onclick=e=>{
    const button=e.target.closest('[data-speed]')
    if(!button||working)return
    chosen=+button.dataset.speed
    shown=data.attempts.findLast(a=>a.plan.multiplier===chosen)||null
    $('chStatus').textContent='';$('chStatus').className=''
    render()
  }
  $('chRun').onclick=async()=>{
    working=true;shown=null;render()
    const status=$('chStatus')
    status.className='';status.textContent='Locking prediction…'
    try{
      const locked=await api(base+'/lock',{multiplier:chosen})
      status.textContent='Locked '+locked.commitment.slice(0,12)+'… before recording. Capturing three pairs and three controls.'
      const done=await api(base+'/measure',{commitment:locked.commitment})
      data.attempts.push(done);shown=done
    }catch(e){status.className='warn';status.textContent=e.message}
    working=false
    if(host.isConnected)render()
  }
  render()
}
