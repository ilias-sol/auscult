const $=id=>document.getElementById(id)
const audio=new Audio(),trace=$('wave'),ctx=trace.getContext('2d')
let clips={},samples=null,sr=0,view='wave',spec=null,task=0,previous=-1
const icon=n=>'<svg class="icon" aria-hidden="true"><use href="vendor/icons.svg#'+n+'"/></svg>'
audio.volume=.6
$('vol').oninput=e=>audio.volume=e.target.value/100
$('play').onclick=()=>audio.paused?audio.play().catch(()=>{}):audio.pause()
$('seek').oninput=e=>{if(samples) audio.currentTime=+e.target.value/1000*audio.duration;draw()}
$('clips').onchange=e=>load(e.target.value)
const specTab=document.createElement('button')
specTab.id='specTab';specTab.type='button';specTab.textContent='STFT'
specTab.title=specTab.ariaLabel='Spectrogram';specTab.setAttribute('aria-pressed','false')
$('freqTab').parentNode.append(specTab)
document.head.append(Object.assign(document.createElement('link'),{rel:'stylesheet',href:new URL('signal.css',import.meta.url)}))
$('waveTab').onclick=()=>mode('wave')
$('freqTab').onclick=()=>mode('freq')
specTab.onclick=()=>mode('spec')
function mode(v){
  view=v
  $('waveTab').setAttribute('aria-pressed',v==='wave')
  $('freqTab').setAttribute('aria-pressed',v==='freq')
  specTab.setAttribute('aria-pressed',v==='spec')
  draw()
}
// STFT: 512-point Hann frames over the loaded samples, cached per clip as an offscreen image.
function spectrogram(){
  if(spec&&spec.src===samples)return spec.cv
  const N=512,B=N/2,cols=Math.max(1,Math.min(720,Math.floor(samples.length/128)))
  const cv=document.createElement('canvas');cv.width=cols;cv.height=B
  const c=cv.getContext('2d'),img=c.createImageData(cols,B)
  const stops=[[8,16,38],[22,48,86],[200,70,24],[245,160,40],[250,244,226]]
  const frames=Array.from({length:cols},(_,x)=>fft(samples,Math.floor(x*(samples.length-1)/Math.max(1,cols-1))-N/2,N))
  // Colour spans this clip's own 10th to 99.7th percentile, so short impacts stand out from steady noise.
  const sorted=Float64Array.from(frames.flatMap(f=>Array.from(f))).sort(),at=q=>sorted[Math.floor(q*(sorted.length-1))]
  const lo=at(.1),span=Math.max(12,at(.997)-lo)
  for(let x=0;x<cols;x++){
    const db=frames[x]
    for(let k=0;k<B;k++){
      const t=Math.min(1,Math.max(0,(db[k]-lo)/span))*(stops.length-1),i=Math.min(stops.length-2,Math.floor(t)),f=t-i,o=((B-1-k)*cols+x)*4
      for(let q=0;q<3;q++)img.data[o+q]=stops[i][q]+(stops[i+1][q]-stops[i][q])*f
      img.data[o+3]=255
    }
  }
  c.putImageData(img,0,0)
  spec={src:samples,cv}
  return cv
}
function drawSpec(w,h,fraction,duration){
  const L=40,T=4,pw=Math.max(10,w-L-6),ph=Math.max(10,h-T-18)
  ctx.imageSmoothingEnabled=true;ctx.drawImage(spectrogram(),L,T,pw,ph)
  ctx.font='10px Plex, monospace';ctx.fillStyle='#5f6a64';ctx.strokeStyle='rgba(248,244,226,.35)'
  ctx.textAlign='right'
  for(let i=0;i<=4;i++){
    const y=T+ph*(1-i/4),f=i*sr/8000
    ctx.fillRect(L-4,Math.min(y,T+ph-1),4,1)
    ctx.textBaseline=i===0?'bottom':i===4?'top':'middle'
    ctx.fillText(f.toFixed(f%1?1:0)+(i===4?' kHz':''),L-6,y)
    if(i&&i<4){ctx.beginPath();ctx.moveTo(L,y);ctx.lineTo(L+pw,y);ctx.stroke()}
  }
  const step=duration<=3?.5:duration<=20?1:duration<=60?5:10
  ctx.textBaseline='top'
  for(let t=0;t<=duration+1e-6;t+=step){
    const x=L+pw*t/duration
    ctx.fillRect(x,T+ph,1,4)
    ctx.textAlign=t===0?'left':x>w-18?'right':'center'
    ctx.fillText(t.toFixed(step<1?1:0)+(t+step>duration?' s':''),x,T+ph+5)
  }
  ctx.fillStyle='#fff3d6';ctx.fillRect(L+pw*fraction-.7,T,1.4,ph)
  ctx.textAlign='left';ctx.textBaseline='alphabetic'
}
audio.onpause=()=>{$('play').innerHTML=icon('play');$('play').setAttribute('aria-label','Play recording');draw()}
audio.onplay=()=>{$('play').innerHTML=icon('pause');$('play').setAttribute('aria-label','Pause recording');tick()}
function tick(){
  if(audio.paused)return
  if(Math.abs(audio.currentTime-previous)>.033){draw();previous=audio.currentTime}
  requestAnimationFrame(tick)
}
function fft(data,start,n=2048){
  const out=new Float64Array(n),im=new Float64Array(n)
  for(let i=0,j=0;i<n;i++){
    out[j]=(data[start+i]||0)*(.5-.5*Math.cos(2*Math.PI*i/n))
    let bit=n>>1;while(j&bit){j^=bit;bit>>=1}j|=bit
  }
  for(let size=2;size<=n;size*=2){
    for(let i=0;i<n;i+=size)for(let k=0;k<size/2;k++){
      const a=i+k,b=a+size/2,w=-2*Math.PI*k/size,c=Math.cos(w),s=Math.sin(w)
      const re=out[b]*c-im[b]*s,iv=out[b]*s+im[b]*c
      out[b]=out[a]-re;im[b]=im[a]-iv;out[a]+=re;im[a]+=iv
    }
  }
  return out.slice(0,n/2).map((v,i)=>20*Math.log10(Math.max(1e-7,Math.hypot(v,im[i])/n*4)))
}
function draw(){
  const w=trace.clientWidth,h=trace.clientHeight
  const dpr=window.devicePixelRatio
  trace.width=w*dpr;trace.height=h*dpr;ctx.scale(dpr,dpr)
  const spc=view==='spec'&&samples
  if(!spc){
    ctx.strokeStyle='#e3e5e0';ctx.lineWidth=1
    for(let x=0;x<w;x+=w/20){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke()}
    ctx.fillStyle='#a5aba8';ctx.fillRect(0,h/2,w,1)
  }
  if(!samples)return
  const duration=samples.length/sr,time=Math.min(audio.currentTime||0,duration),fraction=time/duration
  $('time').textContent=time.toFixed(1)+' / '+duration.toFixed(1)+' s'
  $('seek').value=Math.round(fraction*1000)
  if(spc)drawSpec(w,h,fraction,duration)
  else if(view==='freq'){
    const bins=fft(samples,Math.max(0,Math.min(samples.length-2048,Math.floor(sr*time))))
    ctx.fillStyle='#5f6a64';ctx.font='10px Plex, monospace'
    for(let i=0;i<=4;i++)ctx.fillText(i===0?'0 Hz':(i*sr/8000)+' kHz',Math.min(w-42,i*w/4),h-1)
    ctx.fillStyle='#214351'
    for(let i=0;i<w;i+=3){
      const db=Math.max(...bins.slice(Math.floor(i/w*1024),1+Math.floor((i+3)/w*1024)))
      const y=(h-16)*Math.min(1,Math.max(0,-db/100))
      ctx.fillRect(i,y,2,Math.max(1,h-16-y))
    }
  }else{
    for(let x=0;x<w;x+=3){
      let hi=0,lo=0
      for(let j=Math.floor(x/w*samples.length);j<Math.min(samples.length,(x+3)/w*samples.length);j++){
        hi=Math.max(hi,samples[j]);lo=Math.min(lo,samples[j])
      }
      ctx.fillStyle=x<w*fraction?'#ea501a':'#263d42'
      ctx.fillRect(x,h*.5-hi*h*.48,1.8,Math.max(1,(hi-lo)*h*.48))
    }
    ctx.fillStyle='#ea501a';ctx.fillRect(w*fraction,0,1.4,h)
  }
}
new ResizeObserver(draw).observe(trace)
export function setClips(map={},message='Audio available after the experiment'){
  clips=map
  $('clips').replaceChildren(...Object.keys(clips).map(name=>new Option(name,name)))
  $('clips').hidden=Object.keys(map).length<1
  load(Object.keys(map)[0],message)
}
async function load(name,message){
  const token=++task
  audio.pause();audio.removeAttribute('src');audio.load();samples=null
  $('empty').textContent=name?'Loading audio…':message
  $('audioInfo').textContent='';$('time').textContent='—';$('play').disabled=$('seek').disabled=true;draw()
  if(!name)return
  try{
    const uri=clips[name],response=await fetch(uri)
    if(!response.ok)throw Error()
    const bytes=await response.arrayBuffer()
    if(token!==task)return
    // Our API always supplies PCM16 mono WAV with a canonical 44-byte header.
    sr=new DataView(bytes).getUint32(24,true)
    const raw=new Int16Array(bytes,44)
    let peak=1
    for(const v of raw)peak=Math.max(peak,Math.abs(v))
    samples=Float32Array.from(raw,v=>v/peak)
    audio.src=uri
    $('empty').textContent='';$('play').disabled=$('seek').disabled=false
    $('audioInfo').textContent=(sr/1000)+' kHz · Mono'
    draw()
  }catch{if(token===task)$('empty').textContent='Recording unavailable'}
}
export async function decode(blob){
  const offline=new OfflineAudioContext(1,160000,16000)
  const data=await offline.decodeAudioData(await blob.arrayBuffer())
  if(data.duration<9.95)throw Error('Use a recording at least 10 seconds long.')
  const source=offline.createBufferSource()
  source.buffer=data;source.connect(offline.destination);source.start()
  return (await offline.startRendering()).getChannelData(0).slice()
}
export async function capture(button){
  const stream=await navigator.mediaDevices.getUserMedia({audio:{autoGainControl:false,noiseSuppression:false,echoCancellation:false}})
  try{
    const rec=new MediaRecorder(stream),chunks=[]
    const result=new Promise((resolve,reject)=>{
      rec.ondataavailable=e=>chunks.push(e.data)
      rec.onstop=()=>resolve(new Blob(chunks,{type:rec.mimeType}))
      rec.onerror=()=>reject(Error('Microphone capture failed.'))
    })
    rec.start()
    for(let i=10;i>0;i--){
      button.textContent='Listening · '+i+' s'
      await new Promise(r=>setTimeout(r,1030))
    }
    rec.stop()
    return decode(await result)
  }finally{stream.getTracks().forEach(t=>t.stop())}
}

