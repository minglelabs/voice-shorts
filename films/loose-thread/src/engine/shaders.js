// GLSL shared by every surface in the film.
export const COMMON = /* glsl */`
precision highp float;
precision highp int;
precision highp sampler2DShadow;
#define PI 3.14159265
#define NL 14
uniform float uTime;
uniform vec3 uCamPos;
uniform vec3 uKeyPos, uKeyDir, uKeyCol;
uniform vec4 uKeyCone;            // cosOuter, cosInner, isSpot, range
uniform mat4 uKeyMat;
uniform sampler2DShadow uKeyMap;
uniform mat4 uAoMat;
uniform sampler2DShadow uAoMap;
uniform vec4 uAoPar;              // strength, on, texel, -
uniform vec4 uLP[NL];             // xyz, radius
uniform vec4 uLC[NL];             // rgb, spot cos (or -2)
uniform vec4 uLD[NL];             // dir, inner cos
uniform vec3 uSky, uGround, uShade;
uniform vec4 uFog;                // rgb, density
uniform vec4 uFogH;               // base height, falloff, start, max
uniform vec4 uRim;                // rgb, power
uniform vec4 uWeave;              // centre, radius
uniform vec4 uWeaveB;             // amount, edge width, keep, invert
uniform float uWet;
uniform vec4 uFlash;              // rgb, amount (muzzle light wash)

float h11(float p){ p=fract(p*.1031); p*=p+33.33; p*=p+p; return fract(p); }
float h21(vec2 p){ vec3 q=fract(vec3(p.xyx)*.1031); q+=dot(q,q.yzx+33.33); return fract((q.x+q.y)*q.z); }
float h31(vec3 p){ p=fract(p*.1031); p+=dot(p,p.zyx+31.32); return fract((p.x+p.y)*p.z); }
vec2 h22(vec2 p){ vec3 q=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973)); q+=dot(q,q.yzx+33.33); return fract((q.xx+q.yz)*q.zy); }
float vn2(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y); }
float vn3(vec3 p){ vec3 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(mix(h31(i),h31(i+vec3(1,0,0)),f.x),mix(h31(i+vec3(0,1,0)),h31(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(h31(i+vec3(0,0,1)),h31(i+vec3(1,0,1)),f.x),mix(h31(i+vec3(0,1,1)),h31(i+vec3(1,1,1)),f.x),f.y),f.z); }
float fbm2(vec2 p){ float a=.5,s=0.; for(int i=0;i<4;i++){ s+=a*vn2(p); p=p*2.03+17.1; a*=.5; } return s; }
float fbm3(vec3 p){ float a=.5,s=0.; for(int i=0;i<4;i++){ s+=a*vn3(p); p=p*2.03+17.1; a*=.5; } return s; }

float keyShadow(vec3 wp, vec3 n){
  vec4 q=uKeyMat*vec4(wp+n*.018,1.); vec3 s=q.xyz/q.w*.5+.5;
  if(s.x<0.||s.x>1.||s.y<0.||s.y>1.||s.z>1.||q.w<0.) return 1.;
  float t=1./2048., r=0.;
  r+=texture(uKeyMap,vec3(s.xy+vec2(-.5,-.5)*t,s.z)); r+=texture(uKeyMap,vec3(s.xy+vec2(.5,-.5)*t,s.z));
  r+=texture(uKeyMap,vec3(s.xy+vec2(-.5,.5)*t,s.z));  r+=texture(uKeyMap,vec3(s.xy+vec2(.5,.5)*t,s.z));
  return r*.25;
}
float keyShadowFast(vec3 wp){
  vec4 q=uKeyMat*vec4(wp,1.); vec3 s=q.xyz/q.w*.5+.5;
  if(s.x<0.||s.x>1.||s.y<0.||s.y>1.||s.z>1.||q.w<0.) return 0.;
  return texture(uKeyMap,s);
}
float keyAtt(vec3 wp, out vec3 L){
  if(uKeyCone.z<.5){ L=-uKeyDir; return 1.; }
  vec3 d=uKeyPos-wp; float r=length(d); L=d/r;
  float c=dot(-L,uKeyDir);
  float a=smoothstep(uKeyCone.x,uKeyCone.y,c);
  float f=clamp(1.-pow(r/uKeyCone.w,4.),0.,1.);
  return a*f*f/(1.+r*r*.012);
}
float aoShadow(vec3 wp, vec3 n){
  if(uAoPar.y<.5) return 1.;
  vec4 q=uAoMat*vec4(wp+n*.022,1.); vec3 s=q.xyz*.5+.5;
  if(s.x<.0||s.x>1.||s.y<.0||s.y>1.||s.z>1.) return 1.;
  float e=min(min(s.x,1.-s.x),min(s.y,1.-s.y));
  return mix(1.,texture(uAoMap,s),smoothstep(0.,.06,e));
}
vec3 fogApply(vec3 c, vec3 wp){
  vec3 d=wp-uCamPos; float r=length(d);
  float y0=uCamPos.y-uFogH.x, y1=wp.y-uFogH.x, k=max(uFogH.y,1e-4);
  float dy=y1-y0; float hh=abs(dy)<1e-3?exp(-k*max(y0,0.)):(exp(-k*max(min(y0,y1),0.))-exp(-k*max(max(y0,y1),0.)))/(k*max(abs(dy),1e-3));
  float f=1.-exp(-uFog.w*max(r-uFogH.z,0.)*clamp(hh,0.,1.));
  return mix(c,uFog.rgb,min(f,uFogH.w));
}
// The Weave showing through: running red warp and gold weft on black.
vec3 weaveLook(vec3 rp, vec3 rn, vec3 vdir, vec3 wn, float dens){
  vec3 a=abs(rn); vec2 uv = a.y>a.x&&a.y>a.z? rp.xz : (a.x>a.z? rp.zy : rp.xy);
  uv*=dens;
  vec2 id=floor(uv), f=fract(uv)-.5;
  vec2 aw=fwidth(uv)+1e-4; float fade=clamp(1.2-max(aw.x,aw.y)*1.1,0.,1.);
  float over=mod(id.x+id.y,2.);
  float wa=1.-smoothstep(.10,.10+aw.x*1.2+.10,abs(f.x)), we=1.-smoothstep(.10,.10+aw.y*1.2+.10,abs(f.y));
  float pa=pow(.5+.5*sin(uv.y*.16-uTime*(3.+4.*h11(id.x))+h11(id.x*1.7)*40.),10.);
  float pe=pow(.5+.5*sin(uv.x*.13+uTime*(3.+4.*h11(id.y+9.))+h11(id.y*2.3)*40.),10.);
  vec3 red=vec3(1.0,.055,.045), gold=vec3(1.,.50,.10);
  vec3 c=red*wa*(.20+2.2*pa)*(over>.5?1.:.45)+gold*we*(.10+1.5*pe)*(over>.5?.45:1.);
  c=mix((red*.18+gold*.10)*(.35+pa+pe),c,fade);
  float fr=pow(1.-clamp(abs(dot(vdir,wn)),0.,1.),2.2);
  c+=mix(red,gold,.35)*fr*.8;
  return c*.80;
}
// Rooms are thinner than people: a few running lines on black.
vec3 weaveRoom(vec3 rp, vec3 rn){
  vec3 a=abs(rn); vec2 uv = a.y>a.x&&a.y>a.z? rp.xz : (a.x>a.z? rp.zy : rp.xy); uv*=7.; vec2 id=floor(uv), f=fract(uv)-.5; vec2 aw=fwidth(uv)+1e-4; float fade=clamp(1.3-max(aw.x,aw.y)*1.2,0.,1.);
  float sa=step(.52,h11(id.x*1.31+2.)), se=step(.60,h11(id.y*2.17+5.)); float wa=(1.-smoothstep(.035,.035+aw.x*1.3+.03,abs(f.x)))*sa, we=(1.-smoothstep(.035,.035+aw.y*1.3+.03,abs(f.y)))*se;
  float pa=pow(.5+.5*sin(uv.y*.21-uTime*(2.+3.*h11(id.x))+h11(id.x*1.7)*40.),14.), pe=pow(.5+.5*sin(uv.x*.17+uTime*(2.+3.*h11(id.y+9.))+h11(id.y*2.3)*40.),14.);
  vec3 red=vec3(1.,.05,.045), gold=vec3(1.,.48,.10); vec3 c=red*wa*(.13+1.7*pa)+gold*we*(.05+1.0*pe); float d=length(rp-uCamPos); return mix((red*.7+gold*.3)*.035,c,fade)/(1.+d*d*.012);
}
// returns 1 where the weave is showing; e = glowing rim of the ripple
float weaveMask(vec3 wp, out float e){
  e=0.; if(uWeaveB.x<=0.) return 0.;
  float r=length(wp-uWeave.xyz)+ (vn3(wp*3.1)-.5)*.35+(vn3(wp*11.)-.5)*.10;
  float w=uWeaveB.y; float m=1.-smoothstep(uWeave.w-w,uWeave.w,r);
  e=smoothstep(uWeave.w-w*2.2,uWeave.w-w*.4,r)*(1.-smoothstep(uWeave.w-w*.4,uWeave.w+w*.2,r));
  if(uWeaveB.w>.5) m=1.-m;
  e*=uWeaveB.x;
  return m*uWeaveB.x;
}
`;

export const LIGHTS = /* glsl */`
// Secondary lights: no shadows, but stepped for characters and smooth for sets.
vec3 fillLights(vec3 wp, vec3 n, vec3 v, float toon, float gloss, float specAmt, inout vec3 spec){
  vec3 s=vec3(0.);
  for(int i=0;i<NL;i++){
    vec4 P=uLP[i]; if(P.w<=0.) continue;
    vec3 d=P.xyz-wp; float r2=dot(d,d), r=sqrt(r2);
    if(r>P.w) continue;
    vec3 L=d/max(r,1e-4);
    float f=1.-r2/(P.w*P.w); f=f*f/(1.+r2*.9);
    if(uLC[i].w>-1.5){ f*=smoothstep(uLC[i].w,uLD[i].w,dot(-L,uLD[i].xyz)); }
    float ndl=dot(n,L);
    float a=mix(max(ndl,0.)*.85+.15*max(ndl*.5+.5,0.), smoothstep(-.02,.10,ndl)*.80+smoothstep(.55,.65,ndl)*.20, toon);
    s+=uLC[i].rgb*f*a;
    if(specAmt>0.){ vec3 h=normalize(L+v); float sp=pow(max(dot(n,h),0.),gloss); spec+=uLC[i].rgb*f*mix(sp,smoothstep(.35,.55,sp),toon)*specAmt*step(0.,ndl); }
  }
  return s;
}
`;

export const CHAR_VERT = /* glsl */`
precision highp float; precision highp int;
in vec3 position; in vec3 normal; in vec4 aCol; in vec4 aMat; in vec4 skinIndex; in vec4 skinWeight;
uniform mat4 viewMatrix, projectionMatrix;
uniform highp sampler2D uBones; uniform float uScale;
uniform float uOutline; uniform vec4 uPix;     // px size at 1m, min, max, -
uniform vec3 uCamPos;
out vec3 vW, vN, vR, vRN; out vec4 vCol; flat out vec4 vMat;
mat4 bone(float i){ int k=int(i+.5)*4; int y=0; return mat4(texelFetch(uBones,ivec2(k,y),0),texelFetch(uBones,ivec2(k+1,y),0),texelFetch(uBones,ivec2(k+2,y),0),texelFetch(uBones,ivec2(k+3,y),0)); }
void main(){
  vec4 w=skinWeight/255.; 
  mat4 m=bone(skinIndex.x)*w.x+bone(skinIndex.y)*w.y+bone(skinIndex.z)*w.z+bone(skinIndex.w)*w.w;
  vec3 n0=normal;
  vec4 p=m*vec4(position,1.);
  vec3 n=normalize(mat3(m)*n0);
  vR=position; vRN=n0; vCol=vec4(aCol.rgb*aCol.rgb,aCol.a); vMat=aMat;
  if(uOutline>0.){
    float d=length(p.xyz-uCamPos);
    float t=clamp(uPix.x*d,uPix.y,uPix.z)*uOutline;
    if(aMat.x>1.5&&aMat.x<2.5) t*=.62; 
    p.xyz+=n*t;
  }
  vW=p.xyz; vN=n;
  gl_Position=projectionMatrix*viewMatrix*vec4(p.xyz,1.);
}`;

export const CHAR_FRAG = (paint) => COMMON + LIGHTS + /* glsl */`
in vec3 vW, vN, vR, vRN; in vec4 vCol; flat in vec4 vMat;
uniform vec3 uTintA, uTintB, uTintC; uniform vec4 uPat; // pattern, scale, -, seed
uniform vec3 uHead; uniform float uHeadK; uniform sampler2D uFace; uniform float uHasFace;
uniform float uOutline; uniform vec3 uInk;
uniform vec4 uChar;   // hit flash, dissolve, wetness, dim
uniform vec4 uSeam;   // unravel front: signed height fraction, body height
uniform vec4 uPart;   // keep (w>0) or remove (w<0) what lies beyond a plane across the left forearm
uniform vec3 uOwnRim;
uniform float uSelfWeave,uLoose;
out vec4 oC;
float dash(float u, float n, float duty){ return step(fract(u*n),duty); }
float ln(float d, float w){ float a=fwidth(d); return 1.-smoothstep(w-a,w+a,abs(d)); }
${paint}
void main(){
  vec3 n=normalize(vN); if(!gl_FrontFacing) n=-n;
  vec3 v=normalize(uCamPos-vW);
  int mt=int(vMat.x+.5); int pid=int(vMat.z+.5);
  vec3 base=vCol.rgb; float spec=vMat.y/255.; float emis=0.; float ao=vCol.a; vec3 em=vec3(0.);
  float edge; float wm=weaveMask(vW,edge); wm=max(wm*(1.-uLoose),uSelfWeave); edge*=1.-uLoose*.7;
  if(uChar.y>0.){ // coming undone: horizontal rows of stitches disappear
    float row=floor(vR.y*150.); float k=vn2(vec2(row*.37,vR.x*14.+vR.z*14.))*.55+h11(row)*.45;
    if(k<uChar.y) discard;
    float e2=smoothstep(uChar.y+.10,uChar.y,k); em+=vec3(1.,.82,.55)*e2*1.6;
  }
  if(uPart.w!=0.){ bool b=dot(vR.xy,uPart.xy)+.005*sin(vR.z*190.)+.004*sin(vR.z*83.+vR.y*120.)>uPart.z&&vR.x>abs(uPart.w); if(uPart.w>0.?!b:b) discard; }
  if(uSeam.x!=0.){ float h=vR.y/uSeam.y+.005*sin(atan(vR.x,vR.z)*2.+vR.y*9.), f=abs(uSeam.x); if(uSeam.x>0.?h<f:h>f) discard; em+=vec3(1.,.82,.55)*smoothstep(.014,0.,abs(h-f))*1.3; }
  if(uChar.y<0.){ // only the hem is going: rows drop from the bottom edge of a skirt upwards
    float q=1.-vR.y/3., row=floor(vR.y*26.); float k=q/(.35+1.25*vn2(vec2(row*.61,vR.x*2.6)));
    if(k<-uChar.y) discard;
    em+=vec3(1.,.16,.08)*smoothstep(-uChar.y+.055,-uChar.y,k)*.55;
  }
  if(uOutline>0.){
    vec3 ink=mix(uInk,base*.10,.35);
    vec3 c=ink*(uSky*.6+.25);
    if(wm>.5) c=vec3(1.,.10,.06)*.5;
    c=fogApply(c,vW); oC=vec4(c,1.); return;
  }
  paint(mt,pid,vR,vRN,base,spec,ao,em);
  float gloss=mt==5?60.:(mt==3?34.:(mt==4||mt==7?30.:14.));
  // key light, stepped, with a warm rolled edge
  vec3 L; float att=keyAtt(vW,L);
  float ndl=dot(n,L);
  float sh=att>0.?keyShadow(vW,n):0.;
  float bump=(vn3(vR*vec3(55.))-.5)*.05;
  float t1=smoothstep(.015,.105,ndl*(.55+.45*ao)+bump);
  float t2=smoothstep(.52,.60,ndl+bump);
  float lit=t1*sh*att;
  float ax=aoShadow(vW,n);
  float amb=mix(1.,ax,uAoPar.x)*mix(.35,1.,ao);
  vec3 hemi=mix(uGround,uSky,n.y*.5+.5);
  vec3 sp=vec3(0.);
  vec3 fl=fillLights(vW,n,v,1.,gloss,spec,sp);
  vec3 shadeCol=base*mix(uShade,vec3(1.),.18);
  vec3 c=shadeCol*hemi*amb;
  c+=base*uKeyCol*lit*(.86+.20*t2);
  c+=base*fl*mix(.45,1.,ao);
  c+=base*uFlash.rgb*uFlash.a;
  // terminator glow on skin
  if(mt==1||mt==2){ float tm=smoothstep(-.06,.04,ndl)*(1.-smoothstep(.06,.20,ndl)); c+=vec3(.75,.16,.08)*tm*sh*att*uKeyCol*.16; }
  vec3 hv=normalize(L+v); float s0=pow(max(dot(n,hv),0.),gloss);
  c+=(sp+uKeyCol*smoothstep(.32,.50,s0)*spec*lit)*mix(vec3(1.),base*1.6,mt==5?.6:.35);
  if(mt==3){ // hair: a broken band of light that follows the skull
    vec3 hp=(vR-uHead)/uHeadK; float band=hp.y-.050-.020*abs(hp.x)*8.+(vn2(vec2(atan(hp.x,hp.z)*22.,1.))-.5)*.026;
    float hb=(1.-smoothstep(.006,.013,abs(band)))*smoothstep(.0,.45,dot(n,v));
    c+=base*(uKeyCol*lit*1.2+fl*1.3+hemi*.35)*hb*spec*1.5;
  }
  if(mt==5){ vec3 r=reflect(-v,n); float e=smoothstep(.1,.9,vn3(r*2.6+vW*.6)); c+=base*(uSky*1.4+uKeyCol*.25)*e*spec*.8; }
  // rim: only on edges that face a light source behind
  float fr=1.-clamp(dot(n,v),0.,1.);
  float rm=smoothstep(.58,.72,fr);
  float back=clamp(dot(-v,L)*.5+.6,0.,1.);
  c+=(uRim.rgb*uRim.w*(.35+.65*ax)+uOwnRim)*rm*(.35+.65*smoothstep(-.4,.7,n.y+.25))*mix(vec3(1.),base+.25,.55);
  c+=uKeyCol*rm*sh*att*back*.35*(base+.12)*step(-.3,ndl);
  c+=em;
  c=mix(c,vec3(1.6,1.45,1.3),uChar.x);
  c*=uChar.w;
  if(wm>0.||edge>0.){ vec3 wv=weaveLook(vR,vRN,v,n,46.); c=mix(c,wv,wm); c+=vec3(1.,.42,.12)*edge*.55; }
  oC=vec4(fogApply(c,vW),1.);
}`;

export const ENV_VERT = /* glsl */`
precision highp float; precision highp int;
in vec3 position; in vec3 normal; in vec2 uv;
#ifdef USE_INSTANCING
in mat4 instanceMatrix;
#endif
#ifdef USE_INSTANCING_COLOR
in vec3 instanceColor;
#endif
#ifdef VCOL
in vec4 color;
#endif
uniform mat4 modelMatrix, viewMatrix, projectionMatrix;
uniform float uOutline; uniform vec4 uPix; uniform vec3 uCamPos;
out vec3 vW, vN, vL, vLN, vC; out vec2 vUv; out float vS;
void main(){
  mat4 M=modelMatrix;
#ifdef USE_INSTANCING
  M=M*instanceMatrix;
#endif
  vC=vec3(1.);
#ifdef USE_INSTANCING_COLOR
  vC=instanceColor;
#endif
  vS=-1.;
#ifdef VCOL
  vC*=color.rgb; vS=color.a;
#endif
  vec4 p=M*vec4(position,1.);
  mat3 nm=mat3(M); vec3 n=normalize(nm*(normal/vec3(dot(nm[0],nm[0]),dot(nm[1],nm[1]),dot(nm[2],nm[2]))));
  if(uOutline>0.){ float d=length(p.xyz-uCamPos); p.xyz+=n*clamp(uPix.x*d,uPix.y,uPix.z)*uOutline; }
  vW=p.xyz; vN=n; vL=position; vLN=normal; vUv=uv;
  gl_Position=projectionMatrix*viewMatrix*p;
}`;

export const ENV_FRAG = (body) => COMMON + LIGHTS + /* glsl */`
in vec3 vW, vN, vL, vLN, vC; in vec2 vUv; in float vS;
uniform vec3 uColor, uColor2, uEmis; uniform vec4 uPar, uPar2; uniform sampler2D uTex; uniform float uOutline;
uniform sampler2D uRefl; uniform vec2 uRes; uniform float uReflAmt, uSub;
out vec4 oC;
float ln(float d, float w){ float a=fwidth(d); return 1.-smoothstep(w-a,w+a,abs(d)); }
void surf(inout vec3 base, inout vec3 n, inout float spec, inout float gloss, inout vec3 em, inout float refl, inout float alpha, inout float ao){
${body}
}
void main(){
  vec3 n=normalize(vN); if(!gl_FrontFacing) n=-n;
  vec3 v=normalize(uCamPos-vW);
  if(uOutline>0.){ oC=vec4(fogApply(uColor*.05*(uSky+.2),vW),1.); return; }
  vec3 base=uColor*vC, em=uEmis; float spec=.15, gloss=24., refl=0., alpha=1., ao=1.;
  if(vS>=0.){ float q=vS; if(q>1.5){ em+=vC*uColor*3.; q=0.; } spec=q*.9; gloss=mix(14.,70.,q); if(q>.65){ vec3 r=reflect(-v,n); float e=smoothstep(.25,.75,vn3(r*2.4+vW*.5)); base*=.55+.9*e; em+=base*(uSky*.55+uKeyCol*.10)*e*(q-.5); } }
  surf(base,n,spec,gloss,em,refl,alpha,ao);
  float edge; float wm=weaveMask(vW,edge);
#ifdef NOWEAVE
  wm=0.; edge=0.;
#endif
  vec3 L; float att=keyAtt(vW,L); float ndl=dot(n,L);
  float sh=att>0.?keyShadow(vW,normalize(vN)):0.;
  float br=(vn3(vW*2.3)-.5)*.16+(vn3(vW*9.)-.5)*.07;           // brushy light edge
  float d1=smoothstep(-.02,.85,ndl+br*.6);
  float ax=aoShadow(vW,n);
  vec3 hemi=mix(uGround,uSky,n.y*.5+.5);
  vec3 sp=vec3(0.);
  vec3 fl=fillLights(vW,n,v,.18,gloss,spec,sp);
  vec3 c=base*hemi*mix(1.,ax,uAoPar.x)*ao*(1.+br);
  c+=base*uKeyCol*d1*sh*att;
  c+=base*fl*mix(.7,1.,ax)*ao;
  c+=base*uFlash.rgb*uFlash.a*.6;
  vec3 hv=normalize(L+v); c+=uKeyCol*pow(max(dot(n,hv),0.),gloss)*spec*sh*att+sp;
  if(refl>0.&&uReflAmt>0.){
    vec2 suv=gl_FragCoord.xy/uRes; suv.y=1.-suv.y; suv+=n.xz*.10; 
    float fr=.10+.90*pow(1.-clamp(dot(normalize(vN),v),0.,1.),3.5);
    vec3 r=texture(uRefl,suv).rgb;
    c=mix(c,r,clamp(refl*fr*uReflAmt,0.,.92));
  }
  c+=em;
  if(wm>0.||edge>0.){ vec3 wv=weaveRoom(vW,normalize(vN)); c=mix(c,wv,wm); c+=vec3(1.,.42,.12)*edge*.42; if(wm>.5) alpha=max(alpha,.0); }
  oC=vec4(fogApply(c,vW),alpha);
}`;

export const DEPTH_CHAR_VERT = /* glsl */`
precision highp float; precision highp int;
in vec3 position; in vec4 skinIndex; in vec4 skinWeight;
uniform mat4 viewMatrix, projectionMatrix; uniform highp sampler2D uBones;
out vec3 vR;
mat4 bone(float i){ int k=int(i+.5)*4; return mat4(texelFetch(uBones,ivec2(k,0),0),texelFetch(uBones,ivec2(k+1,0),0),texelFetch(uBones,ivec2(k+2,0),0),texelFetch(uBones,ivec2(k+3,0),0)); }
void main(){ vec4 w=skinWeight/255.; vR=position;
  mat4 m=bone(skinIndex.x)*w.x+bone(skinIndex.y)*w.y+bone(skinIndex.z)*w.z+bone(skinIndex.w)*w.w;
  gl_Position=projectionMatrix*viewMatrix*m*vec4(position,1.); }`;
export const DEPTH_FRAG = /* glsl */`precision highp float; out vec4 o; void main(){ o=vec4(1.); }`;
