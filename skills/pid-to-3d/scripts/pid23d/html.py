"""Interactive 3D piping review page (three.js), one self-contained HTML file."""
import json

from .shapes import dress

THREE = "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js"
ADDONS = "https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root{--ink:#1d2433;--mute:#5b6472;--line:#d9dde3;--bg:#f6f7f9;--acc:#0b5cad}
*{box-sizing:border-box}html,body{margin:0;height:100%;font:13px/1.4 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:var(--ink);background:#fff}
#app{display:grid;grid-template-columns:minmax(0,1fr) 330px;height:100%}
#view{position:relative;min-width:0}#c{position:absolute;inset:0;display:block;width:100%;height:100%}
#side{border-left:1px solid var(--line);overflow:auto;background:var(--bg);padding:14px}
h1{font-size:15px;margin:0 0 2px}h2{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--mute);margin:16px 0 6px}
.sub{color:var(--mute);font-size:12px}
.bar{position:absolute;left:12px;top:12px;display:flex;flex-wrap:wrap;gap:6px;max-width:calc(100% - 24px)}
.bar button{border:1px solid var(--line);background:#fff;border-radius:6px;padding:5px 9px;font:inherit;cursor:pointer}
.bar button.on{background:var(--acc);color:#fff;border-color:var(--acc)}
#info{position:absolute;left:12px;bottom:12px;background:rgba(255,255,255,.96);border:1px solid var(--line);border-radius:8px;padding:10px 12px;max-width:420px;display:none;box-shadow:0 2px 10px rgba(0,0,0,.08)}
#info b{display:block;margin-bottom:4px}#info table{border-collapse:collapse}#info td{padding:1px 8px 1px 0;vertical-align:top}#info td:first-child{color:var(--mute)}
.line{display:flex;align-items:center;gap:8px;padding:4px 6px;border-radius:6px;cursor:pointer}
.line:hover{background:#e9edf2}.line.sel{background:#dce8f6}
.sw{width:12px;height:12px;border-radius:3px;flex:none}
.tag{font-family:ui-monospace,Consolas,monospace;font-size:11.5px}
.meta{color:var(--mute);font-size:11px;margin-left:auto;white-space:nowrap}
.iss{padding:6px 8px;border-radius:6px;background:#fff;border:1px solid var(--line);margin-bottom:6px;font-size:12px}
.iss .lv{font-weight:600;font-size:11px;margin-right:4px}.ERROR .lv{color:#b42318}.WARN .lv{color:#a15c00}.INFO .lv{color:#5b6472}
.iss .r{color:var(--mute);font-size:11px}
details{margin:2px 0}summary{cursor:pointer;padding:3px 6px}
.leg{display:grid;grid-template-columns:14px 1fr;gap:4px 8px;align-items:center;font-size:12px}
#isobox{position:fixed;inset:0;background:rgba(20,24,32,.55);display:none;z-index:9;align-items:center;justify-content:center}
#isobox .in{background:#fff;border-radius:10px;width:min(96vw,1400px);height:min(92vh,990px);display:flex;flex-direction:column;overflow:hidden}
#isobox .hd{display:flex;align-items:center;gap:10px;padding:8px 12px;border-bottom:1px solid var(--line)}
#isobox .hd b{flex:1}#isobox .bd{flex:1;overflow:auto;background:#f3f4f6}
#isobox .bd svg{width:100%;height:auto;display:block;background:#fff}
#isobox button{border:1px solid var(--line);background:#fff;border-radius:6px;padding:4px 10px;font:inherit;cursor:pointer}
.isob{border:1px solid var(--line);background:#fff;border-radius:5px;font-size:11px;padding:1px 6px;cursor:pointer;margin-left:6px}
#measure{position:absolute;right:12px;top:12px;background:#fff;border:1px solid var(--line);border-radius:6px;padding:6px 9px;display:none}
@media (max-width:760px){#app{grid-template-columns:1fr;grid-template-rows:62vh auto}#side{border-left:0;border-top:1px solid var(--line)}}
</style>
<script type="importmap">{"imports":{"three":"__THREE__","three/addons/":"__ADDONS__"}}</script>
</head><body><div id="app"><div id="view"><canvas id="c"></canvas>
<div class="bar" id="bar">
<button data-v="iso" class="on">Iso</button><button data-v="plan">Plan</button><button data-v="north">North</button>
<button data-v="south">South</button><button data-v="east">East</button><button data-v="west">West</button>
<button id="beq">Equipment</button><button id="bpf"></button><button id="bins"></button><button id="bx"></button><button id="bms">Measure</button>
</div><div id="measure"></div><div id="info"></div></div>
<aside id="side"><h1 id="t"></h1><div class="sub" id="st"></div>
<h2>Service colours</h2><div class="leg" id="legend"></div>
<h2 id="pfh">Removable platforms</h2><div id="pflist"></div>
<h2 id="insh">Insulation</h2><div class="sub" id="inslist"></div>
<h2 id="xh">Inside the equipment</h2><div id="xlist"></div>
<h2>Lines</h2><div class="sub" id="isohint"></div><div id="lines"></div>
<h2>Valves and inline items</h2><div id="valves"></div>
<h2>Findings</h2><div id="issues"></div></aside></div>
<div id="isobox"><div class="in"><div class="hd"><b id="isot"></b><button id="isoz">Zoom</button><button id="isoc">Close</button></div><div class="bd" id="isobd"></div></div></div>
<script id="data" type="application/json">__DATA__</script>
<script type="module">
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
const D = JSON.parse(document.getElementById('data').textContent);
const SERVICE = [
 [/^(FLG|FL|PRV|FLR)$/, '#d2553a', 'Flare / relief'],
 [/^(LPS|MPS|HPS|ST)$/, '#8e44ad', 'Steam'],
 [/^(LPC|MPC|CD|COND)$/, '#9b6bb3', 'Condensate'],
 [/^(CWS|CWR|CW)$/, '#1e9e6a', 'Cooling water'],
 [/^(HCD|OD|AD|CD)$/, '#8a6a43', 'Drains'],
 [/^(FG|NG|G|N|IA|PA)$/, '#d99a17', 'Gas / utility gas'],
 [/^(HO|HM)$/, '#c0392b', 'Hot oil'],
 [/.*/, '#2f6fb0', 'Process liquid'],
];
function svc(tag){const c=(tag||'').split('-')[1]||'';for(const [re,col,name] of SERVICE){if(re.test(c))return {col,name}}return {col:'#2f6fb0',name:'Process'}}
document.getElementById('t').textContent = (D.project.title || '').replace(/\s*-\s*equipment layout$/i,'') + ' - 3D piping';
document.getElementById('st').textContent = [D.pid.number?`P&ID ${D.pid.number}${D.pid.rev?' rev '+D.pid.rev:''}`:'', D.project.drawing_no?`layout ${D.project.drawing_no}`:'', `${D.components.length} components`].filter(Boolean).join(' · ');
const used = new Map(); for(const l of D.lines){const s=svc(l.tag); used.set(s.name,s.col)}
document.getElementById('legend').innerHTML=[...used].map(([n,c])=>`<span class="sw" style="background:${c}"></span><span>${n}</span>`).join('');

const canvas=document.getElementById('c');
const renderer=new THREE.WebGLRenderer({canvas,antialias:true,preserveDrawingBuffer:true});
renderer.setPixelRatio(Math.min(2,window.devicePixelRatio||1));
renderer.shadowMap.enabled=true; renderer.localClippingEnabled=true;
const scene=new THREE.Scene(); scene.background=new THREE.Color('#eef1f5');
const camera=new THREE.PerspectiveCamera(40,1,0.1,2000); camera.up.set(0,0,1);
const controls=new OrbitControls(camera,canvas); controls.enableDamping=true;
scene.add(new THREE.HemisphereLight(0xffffff,0xa9aeb8,1.7));
const sun=new THREE.DirectionalLight(0xffffff,1.4); sun.castShadow=true;
sun.shadow.mapSize.set(4096,4096); sun.shadow.normalBias=.03; sun.shadow.bias=-.0003; const sc=sun.shadow.camera;
scene.add(sun);
const [ox,oy]=D.plot.origin, [W,H]=D.plot.size, CX=ox+W/2, CY=oy+H/2;
sun.position.set(CX-30,CY-40,60); const half=Math.max(12,Math.hypot(W,H)*.62); sc.left=sc.bottom=-half; sc.right=sc.top=half; sc.far=80+2*half; sc.updateProjectionMatrix();
sun.target.position.set(CX,CY,0); scene.add(sun.target);
const ground=new THREE.Mesh(new THREE.PlaneGeometry(W,H),new THREE.MeshStandardMaterial({color:'#dfe3e8',roughness:1}));
ground.position.set(CX,CY,-0.01); ground.receiveShadow=true; scene.add(ground);
const grid=new THREE.GridHelper(Math.max(W,H),Math.max(W,H),0xc4c9d1,0xd3d7dd); grid.rotation.x=Math.PI/2; grid.position.set(CX,CY,0); scene.add(grid);

const V=(p)=>new THREE.Vector3(p[0],p[1],p[2]);
const mats={};
function mat(col,opts={}){const k=col+JSON.stringify(opts); if(!mats[k]) mats[k]=new THREE.MeshStandardMaterial(Object.assign({color:col,roughness:.55,metalness:.15},opts)); return mats[k];}
function cyl(a,b,r1,r2,m,seg=24){a=V(a);b=V(b);const d=b.clone().sub(a);const L=d.length(); if(L<1e-5) return null;
 const g=new THREE.CylinderGeometry(r2??r1,r1,L,seg,1); const o=new THREE.Mesh(g,m);
 o.position.copy(a).add(b).multiplyScalar(.5); o.quaternion.setFromUnitVectors(new THREE.Vector3(0,1,0),d.normalize()); o.castShadow=true; o.receiveShadow=true; return o;}
// solids of revolution, drilled flanges, bolts and handwheels: the shapes that shapes.py describes
function lathe(s,m,seg=36){const P=s.p.map(([h,r])=>[h,Math.max(r,0)]); P.unshift([P[0][0],0]); P.push([P[P.length-1][0],0]);
 const u=V(s.u).normalize(), x=new THREE.Vector3(...(Math.abs(u.z)<.9?[0,0,1]:[1,0,0])).cross(u).normalize(), y=new THREE.Vector3().crossVectors(u,x), o=V(s.o);
 const S=[]; for(let i=1;i<P.length;i++){const dh=P[i][0]-P[i-1][0],dr=P[i][1]-P[i-1][1],l=Math.hypot(dh,dr); if(l>1e-7)S.push({a:P[i-1],b:P[i],n:[dh/l,-dr/l]});}
 const mix=(p,q)=>{if(!q||p.n[0]*q.n[0]+p.n[1]*q.n[1]<.8)return p.n; const a=p.n[0]+q.n[0],b=p.n[1]+q.n[1],l=Math.hypot(a,b); return [a/l,b/l];};
 const pos=[],nor=[],idx=[],w=new THREE.Vector3();
 S.forEach((e,i)=>{const n0=mix(e,S[i-1]),n1=mix(e,S[i+1]),k=pos.length/3;
  for(let j=0;j<=seg;j++){const t=2*Math.PI*j/seg,c=Math.cos(t),q=Math.sin(t);
   for(const [p,n] of [[e.a,n0],[e.b,n1]]){w.copy(o).addScaledVector(u,p[0]).addScaledVector(x,p[1]*c).addScaledVector(y,p[1]*q);pos.push(w.x,w.y,w.z);
    w.set(0,0,0).addScaledVector(u,n[1]).addScaledVector(x,n[0]*c).addScaledVector(y,n[0]*q);nor.push(w.x,w.y,w.z);}
   if(j<seg){const a=k+2*j;idx.push(a,a+2,a+1,a+1,a+2,a+3);}}});
 const g=new THREE.BufferGeometry(); g.setAttribute('position',new THREE.Float32BufferAttribute(pos,3)); g.setAttribute('normal',new THREE.Float32BufferAttribute(nor,3)); g.setIndex(idx);
 return new THREE.Mesh(g,m);}
function frame(a,b,ref){const u=V(b).sub(V(a)), L=u.length(); u.normalize(); const x=V(ref).normalize(); return {u,x,y:new THREE.Vector3().crossVectors(u,x),L};}
const around=(h,i)=>{const t=2*Math.PI*(i+.5)/h.n; return [h.bc/2*Math.cos(t),h.bc/2*Math.sin(t)];};
function disc(s,m){const f=frame(s.a,s.b,s.h.ref), circ=(cx,cy,r,n)=>Array.from({length:n},(_,i)=>new THREE.Vector2(cx+r*Math.cos(2*Math.PI*i/n),cy+r*Math.sin(2*Math.PI*i/n)));
 const sh=new THREE.Shape(circ(0,0,s.r,64)); for(let i=0;i<s.h.n;i++){const [x,y]=around(s.h,i); sh.holes.push(new THREE.Path(circ(x,y,s.h.d/2,14)));}
 const g=new THREE.ExtrudeGeometry(sh,{depth:f.L,bevelEnabled:false,steps:1}); g.applyMatrix4(new THREE.Matrix4().makeBasis(f.x,f.y,f.u).setPosition(V(s.a))); return new THREE.Mesh(g,m);}
function bolts(s,m){const f=frame(s.a,s.b,s.h.ref), n=s.h.n, d=s.d, o=new THREE.Group(), q=new THREE.Matrix4();
 const base=new THREE.Matrix4().makeBasis(f.y,f.u,f.x), stud=new THREE.InstancedMesh(new THREE.CylinderGeometry(d/2,d/2,s.s,12),m,n);
 const nut=new THREE.InstancedMesh(new THREE.CylinderGeometry((1.5*d+.003)/Math.sqrt(3),(1.5*d+.003)/Math.sqrt(3),d,6),m,2*n);
 for(let i=0;i<n;i++){const [x,y]=around(s.h,i), at=h=>V(s.a).addScaledVector(f.x,x).addScaledVector(f.y,y).addScaledVector(f.u,h);
  stud.setMatrixAt(i,q.copy(base).setPosition(at(f.L/2))); nut.setMatrixAt(2*i,q.copy(base).setPosition(at(-d/2))); nut.setMatrixAt(2*i+1,q.copy(base).setPosition(at(f.L+d/2)));}
 o.add(stud,nut); return o;}
function ring(s,m){const o=new THREE.Mesh(new THREE.TorusGeometry(s.R,s.r,10,40),m); o.position.copy(V(s.c)); o.quaternion.setFromUnitVectors(new THREE.Vector3(0,0,1),V(s.u).normalize()); return o;}
function brick(s,m){const x=V(s.x).normalize(), z=V(s.z).normalize(), g=new THREE.BoxGeometry(s.s[0],s.s[1],s.s[2]); g.applyMatrix4(new THREE.Matrix4().makeBasis(x,new THREE.Vector3().crossVectors(z,x),z).setPosition(V(s.c))); return new THREE.Mesh(g,m);}
// inside equipment: hollow bodies of a closed section, plates with holes, tubes. keep: 0 whole, 1 or 2 the half that a cut leaves
function turn(s,m,keep=0,cutM=null){const u=V(s.u), x=V(s.ref), y=new THREE.Vector3().crossVectors(u,x), o=V(s.o), P=[...s.p,s.p[0]], seg=keep?32:64, t0=keep===1?Math.PI:0, arc=keep?Math.PI:2*Math.PI;
 const at=(p,t)=>o.clone().addScaledVector(u,p[0]).addScaledVector(x,p[1]*Math.cos(t)).addScaledVector(y,p[1]*Math.sin(t)), E=[];
 for(let i=1;i<P.length;i++){const dh=P[i][0]-P[i-1][0],dr=P[i][1]-P[i-1][1],l=Math.hypot(dh,dr); if(l>1e-7)E.push({a:P[i-1],b:P[i],n:[dr/l,-dh/l]});}
 const mix=(p,q)=>{if(p.n[0]*q.n[0]+p.n[1]*q.n[1]<.8)return p.n; const a=p.n[0]+q.n[0],b=p.n[1]+q.n[1],l=Math.hypot(a,b); return [a/l,b/l];};
 const pos=[],nor=[],idx=[],w=new THREE.Vector3();
 E.forEach((e,i)=>{const n0=mix(e,E[(i+E.length-1)%E.length]),n1=mix(e,E[(i+1)%E.length]),k=pos.length/3;
  for(let j=0;j<=seg;j++){const t=t0+arc*j/seg; for(const [p,n] of [[e.a,n0],[e.b,n1]]){pos.push(...at(p,t).toArray());
    w.set(0,0,0).addScaledVector(u,n[0]).addScaledVector(x,n[1]*Math.cos(t)).addScaledVector(y,n[1]*Math.sin(t)); nor.push(w.x,w.y,w.z);}
   if(j<seg){const a=k+2*j; idx.push(a,a+1,a+2,a+1,a+3,a+2);}}});
 const g=new THREE.BufferGeometry(); g.setAttribute('position',new THREE.Float32BufferAttribute(pos,3)); g.setAttribute('normal',new THREE.Float32BufferAttribute(nor,3)); g.setIndex(idx);
 const r=new THREE.Group(); r.add(new THREE.Mesh(g,m));
 if(keep) for(const q of [1,-1]){const f=new THREE.ShapeGeometry(new THREE.Shape(s.p.map(([h,v])=>new THREE.Vector2(h,v))));
  f.applyMatrix4(new THREE.Matrix4().makeBasis(u,x.clone().multiplyScalar(q),y.clone().multiplyScalar(q)).setPosition(o)); r.add(new THREE.Mesh(f,cutM));}
 return r;}
function plate(s,m){const circ=(a,b,r,n)=>Array.from({length:n},(_,i)=>new THREE.Vector2(a+r*Math.cos(2*Math.PI*i/n),b+r*Math.sin(2*Math.PI*i/n)));
 const sh=new THREE.Shape(s.R?circ(0,0,s.R,72):s.p.map(q=>new THREE.Vector2(...q))); for(const [a,b,r] of s.h) sh.holes.push(new THREE.Path(circ(a,b,r,r>.1?72:14)));
 const g=new THREE.ExtrudeGeometry(sh,{depth:s.t,bevelEnabled:false,steps:1}), x=V(s.x), y=V(s.y);
 g.applyMatrix4(new THREE.Matrix4().makeBasis(x,y,new THREE.Vector3().crossVectors(x,y)).setPosition(V(s.o))); return new THREE.Mesh(g,m);}
function tubes(s,m){const L=s.x1-s.x0, u=V(s.u), x=V(s.x), y=V(s.y), n=s.at.length, o=new THREE.Group(), q=new THREE.Matrix4();
 const z=new THREE.Vector3().crossVectors(u,x), base=new THREE.Matrix4().makeBasis(x,u,z.clone().negate()), P=s.ri?[[s.ri,-L/2],[s.r,-L/2],[s.r,L/2],[s.ri,L/2],[s.ri,-L/2]]:null;
 const flat=P?P.slice(1).flatMap((p,i)=>[P[i],p]):0, g=P?new THREE.LatheGeometry(flat.map(p=>new THREE.Vector2(...p)),14):new THREE.CylinderGeometry(s.r,s.r,L,14);
 const I=new THREE.InstancedMesh(g,m,n); s.at.forEach(([a,b],i)=>I.setMatrixAt(i,q.copy(base).setPosition(V(s.o).addScaledVector(u,(s.x0+s.x1)/2).addScaledVector(x,a).addScaledVector(y,b)))); o.add(I); return o;}
// round section along a path: the scroll of a pump
function loft(s,m){const w=V(s.w).normalize(), n=32, pos=[], idx=[], cap=[], N=s.c.length;
 s.c.forEach((c,i)=>{const y=new THREE.Vector3().crossVectors(V(s.t[i]).normalize(),w); for(let j=0;j<n;j++){const a=2*Math.PI*j/n; pos.push(...V(c).addScaledVector(w,s.r[i]*Math.cos(a)).addScaledVector(y,s.r[i]*Math.sin(a)).toArray());}
  if(i<N-1) for(let j=0;j<n;j++){const a=i*n+j,b=i*n+(j+1)%n; idx.push(a,b,b+n,a,b+n,a+n);}});
 for(let j=1;j<n-1;j++){cap.push(0,j+1,j); const k=(N-1)*n; cap.push(k,k+j,k+j+1);}
 const o=new THREE.Group(), g=new THREE.BufferGeometry(); g.setAttribute('position',new THREE.Float32BufferAttribute(pos,3)); const e=g.clone(); g.setIndex(idx); g.computeVertexNormals(); e.setIndex(cap); e.computeVertexNormals(); o.add(new THREE.Mesh(g,m),new THREE.Mesh(e,m)); return o;}
// a CAD model of the equipment (cad.py): edges sharper than 35 degrees stay sharp
const BG=new Map();
function mesh(s,m){const key=s.b+'/'+s.i+'/'+s.j; if(!BG.has(key)){const {v,f}=D.bodies[s.b].parts[s.i][s.j], n=f.length/3, N=[], at=Array.from({length:v.length/3},()=>[]), a=new THREE.Vector3(), b=new THREE.Vector3(), c=new THREE.Vector3();
  for(let i=0;i<n;i++){const [p,q,r]=[f[3*i],f[3*i+1],f[3*i+2]]; a.fromArray(v,3*p); b.fromArray(v,3*q).sub(a); c.fromArray(v,3*r).sub(a); const w=new THREE.Vector3().crossVectors(b,c); N.push([w,w.clone().normalize()]); at[p].push(i); at[q].push(i); at[r].push(i);}
  const pos=new Float32Array(9*n), nor=new Float32Array(9*n); for(let i=0;i<n;i++) for(let k=0;k<3;k++){const p=f[3*i+k]; a.set(0,0,0); for(const j of at[p]) if(N[j][1].dot(N[i][1])>.82) a.add(N[j][0]); a.normalize();
    for(let q=0;q<3;q++){pos[9*i+3*k+q]=v[3*p+q]/1e4;} a.toArray(nor,9*i+3*k);}
  const g=new THREE.BufferGeometry(); g.setAttribute('position',new THREE.BufferAttribute(pos,3)); g.setAttribute('normal',new THREE.BufferAttribute(nor,3)); BG.set(key,g);}
 const o=new THREE.Mesh(BG.get(key),m); o.applyMatrix4(new THREE.Matrix4().makeBasis(V(s.x),V(s.y),V(s.z)).setPosition(V(s.o))); return o;}
const SHAPE={mesh,lathe,disc,bolts,ring,box:brick,turn,plate,tubes,loft};
const SM={casing:['#5d8fc9'],steel:['#7d8794'],motor:['#55657a',{metalness:.25}],guard:['#e3b23c'],grate:['#9aa5b1',{metalness:.35}],pipe:['#7d8794'],flange:['#8f99a5',{metalness:.45}],bolt:['#3b4048',{metalness:.5}],valve:['#7f8894',{metalness:.3}],wheel:['#c0392b'],actuator:['#f2c230'],plate:['#eef0f2'],vessel:['#c9d3df',{metalness:.25}],tube:['#c8814a',{metalness:.35,side:THREE.DoubleSide}],plate2:['#7c8b9c',{metalness:.3}],baffle:['#4b86b4'],rod:['#4a4f57',{side:THREE.DoubleSide}],guess:['#b79bd0',{side:THREE.DoubleSide}],guess2:['#7d5aa6',{side:THREE.DoubleSide}]};
const paint=s=>s.col?mat(s.col,{metalness:.2,side:THREE.DoubleSide}):mat(...SM[s.m]);
function draw(list,put){for(const s of list){const o=SHAPE[s.k](s,paint(s)); for(const q of o.isGroup?[...o.children]:[o]){q.castShadow=true;q.receiveShadow=true;put(q);}}}
function box(c,s,m){const o=new THREE.Mesh(new THREE.BoxGeometry(s[0],s[1],s[2]),m);o.position.set(c[0],c[1],c[2]);o.castShadow=true;o.receiveShadow=true;return o;}

// ---------------------------------------------------------------- equipment
const eqGroup=new THREE.Group(); scene.add(eqGroup);
const XR=new Map(), cutFace=mat('#e08a3c',{side:THREE.DoubleSide,roughness:.8}), ghostM=mat('#9fb4c8',{transparent:true,opacity:.16,depthWrite:false,side:THREE.DoubleSide}), darkM=mat('#20252d',{side:THREE.DoubleSide,roughness:1});
// equipment whose inside is known (or illustrated): whole for the normal view, see-through, and cut along its axis
function inside(e,parts,axis,note,guess,M){const g=Object.fromEntries(['whole','ghost','cut1','cut2','cut','inner'].map(k=>[k,new THREE.Group()])), top=new THREE.Group();
 const xs=e.footprint.map(p=>p[0]), ys=e.footprint.map(p=>p[1]), mid=new THREE.Vector3((Math.min(...xs)+Math.max(...xs))/2,(Math.min(...ys)+Math.max(...ys))/2,(e.top_el+(e.base_el||0))/2), o=V(axis.o), side=new THREE.Vector3().crossVectors(V(axis.u),V(axis.up)), plane=new THREE.Plane(side.clone().negate(),side.dot(o)), base={kind:'equipment',tag:e.tag,name:e.name||'',type:e.type};
 const clip=(m)=>{const c=m.clone(); c.clippingPlanes=[plane]; c.side=THREE.DoubleSide; return c;}, cm={};
 const off=(b)=>side.dot(V(b).sub(o)), make=(p,m)=>{const l=[]; if(p.shapes) for(const s of p.shapes){const r=SHAPE[s.k](s,m||paint(s)); l.push(...(r.isGroup?[...r.children]:[r]));}
  else l.push(p.shape==='box'?box(p.c,p.size,m||M[p.kind]):cyl(p.a,p.b,p.r,p.r2??p.r,m||M[p.kind],40)); return l;};
 const put=(to,l,p,x={})=>{for(const q of l){q.castShadow=q.receiveShadow=!x.pass; q.userData={...base,...(p?{kind:'internal',part:p.name,note:p.note||'',guess:!!p.illustrative,src:note}:{}),...x}; to.add(q);}};
 for(const p of parts){
  if(p.layer==='inner'){put(g.inner,make(p),p,{keep:true});continue;}
  if(p.layer==='mark'){const far=Math.abs(off(p.b))>.03; put(far?g[off(p.b)>0?'cut2':'cut1']:g.cut,make(p,far?darkM:cm.dark??=clip(darkM)),null,{keep:true});
   const a=V(p.a), d=side.dot(a.clone().sub(o)); if(Math.abs(d)<p.r){const b=V(p.b), w=Math.sqrt(p.r*p.r-d*d), n=b.clone().sub(a), L=n.length(), f=new THREE.PlaneGeometry(2*w,L); n.normalize();
    for(const s of [1,-1]){const h=f.clone(); h.applyMatrix4(new THREE.Matrix4().makeBasis(new THREE.Vector3().crossVectors(n,side),n,side).setPosition(a.clone().add(b).multiplyScalar(.5).addScaledVector(side,s*.0015-d))); put(g['cut'+(s>0?1:2)],[new THREE.Mesh(h,darkM)],null,{keep:true});}}
   continue;}
  if(p.layer==='sheet'&&!p.illustrative){put(top,make(p),p);continue;}
  if(p.layer==='sheet'){put(g.inner,make(p),p,{keep:true});continue;}
  if(p.layer==='skin'){put(g.whole,make(p),null);continue;}
  if(p.kind==='steel'||p.kind==='motor'){put(top,make(p),null);continue;}
  put(g.whole,make(p),null); put(g.ghost,make(p,ghostM),null,{keep:true,pass:true});
  const t=p.section||(p.shapes&&p.shapes[0].k==='turn'?p.shapes[0]:null);
  if(t){for(const h of [1,2]) put(g['cut'+h],turn(t,mat('#c9d3df',{metalness:.25,side:THREE.DoubleSide}),h,cutFace).children.slice(),null,{keep:true});}
  else if(p.b&&Math.abs(off(p.b))>.03) put(g[off(p.b)>0?'cut2':'cut1'],make(p),null,{keep:true});   // a nozzle beside the cut: whole or gone
  else {if(p.shapes&&p.shapes[0].k==='loft')put(g.cut,make(p,ghostM),null,{keep:true,pass:true}); put(g.cut,make(p).map(q=>{q.material=cm[q.material.uuid]??=clip(q.material);return q;}),null,{keep:true});}}
 for(const k in g) top.add(g[k]);
 let label=null; if(guess){const c=document.createElement('canvas'); c.width=1024;c.height=150; const x=c.getContext('2d'); x.fillStyle='rgba(92,58,130,.92)'; x.beginPath(); x.roundRect(4,4,1016,142,26); x.fill();
   x.fillStyle='#fff'; x.textAlign='center'; x.font='600 50px system-ui,sans-serif'; x.fillText(`${e.tag} · ILLUSTRATIVE`,512,66); x.font='36px system-ui,sans-serif'; x.fillText('typical internals, not from a drawing',512,118);
   label=new THREE.Sprite(new THREE.SpriteMaterial({map:new THREE.CanvasTexture(c),depthTest:false})); const w=Math.max(1.6,Math.min(e.top_el-(e.base_el||0),Math.max(...xs)-Math.min(...xs))*2.4); label.scale.set(w,w*150/1024,1); label.position.copy(mid).setZ(e.top_el+w*.16); label.userData={keep:true,pass:true}; top.add(label);}
 XR.set(e.tag,{tall:axis.u[2]>.9?(Math.max(...xs)-Math.min(...xs))/8:0,top,g,o,mid,side,plane,note,guess,label,clip,size:Math.max((e.top_el-(e.base_el||0))/2,...e.footprint.flatMap(p=>[Math.abs(p[0]-mid.x),Math.abs(p[1]-mid.y)]))}); return top;}
const steel=mat('#7d8794'), vesselM=mat('#c9d3df',{metalness:.25}), pumpM=mat('#5d8fc9'), motorM=mat('#3f4b5c'), roadM=mat('#b9bec6',{roughness:1});
for(const e of D.equipment){
 if(e.frame){const f=new THREE.Group(); for(const p of e.frame.parts){const q=box(p.c,p.size,steel); q.userData={kind:'equipment',tag:e.tag,name:p.name+' (assumed)',type:e.type}; f.add(q);} eqGroup.add(f);}
 const xs=e.footprint.map(p=>p[0]), ys=e.footprint.map(p=>p[1]);
 const x0=Math.min(...xs),x1=Math.max(...xs),y0=Math.min(...ys),y1=Math.max(...ys);
 const cx=(x0+x1)/2, cy=(y0+y1)/2, lx=x1-x0, ly=y1-y0, z0=e.base_el||0, z1=e.top_el;
 let o=new THREE.Group(); o.userData={kind:'equipment',tag:e.tag,name:e.name||'',type:e.type};
 if(e.type==='rack'){
  const along=lx>=ly, L=along?lx:ly, bay=e.bay||6, nb=Math.max(1,Math.round(L/bay));
  for(let i=0;i<=nb;i++){const u=i/nb; for(const s of [0,1]){
    const px=along?x0+u*lx:(s?x1:x0), py=along?(s?y1:y0):y0+u*ly;
    o.add(box([px,py,Math.max(...e.tiers)/2],[0.3,0.3,Math.max(...e.tiers)],steel));}
   for(const t of e.tiers){const px=along?x0+u*lx:cx, py=along?cy:y0+u*ly; o.add(box([px,py,t-0.15],along?[0.25,ly,0.3]:[lx,0.25,0.3],steel));}}
  for(const t of e.tiers){for(const s of [0,1]){o.add(along?box([cx,s?y1:y0,t-0.15],[lx,0.2,0.3],steel):box([s?x1:x0,cy,t-0.15],[0.2,ly,0.3],steel));}}
 } else if(e.type==='road'){ o.add(box([cx,cy,0.01],[lx,ly,0.02],roadM));
 } else if(e.vendor&&e.vendor.axis){ o=inside(e,e.vendor.parts,e.vendor.axis,e.vendor.inside,false,{steel,vessel:vesselM,casing:pumpM,motor:motorM}); eqGroup.add(o); continue;
 } else if(e.type==='pump'&&e.inside){ o=inside(e,e.inside.parts,e.inside.axis,e.inside.note,true,{steel,vessel:vesselM,casing:pumpM,motor:motorM}); eqGroup.add(o); continue;
 } else if(e.vendor||e.outside){
  const M={steel,casing:pumpM,motor:motorM,vessel:vesselM};
  for(const p of (e.vendor||e.outside).parts) if(p.shapes) draw(p.shapes,q=>o.add(q)); else o.add(p.shape==='box'?box(p.c,p.size,M[p.kind]):cyl(p.a,p.b,p.r,p.r2??p.r,M[p.kind],40));
 } else if(e.type==='horizontal_vessel'||e.type==='heat_exchanger'){
  const along=lx>=ly, Dm=z1-z0, r=Dm/2, L=(along?lx:ly)-Dm*0.5, zc=(z0+z1)/2;
  const a=along?[cx-L/2,cy,zc]:[cx,cy-L/2,zc], b=along?[cx+L/2,cy,zc]:[cx,cy+L/2,zc];
  if(e.inside){const I=inside(e,e.inside.parts,e.inside.axis,e.inside.note,true,{steel,vessel:vesselM}); eqGroup.add(I);}
  else o.add(cyl(a,b,r,r,vesselM,40));
  if(!e.inside) for(const [p,sgn] of [[a,-1],[b,1]]){const hd=new THREE.Mesh(new THREE.SphereGeometry(r,32,16,0,Math.PI*2,0,Math.PI/2),vesselM);
   hd.scale.set(1,0.5,1); hd.position.set(...p); hd.quaternion.setFromUnitVectors(new THREE.Vector3(0,1,0),new THREE.Vector3(along?sgn:0,along?0:sgn,0)); hd.castShadow=true; o.add(hd);}
  if(!e.frame) for(const f of [-0.3,0.3]){const sx=along?cx+f*L:cx, sy=along?cy:cy+f*L; o.add(box([sx,sy,(z0)/2],along?[0.3,Dm*0.8,Math.max(z0,0.05)]:[Dm*0.8,0.3,Math.max(z0,0.05)],steel));}
 } else if(['vertical_vessel','column','tank','scrubber','silo','stack'].includes(e.type)){
  const r=Math.min(lx,ly)/2;
  if(e.inside) eqGroup.add(inside(e,e.inside.parts,e.inside.axis,e.inside.note,true,{steel,vessel:vesselM})); else o.add(cyl([cx,cy,z0],[cx,cy,z1],r,r,vesselM,40));
  if(z0>0.05) o.add(cyl([cx,cy,e.frame?z0-e.frame.gap:0],[cx,cy,z0+(e.inside?r/2:0)],r*0.95,r*0.95,steel,40));
 } else { o.add(box([cx,cy,(z0+z1)/2],[lx,ly,z1-z0],vesselM)); }
 o.traverse(c=>{if(c.isMesh)c.userData=o.userData}); eqGroup.add(o);
}
const PUMPS=new Set(D.equipment.filter(e=>e.type==='pump').map(e=>e.tag));
for(const n of D.nozzles){const d=n.dir, r=0.5*sizeOD(n.size)+0.01; const q0=XR.get(n.equipment), k=PUMPS.has(n.equipment)?.013:q0&&q0.guess&&Math.abs(d[2])>.5&&q0.tall?.15+q0.tall:.15; const a=[n.E-d[0]*k,n.N-d[1]*k,n.EL-d[2]*k];   // into the round head of an illustrated column
 const o=cyl(a,[n.E-d[0]*.003,n.N-d[1]*.003,n.EL-d[2]*.003],r,r,mat('#9aa6b4')); if(o){o.userData={kind:'nozzle',tag:`${n.equipment}.${n.id}`,name:n.service||'',size:n.size}; const X=XR.get(n.equipment), put=q=>{q.userData=o.userData;(X?X.g.whole:eqGroup).add(q); if(X){const h=q.clone(); const d=X.side.dot(new THREE.Vector3(n.E,n.N,n.EL).sub(X.o)), far=Math.abs(d)>.03; if(!far)h.material=X.clip(q.material); h.userData={...o.userData,keep:true}; X.g[far?(d>0?'cut2':'cut1'):'cut'].add(h); const v=q.clone(); v.material=ghostM; v.castShadow=false; v.userData={keep:true,pass:true}; X.g.ghost.add(v);}}; put(o); draw(n.shapes||[],put);}}
function sizeOD(s){const m=/DN\s*(\d+)/i.exec(s||'');const dn=m?+m[1]:100;const t={15:.0213,20:.0267,25:.0334,32:.0422,40:.0483,50:.0603,65:.073,80:.0889,100:.1143,125:.1413,150:.1683,200:.2191,250:.2731,300:.3239,350:.3556,400:.4064,450:.4572,500:.508,600:.6096,650:.6604,750:.762};
 let best=100,bd=1e9; for(const k in t){const d=Math.abs(k-dn); if(d<bd){bd=d;best=k}} return t[best];}

// ---------------------------------------------------------------- piping
const pipeGroup=new THREE.Group(); scene.add(pipeGroup);
const byLine=new Map(); let insMode=0;             // 0 bare pipe, 1 see-through insulation, 2 cladding
const valveM=mat(...SM.valve);
const insM=new THREE.MeshStandardMaterial({color:'#aeb6bf',transparent:true,opacity:.3,depthWrite:false,roughness:.9});
function add(o,c){if(!o)return; if(c.shell){o.visible=false;o.castShadow=false;} o.userData=Object.assign({},c,{kind:'component',ikind:c.kind}); pipeGroup.add(o); if(!byLine.has(c.tag))byLine.set(c.tag,[]); byLine.get(c.tag).push(o); return o;}
for(const c of D.components){
 const s=svc(c.tag), pm=mat(s.col);
 const r=c.od/2, R=r+(c.ins||0);
 if(c.shapes) draw(c.shapes,q=>add(q,c));
 else if(c.type==='PIPE'){ add(cyl(c.ep1,c.ep2,r,r,pm),c); if(c.ins>0) add(cyl(c.ep1,c.ep2,R,R,insM),{...c,shell:true}); }
 else if(c.type==='ELBOW'){
  const e1=V(c.ep1), e2=V(c.ep2), P=V(c.cp), uin=P.clone().sub(e1).normalize(), uout=e2.clone().sub(P).normalize();
  const A=e1.distanceTo(P), C=e1.clone().add(uout.clone().multiplyScalar(A));
  for(const [rr,m,flag] of [[r,pm,false],[R,insM,true]]){ if(flag && !(c.ins>0)) continue;
   const g=new THREE.TorusGeometry(A,rr,16,24,Math.PI/2); const o=new THREE.Mesh(g,m);
   const ax=uout.clone().negate(), ay=uin.clone(), az=new THREE.Vector3().crossVectors(ax,ay);
   o.matrix.makeBasis(ax,ay,az); o.matrix.setPosition(C); o.matrixAutoUpdate=false; o.castShadow=true; add(o,{...c,shell:flag}); }
 }
 else if(c.type==='TEE'||c.type==='OLET'){
  if(c.type==='TEE'){ add(cyl(c.ep1,c.ep2,r*1.02,r*1.02,pm),c); if(c.ins>0) add(cyl(c.ep1,c.ep2,R,R,insM),{...c,shell:true}); }
  const br=c.branch_size? Math.max(0.012,0.5*({0.5:.0213,0.75:.0267,1:.0334,1.5:.0483,2:.0603,3:.0889,4:.1143,6:.1683,8:.2191}[c.branch_size]||r*2)) : r;
  add(cyl(c.cp,c.bp,br*1.05,br*1.05,c.type==='OLET'?valveM:pm),c);
  if(c.instrument){const bp=V(c.bp), u=bp.clone().sub(V(c.cp)).normalize(); const q=bp.clone().add(u.clone().multiplyScalar(0.12));
   add(cyl(c.bp,[q.x,q.y,q.z],0.012,0.012,valveM),c);
   const isP=/^P[IT]/.test(c.instrument); const g=isP?new THREE.CylinderGeometry(0.06,0.06,0.03,24):new THREE.BoxGeometry(0.08,0.08,0.1);
   const o=new THREE.Mesh(g,mat(/^PI/.test(c.instrument)?'#f4f4f4':'#2e86de')); o.position.copy(q.add(u.clone().multiplyScalar(0.05))); o.lookAt(o.position.clone().add(u)); if(isP) o.rotateX(Math.PI/2); add(o,c);}
 }
 else if(c.type==='REDUCER'){ const r2=(c.od2||c.od)/2; add(cyl(c.ep1,c.ep2,r,r2,pm),c); if(c.ins>0) add(cyl(c.ep1,c.ep2,R,r2+c.ins,insM),{...c,shell:true}); }
 else if(c.type==='CAP'){ const o=new THREE.Mesh(new THREE.SphereGeometry(r*1.05,16,12),pm); o.position.copy(V(c.ep1)); add(o,c); }
 else if(c.type==='UNDERGROUND'){ const o=new THREE.Mesh(new THREE.ConeGeometry(0.15,0.2,16),mat('#6b5638')); o.position.copy(V(c.ep1)).add(new THREE.Vector3(0,0,0.4)); o.rotation.x=-Math.PI/2; add(o,c); }
}
const supM=mat('#55606e');
for(const s of D.supports){ const p=s.at; if(s.shapes){ draw(s.shapes,o=>{o.userData={kind:'support',tag:s.tag,name:s.type}; pipeGroup.add(o);}); continue; } const r=0.5*(sizeOD('DN'+({0.5:15,0.75:20,1:25,1.25:32,1.5:40,2:50,2.5:65,3:80,4:100,5:125,6:150,8:200,10:250,12:300,14:350,16:400,18:450,20:500,24:600,26:650,30:750}[s.size]||100)));
 const shoe=box([p[0],p[1],p[2]-r-0.05],[0.25,0.25,0.1],supM); shoe.userData={kind:'support',tag:s.tag,name:s.type}; pipeGroup.add(shoe);
 if(!/rack/.test(s.type)){ const h=p[2]-r-0.1; if(h>0.05){const post=box([p[0],p[1],h/2],[0.15,0.15,h],supM); post.userData=shoe.userData; pipeGroup.add(post);} } }

// ---------------------------------------------------------------- removable platforms
const pfGroup=new THREE.Group(); scene.add(pfGroup); const PF=D.platforms||[];
for(const p of PF) for(const q of p.parts) draw(q.shapes,o=>{o.userData={kind:'platform',tag:p.mark,part:q.name,p}; pfGroup.add(o);});
// the floor is grating: bars drawn on its top
for(const p of PF){const [x0,y0,x1,y1]=p.rect, z=p.floor_el+.002, P=[], R=p.ring; if(R){const [cx,cy]=R.c, n=Math.round((R.b-R.a)*R.r1/.04), q=(r,t)=>[cx+r*Math.cos(t),cy+r*Math.sin(t),z]; for(let i=1;i<n;i++){const t=R.a+(R.b-R.a)*i/n; P.push(...q(R.r0,t),...q(R.r1,t));} for(let r=R.r0+.1;r<R.r1;r+=.1)for(let i=0;i<24;i++)P.push(...q(r,R.a+(R.b-R.a)*i/24),...q(r,R.a+(R.b-R.a)*(i+1)/24));} else for(let x=x0+.03;x<x1;x+=.034)P.push(x,y0,z,x,y1,z); if(!R)for(let y=y0+.05;y<y1;y+=.1)P.push(x0,y,z,x1,y,z);
 const g=new THREE.BufferGeometry(); g.setAttribute('position',new THREE.Float32BufferAttribute(P,3)); const o=new THREE.LineSegments(g,new THREE.LineBasicMaterial({color:'#4d5763',transparent:true,opacity:.55})); o.userData={pass:true}; pfGroup.add(o);}

// ---------------------------------------------------------------- views
function fit(dir){const bb=new THREE.Box3().setFromObject(pipeGroup).union(new THREE.Box3().setFromObject(eqGroup));
 const c=bb.getCenter(new THREE.Vector3()), r=bb.getSize(new THREE.Vector3()).length()*0.55;
 const d=new THREE.Vector3(...dir).normalize(); camera.position.copy(c.clone().add(d.multiplyScalar(r/Math.tan(THREE.MathUtils.degToRad(camera.fov/2))*0.9)));
 controls.target.copy(c); camera.up.set(0,0,1); if(Math.abs(dir[2])>0.99&&!dir[0]&&!dir[1]) camera.up.set(0,1,0); controls.update();}
const VIEWS={iso:[-1,-1.3,1.1],plan:[0,0,1],north:[0,1,0.0001],south:[0,-1,0.0001],east:[1,0,0.0001],west:[-1,0,0.0001]};
document.querySelectorAll('[data-v]').forEach(b=>b.onclick=()=>{document.querySelectorAll('[data-v]').forEach(x=>x.classList.remove('on'));b.classList.add('on');fit(VIEWS[b.dataset.v]);});
let eqVis=1; document.getElementById('beq').onclick=e=>{eqVis=(eqVis+1)%3; eqGroup.visible=eqVis>0; eqGroup.traverse(o=>{if(o.isMesh&&!o.userData.keep){o.material=o.material.clone();o.material.transparent=eqVis===2;o.material.opacity=eqVis===2?.25:1;}}); e.target.classList.toggle('on',eqVis!==1);};
const bins=document.getElementById('bins'), INS=['off','see-through','cladding'];
function setIns(k){insMode=k; insM.transparent=k<2; insM.opacity=k<2?.3:1; insM.depthWrite=k===2; insM.metalness=k<2?.1:.6; insM.roughness=k<2?.9:.45; insM.needsUpdate=true;
 pipeGroup.traverse(o=>{if(o.userData&&o.userData.shell)o.visible=k>0}); bins.textContent='Insulation: '+INS[k]; bins.classList.toggle('on',k>0);}
const insLines=new Map(); for(const c of D.components) if(c.ins>0) insLines.set(c.tag,c.ins);
if(insLines.size){bins.onclick=()=>setIns((insMode+1)%3); setIns(0);
 document.getElementById('inslist').innerHTML='The grey shell around these pipes is their insulation, not a shadow. Switch it with the button Insulation.'+[...insLines].map(([t,v])=>`<div><span class="tag">${t}</span> ${Math.round(v*1000)} mm</div>`).join('');}
else {bins.remove(); document.getElementById('insh').remove();}

const p0=u=>u.p.posts==='ring'; const bpf=document.getElementById('bpf');
if(PF.length){const setPf=on=>{pfGroup.visible=on; bpf.textContent='Platforms: '+(on?'on':'removed'); bpf.classList.toggle('on',on);}; bpf.onclick=()=>setPf(!pfGroup.visible); setPf(true); window.__platforms=setPf;
 document.getElementById('pflist').innerHTML='<div class="sub">For the valves that nobody reaches from grade. Bolted together, so they can be taken away: button Platforms. On a column the shell carries them, bolted to clips.</div>';
 for(const p of PF){const el=document.createElement('div'); el.className='iss'; el.innerHTML=`<span class="tag">${p.mark}</span> removable, floor EL ${p.floor_el.toFixed(2)}, ${p.size.map(v=>v.toFixed(2)).join(' x ')} m<div class="sub">${p.use?p.use+'; ':''}${p.on}</div>`+p.valves.map(v=>`<div><span class="tag">${v.item||v.line}</span> ${v.type} ${v.size}": handwheel ${v.above_floor.toFixed(2)} m above the floor</div>`).join('');
  el.style.cursor='pointer'; el.onclick=()=>{setPf(true); const [a,b,c,d]=p.rect; window.__look([(a+c)/2,(b+d)/2,p.floor_el+.3],[-1,-1.2,.6],6+Math.hypot(c-a,d-b)*1.6);}; document.getElementById('pflist').appendChild(el);}}
else {bpf.remove(); document.getElementById('pfh').remove();}

// ---------------------------------------------------------------- X-ray
let xMode=0, alone=null; const bx=document.getElementById('bx');
function xSide(){for(const X of XR.values()){const s=X.side.dot(camera.position.clone().sub(X.o))>=0?1:2; X.g.cut1.visible=xMode===2&&s===1; X.g.cut2.visible=xMode===2&&s===2;
  X.plane.normal.copy(X.side).multiplyScalar(s===1?-1:1); X.plane.constant=-X.plane.normal.dot(X.o);}}
function setX(k){xMode=k; for(const X of XR.values()){X.g.whole.visible=k===0; X.g.ghost.visible=k===1; X.g.cut.visible=k===2; X.g.inner.visible=k>0; if(X.label)X.label.visible=k>0;} xSide();
 bx.textContent='X-ray: '+['off','see-through','cutaway'][k]; bx.classList.toggle('on',k>0);}
function only(t){alone=t; const X=XR.get(t); pipeGroup.visible=!X; pfGroup.visible=!X&&!bpf.textContent.includes('removed'); for(const o of eqGroup.children)o.visible=!X||o===X.top; document.querySelectorAll('#xlist .iss').forEach(q=>{const on=q.dataset.t===t; q.style.borderColor=on?'var(--acc)':''; q.querySelector('button').textContent=on?'Show the plant':'Show alone';});
 if(X){if(!xMode)setX(2); const d=X.side.clone().multiplyScalar(1.3).add(new THREE.Vector3(0,0,.55)).add(X.side.clone().cross(new THREE.Vector3(0,0,1)).multiplyScalar(.5)); window.__look(X.mid.toArray(),d.toArray(),Math.max(2.2,X.size*2.9));}}
if(XR.size){bx.onclick=()=>setX((xMode+1)%3); setX(0);
 for(const [t,X] of XR){const el=document.createElement('div'); el.className='iss'; el.dataset.t=t; el.innerHTML=`<span class="tag">${t}</span> ${X.guess?'<b style="color:#5c3a82">illustrative</b>':'<b>from the drawing</b>'}<button class="isob">Show alone</button><div class="sub">${X.note}</div>`;
  el.querySelector('button').onclick=()=>only(alone===t?null:t); document.getElementById('xlist').appendChild(el);}}
else {bx.remove(); document.getElementById('xh').remove();}
window.__xray=(k,t)=>{setX(k); only(t||null); renderer.render(scene,camera);};

// ---------------------------------------------------------------- lines panel
const lines=document.getElementById('lines'); let selected=null;
const ISO=D.iso||{};
function showIso(tag){const svg=ISO[tag]; if(!svg)return; document.getElementById('isot').textContent='Isometric '+tag; const bd=document.getElementById('isobd'); bd.innerHTML=svg; const sv=bd.querySelector('svg'); if(sv){sv.removeAttribute('width');sv.removeAttribute('height');} document.getElementById('isobox').style.display='flex';}
document.getElementById('isoc').onclick=()=>{document.getElementById('isobox').style.display='none'};
document.getElementById('isobox').onclick=e=>{if(e.target.id==='isobox')e.target.style.display='none'};
let zoomed=false; document.getElementById('isoz').onclick=()=>{zoomed=!zoomed; const sv=document.querySelector('#isobd svg'); if(sv) sv.style.width=zoomed?'220%':'100%';};
for(const l of D.lines){const s=svc(l.tag); const el=document.createElement('div'); el.className='line';
 el.innerHTML=`<span class="sw" style="background:${s.col}"></span><span class="tag">${l.tag}</span><span class="meta">${l.pipe_m} m · ${l.elbows} ell · ${l.valves} v</span>`+(ISO[l.tag]?`<button class="isob">ISO</button>`:'');
 el.onclick=(ev)=>{ if(ev.target.classList.contains('isob')){ev.stopPropagation(); showIso(l.tag); return;} select(l.tag,el);}; lines.appendChild(el);}
function select(tag,el){ selected = selected===tag?null:tag; document.querySelectorAll('.line').forEach(x=>x.classList.remove('sel')); if(selected&&el)el.classList.add('sel');
 for(const [t,objs] of byLine){for(const o of objs){ if(!o.material)continue; if(!o.userData.__m)o.userData.__m=o.material;
  o.material = (!selected||t===selected)? o.userData.__m : mat('#c3c8cf',{transparent:true,opacity:.18}); }}
 eqGroup.visible = eqVis>0; }
if(Object.keys(ISO).length) document.getElementById('isohint').textContent='ISO opens the isometric sheet of a line.';
const VN={gate:'Gate valves',globe:'Globe valves',check:'Check valves',ball:'Ball valves',plug:'Plug valves',butterfly:'Butterfly valves',control:'Control valves',onoff:'On-off valves',psv:'Relief valves',strainer:'Strainers',fe:'Flow elements',flowelement:'Flow elements',ro:'Restriction orifices',blind:'Spectacle blinds',trap:'Steam traps',steamtrap:'Steam traps'};
const kindOf=c=>c.type==='VALVE'?(c.actuated&&c.vtype!=='control'?'onoff':c.vtype):c.type==='STRAINER'?'strainer':c.type==='MISC'?c.kind:null;
const vg=new Map(); for(const c of D.components){const k=kindOf(c); if(k&&c.ep2){if(!vg.has(k))vg.set(k,[]); vg.get(k).push(c);}}
for(const k of Object.keys(VN)){const L=vg.get(k); if(!L)continue; const d=document.createElement('details'); d.innerHTML=`<summary>${VN[k]} <span class="sub">${L.length}</span></summary>`;
 for(const c of L){const el=document.createElement('div'); el.className='line'; el.innerHTML=`<span class="tag">${c.item_tag||c.tag}</span><span class="meta">${c.size}" · ${c.cls||''}</span>`;
  el.onclick=()=>{const m=V(c.ep1).add(V(c.ep2)).multiplyScalar(.5); window.__look([m.x,m.y,m.z],[-1,-1.1,.55],1.2+c.od*9);}; d.appendChild(el);}
 document.getElementById('valves').appendChild(d);}
const iss=document.getElementById('issues');
iss.innerHTML = D.issues.length? D.issues.map(i=>`<div class="iss ${i.level}"><span class="lv">${i.level}</span><span class="tag">${i.where||''}</span><div>${i.text}</div><div class="r">${i.rule||''}</div></div>`).join('') : '<div class="iss INFO">No findings.</div>';

// ---------------------------------------------------------------- picking, measuring
const ray=new THREE.Raycaster(), mouse=new THREE.Vector2(), info=document.getElementById('info');
let measuring=false, mpts=[], mline=null; const mbox=document.getElementById('measure');
document.getElementById('bms').onclick=e=>{measuring=!measuring; mpts=[]; e.target.classList.toggle('on',measuring); mbox.style.display=measuring?'block':'none'; mbox.textContent='Click two points'; if(mline){scene.remove(mline);mline=null}};
function fmt(v){return typeof v==='number'?(Math.round(v*1000)/1000):v}
canvas.addEventListener('click',ev=>{const r=canvas.getBoundingClientRect(); mouse.set(((ev.clientX-r.left)/r.width)*2-1,-((ev.clientY-r.top)/r.height)*2+1);
 ray.setFromCamera(mouse,camera); const hits=ray.intersectObjects([...pipeGroup.children,...eqGroup.children,...pfGroup.children],true).filter(h=>{if(h.object.userData.pass)return false; for(let o=h.object;o;o=o.parent)if(!o.visible)return false; return !(h.object.material.clippingPlanes||[]).some(p=>p.distanceToPoint(h.point)<0);});
 if(measuring){ if(!hits.length)return; mpts.push(hits[0].point.clone()); if(mpts.length===2){const [a,b]=mpts; const d=b.clone().sub(a);
   if(mline)scene.remove(mline); mline=new THREE.Line(new THREE.BufferGeometry().setFromPoints([a,b]),new THREE.LineBasicMaterial({color:0x000000})); scene.add(mline);
   mbox.textContent=`L ${d.length().toFixed(3)} m · dE ${d.x.toFixed(3)} · dN ${d.y.toFixed(3)} · dEL ${d.z.toFixed(3)}`; mpts=[];} else mbox.textContent='Click the second point'; return;}
 if(!hits.length){info.style.display='none';return}
 const u=hits[0].object.userData; let rows=[];
 if(u.kind==='component'){ rows=[['Line',u.tag],['Item',u.type+((u.vtype||u.ikind)?' ('+(u.vtype||u.ikind)+')':'')],['Size',u.size+'"'+(u.size2?' x '+u.size2+'"':'')],['Class',u.cls]];
  if(u.item_tag)rows.push(['Tag',u.item_tag]); if(u.pos)rows.push(['Position',u.pos]); if(u.skey)rows.push(['SKEY',u.skey]);
  if(u.handwheel_el!==undefined)rows.push(['Handwheel EL',u.handwheel_el+' m']); if(u.platform)rows.push(['Worked from',u.platform+', '+u.above_floor.toFixed(2)+' m above its floor']); if(u.vdim)rows.push(['Height above centreline',fmt(u.vdim.H)+' m']); if(u.bolting)rows.push(['Stud bolts',u.bolting]); if(u.ins>0)rows.push(['Insulation',Math.round(u.ins*1000)+' mm']); if(u.instrument)rows.push(['Instrument',u.instrument]);
  if(u.ep1)rows.push(['From',u.ep1.map(fmt).join(', ')]); if(u.ep2)rows.push(['To',u.ep2.map(fmt).join(', ')]); }
 else if(u.kind==='internal') rows=[['Part',u.part],['Source',u.guess?'illustrative, not from a drawing':u.src]].concat(u.note?[['Note',u.note]]:[]);
 else if(u.kind==='platform') rows=[['Part',u.part],['Platform','removable: bolted'+(p0(u)?', on clips of the vessel':', nothing welded to the equipment')],['Floor','EL '+u.p.floor_el.toFixed(2)+', '+u.p.size.map(v=>v.toFixed(2)).join(' x ')+' m'],['Stands on',u.p.on],...u.p.valves.map(v=>['For',(v.item||v.line)+' '+v.type+' '+v.size+'", '+v.above_floor.toFixed(2)+' m above the floor'])];
 else rows=[['Tag',u.tag],['Name',u.name||''],['Type',u.type||u.kind]].concat(u.size?[['Size',u.size]]:[]);
 info.innerHTML=`<b>${u.kind==='component'?u.tag:u.tag}</b><table>${rows.map(r=>`<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join('')}</table>`+(u.kind==='component'&&ISO[u.tag]?`<button class="isob" id="openiso">Open isometric</button>`:''); info.style.display='block';
 const oi=document.getElementById('openiso'); if(oi) oi.onclick=()=>showIso(u.tag);
 if(u.kind==='component') select(u.tag,[...document.querySelectorAll('.line')].find(x=>x.textContent.includes(u.tag)));});

function resize(){const r=canvas.parentElement.getBoundingClientRect(); renderer.setSize(r.width,r.height,false); camera.aspect=r.width/Math.max(1,r.height); camera.updateProjectionMatrix();}
window.addEventListener('resize',resize); resize(); fit(VIEWS.iso);
window.__setView=(k)=>{fit(VIEWS[k]||k); renderer.render(scene,camera);};
window.__look=(t,d,dist)=>{const T=new THREE.Vector3(...t),U=new THREE.Vector3(...d).normalize();camera.position.copy(T.clone().add(U.multiplyScalar(dist)));controls.target.copy(T);camera.up.set(0,0,1);controls.update();renderer.render(scene,camera);};
window.__ready=true;
(function loop(){controls.update(); if(xMode===2)xSide(); renderer.render(scene,camera); requestAnimationFrame(loop);})();
</script></body></html>
"""


def _short(x):
    """Floats to 0.01 mm: the shapes would otherwise fill the page with digits."""
    if isinstance(x, float):
        return round(x, 5)
    if isinstance(x, dict):
        return {k: _short(v) for k, v in x.items()}
    return [_short(v) for v in x] if isinstance(x, (list, tuple)) else x


def write_html(model_json, path, three=THREE, addons=ADDONS):
    model_json = {**model_json, "bodies": {k: {"parts": b["parts"]} for k, b in (model_json.get("bodies") or {}).items()}}
    data = json.dumps(_short(dress(model_json)), default=float).replace("</", "<\\/")
    title = (model_json.get("project", {}).get("title") or "3D piping") + " - 3D piping model"
    page = (PAGE.replace("__TITLE__", title).replace("__THREE__", three)
            .replace("__ADDONS__", addons).replace("__DATA__", data))
    with open(path, "w") as f:
        f.write(page)
    return path
