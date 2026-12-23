// Accumulation renderer: every film frame is the average of many sub-frames, each with its own
// time, lens position, light position and sky direction. That gives motion blur, depth of field,
// soft shadows, ambient occlusion and anti-aliasing from one simple loop.
import * as THREE from 'three';
import { COMMON, CHAR_VERT, CHAR_FRAG, ENV_VERT, ENV_FRAG, DEPTH_CHAR_VERT, DEPTH_FRAG } from './shaders.js';

export const NL = 14;
export const L_AO = 1, L_KEY = 2, L_NOREFL = 3, L_FX = 4;
const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);

export const G = {   // uniforms shared by reference across every material
  uTime: { value: 0 }, uCamPos: { value: V() },
  uKeyPos: { value: V(3, 6, 3) }, uKeyDir: { value: V(0, -1, 0) }, uKeyCol: { value: V(1, 1, 1) },
  uKeyCone: { value: new THREE.Vector4(.7, .8, 1, 40) }, uKeyMat: { value: new THREE.Matrix4() }, uKeyMap: { value: null },
  uAoMat: { value: new THREE.Matrix4() }, uAoMap: { value: null }, uAoPar: { value: new THREE.Vector4(.8, 1, 0, 0) },
  uLP: { value: Array.from({ length: NL }, () => new THREE.Vector4()) },
  uLC: { value: Array.from({ length: NL }, () => new THREE.Vector4()) },
  uLD: { value: Array.from({ length: NL }, () => new THREE.Vector4()) },
  uSky: { value: V(.3, .35, .5) }, uGround: { value: V(.15, .12, .15) }, uShade: { value: V(.45, .42, .75) },
  uFog: { value: new THREE.Vector4(.02, .03, .05, .02) }, uFogH: { value: new THREE.Vector4(0, .15, 0, 1) },
  uRim: { value: new THREE.Vector4(1, 1, 1, .5) },
  uWeave: { value: new THREE.Vector4(0, 0, 0, 0) }, uWeaveB: { value: new THREE.Vector4(0, .5, 0, 0) },
  uWet: { value: 0 }, uFlash: { value: new THREE.Vector4(1, .8, .5, 0) },
  uPix: { value: new THREE.Vector4(.001, .0006, .012, 0) },
  uSub: { value: 0 }, uRefl: { value: null }, uRes: { value: new THREE.Vector2(1, 1) }, uReflAmt: { value: 1 },
};

const envCache = new Map();
export function envMat(body = '', o = {}) {
  const key = body;
  const m = new THREE.RawShaderMaterial({
    glslVersion: THREE.GLSL3, vertexShader: ENV_VERT, fragmentShader: envCache.get(key) || ENV_FRAG(body),
    uniforms: {
      ...G, uColor: { value: new THREE.Color(o.color ?? 0x888888) }, uColor2: { value: new THREE.Color(o.color2 ?? 0x444444) },
      uEmis: { value: new THREE.Color(o.emis ?? 0x000000).multiplyScalar(o.emisK ?? 1) }, uPar: { value: new THREE.Vector4(...(o.par || [1, 1, 1, 1])) },
      uPar2: { value: new THREE.Vector4(...(o.par2 || [0, 0, 0, 0])) }, uTex: { value: o.tex || null }, uOutline: { value: 0 },
    },
    side: o.side ?? THREE.FrontSide, transparent: !!o.transparent, depthWrite: o.depthWrite ?? !o.transparent,
    blending: o.blending ?? THREE.NormalBlending, defines: { ...(o.vcol ? { VCOL: 1 } : {}), ...(o.noweave ? { NOWEAVE: 1 } : {}) },
  });
  envCache.set(key, m.fragmentShader);
  return m;
}
/** Same look, same uniforms, compiled for InstancedMesh (raw shaders do not get the define for free). */
export function instanced(m, color = false) {
  const k = color ? 'instC' : 'inst'; if (m.userData[k]) return m.userData[k];
  const x = new THREE.RawShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: m.vertexShader, fragmentShader: m.fragmentShader, side: m.side, transparent: m.transparent, depthWrite: m.depthWrite, blending: m.blending, defines: { ...m.defines, USE_INSTANCING: 1, ...(color ? { USE_INSTANCING_COLOR: 1 } : {}) } });
  x.uniforms = m.uniforms; m.userData[k] = x; return x;
}
const edgeMats = new Map();
export function edgeMat(color = 0x222222) {
  if (!edgeMats.has(color)) {
    const m = envMat('', { color, side: THREE.BackSide });
    m.uniforms.uOutline.value = 1;
    edgeMats.set(color, m);
  }
  return edgeMats.get(color);
}
/** Adds an ink hull to a mesh. */
export function ink(mesh, w = 1) {
  const m = envMat('', { color: 0x222222, side: THREE.BackSide }); m.uniforms.uOutline = { value: w }; if (mesh.material.uniforms?.uColor) m.uniforms.uColor = mesh.material.uniforms.uColor;
  const e = mesh.isInstancedMesh ? new THREE.InstancedMesh(mesh.geometry, instanced(m), mesh.count) : new THREE.Mesh(mesh.geometry, m);
  if (mesh.isInstancedMesh) { e.instanceMatrix = mesh.instanceMatrix; e.frustumCulled = false; }
  e.userData.ink = true;
  mesh.add(e);
  return mesh;
}

const charFrag = new Map();
export function charMat(paint, uniforms, o = {}) {
  if (!charFrag.has(paint)) charFrag.set(paint, CHAR_FRAG(paint));
  return new THREE.RawShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: o.vert || CHAR_VERT, fragmentShader: charFrag.get(paint), uniforms: { ...G, ...uniforms }, side: o.side ?? THREE.FrontSide, defines: o.defines || {} });
}
export const depthCharMat = (bones) => new THREE.RawShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: DEPTH_CHAR_VERT, fragmentShader: DEPTH_FRAG, uniforms: { uBones: bones }, side: THREE.DoubleSide, colorWrite: false });

// ------------------------------------------------------------------ low-discrepancy jitter
const R2 = [0.7548776662466927, 0.5698402909980532];
const halton = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; };

const FS_VERT = `precision highp float; in vec3 position; out vec2 vUv; void main(){ vUv=position.xy*.5+.5; gl_Position=vec4(position.xy,0.,1.); }`;
const fsq = (frag, uniforms, o = {}) => new THREE.RawShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: FS_VERT, fragmentShader: `precision highp float; precision highp int; in vec2 vUv; out vec4 o;\n` + frag, uniforms, depthTest: false, depthWrite: false, ...o });

export class Renderer {
  constructor(canvas, w, h) {
    const r = this.r = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, powerPreference: 'high-performance', preserveDrawingBuffer: true });
    r.setPixelRatio(1); r.autoClear = false; r.outputColorSpace = THREE.LinearSRGBColorSpace; r.toneMapping = THREE.NoToneMapping;
    r.info.autoReset = false;
    this.fsCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    this.fsMesh = new THREE.Mesh(new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 3, -1, 0, -1, 3, 0]), 3)));
    this.fsMesh.frustumCulled = false; this.fsScene = new THREE.Scene(); this.fsScene.add(this.fsMesh);
    const sm = (n) => { const t = new THREE.WebGLRenderTarget(n, n, { depthBuffer: true, format: THREE.RedFormat, type: THREE.UnsignedByteType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter }); t.depthTexture = new THREE.DepthTexture(n, n, THREE.UnsignedIntType); t.depthTexture.compareFunction = THREE.LessEqualCompare; t.depthTexture.minFilter = t.depthTexture.magFilter = THREE.LinearFilter; return t; };
    this.keyRT = sm(2048); this.aoRT = sm(1536);
    G.uKeyMap.value = this.keyRT.depthTexture; G.uAoMap.value = this.aoRT.depthTexture; for (const t of [this.keyRT, this.aoRT]) { r.setRenderTarget(t); r.clear(); } r.setRenderTarget(null);  // both maps must exist before the first draw, even for sets that use neither
    this.keyCam = new THREE.PerspectiveCamera(60, 1, .2, 60); this.keyOrtho = new THREE.OrthographicCamera(-8, 8, 8, -8, .1, 80); this.aoCam = new THREE.OrthographicCamera(-7, 7, 7, -7, .1, 40);
    this.depthMat = new THREE.MeshBasicMaterial({ colorWrite: false, side: THREE.DoubleSide });
    this.mirrorCam = new THREE.PerspectiveCamera();
    this.stats = {};
    this.setSize(w, h);
    this.buildPost();
  }
  setSize(w, h) {
    this.w = w; this.h = h; this.r.setSize(w, h, false);
    for (const k of ['sub', 'acc', 'refl', 'pp', ...(this.bl || []).map((_, i) => 'x')]) this[k]?.dispose?.();
    const T = (a, b, o = {}) => new THREE.WebGLRenderTarget(a, b, { type: THREE.HalfFloatType, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false, ...o });
    this.sub = T(w, h, { depthBuffer: true }); this.sub.depthTexture = new THREE.DepthTexture(w, h, THREE.FloatType);
    this.acc = T(w, h, { type: THREE.FloatType }); this.pp = T(w, h);
    this.refl = T(w >> 1, h >> 1, { depthBuffer: true }); G.uRefl.value = this.refl.texture;
    this.bl = []; let a = w >> 1, b = h >> 1; for (let i = 0; i < 6; i++) { this.bl.push([T(a, b), T(a, b)]); a = Math.max(2, a >> 1); b = Math.max(2, b >> 1); }
    G.uRes.value.set(w, h);
  }
  fs(mat, target, clear = false) { this.fsMesh.material = mat; this.r.setRenderTarget(target); if (clear) this.r.clear(); this.r.render(this.fsScene, this.fsCam); }

  buildPost() {
    this.mAdd = fsq(`uniform sampler2D t; uniform float k; void main(){ vec3 c=texture(t,vUv).rgb; c=min(max(c,0.),vec3(60.)); o=vec4(c*k,1.); }`, { t: { value: null }, k: { value: 1 } }, { blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendEquation: THREE.AddEquation, transparent: true });
    // light shafts: a jittered march through the key light's shadow map + analytic halos for the small lights
    this.mVol = new THREE.RawShaderMaterial({
      glslVersion: THREE.GLSL3, vertexShader: FS_VERT, depthTest: false, depthWrite: false, transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendEquation: THREE.AddEquation,
      uniforms: { ...G, tD: { value: this.sub?.depthTexture }, uInv: { value: new THREE.Matrix4() }, uJ: { value: 0 }, uVol: { value: new THREE.Vector4(.04, .5, 26, 1) }, uHalo: { value: .02 }, uK: { value: 1 } },
      fragmentShader: COMMON + `in vec2 vUv; out vec4 o; uniform sampler2D tD; uniform mat4 uInv; uniform float uJ; uniform vec4 uVol; uniform float uHalo,uK;
      void main(){ float z=texture(tD,vUv).r; vec4 p=uInv*vec4(vUv*2.-1.,z*2.-1.,1.); vec3 wp=p.xyz/p.w; vec3 d=wp-uCamPos; float R=length(d); d/=R; R=min(R,uVol.z);
        vec3 c=vec3(0.); const int N=9; float dt=R/float(N); float j=fract(h21(gl_FragCoord.xy)+uJ);
        if(uVol.x>0.) for(int i=0;i<N;i++){ vec3 q=uCamPos+d*(float(i)+j)*dt; vec3 L; float a=keyAtt(q,L); if(a<=.001) continue; a*=keyShadowFast(q);
          float den=mix(1.,smoothstep(.25,.85,fbm3(q*.55+vec3(uTime*.07,-uTime*.03,uTime*.05))*1.25),uVol.y); float mu=dot(d,-L); float ph=.35+.9*pow(max(mu*.5+.5,0.),6.);
          c+=uKeyCol*a*den*ph*dt*uVol.x; }
        if(uHalo>0.) for(int i=0;i<NL;i++){ vec4 P=uLP[i]; if(P.w<=0.) continue; vec3 q=uCamPos-P.xyz; float b=dot(d,q); float cc=dot(q,q)-b*b; float s=1./sqrt(max(cc,.004)); float l=s*(atan((R+b)*s)-atan(b*s));
          float w=1.; if(uLC[i].w>-1.5){ vec3 n=normalize(uCamPos+d*clamp(-b,0.,R)-P.xyz); w=smoothstep(uLC[i].w-.15,uLD[i].w,dot(n,uLD[i].xyz)); }
          c+=uLC[i].rgb*l*uHalo*w; }
        o=vec4(c*uVol.w*uK,1.); }`
    });
    this.mDown = fsq(`uniform sampler2D t; uniform vec2 px; uniform float th; void main(){ vec3 s=vec3(0.); s+=texture(t,vUv).rgb*.25; 
      s+=(texture(t,vUv+px*vec2(1.,1.)).rgb+texture(t,vUv+px*vec2(-1.,1.)).rgb+texture(t,vUv+px*vec2(1.,-1.)).rgb+texture(t,vUv+px*vec2(-1.,-1.)).rgb)*.1875;
      float l=max(s.r,max(s.g,s.b)); s*=th>0.?smoothstep(th*.5,th*1.6,l):1.; o=vec4(min(s,vec3(24.)),1.); }`, { t: { value: null }, px: { value: new THREE.Vector2() }, th: { value: 0 } });
    this.mUp = fsq(`uniform sampler2D t,b; uniform vec2 px; uniform float k; void main(){ vec3 s=vec3(0.); for(int x=-1;x<=1;x++) for(int y=-1;y<=1;y++){ float w=(2.-abs(float(x)))*(2.-abs(float(y)))/16.; s+=texture(t,vUv+px*vec2(x,y)).rgb*w; } o=vec4(texture(b,vUv).rgb+s*k,1.); }`, { t: { value: null }, b: { value: null }, px: { value: new THREE.Vector2() }, k: { value: 1 } });
    // residual lens blur: fills the gaps between lens samples
    this.mDof = fsq(`uniform sampler2D t,d; uniform vec4 cam; uniform vec2 res; uniform float fill; uniform vec4 P2;
      float lin(float z){ float n=cam.x,f=cam.y; return 2.*n*f/(f+n-(z*2.-1.)*(f-n)); }
      float coc(vec2 u){ float z=lin(texture(d,u).r); return clamp(abs(1.-cam.z/z)*cam.w,0.,60.); }
      void main(){ float c=coc(vUv)*fill; vec3 s=texture(t,vUv).rgb; float w=1.; if(c>.6){ for(int i=1;i<24;i++){ float a=float(i)*2.39996, r=sqrt(float(i)/24.)*c; vec2 u=vUv+vec2(cos(a),sin(a))*r/res; float k=smoothstep(0.,1.,coc(u)*fill/max(r,.5)); s+=min(texture(t,u).rgb,vec3(30.))*k; w+=k; } }
        o=vec4(s/w,1.); }`, { t: { value: null }, d: { value: null }, cam: { value: new THREE.Vector4() }, res: { value: new THREE.Vector2() }, fill: { value: 0 }, P2: { value: new THREE.Vector4() } });
    this.post = {
      exposure: { value: 1 }, bloom: { value: .55 }, sat: { value: 1.05 }, con: { value: 1.06 }, lift: { value: V(0, 0, 0) }, gain: { value: V(1, 1, 1) }, vig: { value: .45 }, grain: { value: .045 }, ca: { value: .0012 },
      invert: { value: 0 }, fade: { value: 0 }, fadeCol: { value: V(0, 0, 0) }, speed: { value: new THREE.Vector4(.5, .5, 0, 0) }, warp: { value: new THREE.Vector4(.5, .5, 0, 0) }, duo: { value: 0 }, duoA: { value: V(.02, .01, .04) }, duoB: { value: V(1, .1, .1) },
      bars: { value: 0 }, seed: { value: 0 }, tint: { value: new THREE.Vector4(0, 0, 0, 0) }, cut: { value: new THREE.Vector4(0, 0, 0, 0) },
    };
    this.mFinal = fsq(`uniform sampler2D t,b,ov; uniform vec2 res; uniform float exposure,bloom,sat,con,vig,grain,ca,invert,fade,duo,bars,seed,ovOn; uniform vec3 lift,gain,fadeCol,duoA,duoB; uniform vec4 speed,warp,tint,cut;
      float h(vec2 p){ vec3 q=fract(vec3(p.xyx)*.1031); q+=dot(q,q.yzx+33.33); return fract((q.x+q.y)*q.z); }
      float vn(float x){ float i=floor(x),f=fract(x); f=f*f*(3.-2.*f); return mix(h(vec2(i,seed)),h(vec2(i+1.,seed)),f); }
      vec3 film(vec3 x){ x=max(x,0.); const float a=2.43,b_=.03,c=2.35,d=.59,e=.12; return clamp((x*(a*x+b_))/(x*(c*x+d)+e),0.,1.); }
      void main(){ vec2 u=vUv; float asp=res.x/res.y;
        if(cut.w>0.){ vec2 n=vec2(cos(cut.z),sin(cut.z)); float s=dot((u-cut.xy)*vec2(asp,1.),n); u+=vec2(-n.y/asp,n.x)*sign(s)*cut.w; }
        vec2 q=(u-warp.xy)*vec2(asp,1.); float r=length(q); if(warp.w>0.){ float k=exp(-pow((r-warp.z)/.07,2.)); u-=normalize(q+1e-5)/vec2(asp,1.)*k*warp.w; }
        vec2 c0=(u-.5); vec2 dv=c0*dot(c0,c0)*ca*8.+c0*ca;
        vec3 c=vec3(texture(t,u+dv).r,texture(t,u).g,texture(t,u-dv).b); vec3 bl=vec3(texture(b,u+dv).r,texture(b,u).g,texture(b,u-dv).b);
        c+=bl*bloom; c*=exposure;
        c*=1.-vig*smoothstep(.25,1.05,length(c0*vec2(asp*.62,1.))*1.25);
        c=c*gain+lift*(1.-min(c,1.));
        c=film(c*.95); float l=dot(c,vec3(.2126,.7152,.0722)); c=mix(vec3(l),c,sat); c=clamp((c-.5)*con+.5,0.,1.);
        c=mix(c,tint.rgb*(l*1.5+.05),tint.w);
        if(duo>0.){ float s=smoothstep(.20,.24,l); vec3 d2=mix(duoA,duoB,s); if(invert>.5) d2=mix(duoB,duoA,s); c=mix(c,d2,duo); }
        else if(invert>0.) c=mix(c,1.-c,invert);
        if(speed.z>0.){ vec2 p=(vUv-speed.xy)*vec2(asp,1.); float an=atan(p.y,p.x); float rr=length(p); float n=vn(an*38.)*.55+vn(an*97.+9.)*.45; float s=smoothstep(.60,.78,n)*smoothstep(speed.w,speed.w+.55,rr); c=mix(c,vec3(1.),s*speed.z); }
        c=pow(c,vec3(1./2.2));
        float g=h(gl_FragCoord.xy+seed*91.7)+h(gl_FragCoord.xy*1.3+seed*37.1)-1.; c+=g*grain*(1.-.6*l);
        c=mix(c,fadeCol,fade);
        if(ovOn>.5){ vec4 k=texture(ov,vUv); c=mix(c,k.rgb/max(k.a,1e-3),k.a); }
        o=vec4(c,1.); }`, { t: { value: null }, b: { value: null }, ov: { value: null }, ovOn: { value: 0 }, res: { value: new THREE.Vector2() }, ...this.post });
  }

  /** stage: { scene, camera, key, ao, lens, vol, reflY, evaluate(t) } */
  chk(w) { if (!this.debug) return; const e = this.r.getContext().getError(); if (e && !(this._seen = this._seen || {})[w]) { this._seen[w] = 1; console.warn('GL', e, 'after', w); } }
  frame(stage, t, dt, N, target = null) {
    const r = this.r, P = this; this.chk('start');
    r.setRenderTarget(this.acc); r.setClearColor(0x000000, 0); r.clear();
    const shutter = stage.shutter ?? .5;
    this.mAdd.uniforms.k.value = 1 / N;
    const seed = Math.floor(t * 24 + .5);
    for (let i = 0; i < N; i++) {
      G.uSub.value = i;
      const u = (i + .5) / N;
      const ts = t + (u - .5) * dt * shutter;
      stage.evaluate(ts, i, N);
      G.uTime.value = stage.time ?? ts;
      const cam = stage.camera;
      cam.updateMatrixWorld();
      const k = i + 1 + (seed % 7) * 3;
      const jx = halton(k, 2) - .5, jy = halton(k, 3) - .5;
      const la = 6.2832 * ((k * R2[0]) % 1), lr = Math.sqrt((i + .5) / N);
      const lens = stage.lens || {};
      const ap = lens.aperture || 0, fd = lens.focus || 5;
      this.jitterCamera(cam, jx, jy, Math.cos(la) * lr * ap, Math.sin(la) * lr * ap, fd);
      G.uCamPos.value.setFromMatrixPosition(cam.matrixWorld);
      const pxAt1 = 2 * Math.tan(cam.fov * Math.PI / 360) / this.h * (this.h / 804);
      G.uPix.value.set(pxAt1 * 1.35, .0007, .016, 0);
      this.shadowKey(stage, (k * R2[1]) % 1, (k * R2[0] + .37) % 1); this.chk('key');
      this.shadowAO(stage, halton(k, 2), halton(k, 3)); this.chk('ao');
      if (stage.reflY !== undefined && stage.reflY !== null) this.reflection(stage, cam);
      r.setRenderTarget(this.sub); r.setClearColor(stage.clear ?? 0x000000, 1); r.clear();
      this.chk('refl'); cam.layers.enableAll(); r.render(stage.scene, cam); this.chk('main');
      const vol = stage.vol;
      if (vol) {
        const m = this.mVol.uniforms; m.tD.value = this.sub.depthTexture; m.uInv.value.copy(cam.projectionMatrix).multiply(cam.matrixWorldInverse).invert(); m.uJ.value = (i * .61803) % 1;
        m.uVol.value.set(vol.density ?? .04, vol.noise ?? .5, vol.range ?? 26, vol.gain ?? 1); m.uHalo.value = vol.halo ?? .02;
        m.uK.value = 1 / N; this.fs(this.mVol, this.acc);
      }
      this.mAdd.uniforms.t.value = this.sub.texture; this.fs(this.mAdd, this.acc); this.chk('add');
      this.unjitter(cam);
    }
    this.finish(stage, seed, N, target); this.chk('finish');
  }
  jitterCamera(cam, jx, jy, lx, ly, focus) {
    cam.updateProjectionMatrix();
    this._pm = this._pm || new THREE.Matrix4(); this._pm.copy(cam.projectionMatrix); this._mw = this._mw || new THREE.Matrix4(); this._mw.copy(cam.matrixWorld);
    const e = cam.projectionMatrix.elements;
    e[8] += (2 * jx) / this.w; e[9] += (2 * jy) / this.h;
    if (lx || ly) { // shift the lens, shear the frustum so the focal plane stays put
      e[8] -= e[0] * lx / focus; e[9] -= e[5] * ly / focus;
      const m = cam.matrixWorld.elements; for (let i = 0; i < 3; i++) m[12 + i] += m[i] * lx + m[4 + i] * ly;
      cam.matrixWorldInverse.copy(cam.matrixWorld).invert();
    }
    cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert();
    cam.matrixWorldAutoUpdate = false;
  }
  unjitter(cam) { cam.projectionMatrix.copy(this._pm); cam.projectionMatrixInverse.copy(this._pm).invert(); cam.matrixWorld.copy(this._mw); cam.matrixWorldInverse.copy(this._mw).invert(); cam.matrixWorldAutoUpdate = true; }

  depthPass(scene, cam, rt, layer) {
    const r = this.r; cam.layers.set(layer);
    // swap in depth-only materials (skinned bodies carry their own)
    const swapped = [];
    scene.traverseVisible(o => {
      if (!o.isMesh || !o.layers.test(cam.layers)) return;
      swapped.push(o, o.material, o.geometry); o.material = o.userData.depthMat || (o.isInstancedMesh ? this.depthInst || (this.depthInst = this.depthMat.clone()) : this.depthMat); if (o.userData.lowGeo) o.geometry = o.userData.lowGeo;
    });
    r.setRenderTarget(rt); r.clear(); r.render(scene, cam);
    for (let i = 0; i < swapped.length; i += 3) { swapped[i].material = swapped[i + 1]; swapped[i].geometry = swapped[i + 2]; }
  }
  shadowKey(stage, a, b) {
    const k = stage.key; if (!k) return;
    G.uKeyCol.value.set(k.color.r, k.color.g, k.color.b).multiplyScalar(k.intensity ?? 1);
    const pos = V().copy(k.pos), tgt = V().copy(k.target), rad = k.radius ?? .15;
    const d = tgt.clone().sub(pos).normalize(); const sx = V(0, 1, 0).cross(d); if (sx.lengthSq() < 1e-4) sx.set(1, 0, 0); sx.normalize(); const sy = d.clone().cross(sx);
    const an = a * 6.2832, rr = Math.sqrt(b) * rad; pos.addScaledVector(sx, Math.cos(an) * rr).addScaledVector(sy, Math.sin(an) * rr);
    let cam;
    if (k.dir) { cam = this.keyOrtho; const s = k.size ?? 10; cam.left = -s; cam.right = s; cam.top = s; cam.bottom = -s; cam.near = .1; cam.far = k.range ?? 60; G.uKeyCone.value.set(0, 1, 0, 1); }
    else { cam = this.keyCam; const ang = k.angle ?? 35; cam.fov = Math.min(150, ang * 2 + 4); cam.near = k.near ?? .3; cam.far = k.range ?? 40; const c = Math.cos(ang * Math.PI / 180), ci = Math.cos(ang * (1 - (k.soft ?? .35)) * Math.PI / 180); G.uKeyCone.value.set(c, ci, 1, k.range ?? 40); }
    cam.position.copy(pos); cam.up.set(0, 1, 0); if (Math.abs(d.y) > .98) cam.up.set(0, 0, 1); cam.lookAt(tgt); cam.updateMatrixWorld(); cam.updateProjectionMatrix();
    G.uKeyPos.value.copy(pos); G.uKeyDir.value.copy(tgt).sub(pos).normalize();
    G.uKeyMat.value.copy(cam.projectionMatrix).multiply(cam.matrixWorldInverse);
    if (k.shadow !== false) this.depthPass(stage.scene, cam, this.keyRT, L_KEY); else { this.r.setRenderTarget(this.keyRT); this.r.clear(); }
  }
  shadowAO(stage, a, b) {
    const o = stage.ao; if (!o || o.strength === 0) { G.uAoPar.value.set(0, 0, 0, 0); return; }
    G.uAoPar.value.set(o.strength ?? .85, 1, 0, 0);
    const c = V().copy(o.center), s = o.size ?? 7; const el = Math.acos(Math.sqrt(1 - b * .92)), az = a * 6.2832;   // cosine-weighted sky
    const d = V(Math.sin(el) * Math.cos(az), Math.cos(el), Math.sin(el) * Math.sin(az));
    const cam = this.aoCam; cam.left = -s; cam.right = s; cam.top = s; cam.bottom = -s; cam.far = 34; cam.position.copy(c).addScaledVector(d, 16); cam.up.set(0, 0, 1); if (Math.abs(d.z) > .95) cam.up.set(1, 0, 0); cam.lookAt(c); cam.updateMatrixWorld(); cam.updateProjectionMatrix();
    G.uAoMat.value.copy(cam.projectionMatrix).multiply(cam.matrixWorldInverse);
    this.depthPass(stage.scene, cam, this.aoRT, L_AO);
  }
  reflection(stage, cam) {
    const m = this.mirrorCam, y = stage.reflY; const S = new THREE.Matrix4().set(1, 0, 0, 0, 0, -1, 0, 2 * y, 0, 0, 1, 0, 0, 0, 0, 1);
    m.matrixWorldAutoUpdate = false; m.matrixAutoUpdate = false; m.matrixWorld.copy(S).multiply(cam.matrixWorld);
    // keep handedness: mirror x in view space as well and flip it back through the projection
    m.matrixWorld.multiply(new THREE.Matrix4().makeScale(1, -1, 1)); m.matrixWorldInverse.copy(m.matrixWorld).invert();
    m.projectionMatrix.copy(cam.projectionMatrix); m.projectionMatrix.elements[9] *= -1;
    // oblique near plane at the floor
    const pl = new THREE.Plane(V(0, 1, 0), -y - .004).applyMatrix4(m.matrixWorldInverse); const cp = new THREE.Vector4(pl.normal.x, pl.normal.y, pl.normal.z, pl.constant); const e = m.projectionMatrix.elements; const q = new THREE.Vector4((Math.sign(cp.x) + e[8]) / e[0], (Math.sign(cp.y) + e[9]) / e[5], -1, (1 + e[10]) / e[14]); cp.multiplyScalar(2 / cp.dot(q)); e[2] = cp.x; e[6] = cp.y; e[10] = cp.z + 1; e[14] = cp.w;
    m.projectionMatrixInverse.copy(m.projectionMatrix).invert();
    G.uRefl.value = this.black || (this.black = new THREE.DataTexture(new Uint8Array([0, 0, 0, 255]), 1, 1)); this.black.needsUpdate = !this._bk; this._bk = true; const keep = G.uReflAmt.value, cp0 = G.uCamPos.value.clone(); G.uReflAmt.value = 0; G.uCamPos.value.setFromMatrixPosition(m.matrixWorld);
    m.layers.enableAll(); m.layers.disable(L_NOREFL);
    const hide = []; stage.scene.traverseVisible(o => { if (o.userData.noRefl) hide.push(o); }); hide.forEach(o => o.visible = false);
    this.r.setRenderTarget(this.refl); this.r.setClearColor(stage.clear ?? 0, 1); this.r.clear(); this.r.render(stage.scene, m); hide.forEach(o => o.visible = true);
    G.uRefl.value = this.refl.texture; G.uReflAmt.value = keep; G.uCamPos.value.copy(cp0); this._reflFlip = true;
  }
  finish(stage, seed, N, target) {
    const cam = stage.camera, lens = stage.lens || {}; let src = this.acc.texture;
    if (lens.aperture > 0) {
      const u = this.mDof.uniforms; u.t.value = src; u.d.value = this.sub.depthTexture; u.res.value.set(this.w, this.h);
      const pxScale = this.h / (2 * Math.tan(cam.fov * Math.PI / 360)); u.cam.value.set(cam.near, cam.far, lens.focus, lens.aperture * 2 / lens.focus * pxScale); u.fill.value = 1.15 / Math.sqrt(N);
      this.fs(this.mDof, this.pp); src = this.pp.texture;
    }
    let t = src, w = this.w, h = this.h;
    for (let i = 0; i < 6; i++) { const u = this.mDown.uniforms; u.t.value = t; u.px.value.set(1 / w, 1 / h); u.th.value = i === 0 ? (this.bloomTh ?? .9) : 0; this.fs(this.mDown, this.bl[i][0]); t = this.bl[i][0].texture; w = this.bl[i][0].width; h = this.bl[i][0].height; }
    for (let i = 4; i >= 0; i--) { const u = this.mUp.uniforms, s = i === 4 ? this.bl[5][0] : this.bl[i + 1][1]; u.t.value = s.texture; u.b.value = this.bl[i][0].texture; u.px.value.set(1 / s.width, 1 / s.height); u.k.value = .82; this.fs(this.mUp, this.bl[i][1]); }
    const f = this.mFinal.uniforms; f.t.value = src; f.b.value = this.bl[0][1].texture; f.res.value.set(this.w, this.h); f.seed.value = seed % 997; f.ov.value = this.overlay || null; f.ovOn.value = this.overlay ? 1 : 0;
    this.r.setRenderTarget(target); this.fs(this.mFinal, target);
    this.r.info.reset();
  }
}
