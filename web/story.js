// Investigation progress, the elimination tests, and the check against the hidden label.
const text=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const icon=name=>'<svg class="icon" aria-hidden="true"><use href="vendor/icons.svg#'+name+'"/></svg>'
const STEPS=['Listen','Plan','Lock','Test','Check']
const KINDS={bearing:'Bearing wear',transient:'One-off sound',clean:'Healthy',track:'Track defect',wheel:'Wheel defect',anomaly:'Anomaly recording',normal:'Normal recording',unlabelled:'Unlabelled'}

export const title=id=>id==null?'':String(id).replace(/^([a-z]+)(\d+)$/,(_,a,n)=>a[0].toUpperCase()+a.slice(1)+' '+n)

const who=source=>source==='grok'?'Grok 4.7':'local rules'

export function track(events,commitment,done=false){
  const list=events||[]
  const has=stage=>list.some(e=>e.stage===stage)
  // Lock is recorded before the new audio exists, so the live step is Test.
  const at=done||has('Result')?5:has('Check')?4:has('Lock')?3:has('Plan')?1:0
  const items=STEPS.map((name,i)=>{
    const state=i<at?'done':i===at?'active':''
    const mark=state==='done'?icon(name==='Lock'?'lock-keyhole':'check'):''
    return '<li'+(state?' class="'+state+'"':'')+(state==='active'?' aria-current="step"':'')+'><i>'+mark+'</i><span>'+text(name)+'</span></li>'
  }).join('')
  let seal=''
  if(typeof commitment==='string'&&commitment){
    const source=list.findLast(e=>e.source)?.source
    seal='<p class="seal">'+icon('lock-keyhole')+'<span>Plan by <b>'+text(who(String(source||'').toLowerCase()))+'</b>, locked before the test audio was analyzed</span><code title="'+text(commitment)+'">'+text(commitment.slice(0,12))+'…</code></p>'
  }
  return '<ol class="track" aria-label="Investigation progress">'+items+'</ol>'+seal
}

export function probes(plan){
  const list=plan?.probes
  if(!list?.length)return ''
  // A hit stores remaining as the group switched off, so the pool is every id that appears.
  const ids=new Set()
  const add=id=>{if(id!=null&&id!=='')ids.add(String(id))}
  for(const p of list){
    for(const id of p.off||[])add(id)
    for(const id of p.remaining||[])add(id)
  }
  add(plan.id)
  for(const r of plan.ranked||[])if(r&&r.kind===plan.kind&&Math.abs(r.rpm-plan.rpm)<=1)add(r.id)
  const full=[...ids].sort((a,b)=>a.localeCompare(b,'en',{numeric:true}))
  const buttons=list.map((p,i)=>{
    const candidates=new Set((i?list[i-1].remaining||[]:full).map(String))
    const off=new Set((p.off||[]).map(String))
    const chips=full.map(id=>{
      const cls=candidates.has(id)?off.has(id)?'off':'on':'out'
      const say=cls==='off'?'switched off':cls==='on'?'running':'already ruled out'
      return '<b class="'+cls+'" title="'+text(title(id)+' '+say)+'">'+text((String(id).match(/\d+$/)||[''])[0])+'</b>'
    }).join('')
    const drop=+p.drop
    const shown=(drop>0?'−':'+')+Math.abs(drop).toFixed(1)
    const says=drop>=5?'Line vanished → source is in the group that was off':'Line stayed → source is still running'
    return '<button type="button" class="probe" data-off="'+text((p.off||[]).join(','))+'" aria-pressed="false"><span class="probeName">Test '+(i+1)+'</span><span class="chips">'+chips+'</span><span class="probeDrop">'+text(shown)+' dB</span><span class="probeSays">'+says+'</span></button>'
  }).join('')
  return '<section class="probes" aria-label="How the source was narrowed"><h3>How it found the source</h3>'+buttons+'<p class="probeNote">Solid = running, hollow = switched off. Select a test to see it on the model.</p></section>'
}

export function compare(verdict,truth){
  const state=verdict.status==='inconclusive'?'abstain':truth.match?'match':'miss'
  const words=KINDS[truth.kind]||String(truth.kind??'')
  const body=text(words)+(truth.id?' · '+text(title(truth.id)):'')
  const file=truth.file?'<small>'+text(truth.file)+'</small>':''
  const sentence=state==='match'?'Match.':state==='miss'?'Miss. The checker was wrong here.':
    ['clean','normal','transient'].includes(truth.kind)?'No claim made, and there was no lasting fault to find.':'No claim made. There was a fault the checker did not confirm.'
  const mark=state==='match'?'check':state==='miss'?'x':'info'
  return '<div class="compare '+state+'"><div><span>Checker said</span><b>'+text(verdict.subject)+'</b></div><div><span>Hidden truth</span><b>'+body+'</b>'+file+'</div><p>'+icon(mark)+sentence+'</p></div>'
}
