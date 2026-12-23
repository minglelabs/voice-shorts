// The Loom: a cloth that is really woven, row by row, in the pixel shader, and the frame that weaves it.
import * as THREE from 'three';
import { envMat, instanced, L_KEY } from '../engine/core.js';
import { V, clamp, lerp, ss, rng, fbm1 } from '../engine/math.js';

export const NX = 800, NY = 270, CW = 9.6, CH = 3.24;
const BODY = /* glsl */`
vec2 N=vec2(${NX}.,${NY}.), g=vUv*N, id=floor(g), f=fract(g)*2.-1.;
vec3 dx=dFdx(vW), dy=dFdy(vW); vec2 ux=dFdx(vUv), uy=dFdy(vUv); float sd=sign(ux.x*uy.y-ux.y*uy.x+1e-12);
vec3 T=normalize((dx*uy.y-dy*ux.y)*sd+1e-9), B=normalize((dy*ux.x-dx*uy.x)*sd+1e-9);
vec4 tx=texture(uTex,(id+.5)/N); float em1=texture(uTex,vUv).g; float gold=step(.5,tx.r), blue=step(.5,tx.b);
float xf=mod(id.y,2.)<.5?(id.x+.5)/N.x:1.-(id.x+.5)/N.x; float rt=floor(uPar.x), rb=floor(uPar.y);
bool wov=(id.y<rt||(id.y==rt&&xf<fract(uPar.x)))&&(id.y>rb||(id.y==rb&&xf>=fract(uPar.y)));
vec3 RD=vec3(.62,.030,.040), CR=vec3(.30,.014,.030), GD=vec3(.98,.60,.11), IV=vec3(.93,.86,.70), BL=vec3(.10,.16,.42); float u,v,h; vec3 n0=n; float mw=smoothstep(.40,1.05,max(fwidth(g.x),fwidth(g.y))); float c2=floor(g.x*.5), f2=fract(g.x*.5)*2.-1.;
if(!wov){ float cov=mix(step(abs(f.x),.50),.5,smoothstep(.25,.7,fwidth(g.x))); if(uColor.r<.5||fract(52.9829189*fract(dot(floor(gl_FragCoord.xy),vec2(.06711056,.00583715)))+uSub*.61803399)>cov) discard; bool gc=mod(id.x,2.)>.5; base=mix(gc?GD:CR*1.6,(GD+CR*1.6)*.42,smoothstep(.25,.7,fwidth(g.x))); u=f.x*2.*(1.-mw); n=normalize(n+T*u*.9); base*=.55+.45*sqrt(max(0.,1.-u*u)); base*=.86+.14*sin(g.y*2.4+u*2.5); spec=gc?.7:.2; gloss=30.; }
else if(gold>.5||blue>.5){ float k=mod(id.y+c2*2.,5.); if(k>.5){ u=f2; v=(k-1.+fract(g.y))/4.; h=sqrt(max(0.,1.-u*u*.92)); n=normalize(n+T*u*.75+B*(v-.5)*.55); base=(blue>.5?IV:GD)*(.42+.62*h)*(.70+.30*sin(3.14159*v)); base*=.92+.10*sin((v*4.+u*.5)*9.); spec=.45; gloss=22.; } else { u=f.y; h=sqrt(max(0.,1.-u*u*.92)); base=RD*.55*(.4+.6*h); n=normalize(n+B*u*.7); spec=.1; } }
else { float k=mod(id.x+id.y,4.); if(k<.5){ u=f.x; h=sqrt(max(0.,1.-u*u*.92)); n=normalize(n+T*u*.8+B*f.y*.3); base=CR*(.4+.7*h); spec=.12; } else { u=f.y; v=(k-1.+fract(g.x))/3.; h=sqrt(max(0.,1.-u*u*.92)); n=normalize(n+B*u*.8+T*(v-.5)*.5); base=RD*(.38+.66*h)*(.66+.34*sin(3.14159*v)); base*=.90+.13*sin((v*3.+u*.6)*8.); spec=.10; gloss=14.; } base*=.88+.24*h11(id.y*3.7); }
if(wov&&mw>0.){ vec3 av=gold>.5?GD*.62:(blue>.5?IV*.62:RD*.66); base=mix(base,av,mw); n=normalize(mix(n,n0,mw)); }
if(wov&&uPar2.z>0.&&em1>.02){ float a=smoothstep(.35,.62,em1); float st=fract((vUv.x*2.96+vUv.y)*uPar2.w), q=st*2.-1.; vec3 e=IV*(.55+.5*sqrt(1.-q*q*.9)); base=mix(base*mix(1.,.45,smoothstep(.02,.4,em1)),e,a); n=normalize(mix(n,normalize(n+T*q*.4),a)); spec=mix(spec,.35,a); }
float dt=abs(id.y-uPar.x), db=abs(id.y-uPar.y), xs=uPar.z<0.?1.:exp(-abs(vUv.x-uPar.z)*7.); em+=vec3(1.,.55,.16)*uPar.w*(exp(-dt*.55)+exp(-db*.55)*step(1.,uPar.y))*(.12+xs);
em+=base*gold*uPar2.y*exp(-pow((vUv.x+vUv.y*.18-uPar2.x)*9.,2.))*1.6;`;

/** fn draws on an 800x270 canvas: red channel = gold warp floats, blue = ivory floats, green = embroidery on top */
export function weave(W, draw, o = {}) {
  const k = o.px || 1, c = document.createElement('canvas'); c.width = NX * k; c.height = NY * k; const x = c.getContext('2d'); x.fillStyle = '#000'; x.fillRect(0, 0, c.width, c.height); x.scale(k, k); draw(x, NX, NY); const tex = new THREE.CanvasTexture(c); tex.minFilter = tex.magFilter = k > 1 ? THREE.LinearFilter : THREE.NearestFilter; tex.generateMipmaps = false; tex.colorSpace = THREE.NoColorSpace;
  const m = envMat(o.pal ? Object.entries(o.pal).reduce((s, [k, v]) => s.replace(new RegExp(k + '=vec3\\([^)]*\\)'), `${k}=vec3(${v.map(x => x.toFixed(4)).join(',')})`), BODY) : BODY, { color: o.bare ? 0x000000 : 0xffffff, tex, side: THREE.DoubleSide, par: [NY + 1, -1, -1, 0], par2: [-9, 0, o.stitch ? 1 : 0, o.stitch || 0] }); const g = new THREE.PlaneGeometry(CW, CH, 80, 28), mesh = new THREE.Mesh(g, m); mesh.frustumCulled = false; mesh.layers.enable(L_KEY); W.add(mesh); const P = g.attributes.position, N = g.attributes.normal, X = Float32Array.from(P.array);
  const cl = { mesh, par: m.uniforms.uPar.value, par2: m.uniforms.uPar2.value, amp: 0, pull: null, top: NY + 1, bot: -1, rowY: (r) => (r / NY - .5) * CH }; const z = (px, py, t) => { let q = cl.amp * (.50 * Math.sin(px * .9 + t * 1.5) + .30 * Math.sin(px * 1.9 - py * 1.3 + t * 2.1) + .16 * Math.sin(px * 3.7 + py * .9 + t * 2.6) + .10 * Math.sin(py * 2.6 + t * 1.2)); if (cl.pull) { const [ax, ay, k, r] = cl.pull; const d2 = (px - ax) ** 2 + (py - ay) ** 2; q += k * Math.exp(-d2 / (r * r)) + k * .25 * Math.sin(Math.atan2(py - ay, px - ax) * 9) * Math.exp(-d2 / (r * r * 5)); } return q; };
  W.tick((t) => { if (!mesh.visible) return; const e = .03; for (let i = 0; i < P.count; i++) { const px = X[i * 3], py = X[i * 3 + 1], a = z(px, py, t); P.array[i * 3 + 2] = a; const nx = -(z(px + e, py, t) - a) / e, ny = -(z(px, py + e, t) - a) / e, l = 1 / Math.hypot(nx, ny, 1); N.array[i * 3] = nx * l; N.array[i * 3 + 1] = ny * l; N.array[i * 3 + 2] = l; } P.needsUpdate = N.needsUpdate = true; }); cl.z = z; return cl;
}

// ---- what the Loom has already decided: a skyline, a train, and everybody in a row
const R_ = '#f00', B_ = '#00f';
const person = (g, x, y, k = 1, up = false) => { g.beginPath(); g.arc(x, y - 27 * k, 4.6 * k, 0, 7); g.fill(); g.beginPath(); g.moveTo(x - 5 * k, y - 21 * k); g.lineTo(x + 5 * k, y - 21 * k); g.lineTo(x + 7 * k, y - 8 * k); g.lineTo(x - 7 * k, y - 8 * k); g.fill(); g.fillRect(x - 5 * k, y - 8 * k, 4 * k, 8 * k); g.fillRect(x + 1 * k, y - 8 * k, 4 * k, 8 * k); if (up) { g.save(); g.lineWidth = 3 * k; g.strokeStyle = g.fillStyle; g.beginPath(); g.moveTo(x - 5 * k, y - 19 * k); g.lineTo(x - 11 * k, y - 32 * k); g.moveTo(x + 5 * k, y - 19 * k); g.lineTo(x + 11 * k, y - 32 * k); g.stroke(); g.restore(); } else { g.fillRect(x - 12 * k, y - 20 * k, 24 * k, 2.6 * k); } };
const dash = (g, y, W, a = 14, b = 8, h = 3) => { for (let x = 10; x < W - 10; x += a + b) g.fillRect(x, y, a, h); };
const skyline = (g, y, W, seed = 3, k = 1) => { const r = rng(seed); let x = 0; while (x < W) { const w = (14 + 22 * r()) * k, h = (14 + 34 * r()) * k; g.fillRect(x, y - h, w - 2, h); g.save(); g.fillStyle = '#000'; for (let q = y - h + 5; q < y - 4; q += 7) for (let p = x + 4; p < x + w - 6; p += 7) if (r() < .7) g.fillRect(p, q, 3, 3); g.restore(); x += w; } };
const train = (g, y, W) => { for (let i = 0; i < 6; i++) { const x = 40 + i * 122; g.fillRect(x, y - 26, 116, 22); g.save(); g.fillStyle = '#000'; for (let q = 0; q < 6; q++) g.fillRect(x + 8 + q * 18, y - 21, 11, 8); g.restore(); g.beginPath(); g.arc(x + 20, y - 2, 4, 0, 7); g.arc(x + 96, y - 2, 4, 0, 7); g.fill(); } dash(g, y + 5, W, 9, 5, 2); };
export const tapestry = (g, W, H) => { g.fillStyle = R_; skyline(g, 58, W, 5); dash(g, 64, W); train(g, 104, W); dash(g, 120, W); for (let i = 0; i < 31; i++) { g.fillStyle = i === 19 ? B_ : R_; person(g, 25 + i * 25, 168, 1, i === 19); } g.fillStyle = R_; dash(g, 178, W); skyline(g, 232, W, 11, .9); dash(g, 240, W); dash(g, 252, W, 5, 5, 6); };
export const title = (g, W, H) => { g.fillStyle = R_; skyline(g, 46, W, 7, .8); dash(g, 54, W); g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = '700 84px "Baskerville","Georgia",serif'; g.save(); g.translate(W / 2, H * .505); const s = 'LOOSE THREAD'; const wd = g.measureText(s).width; g.scale(628 / wd, 1); g.fillText(s, 0, 0); g.restore(); dash(g, 206, W); for (let i = 0; i < 40; i++) { if (i === 25) g.fillStyle = B_; person(g, 10 + i * 20, 252, .82, i === 25); g.fillStyle = R_; } };
export const TITLE_END = [(314 / NX) * CW - .10, -.33];

/** a comb of steel: blades along one axis, spaced along x */
export function reed(W, n, w, blade, o = {}) { const g = new THREE.Group(); const m = envMat('spec=.9; gloss=50.; base*=.6+.5*h11(floor(vW.x*40.)); ', { color: 0x3a3c46 }); const I = new THREE.InstancedMesh(new THREE.BoxGeometry(...blade), instanced(m), n); const M = new THREE.Matrix4(); for (let i = 0; i < n; i++) I.setMatrixAt(i, M.makeTranslation((i / (n - 1) - .5) * w, 0, 0)); I.frustumCulled = false; g.add(I); g.I = I; g.m = m; return g; }
