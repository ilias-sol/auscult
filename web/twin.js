import * as T from 'three'
import {OrbitControls} from './vendor/OrbitControls.js'
import {RoomEnvironment} from './vendor/RoomEnvironment.js'

const PI=Math.PI, TAU=2*PI
const paint=0x244654, dark=0x19282d, steel=0x87908e, black=0x070b0c, silver=0xcad3cf, copper=0xf0500f
const group=()=>new T.Group()
const off=(state,id)=>!!state.muted?.includes(id)
const stock=new Map()
function mat(color,metal=.55,rough=.34) {
  if(color?.isMaterial)return color
  if(color===paint||color===copper){metal=.26;rough=.41}
  const key=[color,metal,rough].join('_')
  if(!stock.has(key)) stock.set(key,new T.MeshStandardMaterial({color,metalness:metal,roughness:rough}))
  return stock.get(key)
}
function attach(p,obj,x=0,y=0,z=0){
  obj.position.set(x,y,z);p.add(obj);return obj
}
function mesh(p,geo,color,...pos){return attach(p,new T.Mesh(geo,mat(color)),...pos)}
function box(p,w,h,d,c,x,y,z){return mesh(p,new T.BoxGeometry(w,h,d),c,x,y,z)}
function cyl(p,r,h,c,x,y,z,axis='x',n=48){
  const m=mesh(p,new T.CylinderGeometry(r,r,h,n),c,x,y,z)
  if(axis==='x')m.rotation.z=PI/2
  if(axis==='z')m.rotation.x=PI/2
  return m
}
function ring(p,r,b,c,x,y,z,axis='x'){
  const m=mesh(p,new T.TorusGeometry(r,b,8,56),c,x,y,z)
  if(axis==='x')m.rotation.y=PI/2
  if(axis==='y')m.rotation.x=PI/2
  return m
}
function line(p,pts,r,c) {
  const curve=new T.CatmullRomCurve3(pts.map(pt=>new T.Vector3(...pt)))
  return mesh(p,new T.TubeGeometry(curve,40,r,8,false),c,0,0,0)
}
function radial(n,fn){
  for(let i=0;i<n;i++)fn(TAU*i/n, Math.cos(TAU*i/n),Math.sin(TAU*i/n))
}
function flange(p,x,y,z,r,axis='x',color=steel){
  cyl(p,r,.105,color,x,y,z,axis)
  ring(p,r-.025,.012,silver,x,y,z,axis)
  radial(10,(_,a,b)=>{
    const u=a*r*.81,v=b*r*.81
    cyl(p,.034,.166,black,x+(axis==='y'?u:0),y+(axis==='x'?u:0),z+v,axis,6)
    cyl(p,.028,.186,silver,x+(axis==='y'?u:0),y+(axis==='x'?u:0),z+v,axis,6)
  })
}
function foundation(p){
  for (const z of [-.68,.68]){
    box(p,5.25,.25,.19,dark,0,.2,z)
    box(p,5.35,.055,.32,steel,0,.35,z)
    box(p,5.35,.05,.32,dark,0,.065,z)
    for (const x of [-2.46,-1.78,-.56,.54,1.97,2.46]){
      cyl(p,.057,.058,silver,x,.40,z,'y',6)
      cyl(p,.08,.019,black,x,.38,z,'y')
    }
  }
  for(const x of [-2,0,2])box(p,.25,.18,1.35,dark,x,.21,0)
}
function propeller(p,r,count=8,axis='z',color=steel){
  const rotor=attach(p,group())
  if(axis==='x')rotor.rotation.y=PI/2
  radial(count,(a,b,c)=>{
    const pivot=attach(rotor,group());pivot.rotation.z=a
    const blade=mesh(pivot,new T.SphereGeometry(1,16,10),color,r*.56,0,0)
    blade.scale.set(r*.46,r*.18,r*.045)
    blade.rotation.x=.52;blade.rotation.z=.25
  })
  cyl(rotor,r*.24,r*.23,black,0,0,.02,'z')
  cyl(rotor,r*.16,r*.25,steel,0,0,.03,'z')
  return rotor
}
function motor(p){
  const m=attach(p,group(),.97,1.23,0)
  cyl(m,.692,1.98,dark,0,0,0)
  radial(36,(a,b,c)=>{
    box(m,1.74,.105,.04,paint,.02,.72*b,.72*c).rotation.x=a
  })
  for(const x of [-.96,.97]){
    cyl(m,.76,.13,paint,x,0,0)
    ring(m,.735,.027,steel,x,0,0)
    cyl(m,.683,.19,dark,x*1.08,0,0)
    radial(8,(_,u,v)=>cyl(m,.032,.24,steel,x,.697*u,.697*v,'x',6))
    box(m,.28,.52,.85,paint,x*.76,-.55,0)
    box(m,.41,.095,1.57,paint,x*.76,-.807,0)
  }
  cyl(m,.714,.32,copper,1.24,0,0)
  cyl(m,.665,.035,black,1.41,0,0)
  for(let i=1;i<=12;i++)ring(m,.051*i,.011,steel,1.45,0,0)
  radial(10,(a,b,c)=>box(m,.03,.62,.021,dark,1.46,.33*b,.33*c).rotation.x=a)
  cyl(m,.145,.05,dark,1.46,0,0)
  cyl(m,.075,.05,steel,1.49,0,0,'x',6)
  box(m,.77,.34,.64,dark,0,.78,0)
  box(m,.82,.055,.7,paint,0,.977,0)
  for(const x of [-.33,.33])for(const z of [-.26,.26])cyl(m,.029,.035,silver,x,1.022,z,'y',6)
  box(m,.58,.32,.035,steel,.23,.1,.79)
  for(let i=0;i<5;i++)box(m,.47,.012,.014,black,.23,.2-i*.049,.812)
  line(m,[[.13,.83,.32],[.2,.83,.72],[.58,.48,.87],[.72,-.34,.9],[1,-.77,.84],[1.68,-.8,.7]],.045,black)
  return m
}
function pump(p,anim){
  foundation(p)
  const m=motor(p)
  anim.push((t,e)=>m.position.x=.97+e*.49)
  const pump=attach(p,group(),-1.42,1.23,0)
  cyl(p,.13,2.64,steel,-.63,1.23,0)
  cyl(p,.28,.56,copper,-.47,1.23,0)
  for(let i=0;i<6;i++)ring(p,.282,.018,dark,-.72+i*.1,1.23,0)
  box(pump,.54,.48,1.02,paint,0,-.59,0)
  box(pump,.7,.095,1.57,paint,0,-.807,0)
  cyl(pump,.73,.6,paint,0,0,0)
  cyl(pump,.57,.45,dark,.37,0,0)
  for(let x of [-.3,.3]){
    flange(pump,x,0,0,.798,'x',paint)
    ring(pump,.608,.056,paint,x,0,0)
  }
  const rotor=propeller(pump,.58,9,'x',copper);rotor.position.x=.39
  anim.push((t,e)=>{rotor.position.x=.39+.56*e;rotor.rotation.x=t})
  cyl(pump,.525,.25,paint,-.41,0,0)
  const cover=attach(pump,group())
  cyl(cover,.34,.83,dark,-.86,0,0)
  flange(cover,-1.05,0,0,.53,'x',paint)
  flange(cover,-1.185,0,0,.53)
  cyl(cover,.3,.81,steel,-1.61,0,0)
  cyl(cover,.267,.015,black,-2.021,0,0)
  ring(cover,.296,.024,steel,-2.015,0,0)
  anim.push((t,e)=>{cover.position.x=-e*.45;pump.position.x=-1.42-e*.19})
  const riser=attach(pump,group(),0,0,.27)
  cyl(riser,.243,.95,paint,0,.825,0,'y')
  flange(riser,0,1.19,0,.393,'y',paint)
  flange(riser,0,1.33,0,.393,'y')
  cyl(riser,.208,.56,steel,0,1.61,0,'y')
  cyl(riser,.18,.01,black,0,1.89,0,'y')
  ring(riser,.211,.024,steel,0,1.89,0,'y')
  ring(riser,.21,.023,copper,0,1.7,0,'y')
  cyl(pump,.05,.49,steel,.23,.8,.58,'y')
  cyl(pump,.215,.12,black,.23,1.12,.58,'z')
  cyl(pump,.184,.128,silver,.23,1.12,.58,'z')
  ring(pump,.20,.02,steel,.23,1.12,.637,'z')
  box(pump,.019,.15,.02,black,.255,1.17,.65).rotation.z=-.52
  return [[.88,2.23,.1,'M1']]
}
function fan(p,anim){
  const housing=attach(p,group(),0,1.65,0)
  cyl(housing,1.51,1.38,dark,0,0,0,'z')
  cyl(housing,1.43,.04,black,0,0,.71,'z')
  for(const z of [-.69,.75]){
    ring(housing,1.5,.105,paint,0,0,z,'z')
    radial(16,(_,u,v)=>cyl(housing,.044,.22,steel,u*1.5,v*1.5,z,'z',6))
  }
  const rotor=propeller(housing,1.38,8,'z',copper)
  const cage=attach(housing,group())
  for(let i=1;i<12;i++)ring(cage,i*.125,.009,dark,0,0,0,'z')
  radial(6,(a,u,v)=>box(cage,1.46,.026,.034,paint,u*.73,v*.73,0).rotation.z=a)
  cyl(cage,.27,.11,paint,0,0,.03,'z')
  anim.push((t,e)=>{rotor.position.z=.86+e*.42;rotor.rotation.z=-t; cage.position.z=1.09+e*.98})
  for(const x of [-1.19,1.19]){
    box(p,.2,.9,1.17,paint,x,.49,0)
    box(p,.58,.12,1.97,steel,x,.066,0)
  }
  box(p,.38,.53,.78,dark,1.55,1.69,0)
  return [[1.52,1.98,0,'M1']]
}
function rack(p,anim,state){
  const tower=attach(p,group())
  box(tower,2.55,3.8,1.7,black,0,2.02,-.16)
  for(const y of [.15,3.91])box(p,2.74,.14,2.27,steel,0,y,0)
  for(const x of [-1.32,1.32])for(const z of [-1.04,1.04]){
    box(p,.103,3.82,.12,steel,x,2,z)
    for(let i=0;i<23;i++)box(p,.058,.065,.016,black,x,.3+i*.156,z+.066)
  }
  for(let i=0;i<state.fans;i++){
    const x=(i%2-.5)*1.21,y=3.276-Math.floor(i/2)*1.11
    const face=attach(p,group(),x,y,.78)
    box(face,1.166,1.071,.32,dark,0,0,0)
    cyl(face,.48,.079,black,0,0,.168,'z')
    const rotor=propeller(face,.43,8,'z',steel);rotor.position.z=.23
    ring(face,.46,.033,paint,0,0,.26,'z')
    const led=mat(0x43faca).clone()
    led.emissive.set(0x0db98c)
    cyl(face,.036,.03,led,.5,.422,.17,'z')
    let turn=0,seen=0
    anim.push((t,e)=>{const id='fan'+(i+1),idle=off(state,id)
      if(!idle)turn+=(t-seen)*(1+.1*i)
      seen=t;rotor.rotation.z=-turn;face.position.z=.78+e*(.26+.2*i)
      led.emissive.set(idle?0x000000:state.target===id?0xff6422:0x0db98c)})
  }
  for(let x of [-.604,.604]){
    box(p,1.13,.348,.5,steel,x,.466,.72)
    for(let i=0;i<13;i++)box(p,.033,.23,.04,black,x-.47+.058*i,.466,.975)
    box(p,.182,.13,.06,black,x+.362,.47,.98)
  }
  for(let i=0;i<7;i++){
    let z=-.81+i*.23
    line(p,[[1.31,3.6,z],[1.45,3.13,z],[1.46,.94,z],[1.52,.42,z-.13],[1.51,.35,-1.19]],.038,i%2?paint:dark)
  }
  return [[0,3.98,1,'M1'],[.76,.36,-1,'M2']]
}
function railway(p,anim,state){
  const pins=[]
  for(let i=0;i<4;i++){
    let x=(i-1.5)*2.67
    const bed=mat(dark).clone()
    box(p,2.62,.23,1.68,bed,x,.79,0)
    anim.push(()=>bed.color.set(state.target==='S'+(i+1)?0xd67537:dark))
    for(const z of [-.83,.83]){
      box(p,2.65,.066,.075,paint,x,.92,z)
      box(p,2.65,.034,.038,steel,x,1.27,z)
      for(let j=0;j<7;j++)box(p,.025,.36,.025,steel,x-1.18+j*.39,1.1,z)
    }
    box(p,.35,.72,.69,dark,x,.35,0)
    box(p,.59,.12,1.17,steel,x,.064,0)
    box(p,.59,.125,1.24,steel,x,.67,0)
    for(let k=0;k<12;k++)box(p,.108,.068,1.08,black,x-1.21+k*.219,.93,0)
    pins.push([x,1.24,.82,'S'+(i+1)])
  }
  for(let z of [-.38,.38])box(p,10.7,.08,.067,steel,0,1,z)
  const train=attach(p,group())
  for(let j=0;j<3;j++){
    const body=attach(train,group(),(j-1)*1.92,1.52,0)
    box(body,1.87,.64,.92,silver,0,0,0)
    box(body,1.875,.25,.936,dark,0,.094,0)
    box(body,1.88,.086,.951,copper,0,-.134,0)
    box(body,1.62,.072,.69,steel,0,.34,0)
    for(let k=0;k<6;k++)box(body,.05,.259,.94,steel,-.755+k*.305,.09,0)
    for(const x of [-.65,.65])cyl(body,.128,.86,black,x,-.35,0,'z')
  }
  anim.push((t,e)=>{train.position.x=2.31*Math.sin(t*.53);train.position.y=e*.66})
  return pins
}
// Merge each group's own meshes by material, so a room of detailed machines stays cheap to draw.
function bake(root,B){
  const groups=[];root.traverse(o=>{if(!o.isMesh)groups.push(o)})
  for(const g of groups){
    const sets=new Map()
    for(const m of g.children.filter(c=>c.isMesh)){
      m.updateMatrix()
      const geo=m.geometry.index?m.geometry.toNonIndexed():m.geometry.clone();geo.applyMatrix4(m.matrix);m.geometry.dispose()
      const key=m.material===mat(paint)?B:m.material
      if(!sets.has(key))sets.set(key,[])
      sets.get(key).push(geo);g.remove(m)
    }
    for(const [material,list] of sets){
      const merged=new T.BufferGeometry()
      for(const name of ['position','normal']){
        const all=new Float32Array(list.reduce((n,q)=>n+q.attributes[name].array.length,0));let at=0
        for(const q of list){all.set(q.attributes[name].array,at);at+=q.attributes[name].array.length}
        merged.setAttribute(name,new T.BufferAttribute(all,3))
      }
      list.forEach(q=>q.dispose());g.add(new T.Mesh(merged,material))
    }
  }
}
export function createTwin(host){
  const canvas=host.querySelector('canvas'), scene=new T.Scene()
  const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true,powerPreference:'low-power'})
  renderer.setPixelRatio(Math.min(2,window.devicePixelRatio))
  renderer.toneMapping=T.ACESFilmicToneMapping; renderer.toneMappingExposure=1.08
  const env=new RoomEnvironment(),pmrem=new T.PMREMGenerator(renderer)
  scene.environment=pmrem.fromScene(env,.04).texture;scene.environmentIntensity=.88
  env.dispose();pmrem.dispose()
  const camera=new T.PerspectiveCamera(33,1,.05,120)
  const controls=new OrbitControls(camera,canvas)
  controls.enablePan=false;controls.enableDamping=true;controls.maxPolarAngle=PI*.49;controls.minPolarAngle=.22
  scene.add(new T.HemisphereLight(0xe4eeff,0xa09283,.66))
  const key=attach(scene,new T.DirectionalLight(0xfff8ec,2.1),-4,9,4)
  attach(scene,new T.DirectionalLight(0xe1f6ff,1.3),6,4,-2)
  renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap
  key.castShadow=true;key.shadow.mapSize.set(1024,1024);key.shadow.bias=-.0003;key.shadow.normalBias=.018
  Object.assign(key.shadow.camera,{left:-7,right:7,top:6,bottom:-6,near:.1,far:25})
  const floor=mesh(scene,new T.PlaneGeometry(34,34),new T.ShadowMaterial({opacity:.17}),0,0,0)
  floor.rotation.x=-PI/2;floor.receiveShadow=true
  const map=document.createElement('canvas');map.width=map.height=256
  const ctx=map.getContext('2d'),g=ctx.createRadialGradient(128,128,0,128,128,127)
  g.addColorStop(0,'rgba(0,0,0,.46)');g.addColorStop(.59,'rgba(0,0,0,.19)');g.addColorStop(1,'rgba(0,0,0,0)')
  ctx.fillStyle=g;ctx.fillRect(0,0,256,256)
  const shadow=mesh(scene,new T.PlaneGeometry(1,1),new T.MeshBasicMaterial({map:new T.CanvasTexture(map),transparent:true,depthWrite:false}),0,.01,0)
  shadow.rotation.x=-PI/2
  let root,asset,anim=[],pins=[],state={},explode=false,e=0,t=0,last=0,dist=10
  function reset(){
    const rail=asset==='rail', aspect=camera.aspect, site=asset==='plant'
    dist=({rail:13.6,rack:10.45,pump:9.75,fan:9.45,custom:9.75,plant:17.7})[asset]
    dist*=Math.max(1,({rail:1.55,rack:.84,pump:1.49,fan:.9,custom:1.45,plant:1.38})[asset]/aspect)
    controls.target.set(['pump','custom'].includes(asset)?-.28:0,site?.2:rail?1.18:asset==='rack'?2:asset==='fan'?1.76:1.2,0)
    camera.position.copy(new T.Vector3(rail?4:asset==='fan'?4.1:site?4:6,site?7.6:rail?4.8:4.15,9).normalize().multiplyScalar(dist)).add(controls.target)
    controls.minDistance=dist*.48;controls.maxDistance=dist*2.35;controls.update()
  }
  function resize(){
    const w=host.clientWidth,h=host.clientHeight
    if(!w||!h)return
    renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();reset()
  }
  function load(name,fans=6,spec){
    if(root){scene.remove(root);root.traverse(m=>{m.geometry?.dispose();if(m.material&&!Array.from(stock.values()).includes(m.material))m.material.dispose()})}
    pins.forEach(p=>p.el.remove());anim=[];asset=name;state={fans,spec};explode=false;e=0
    root=group();scene.add(root)
    const coords=({pump,fan,rack,rail:railway,custom:pump,plant})[name](root,anim,state)
    root.traverse(m=>{if(m.isMesh){m.castShadow=m.receiveShadow=!m.material.transparent}})
    shadow.scale.set(asset==='rail'?15:asset==='pump'||asset==='custom'?8.55:5.7,4.7,1)
    pins=coords.map(([x,y,z,id,label])=>{
      const el=document.createElement('span');el.className='pin';el.textContent=label||id;host.append(el)
      if(name==='plant'&&!/^m\d/i.test(id))el.classList.add('machine')
      return {id,el,pos:new T.Vector3(x,y,z)}
    })
    resize()
  }
  new ResizeObserver(resize).observe(host)
  function draw(now){
    requestAnimationFrame(draw)
    if(!root||document.hidden||now-last<32)return
    t+=Math.min(.08,(now-last)/1000);last=now;e+=((explode?1:0)-e)*.13
    for(const f of anim)f(t,e)
    controls.update();renderer.render(scene,camera)
    for(const {pos,el,id} of pins){
      let v=pos.clone().project(camera)
      el.style.left=(v.x+1)*50+'%';el.style.top=(1-v.y)*50+'%';el.classList.toggle('hot',state.target===id&&!off(state,id));el.classList.toggle('muted',off(state,id))
    }
  }
  requestAnimationFrame(draw)
  return {load,reset,highlight(id){state.target=id;state.muted=null},mute(ids){state.muted=ids},explode(){return explode=!explode}}
}
function plant(p,anim,state){
  const sp=state.spec,W=sp.width,D=sp.depth,S=9.5/Math.max(W,D),fw=W*S,fd=D*S,cs=sp.components,mics=sp.mics||[]
  const Pt=(x,y,z)=>[(x-W/2)*S,(z||0)*S,(y-D/2)*S]
  const gap=a=>{a=[...new Set(a.map(v=>+v.toFixed(2)))].sort((u,v)=>u-v);let g=99;for(let i=1;i<a.length;i++)g=Math.min(g,a[i]-a[i-1]);return g*S}
  const k=Math.min(gap(cs.map(c=>c.position[0]))*1.02/2.9,gap(cs.map(c=>c.position[1]))*.86/1.45,1.5)
  const ex=(o,x,y,z)=>{const b=o.position.clone();anim.push((t,e)=>o.position.set(b.x+x*e,b.y+y*e,b.z+z*e))}
  let owner
  const spin=(o,ax,s,ph=0)=>{const id=owner;let a=ph,seen=0;anim.push(t=>{if(!off(state,id))a+=(t-seen)*s;seen=t;o.rotation[ax]=a})}
  // floor slab, plinth, trim, scale markings
  box(p,fw+.9,.22,fd+.9,mat(0xd9dbd4,0,.82),0,-.13,0);box(p,fw+1.1,.12,fd+1.1,dark,0,-.3,0)
  // cutaway walls on the two far sides
  for(const [w,d,x,z] of [[fw+.9,.12,0,-fd/2-.4],[.12,fd+.9,-fw/2-.4,0]]){box(p,w,1.7,d,mat(0xe3e5de,0,.95),x,.82,z);box(p,w+.04,.07,d+.06,dark,x,1.7,z);box(p,w+.02,.16,d+.04,paint,x,.08,z)}
  for(const [w,d,x,z] of [[fw+1,.06,0,fd/2+.48],[fw+1,.06,0,-fd/2-.48],[.06,fd+1,fw/2+.48,0],[.06,fd+1,-fw/2-.48,0]])box(p,w,.1,d,copper,x,-.13,z)
  const gl=[],tk=[]
  for(let i=0;i<=W;i++){const x=(i-W/2)*S;gl.push(x,0,-fd/2,x,0,fd/2);tk.push(x,0,fd/2,x,0,fd/2+(i%5?.14:.28))}
  for(let j=0;j<=D;j++){const z=(j-D/2)*S;gl.push(-fw/2,0,z,fw/2,0,z);tk.push(fw/2,0,z,fw/2+(j%5?.14:.28),0,z)}
  for(const [a,c,o] of [[gl,0x9a8d72,.3],[tk,paint,.9]]){
    const l=new T.LineSegments(new T.BufferGeometry().setAttribute('position',new T.Float32BufferAttribute(a,3)),new T.LineBasicMaterial({color:c,transparent:true,opacity:o}))
    l.position.y=-.012;p.add(l)
  }
  // The site uses the same detailed pump and fan as the single-machine views.
  const detailed=(build,scale,x0)=>(g,B,w)=>{
    const id=owner,o=attach(g,group(),x0,0,0),parts=[]
    build(o,parts);bake(o,B);o.scale.setScalar(scale)
    let a=0,seen=0
    anim.push((t,e)=>{if(!off(state,id))a+=(t-seen)*w*.6;seen=t;for(const f of parts)f(a,e)})
  }
  const mk={
    pump:detailed(pump,.47,.22),
    fan:detailed(fan,.54,0),
    gearbox(g,B,w){
      const Gr=attach(g,group())
      box(g,1.7,.14,1.1,steel,0,.07,0);box(g,1.3,.05,.8,black,0,.17,0)
      for(const z of [-.45,.45]){box(g,1.5,.65,.1,B,0,.46,z);box(g,1.52,.04,.12,copper,0,.8,z)}
      for(const x of [-.7,.7])box(g,.1,.65,.8,B,x,.46,0)
      cyl(g,.09,.5,steel,-.95,.5,0);cyl(g,.09,.5,steel,.95,.5,0);ring(g,.13,.03,copper,1.12,.5,0)
      const gear=(x,r,n,sk,ph,s)=>{
        const o=attach(Gr,group(),x,.5,0);cyl(o,r-.03,.22,steel,0,0,0,'y')
        radial(n,(a,u,v)=>{const b=box(o,.1,.2,.11,steel,r*u,0,r*v);b.rotation.order='YXZ';b.rotation.set(sk,-a,0)})
        spin(o,'y',s,ph)
      }
      gear(-.3,.3,12,.45,0,w*.5);gear(.3,.22,9,-.45,PI/9,-w*.67);ex(Gr,0,.9,0)
    }
  }
  const C=[],hl=[],pins=[],rows={},tops={pump:1.9,fan:1.9,gearbox:1.3}
  cs.forEach(c=>{
    const [x,y,z]=Pt(...c.position),g=attach(p,group(),x,y,z),B=mat(paint).clone()
    const H=new T.MeshBasicMaterial({color:copper,transparent:true,opacity:0,depthWrite:false})
    g.scale.setScalar(k);hl.push([c.id,B,H]);ring(g,1.5,.035,H,0,.03,0,'y')
    owner=c.id
    ;(mk[c.type]||mk.pump)(g,B,(c.params?.rpm||1500)/1500*6)
    C.push({id:c.id,v:new T.Vector3(x,1.4*k+.2,z)});pins.push([x,(tops[c.type]||1.9)*k+.3,z,c.id,c.label])
    ;(rows[z.toFixed(2)]??={z,xs:[]}).xs.push(x)
  })
  // conduit: side trunk, aisle runs behind each row, drops to machines
  const rz=Object.values(rows),lx=-fw/2-.25
  for(const r of rz){
    const az=r.z-.78*k
    line(p,[[lx,.05,az],[Math.max(...r.xs),.05,az]],.035,silver);box(p,.28,.12,.28,copper,lx,.07,az)
    for(const x of r.xs){line(p,[[x,.05,az],[x,.05,r.z-.5*k]],.03,silver);box(p,.2,.1,.2,copper,x,.06,az)}
  }
  if(rz.length>1)line(p,[[lx,.05,Math.min(...rz.map(r=>r.z))-.78*k],[lx,.05,Math.max(...rz.map(r=>r.z))-.78*k]],.04,silver)
  // Pump discharge lines rise and meet one header on the back wall. Hidden in the exploded view.
  const pumps=cs.filter(c=>c.type==='pump').map(c=>Pt(...c.position))
  if(pumps.length){
    const pipes=attach(p,group()),hy=2.05*k,hz=-fd/2-.18,xs=pumps.map(q=>q[0]-.447*k)
    cyl(pipes,.1*k,Math.max(...xs)-Math.min(...xs)+.9*k,steel,(Math.max(...xs)+Math.min(...xs))/2,hy,hz,'x',24)
    pumps.forEach((q,i)=>{
      const x=xs[i],z=q[2]+.127*k,top=1.46*k
      cyl(pipes,.085*k,hy-top,steel,x,(hy+top)/2,z,'y',24);cyl(pipes,.085*k,z-hz,steel,x,hy,(z+hz)/2,'z',24)
      mesh(pipes,new T.SphereGeometry(.1*k,20,14),steel,x,hy,z);ring(pipes,.1*k,.025*k,copper,x,hy-.16*k,z,'y')
      cyl(pipes,.15*k,.05*k,silver,x,hy,hz+.22*k,'z',24)
    })
    anim.push((t,e)=>{pipes.visible=e<.04})
  }
  // microphones with dashed leaders
  const L=mics.map(m=>{
    const [x,y,z]=Pt(...m.position),h=Math.max(.1,y-.2),v=new T.Vector3(x,y,z)
    cyl(p,.17,.05,dark,x,.025,z,'y');ring(p,.14,.012,copper,x,.055,z,'y');cyl(p,.025,h,steel,x,h/2,z,'y',12);cyl(p,.05,.06,black,x,h,z,'y',12)
    mesh(p,new T.CapsuleGeometry(.05,.16,4,12),silver,x,y,z);mesh(p,new T.SphereGeometry(.058,12,8),black,x,y+.14,z);ring(p,.056,.012,copper,x,y+.02,z,'y')
    pins.push([x,y+.4,z,m.id.toUpperCase()])
    const l=new T.Line(new T.BufferGeometry().setFromPoints([v,v]),new T.LineDashedMaterial({color:copper,dashSize:.14,gapSize:.1,transparent:true}))
    l.frustumCulled=false;p.add(l)
    return {l,v,near:C.reduce((a,b)=>a.v.distanceToSquared(v)<b.v.distanceToSquared(v)?a:b)}
  })
  anim.push((t,e)=>{
    for(const [id,B,H] of hl){const idle=off(state,id),on=state.target===id&&!idle;B.color.set(idle?0xc3c8c2:on?copper:paint);B.emissive.set(copper);B.emissiveIntensity=on?.28+.14*Math.sin(t*6):0;H.opacity=on?.75:0}
    const tg=C.find(c=>c.id===state.target)
    for(const {l,v,near} of L){
      const q=(tg||near).v,a=l.geometry.attributes.position
      a.setXYZ(0,v.x,v.y,v.z);a.setXYZ(1,q.x,q.y,q.z);a.needsUpdate=true;l.computeLineDistances()
      l.visible=e>.02;l.material.opacity=e*.85
    }
  })
  return pins
}


