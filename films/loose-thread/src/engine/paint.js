// Garment details painted in rest space: crisp at any distance, no textures or UVs.
// Y is the "pattern height" shared by every body (hips .965, chest 1.205, neck 1.44).
const HEAD = /* glsl */`
uniform vec2 uYn; uniform vec4 uArm; // shoulder x, y, arm scale, -
uniform vec3 uSkin;
float Yp(vec3 p){ return (p.y-uYn.x)/uYn.y+.965; }
// distance along the sleeve, 0 at the shoulder
float armU(vec3 p){ float s=sign(p.x); return dot(p-vec3(uArm.x*s,uArm.y,-.012),vec3(.669*s,-.743,0.)); }
bool isArm(vec3 p){ return armU(p)>.075 && abs(p.x)>uArm.x; }
void seam(inout vec3 b, float d, float w){ b*=1.-.55*ln(d,w); }
void stitch(inout vec3 b, vec3 c, float d, float u, float n){ float s=ln(d,.0013)*step(fract(u*n),.62); b=mix(b,c,s); }
float weaveTex(vec3 p, float f){ vec2 q=vec2(atan(p.x,p.z+.0001)*.16,p.y)*f; float a=clamp(1.4-max(fwidth(q.x),fwidth(q.y))*1.6,0.,1.); return ((sin(q.x*6.283)*sin(q.y*6.283))*.5)*a; }
void face(vec3 p, vec3 n, inout vec3 b, inout float spec, inout vec3 em){
  if(uHasFace<.5) return; vec3 h=(p-uHead)/uHeadK; if(h.z<.010||n.z<-.15) return;
  vec2 uv=vec2((h.x+.085)/.170,(h.y+.108)/.170); vec4 t=texture(uFace,uv); float k=t.a*smoothstep(-.12,.10,n.z);
  vec3 c=t.a>.001?t.rgb/t.a:vec3(0.); b=mix(b,c,k); spec=mix(spec,.35,k*step(.6,min(c.r,min(c.g,c.b)))); em+=vec3(.55)*k*step(.985,min(c.r,min(c.g,c.b)));
}
`;
const wrap = (body) => HEAD + `void paint(int mt, int pid, vec3 p, vec3 n, inout vec3 base, inout float spec, inout float ao, inout vec3 em){ float Y=Yp(p); float sx=sign(p.x); bool front=n.z>0.;\n if(mt==2){ base*=mix(vec3(1.),vec3(1.05,.86,.82),smoothstep(.020,.0,length((p-uHead)/uHeadK-vec3(.046*sx,-.022,.052)))*.6); face(p,n,base,spec,em); }\n${body}\n}`;

export const PAINT = {
  ravel: wrap(`
  if(mt==3) base*=vec3(.50,.50,.57);
  vec3 red=vec3(.72,.030,.035);
  if(pid==2||pid==3||pid==4){ base*=1.+weaveTex(p,230.)*.25; }
  if(pid==2){
    if(isArm(p)){ float u=armU(p); float a=atan(n.z,n.y*.67+n.x*sx*.743);
      stitch(base,red,u-.458*uArm.z,a,5.5); stitch(base,red,u-.470*uArm.z,a+.3,5.5); seam(base,u-.430*uArm.z,.0014); seam(base,(a-1.2)*.045,.0010); stitch(base,red,(a-1.2)*.045-.006,u,70.);
      if(u>.20*uArm.z&&u<.262*uArm.z&&a<-.2){ float g=step(.5,fract(u*120.)); base*=.72+.28*g; }
    } else {
      float cx=.052*smoothstep(1.02,1.40,Y)+.006;
      if(front){ float d=p.x-cx; seam(base,d,.0016); stitch(base,red,d+.010,p.y,58.); stitch(base,red,d-.010,p.y+.004,58.);
        for(int i=0;i<4;i++){ vec2 q=vec2(p.x-cx+.022,Y-(1.10+.075*float(i))); float r=length(q); base=mix(base,vec3(.55,.33,.10),smoothstep(.0072,.0064,r)); base*=1.-.6*ln(r-.0068,.0009); } spec=max(spec,.1);
        float e=abs(p.x)-.088-.02*sin(Y*7.); seam(base,e,.0012); stitch(base,red,e-.007,p.y,58.);
      } else { seam(base,p.x,.0014); stitch(base,red,p.x-.008,p.y,58.); stitch(base,red,p.x+.008,p.y+.005,58.); float e=abs(p.x)-.080+.25*max(Y-1.25,0.); seam(base,e,.0012); 
        float yk=Y-1.345-.12*abs(p.x); seam(base,yk,.0012); stitch(base,red,yk-.008,p.x,58.); }
    } }
  if(pid==3){ float e=Y-1.497+.35*(-p.z)*0.; stitch(base,red,e,atan(p.x,p.z)*.08,58.); }
  if(pid==4){ float a=length(p-vec3(uArm.x*sx+.02*sx,uArm.y+.015,0.)); stitch(base,red,a-.052,atan(p.z,p.x*sx-uArm.x)*.05,58.); }
  if(pid==7){ base*=1.+weaveTex(p,200.)*.2; float e=p.z+.004; if(abs(n.x)>.55) { seam(base,e,.0012); stitch(base,red*.8,e-.007,p.y,50.); } }
  if(pid==10){ float s=abs(p.y-.12)-.06; if(front&&abs(p.x*sx-.10)<.030){ float q=fract(p.y*42.); base=mix(base,vec3(.50,.03,.035),step(.72,q)*step(.09,p.y)*step(p.y,.32)); } }
  if(pid==12){ float u=dot(p-vec3((uArm.x+.334*uArm.z)*sx,uArm.y-.371*uArm.z,0.),vec3(.669*sx,-.743,0.)); if(u>.110){ base=uSkin; spec=.08; } else { stitch(base,red,u-.104,p.z,140.); float kn=length(vec2(u-.088,mod(p.z+.009,.018)-.009)); if(dot(n,vec3(.743*sx,.669,0.))>.3) base=mix(base,vec3(.12,.12,.17),smoothstep(.0075,.0060,kn)); } }
  if(pid==13){ float a=atan(p.x,p.z); float k=sin(a*70.+sin(p.y*220.)*1.2)*sin(p.y*760.+a*8.); float f=clamp(1.3-fwidth(a*70.)*.8,0.,1.); base*=1.+.22*k*f; }
  `),
  joon: wrap(`
  vec3 thr=vec3(.60,.30,.07);
  if(pid==2){ base*=1.+weaveTex(p,190.)*.22; if(Y<1.012) base*=.80+.25*step(.5,fract(atan(p.x,p.z)*26.)); if(front){ float w=.105-.55*max(Y-1.06,0.)*step(1.06,Y); float e=max(abs(p.x)-w,max(Y-1.165,1.022-Y)); seam(base,e,.0020); stitch(base,base*1.5,e+.007,p.y+p.x,70.); } }
  if(pid==5||pid==6){ float twa=(p.y*1.0+p.x*.8+p.z*.8)*900.; float tw=sin(twa); float fd=clamp(1.4-fwidth(twa)*.8,0.,1.); base*=1.+.06*tw*fd; base*=1.+.22*(fbm3(p*18.)-.5);
    if(isArm(p)&&pid==5){ float u=armU(p); float a=atan(n.z,n.y*.67+n.x*sx*.743); float cu=.445*uArm.z; seam(base,u-cu,.0018); stitch(base,thr,u-cu-.007,a*.05,80.); stitch(base,thr,(a-1.3)*.05,u,80.); seam(base,(a-1.3)*.05+.006,.0014);
      if(u>cu){ base*=.90; vec2 q=vec2(u-cu-.018,(a-.35)*.05); base=mix(base,vec3(.62,.42,.18),smoothstep(.0068,.0058,length(q))); } }
    else if(pid==5){ if(front){ float ex=abs(p.x)-.108; vec2 q=vec2(ex,Y-1.300); float pk=max(abs(q.x)-.040,abs(q.y)-.044); float fl=max(abs(q.x)-.042,abs(q.y-.030-.012*(1.-abs(q.x)/.042)*-1.)-.016); seam(base,pk,.0014); stitch(base,thr,pk+.005,p.y+p.x,80.); seam(base,fl,.0014); stitch(base,thr,fl+.005,p.x,80.); base=mix(base,vec3(.62,.42,.18),smoothstep(.0068,.0058,length(q-vec2(0.,.024))));
        stitch(base,thr,Y-1.357,p.x,80.); seam(base,Y-1.362,.0014); }
      else { float y2=Y-1.352-.10*abs(p.x); seam(base,y2,.0014); stitch(base,thr,y2-.006,p.x,80.); float e=abs(p.x)-.070-.10*(1.35-Y); if(Y<1.35){ seam(base,e,.0014); stitch(base,thr,e-.006,p.y,80.); } }
      float hb=Y-1.062; seam(base,hb,.0016); stitch(base,thr,hb-.006,atan(p.x,p.z)*.16,80.); } }
  if(pid==7){ float twb=(p.y+p.x*.8)*1400.; base*=1.+.10*sin(twb)*clamp(1.4-fwidth(twb)*.8,0.,1.); base*=1.+.35*smoothstep(.55,.9,Y)*smoothstep(.95,.8,Y)*step(0.,n.z)*(fbm3(p*12.)); if(abs(n.x)>.6){ seam(base,p.z,.0014); stitch(base,thr,p.z-.006,p.y,70.);} if(front){ float e=Y-.985+.35*(abs(p.x)-.07); if(abs(p.x)>.07){ seam(base,e,.0014); stitch(base,thr,e+.006,p.x,80.);} } }
  if(pid==8){ float s=p.y-.052-.10*max(p.z,0.); if(abs(n.x)>.35){ float k=ln(s-.012*sin(p.z*34.),.0042)*step(-.03,p.z)*step(p.z,.075); base=mix(base,vec3(.78,.32,.04),k); } if(front&&p.y>.06&&abs(p.x*sx-.102)<.020){ base*=.78+.3*step(.45,fract((p.y+p.z)*62.)); } }
  if(pid==9){ base*=1.-.35*ln(p.y-.018,.0012); }
  `),
  tailor: wrap(`
  base*=.58;
  vec3 chalk=vec3(.10,.14,.34), blk=vec3(.03,.025,.03);
  if(pid==4||pid==6||pid==1){ base*=1.+weaveTex(p,210.)*.16; }
  if(pid==4){ if(isArm(p)){ float u=armU(p); float a=atan(n.z,n.y*.67+n.x*sx*.743); stitch(base,blk,(a-.7)*.045,u,34.); stitch(base,blk,u-.035,a*.06,34.); for(int i=0;i<4;i++){ float r=length(vec2(u-(.500-.016*float(i))*uArm.z,(a+1.9)*.045)); base=mix(base,vec3(.09,.05,.03),smoothstep(.0052,.0044,r)); } }
    else { if(front){ float ex=abs(p.x); float dt=ex-.086-.03*sin((Y-1.)*9.); seam(base,dt,.0011); stitch(base,blk,dt-.008,p.y,30.); float pk=max(abs(ex-.112)-.040,abs(Y-1.045)-.010); seam(base,pk,.0014);
        float cx=Y-1.300-.10*(p.x-.1); if(p.x>.075&&p.x<.150){ seam(base,cx,.0018); if(cx>0.&&cx<.030-.25*abs(p.x-.110)) base=vec3(.50,.02,.03); }
        for(int i=0;i<2;i++){ float r=length(vec2(p.x+.014,Y-1.100+.055*float(i))); base=mix(base,vec3(.09,.05,.03),smoothstep(.0085,.0075,r)); }
        vec2 c=vec2(p.x+.112,Y-1.225); float x1=ln((c.x+c.y)*.707,.0014)*step(max(abs(c.x),abs(c.y)),.020), x2=ln((c.x-c.y)*.707,.0014)*step(max(abs(c.x),abs(c.y)),.020); base=mix(base,chalk,max(x1,x2)*.8);
      } else { seam(base,p.x,.0014); stitch(base,blk,p.x-.010,p.y,30.); float e=abs(p.x)-.095+.30*max(Y-1.2,0.); stitch(base,blk,e,p.y,30.); float hh=Y-1.33; base=mix(base,chalk,ln(hh,.0013)*.55*step(.35,vn2(p.xy*60.))); } } }
  if(pid==5){ float e=vn2(vec2(p.y*30.,1.))*.0; stitch(base,blk,fract((abs(p.x)+p.y*.35)*26.)*.038-.019,p.y*1.,30.); }
  if(pid==6&&front){ float s=J1X(p); }
  if(pid==1){ base*=.93+.10*step(.5,fract(p.x*62.)); if(front) for(int i=0;i<5;i++){ float r=length(vec2(p.x,Y-1.02-.050*float(i))); base=mix(base,vec3(.35,.22,.08),smoothstep(.0068,.0058,r)); } }
  if(pid==3){ base*=.8+.35*step(.62,fract((p.x+p.y)*70.)); }
  if(pid==7){ base*=1.+.3*smoothstep(.1,.2,p.z); if(abs(p.y-.06)<.02) base*=1.-.4*ln(p.z-.075,.0014); }
  if(pid==9){ if(dot(n,vec3(.743*sx,.669,0.))>.35){ float u=dot(p-vec3((uArm.x+.44*uArm.z)*sx,uArm.y-.49*uArm.z,0.),vec3(.669*sx,-.743,0.)); float l=min(abs(p.z-.009),min(abs(p.z+.009),abs(p.z-.027))); if(u<.09&&u>.03) base*=1.-.35*(1.-smoothstep(.0008,.0018,l)); } }
  if(pid==0){ vec3 h=(p-uHead)/uHeadK; float c=vn3(h*60.); base*=1.-.04*c; float d=h.x-.018*sin(h.y*22.+.6)-.004; if(h.z<.02){ float s=ln(d,.0011); base*=1.-.7*s; float m=ln(fract(h.y*70.)-.5,.10)*step(abs(d),.0075); base=mix(base,blk,m); } }
  `.replace('float s=J1X(p);', 'float s=abs(p.x)-.092; stitch(base,blk,s,p.y,24.); base*=1.-.18*ln(s,.0022);')),
  dummy: wrap(`
  if(pid==0){ vec2 q=vec2(atan(p.x,p.z)*.075,p.y); vec2 u=q*340.; float f=clamp(1.3-max(fwidth(u.x),fwidth(u.y))*.9,0.,1.); base*=1.+.18*sin(u.x*3.14)*sin(u.y*3.14)*f; base*=.86+.30*fbm3(p*26.);
    vec3 h=(p-uHead)/uHeadK; seam(base,h.x,.0014); stitch(base,vec3(.05,.03,.02),h.x-.006,p.y,80.); float e=h.y-.012; if(h.z>0.){ seam(base,e,.0014); stitch(base,vec3(.05,.03,.02),e-.006,p.x,80.);
      // registration mark where a face should be
      vec2 c=vec2(h.x-.030,h.y+.030); float r=length(c); base=mix(base,vec3(.35,.02,.02),max(ln(r-.013,.0012),max(ln(c.x,.0009)*step(abs(c.y),.019),ln(c.y,.0009)*step(abs(c.x),.019)))*.9); } }
  if(pid==2||pid==4||pid==3){ base*=.85+.30*fbm3(p*7.); float st=fbm2(vec2(atan(p.x,p.z)*9.,p.y*1.3)); base*=.80+.40*st; }
  if(pid==2){ if(isArm(p)){ float u=armU(p); seam(base,u-.405*uArm.z,.0020); seam(base,u-.380*uArm.z,.0014); } else if(front){ seam(base,p.x-.028,.0018); for(int i=0;i<5;i++){ float r=length(vec2(p.x-.010,Y-1.02-.072*float(i))); base=mix(base,vec3(.02,.02,.018),smoothstep(.0110,.0098,r)); base*=1.-.5*ln(r-.0115,.0010);} float pk=max(abs(abs(p.x)-.110)-.045,abs(Y-1.02)-.016); seam(base,pk,.0016); } else { seam(base,p.x,.0016); float yk=Y-1.30-.05*cos(p.x*20.); seam(base,yk,.0018);} }
  if(pid==8){ base*=.65+.6*fbm3(vec3(p.x*30.,p.y*30.,p.z*160.)); float u=dot(p-vec3(uArm.x*sx,uArm.y,0.),vec3(.669*sx,-.743,0.)); base*=1.-.6*ln(fract((u-.49*uArm.z)*31.)*.032-.016,.0014)*step(.57*uArm.z,u); }
  `),
  mother: wrap(`
  if(pid==3){ float a=atan(p.x,p.z); float k=sin(a*60.)*sin(p.y*560.); float f=clamp(1.4-max(fwidth(p.y*560.),fwidth(a*60.))*.8,0.,1.); base*=1.+.20*k*f; base*=.85+.3*fbm3(p*9.); if(isArm(p)){ float u=armU(p); vec2 q=vec2(u-.245*uArm.z,atan(n.z,n.y*.67+n.x*sx*.743)*.045+.02); if(p.x>0.&&max(abs(q.x),abs(q.y))<.026){ base=vec3(.33,.20,.10); stitch(base,vec3(.8,.7,.5),max(abs(q.x),abs(q.y))-.021,q.x+q.y,90.); } } }
  if(pid==2){ vec2 q=vec2(p.x,p.y)*34.; vec2 g=fract(q)-.5; base=mix(base,vec3(.45,.10,.10),smoothstep(.16,.12,length(g))*.7); }
  `),
  baby: wrap(`
  if(pid==1||pid==2){ vec2 q=vec2(atan(p.x,p.z)*.10,p.y)*22.; vec2 id=floor(q), f=fract(q); float r=h21(id); vec3 a=vec3(.80,.47,.04), b=vec3(.86,.66,.28), c=vec3(.72,.24,.09), d=vec3(.23,.40,.50); base=r<.42?a:(r<.66?b:(r<.85?c:d)); if(r>.5){ base*=.85+.3*step(.5,fract((f.x+f.y)*4.)); } vec2 e=min(f,1.-f); float g=min(e.x,e.y); base*=mix(.55,1.,smoothstep(.0,.05,g)); float s=smoothstep(.022,.008,abs(g-.09))*step(fract((f.x+f.y)*9.),.6); base=mix(base,vec3(.95,.9,.78),s); }
  if(pid==4){ base*=.85+.3*step(.5,fract(armU(p)*90.)); }
  `),
  mannequin: wrap(`
  base=vec3(.50,.455,.375); spec=.04; base*=1.+weaveTex(p,170.)*.30; base*=.80+.34*fbm3(p*6.); vec3 rd=vec3(.40,.02,.03); vec3 h=(p-uHead)/uHeadK;
  if(p.y>uHead.y-.13){ seam(base,h.x,.0016); stitch(base,rd,h.x-.006,p.y,70.); if(h.z>0.) seam(base,h.y-.010,.0012); }
  else if(isArm(p)){ float u=armU(p); seam(base,u-.25*uArm.z,.0018); stitch(base,rd,u-.25*uArm.z-.007,atan(n.z,n.y)*.05,60.); seam(base,u-.46*uArm.z,.0018); }
  else { seam(base,p.x,.0018); if(front) stitch(base,rd,p.x-.008,p.y,40.); seam(base,Y-1.0,.0018); seam(base,Y-1.33,.0014); }
  `),
  crowd: wrap(`
  int tn=int(vMat.w+.5); vec3 T=tn==1?uTintA:tn==2?uTintB:uTintC;
  if(tn>0){ base=T; if(tn==1){ int k=int(uPat.x+.5); vec2 q=vec2(atan(p.x,p.z)*.17,p.y)*uPat.y; if(isArm(p)) q=vec2(armU(p),atan(n.z,n.y)*.05)*uPat.y;
      if(k==1){ vec2 g=fract(q); float a=step(.5,g.x)*.5+step(.5,g.y)*.5; base=mix(base,uTintB,a*.75); } else if(k==2){ base=mix(base,uTintB,step(.62,fract(q.y))); } else if(k==3){ base*=1.+.22*sin(q.x*12.)*sin(q.y*30.); } else if(k==4){ base=mix(base,uTintB,step(.86,fract(q.x*1.3))); }
      base*=.88+.24*fbm3(p*8.); if(front&&!isArm(p)){ seam(base,p.x-.006,.0016); for(int i=0;i<4;i++){ float r=length(vec2(p.x+.010,Y-1.0-.09*float(i))); base=mix(base,base*.35,smoothstep(.0095,.0085,r)); } float pk=max(abs(abs(p.x)-.105)-.038,abs(Y-1.03)-.010); seam(base,pk,.0016); } else if(!isArm(p)) seam(base,p.x,.0014); } }
  `),
};
PAINT.bale = PAINT.dummy; PAINT.cA = PAINT.cB = PAINT.cC = PAINT.cD = PAINT.cE = PAINT.crowd;
