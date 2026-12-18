import {setClips as loadClips,decode,capture} from './audio.js'
import {renderEvidence} from './charts.js'
import {mountChallenge} from './challenge.js'
import {track,probes,compare} from './story.js'
import {refineView} from './refine.js'
const $=id=>document.getElementById(id)
const text=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const icon=name=>'<svg class="icon" aria-hidden="true"><use href="vendor/icons.svg#'+name+'"/></svg>'
document.querySelectorAll('[data-i]').forEach(x=>x.outerHTML=icon(x.dataset.i))
let twin=null,asset='pump',cfg={},job=null,busy=false,provider='grok',population,notice,setup=null
const files=[null,null],history=[]
const assets={
  plant:['Machine room','Generated site','Investigate a new site',''],
  pump:['Centrifugal pump','Pump 00 · Single channel','Does the pump sound different?','Compare a new recording with normal operation. I’ll test whether the change lasts across the clip.'],
  fan:['Industrial fan','Fan 00 · Single channel','Has the fan’s acoustic profile shifted?','Compare the fan against its own recordings. A shift in the signal calls for review, even when its cause is unknown.'],
  rack:['Server rack','6 fans · 2 microphones','Which fan is the source?','I’ll use shaft speeds to look for repeated impacts, then test the leading candidate against another fan.'],
  rail:['Rail network','4 trains · 4 track sections','Does the sound travel with the train?','I’ll use repeated crossings to separate a moving vehicle signature from a change at a fixed location.'],
  custom:['My equipment','Local capture · Single channel','Learn your machine’s signature','Provide a normal reference and a new recording. I’ll use the first 10 seconds of each and keep the raw audio on this laptop.']
}
const fieldSteps=[
  ['Learn the baseline','Calibrate on 42 normal recordings from the same machine.'],
  ['Choose an analyzer','Compare spectral peaks and repeating impacts in the first two seconds.'],
  ['Test for persistence','Lock the prediction, then check eight unseen windows.']
]
const strategies={
  pump:fieldSteps,fan:fieldSteps,custom:[['Capture a baseline','Use a steady 10-second recording in normal operation.'],...fieldSteps.slice(1)],
  rack:[['Build a frequency map','Calculate each fan’s expected bearing signature.'],['Design a control','Select the strongest suspect and a comparison fan.'],['Isolate and repeat','Run three matched trials with independent noise seeds.']],
  rail:[['Learn the environment','Fit speed, weather and section effects on 32 passes.'],['Challenge the model','Keep the regression only if it beats a constant on 16 held-out passes.'],['Cross-check the location','Test the prediction against a fresh set of crossings.']]
}
const scenarios={pump:[['anomaly','Anomaly example'],['normal','Normal example'],['blind','Blind recording']],
  rack:[['blind','Blind challenge'],['bearing','Bearing wear'],['transient','One-off sound'],['clean','Healthy rack']],
  rail:[['blind','Blind challenge'],['track','Track defect'],['wheel','Wheel defect'],['transient','One-off sound'],['clean','Normal traffic']]}
scenarios.fan=scenarios.pump
scenarios.plant=scenarios.rack
const sim=()=>['rail','rack','plant'].includes(asset)
const pause=ms=>new Promise(r=>setTimeout(r,ms))
// While the autonomous demo plays, answers and audio come from its recording.
let recorded=null
const setClips=(map,message)=>loadClips(recorded?Object.fromEntries(Object.entries(map).map(([k,url])=>[k,recorded.source(url)])):map,message)
async function api(url,data){
  if(recorded)return recorded.answer(url,data)
  const res=await fetch('/api/'+url,data===undefined?{}:data instanceof ArrayBuffer?
    {method:'POST',headers:{'x-site-note':encodeURIComponent(cfg.note)},body:data}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
  const result=await res.json()
  if(!res.ok)throw Error(typeof result.detail==='string'?result.detail:'Check experiment settings.')
  return result
}
function toast(msg){
  $('toast').hidden=false;$('toast').textContent=msg;clearTimeout(notice)
  notice=setTimeout(()=>$('toast').hidden=true,4600)
}
function modal(title,body){
  $('modalTitle').textContent=title;$('modalBody').innerHTML=body
  // A modal dialog would block the demo's own buttons.
  if(!$('dialog').open)recorded?$('dialog').show():$('dialog').showModal()
}
$('close').onclick=()=>$('dialog').close()
$('dialog').onclick=e=>{if(e.target===$('dialog')&&e.offsetX<0)$('dialog').close()}
function phase(t,cls=''){
  $('state').textContent=t;$('state').className='pill '+cls
}
function progress(val,label='Investigating'){
  busy=val
  $('run').disabled=val;$('run').classList.toggle('busy',val)
  $('run').innerHTML=val?icon('loader-circle')+label+'…':(job?.verdict?'Run again':'Start investigation')+icon('arrow-right')
  document.querySelectorAll('nav button,#options select,#options input,#options button,#send,#history,#provider').forEach(el=>el.disabled=val)
}
// Component ids such as pump3 read as the labels on the model.
const named=s=>text(s).replace(/\b(pump|fan|gearbox|psu)(\d+)\b/g,(_,a,n)=>a[0].toUpperCase()+a.slice(1)+' '+n)
function timeline(events,ready=false){
  return '<div class="timeline">'+events.map((item,i)=>'<div class="step '+(ready?'':'done')+'"><span>'+(ready?'0'+(i+1):icon('check'))+'</span><div>'+
    (item.stage?'<span class="phase">'+text(item.stage)+(item.source?' · '+text(item.source):'')+'</span>':'')+
    '<h3>'+named(item.title)+'</h3><p>'+named(item.detail)+'</p></div></div>').join('')+'</div>'
}
function options(){
  if(asset==='custom'){
    $('options').innerHTML='<button id="manage">'+icon('mic')+' Audio inputs · '+files.filter(Boolean).length+'/2</button><span class="pill">10 s each</span>'
    $('manage').onclick=uploads;return
  }
  $('options').innerHTML='<select id="case" aria-label="Experiment">'+scenarios[asset].map(([value,label])=>'<option value="'+value+'">'+label+'</option>').join('')+'</select><select id="choice" aria-label="Choose sample or fan"></select>'+
  (sim()?'<label><input id="rain" type="checkbox" '+(cfg.rain?'checked':'')+'>'+icon('cloud-rain')+' Rain</label>':'')
  $('case').value=cfg.case
  function update(){
    const rack=['plant','rack'].includes(asset),blind=$('case').value==='blind'
    $('choice').hidden=blind||asset==='rail'||(rack&&$('case').value!=='bearing')
    $('choice').replaceChildren(...Array.from({length:asset==='plant'?setup.spec.components.length:rack?cfg.fans:4},(_,i)=>new Option(asset==='plant'?setup.spec.components[i].label:(rack?'Fan ':'Clip 0')+(i+1),rack?i+1:i)))
    $('choice').value=rack?cfg.target:cfg.index
  }
  $('case').onchange=()=>{cfg.case=$('case').value;update();clearResult()}
  $('choice').onchange=()=>{cfg[['plant','rack'].includes(asset)?'target':'index']=+$('choice').value;clearResult()}
  if(sim())$('rain').onchange=()=>{cfg.rain=$('rain').checked;clearResult()}
  update()
}
function clearResult(){
  job=null;twin?.highlight(null);intro();progress(false)
  if(!sim()&&asset!=='custom')setClips({'Reference':'/api/reference/'+asset})
  else setClips({},asset==='custom'?'Add a reference and observation':'Start an investigation to render sensor audio')
}
function intro(){
  phase('Ready')
  if(asset==='plant'){
    const s=setup.spec
    $('feed').innerHTML='<div class="phase">'+text(setup.source)+' · Site commissioned</div>'+
      '<h3 class="intro">'+text(cfg.note)+'</h3><p>'+text(setup.placement)+'</p>'+
      '<div class="actions"><button id="refine">'+icon('refresh-cw')+' Refine the twin</button><button id="layout">'+icon('locate')+' Placement & RPM</button><button id="editSite">'+icon('settings-2')+' Revise brief</button></div>'+
      timeline([{title:'Optimize microphone coverage',detail:s.search.toLocaleString()+' layouts tested. Every machine is within '+s.reach+' m of a microphone.'},
                {title:'Resolve overlapping frequencies',detail:'If two machines sound alike, the agent can isolate groups and test again.'}],true)
    $('editSite').onclick=()=>builder(true)
    $('refine').onclick=refine
    $('layout').onclick=()=>modal('Site model','<p>Coordinates are in metres. Unknown speeds use synthetic defaults. The optimizer minimizes the longest path to a microphone across a grid of 24 candidate positions.</p><table><tr><th>Part</th><th>RPM</th><th>X</th><th>Y</th><th>Z</th></tr>'+
      [...s.components,...s.mics].map(c=>'<tr><td>'+text(c.label)+'</td><td>'+(c.params?.rpm||'—')+'</td>'+c.position.map(v=>'<td>'+v.toFixed(2)+'</td>').join('')+'</tr>').join('')+'</table><p>'+text(setup.question)+'</p>')
    return
  }
  $('feed').innerHTML=(setup?'<div class="phase">'+text(setup.source)+' · Site plan</div><h3 class="intro">'+text(setup.question)+'</h3><p>'+text(setup.placement)+'</p><p>'+text(cfg.note)+'</p>':
    '<h3 class="intro">'+assets[asset][2]+'</h3><p>'+assets[asset][3]+'</p>')+
    timeline(strategies[asset].map(([title,detail])=>({title,detail})),true)
  $('feed').scrollTop=0
}
function choose(next,custom=null,saved=null){
  asset=next;setup=custom
  cfg=saved||{asset,case:asset==='custom'?'recording':scenarios[asset][0][0],note:custom?.note||'',fans:custom?.fans||6,
    index:asset==='pump'?3:asset==='fan'?2:0,rpm:custom?.rpm||0,method:custom?.method||'auto',rain:custom?.rain||false,target:Math.min(3,custom?.spec?.components.length||custom?.fans||6),layout:custom?.layout||null}
  document.querySelectorAll('nav button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.asset===asset))
  $('title').textContent=assets[asset][0]
  $('subtitle').textContent=asset==='rack'?cfg.fans+' fans · 2 microphones'+(cfg.rpm?' · '+cfg.rpm+' rpm':''):assets[asset][1]
  $('assetType').textContent=sim()?'Simulation':asset==='custom'?'Your recording':'Field recording'
  $('assetType').style.color=sim()?'var(--soft)':''
  $('source').innerHTML=sim()?'Synthetic PCM · Controlled experiment':asset==='custom'?'User audio · 16 kHz mono':'<a href="https://doi.org/10.5281/zenodo.3678171" target="_blank" rel="noopener">MIMII / DCASE 2020 · CC BY-NC-SA 4.0 ↗</a>'
  $('modelNote').textContent=sim()?'Schematic · Simulated audio':asset==='custom'?'Illustrative geometry':'Representative model · Real audio'
  $('explode').setAttribute('aria-pressed','false')
  if(asset==='plant'){
    const s=custom.spec
    $('title').textContent=s.name
    $('subtitle').textContent=s.width+' × '+s.depth+' m · '+s.components.length+' machines · '+s.mics.length+' microphones'
  }
  $('note').placeholder=asset==='plant'?'Try “Add one fan at 2800 rpm and one more microphone”':'Try “Four pumps, two fans and three microphones”'
  twin?.load(asset,cfg.fans,custom?.spec)
  options();clearResult()
}
$('assets').onclick=e=>{
  const next=e.target.closest('button')?.dataset.asset
  if(next==='plant'&&!busy)return builder(asset==='plant')
  if(next&&!busy){choose(next);if(next==='custom')uploads()}
}
function builder(edit=false){
  const old=edit&&cfg.layout,sheet=old?{width:old.width,depth:old.depth,mics:old.mics,rows:Object.values(old.groups.reduce((all,g)=>{
    const key=g.type+g.rpm;(all[key]??=[g.type,0,g.rpm])[1]+=g.count;return all},{}))}:{width:12,depth:8,mics:3,rows:[['pump',4,1500],['fan',2,2800]]}
  modal(edit?'Revise the site':'Build a listening site',
    '<p>Enter what the spec sheets say. The twin starts from these numbers, then corrects them by listening.</p>'+
    '<table class="sheet"><thead><tr><th>Machine</th><th>Count</th><th>Nameplate rpm</th></tr></thead><tbody>'+
    sheet.rows.map(([kind,count,rpm],i)=>'<tr><td><select aria-label="Machine type '+(i+1)+'" data-kind>'+['pump','fan'].map(k=>'<option'+(k===kind?' selected':'')+'>'+k+'</option>').join('')+
      '</select></td><td><input aria-label="Count '+(i+1)+'" data-count type="number" min="0" max="12" value="'+count+'"></td><td><input aria-label="Speed '+(i+1)+'" data-rpm type="number" min="300" max="4800" value="'+(rpm||'')+'"></td></tr>').join('')+'</tbody></table>'+
    '<div class="roomRow"><label>Width, m<input id="roomW" type="number" min="3" max="100" value="'+sheet.width+'"></label><label>Depth, m<input id="roomD" type="number" min="3" max="100" value="'+sheet.depth+'"></label><label>Microphones<input id="roomM" type="number" min="1" max="4" value="'+sheet.mics+'"></label></div>'+
    '<h3>Notes for the planner</h3><textarea id="brief" aria-label="Notes for the planner" rows="2" maxlength="400"></textarea>'+
    '<p>The site is simulated. No physical equipment is connected.</p>'+
    '<div class="actions"><button id="build" class="primary">Build model '+icon('arrow-right')+'</button></div>')
  $('brief').value=edit?'':'Waterworks hall. Heavy rain.'
  $('build').onclick=()=>{
    const rows=[...document.querySelectorAll('.sheet tbody tr')].map(r=>[r.querySelector('[data-count]').value,r.querySelector('[data-kind]').value,r.querySelector('[data-rpm]').value]).filter(r=>+r[0]>0)
    if(rows.reduce((n,r)=>n+ +r[0],0)<2)return toast('Enter at least two machines.')
    cfg.layout=null
    $('note').value=$('roomW').value+' × '+$('roomD').value+' m. '+rows.map(([n,kind,rpm])=>n+' '+kind+(+n>1?kind==='gearbox'?'es':'s':'')+(rpm?' at '+rpm+' rpm':'')).join(', ')+'. '+$('roomM').value+' microphones. '+$('brief').value
    $('dialog').close()
    $('site').requestSubmit()
  }
}
$('site').onsubmit=async e=>{
  e.preventDefault()
  const note=$('note').value.trim()
  if(!note||busy)return
  progress(true,'Configuring');phase('Planning','ok')
  try{
    const plan=await api('setup',{asset,note,provider,layout:cfg.layout})
    $('note').value=''
    choose(plan.asset,{...plan,note})
    if(plan.asset==='custom')uploads()
  }catch(err){toast(err.message);phase('Retry','warn')}
  finally{progress(false)}
}
// Spec sheet -> twin -> compare -> correct, until the twin is as close to the site as the site is to itself.
async function refine(){
  if(busy||asset!=='plant')return
  const before=setup
  progress(true,'Refining');phase('Refining twin','ok')
  twin?.load('plant',0,{...before.spec,mics:[]})
  setClips({},'Recording four seconds beside each machine')
  let view={rounds:[]}
  refineView($('feed'),view)
  try{
    const {id}=await api('refine',{asset,note:cfg.note,provider,layout:cfg.layout})
    for(;;){
      const next=await api('refine/'+id)
      if(next.status==='error')throw Error(next.error)
      if(next.rounds.length!==view.rounds.length||next.result){view=next;refineView($('feed'),view)}
      if(next.status==='done')break
      await pause(recorded?120:400)
    }
    setup={...before,layout:view.result.layout,spec:view.result.spec,twin:view}
    cfg.layout=setup.layout
    twin?.load('plant',0,setup.spec)
    options()
    phase(view.result.confident?'Twin confident':'Twin uncertain',view.result.confident?'ok final':'warn final')
    $('feed').scrollTop=0
  }catch(err){toast(err.message);phase('Retry','warn');twin?.load('plant',0,before.spec);intro()}
  finally{progress(false)}
}
function uploads(){
  modal('Connect audio','<p>Use a file or record from your microphone. Each input must be at least 10 seconds. The browser converts it to 16 kHz mono. Capture starts only when you press Record.</p>'+
    ['Normal reference','Current observation'].map((name,i)=>'<h3>'+name+' <span class="pill" id="fileStatus'+i+'">'+(files[i]?'Ready':'Missing')+'</span></h3><div class="row"><input type="file" accept="audio/*" aria-label="'+name+'" id="file'+i+'"><button id="mic'+i+'">'+icon('mic')+' Record</button></div>').join('')+
    '<p id="fileError" class="warn"></p><div class="actions"><button id="done" class="primary">Use inputs</button></div>')
  for(let i=0;i<2;i++){
    const save=async operation=>{
      document.querySelectorAll('#dialog button,#dialog input').forEach(el=>el.disabled=true)
      $('fileError').textContent=''
      try{files[i]=await operation();$('fileStatus'+i).textContent='Ready';options();clearResult()}
      catch(e){$('fileError').textContent=e.message}
      finally{document.querySelectorAll('#dialog button,#dialog input').forEach(el=>el.disabled=false);$('mic'+i).innerHTML=icon('mic')+' Record'}
    }
    $('file'+i).onchange=e=>{if(e.target.files[0])save(()=>decode(e.target.files[0]))}
    $('mic'+i).onclick=()=>save(()=>capture($('mic'+i)))
  }
  $('done').onclick=()=>$('dialog').close()
}
$('run').onclick=async()=>{
  if(busy)return
  if(asset==='custom'&&files.some(f=>!f))return uploads()
  progress(true);phase('Running','ok');twin?.highlight(null)
  $('feed').innerHTML=track([])+'<p>Preparing recordings…</p>'
  try{
    const request={...cfg,provider}
    if(request.case==='blind')request.target=0
    const {id}=asset==='custom'?await api('recording?provider='+provider+'&method='+cfg.method,new Float32Array([...files[0],...files[1]]).buffer):await api('runs',request)
    let count=0
    for(;;){
      const res=await api('runs/'+id)
      if(res.status==='error')throw Error(res.error)
      if(res.events.length!==count){
        count=res.events.length
        $('feed').innerHTML='<div class="pinned">'+track(res.events,res.commitment)+'</div>'+timeline(res.events)+'<p class="phase" style="margin-top:16px">Computing…</p>'
        $('feed').scrollTop=$('feed').scrollHeight
        const last=res.events.at(-1)
        twin?.mute(last?.stage==='Probe'?last.title.replace('Isolate ','').split(', '):null)
      }
      if(res.status==='done'){
        job={...res,id,cfg:{...cfg},setup,at:new Date().toLocaleTimeString()}
        history.unshift(job);history.splice(12);$('historyCount').textContent=history.length
        result();break
      }
      await pause(recorded?120:300)
    }
  }catch(err){toast(err.message);phase('Retry','warn');$('feed').innerHTML='<p>'+text(err.message)+'</p>'}
  finally{progress(false)}
}
function result(){
  const {verdict:v,events,id,clips}=job
  phase(v.status,v.status==='inconclusive'?'warn final':'ok final')
  twin?.highlight(v.id)
  $('feed').innerHTML=track(events,job.commitment,true)+
    '<div class="result '+(v.status==='inconclusive'?'warn':'')+'"><h3>'+text(v.subject)+'</h3><p>'+text(v.detail)+'</p></div>'+
    '<div id="figure"></div><div class="actions"><button id="evidence">'+icon('shield-check')+' Evidence</button>'+(asset==='custom'?'':'<button id="reveal">'+icon('eye')+' Reveal label</button>')+
    (job.plan.family==='rack'&&v.status==='supported'?'<button id="challengeOpen" aria-expanded="false" aria-controls="challenge">'+icon('gauge')+' Speed challenge</button>':'')+
    '</div><div id="revealResult" role="status"></div>'+probes(job.plan)+'<section id="challenge" aria-label="Speed challenge" hidden></section>'+
    '<details><summary>Investigation log · '+events.length+' steps</summary>'+timeline(events)+'</details>'
  renderEvidence($('figure'),v,job.plan)
  // Selecting a group test greys out the machines that were off, using the recorded probe.
  const tests=$('feed').querySelectorAll('.probe')
  tests.forEach(button=>button.onclick=()=>{
    const show=button.getAttribute('aria-pressed')!=='true'
    tests.forEach(b=>b.setAttribute('aria-pressed',b===button&&show))
    twin?.mute(show?button.dataset.off.split(','):null)
  })
  $('feed').scrollTop=0
  const sounds=Object.fromEntries(clips.map(k=>[k,'/api/runs/'+id+'/clip/'+encodeURIComponent(k)]))
  setClips(sounds)
  $('evidence').onclick=evidence
  if($('challengeOpen'))$('challengeOpen').onclick=async()=>{
    const panel=$('challenge'),show=panel.hidden
    panel.hidden=!show;$('challengeOpen').setAttribute('aria-expanded',show)
    if(!show)return
    if(!panel.childElementCount)await mountChallenge(panel,{id,api,icon,text,clips:extra=>setClips({...extra,...sounds})})
    if(panel.isConnected)panel.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'})
  }
  if($('reveal'))$('reveal').onclick=async()=>{
    try{
      const data=await api('runs/'+id+'/reveal')
      if(job?.id!==id)return
      const el=$('revealResult')
      el.innerHTML=compare(v,data)
      el.scrollIntoView({block:'nearest'})
    }catch(e){toast(e.message)}
  }
}
function evidence(){
  const {verdict:v,plan,id,count,commitment}=job
  const headers='<tr>'+v.columns.map(c=>'<th>'+text(c)+'</th>').join('')+'</tr>'
  const table=rows=>'<table><thead>'+headers+'</thead><tbody>'+rows.map(r=>'<tr>'+r.map((v,i)=>'<td class="'+(plan.family==='rail'&&i&&v>=5?'hot':'')+'">'+text(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table>'
  modal('Evidence · '+v.subject,'<div class="phase">Prediction before confirmation</div><h3>'+named(v.prediction)+'</h3>'+
  '<p>'+text(v.detail)+'</p>'+(v.survey?'<h3>Survey · residual dB</h3>'+table(v.survey.map((r,i)=>['T'+(i+1),...r])):'')+
  '<h3>'+text(v.metric)+'</h3>'+table(v.rows)+'<div class="phase">'+count+' PCM records · Checker v'+plan.version+'</div>'+
  '<details><summary>Locked plan and SHA-256</summary><pre>'+text(commitment)+'\n'+text(JSON.stringify({...plan,model:v.model},null,2))+'</pre></details>'+
  '<div class="actions"><button id="replay">'+icon('refresh-cw')+' Replay</button><button id="tamper">'+icon('shield-question')+' Alter a copy</button><a class="button" download href="/api/runs/'+id+'/evidence">'+icon('download')+' Export ZIP</a><a class="button" id="report" download href="/api/runs/'+id+'/report">'+icon('scroll-text')+' Report</a></div><div id="replayResult" role="status"></div>')
  for(const action of ['replay','tamper'])$(action).onclick=async()=>{
    const el=$('replayResult'),btn=$(action)
    $('tamper').disabled=$('replay').disabled=true;el.textContent='Checking recordings…'
    try{const r=await api('runs/'+id+'/replay?tamper='+(action==='tamper'),{})
      el.textContent=r.ok?'Reproduced · '+r.count+' audio hashes and verdict match.':r.error==='PCM changed'?'Rejected · A single PCM sample in the copy changed. The original remains intact.':(r.error||'Verdict mismatch')
      el.className=r.ok?'':'warn'
    }catch(e){el.textContent=e.message}finally{if(btn.isConnected)$('tamper').disabled=$('replay').disabled=false}
  }
}
$('history').onclick=()=>{
  modal('Recent investigations','<p>Last 12 runs on this page. Export evidence before closing the lab.</p><br>'+
    history.map((j,i)=>'<button class="history" data-row="'+i+'"><span>'+text(assets[j.cfg.asset][0])+' · '+text(j.verdict.subject)+'</span><small>'+j.at+'</small></button>').join(''))
  document.querySelectorAll('[data-row]').forEach(btn=>btn.onclick=()=>{
    const j=history[+btn.dataset.row]
    $('dialog').close();choose(j.cfg.asset,j.setup,{...j.cfg});job=j;result();progress(false)
  })
}
$('provider').onclick=async()=>{
  try{
    population=(await api('status')).planner
    modal('Planner & usage','<p>Grok proposes, code measures. A failed or slow call falls back to local rules. The checker always runs locally.</p>'+
      '<div class="row"><label for="providerChoice">Planner</label><select id="providerChoice">'+['grok','local'].map(p=>'<option value="'+p+'">'+({grok:'Grok 4.7',local:'Local rules only'})[p]+'</option>').join('')+'</select></div>'+
      '<h3>'+population.remaining+' of '+population.cap+' model calls left in this server session</h3>'+
            '<p>Site notes and numerical summaries go to the selected CLI. Use local rules to stay offline. Audio stays local.</p>'+
      '<pre>'+text(population.events.join('\n')||'No model calls yet')+'</pre>')
    $('providerChoice').value=provider
    $('providerChoice').onchange=e=>{provider=e.target.value;$('providerName').textContent=provider[0].toUpperCase()+provider.slice(1)+' planner';$('dialog').close()}
  }catch(err){toast(err.message)}
}
$('reset').onclick=()=>twin?.reset()
$('explode').onclick=()=>$('explode').setAttribute('aria-pressed',twin?.explode()||false)
$('full').onclick=()=>$('stage').classList.toggle('expanded')
window.addEventListener('keydown',e=>{if(e.key==='Escape')$('stage').classList.remove('expanded')})
choose('pump')
try{
  const {createTwin}=await import('./twin.js')
  twin=createTwin($('viewport'));twin.load(asset,cfg.fans,setup?.spec)
}catch(err){
  console.warn(err);$('viewport').innerHTML='<div style="padding:140px 26px;color:#a6bbc9">WebGL unavailable. Audio and investigations are still active.</div>'
}
async function demo(loop){
  if(busy)return
  try{const module=await import('./demo.js');recorded=module;await module.startDemo(loop)}
  catch(err){recorded=null;toast(err.message)}
}
document.addEventListener('twin',e=>{if('highlight' in e.detail)twin?.highlight(e.detail.highlight)})
$('demo').onclick=()=>demo(false)
// The page opens on the recorded autonomous run. /?lab opens the manual workbench.
const query=new URLSearchParams(location.search)
if(!query.has('lab'))demo(query.get('demo')==='loop')
