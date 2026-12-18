// Autonomous demo. Plays back one recorded run (web/demo/run.json) through the normal page, hands-free.
// The page's own code renders everything; only the API answers come from the recording.
// The page opens here. /?demo=loop repeats for a booth. Space pauses, → skips, Esc opens the manual lab.
import {watch} from './watch.js'
const $=id=>document.getElementById(id)
const title=id=>String(id??'').replace(/^([a-z]+)(\d+)$/,(_,a,n)=>a[0].toUpperCase()+a.slice(1)+' '+n)
const names={grok:'Grok',local:'The local planner'}
const DWELL={Ambiguity:3600,Probe:3600,Control:3000,Plan:3400,Lock:4200,Check:3600,Result:700}
let rec,bar,paused=false,rush=false,shown=0,fitted=0,started=false

// Next rushes through every wait until a new caption appears. It also works while paused, one caption at a time.
function hold(ms){
  return new Promise(done=>{
    let left=ms,last=performance.now()
    const timer=setInterval(()=>{
      const now=performance.now()
      if(!paused)left-=now-last
      last=now
      if(left<=0||rush){clearInterval(timer);done()}
    },40)
  })
}
async function until(test){
  for(;;){if(test())return;await new Promise(r=>setTimeout(r,50))}
}
const say=caption=>{rush=false;bar.querySelector('p').textContent=caption}
async function press(id){
  const el=typeof id==='string'?$(id):id
  el.scrollIntoView({block:'nearest'});el.classList.add('tapped')
  await hold(650)
  el.classList.remove('tapped');el.click()
}

// Captions follow the recorded events, so they can only describe steps that happened.
const captions={
  Survey:()=>'It starts by listening to the whole room.',
  Ambiguity:e=>parseInt(e.title)+' machines run at almost the same speed, so they sound alike. Listening is not enough.',
  Probe:e=>'So it switches off '+title(e.title.replace('Isolate ','').split(', ')[0])+(e.title.includes(',')?' and '+title(e.title.split(', ').at(-1)):'')+', and listens again.',
  Control:()=>'It picks a healthy machine as the control.',
  Lock:()=>'The plan is sealed with a hash before the test audio is recorded.',
  Check:()=>'Separate code checks the result. No language model is involved.'
}
async function play(events){
  for(const e of events){
    shown++
    if(captions[e.stage])say(captions[e.stage](e))
    await hold(DWELL[e.stage]||1500)
  }
}

async function playRounds({rounds}){
  for(const r of rounds){
    fitted++
    say(!r.round?'The first twin knows only the spec sheet. It is '+r.error.toFixed(1)+' dB away from the real sound.':
      'Round '+r.round+'. '+(names[r.source]||names.local)+' suspects the '+r.theory+'. '+(r.kept?'Mismatch falls to ':'No better, rejected at ')+r.error.toFixed(2)+' dB.')
    await hold(r.round?4400:5200)
  }
  fitted++
}

export const source=url=>rec.files[url.replace(/^\/api\//,'')]?'demo/'+rec.files[url.replace(/^\/api\//,'')]:url
export async function answer(url,data){
  const run='runs/'+rec.run,full=rec.calls[run]
  if(url==='runs'){shown=0;play(full.events);return {id:rec.run}}
  if(url===run){
    const events=full.events.slice(0,shown)
    if(shown>=full.events.length)return full
    return {status:'running',events,commitment:events.some(e=>e.stage==='Lock')?full.commitment:null}
  }
  if(url==='refine'){fitted=0;playRounds(rec.calls[rec.twin]);return rec.calls.refine}
  if(url===rec.twin){
    const twin=rec.calls[url]
    return fitted>twin.rounds.length?twin:{...twin,status:'running',result:null,rounds:twin.rounds.slice(0,fitted)}
  }
  if(!(url in rec.calls))throw Error('This step is not part of the recording.')
  if(url==='setup')await hold(1800)
  if(url.endsWith('/measure'))await hold(2200)
  return structuredClone(rec.calls[url])
}

async function scenes(){
  const run=rec.calls['runs/'+rec.run],v=run.verdict,site=rec.calls.setup
  const speed=rec.calls['runs/'+rec.run+'/challenge/measure'],hz=speed.verdict.measured_hz
  const planner=names[run.events.findLast(e=>e.source)?.source]||names.local
  say('It starts with a spec sheet. From here on, nobody touches the mouse.')
  document.querySelector('[data-asset=plant]').click()
  await hold(4200)
  say((names[site.source]||names.local)+' turns the sheet into a first digital twin.')
  await press('build')
  await until(()=>$('layout'))
  await hold(2600)
  say('A spec sheet is never quite right. The twin has to earn trust by sound.')
  await press('refine')
  await until(()=>fitted&&document.querySelector('.truth')&&!$('run').disabled)
  const fit=rec.calls[rec.twin].result
  say(fit.confident?'It stops when the twin is about as close to the site as the site is to itself.':'It stops, and says the twin is not close enough yet.')
  await hold(7000)
  say('Now the sensors. Code tests '+site.spec.search.toLocaleString('en')+' microphone layouts and keeps the best one.')
  await hold(4200)
  say('We hid a fault in one machine. The agent is not told which.')
  await hold(3800)
  say(planner+' plans the investigation.')
  $('run').click()
  await until(()=>$('evidence'))
  say('Verdict: '+title(v.id)+'. Its line vanishes when it stops, and stays when '+title(run.plan.control)+' stops.')
  await hold(6500)
  say('Was it right? Open the hidden label.')
  await press('reveal')
  await hold(4200)
  say('Now try to break the claim. Change only '+title(v.id)+'’s speed, and its line must move.')
  await press('challengeOpen')
  await until(()=>$('chRun'))
  await hold(4500)
  await press('chRun')
  await until(()=>document.querySelector('#chResult .result'))
  $('chFigure').scrollIntoView({block:'start'})
  say('Predicted '+speed.plan.predicted_hz.toFixed(1)+' Hz. Measured '+hz.shift.toFixed(1)+' Hz.')
  await hold(6000)
  say('Anyone can replay the evidence and get the same verdict.')
  await press('evidence')
  await hold(900)
  await press('replay')
  await hold(3000)
  say('Change a single audio sample, and the record is rejected.')
  await press('tamper')
  await hold(4500)
  $('dialog').close()
  say('It does not stop here. A separate 26-week simulation: the agent listens through the microphones it placed.')
  const weeks=await (await fetch('demo/lifecycle.json')).json()
  await hold(2500)
  await watch($('feed'),$('state'),weeks,{hold,say})
  await hold(2500)
  say('Recorded run on simulated audio. No person stepped in.')
  await hold(6000)
}

export async function startDemo(loop=false){
  if(started)return
  started=true;rush=false
  const reply=await fetch('demo/run.json')
  if(!reply.ok){started=false;throw Error('No recording found. Run tools/record_demo.py first.')}
  rec=await reply.json()
  bar=document.createElement('section')
  bar.id='demoBar';bar.setAttribute('aria-label','Autonomous demo')
  const by=!rec.planners.includes('grok')?'Local planner':rec.planners.includes('local')?'Planned by Grok and local rules':'Planned by Grok'
  bar.innerHTML='<div><b>Recorded run</b><span></span></div><p role="status"></p>'+
    '<button type="button" id="demoPause">Pause</button><button type="button" id="demoNext">Next</button><button type="button" id="demoExit">Open the lab</button>'
  bar.querySelector('span').textContent=rec.recorded+' · '+by
  document.body.append(bar);document.body.classList.add('demo')
  $('providerName').textContent=by
  // Hosted as plain files there is no server behind the lab, so the way out is hidden.
  let lab=false
  $('demoExit').hidden=true
  fetch('/api/status').then(r=>{lab=r.ok;$('demoExit').hidden=!lab}).catch(()=>{})
  const exit=()=>{if(lab)location.assign(location.pathname+'?lab')}
  const toggle=()=>{paused=!paused;$('demoPause').textContent=paused?'Resume':'Pause'}
  $('demoPause').onclick=toggle;$('demoNext').onclick=()=>{rush=true};$('demoExit').onclick=exit
  $('dialog').addEventListener('cancel',exit)
  addEventListener('keydown',e=>{
    if(e.key==='Escape')exit()
    else if(e.key==='ArrowRight')rush=true
    else if(e.key===' '){e.preventDefault();toggle()}
  },true)
  do await scenes();while(loop)
  $('demoPause').hidden=$('demoNext').hidden=true
  document.body.dataset.demo='done'
}
