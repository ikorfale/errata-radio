#version 330
uniform sampler2D paper,land,letters;
uniform vec2 size,orb;
uniform vec3 top,low,water,light;
uniform float t,night,rain,phase,polar,music,drift;
uniform vec3 taps[40];
uniform int count;
out vec4 frag;
float sq(float x){return x*x;}
float bell(float x){return exp(-x*x);}
float noise(vec2 p){return textureLod(paper,p,0.).r;}
void main(){
 vec2 uv=gl_FragCoord.xy/size;
 vec2 p=uv*vec2(1280,720)+drift*vec2(3.*sin(t*.04209734),1.5*sin(t*.060946898));
 float x=p.x,y=p.y,h=430.-y;
 float day=1.-night;
 float dusk=clamp((light.r-light.b)*2.,0.,1.)*day;
 vec2 q=p-orb;
 float r=length(q);
 float glow=exp(-r*.0035);
 float sweep=sin(t*.309761036),face=cos(t*.309761036);
 float power=(.7+.3*music)*(.7+.6*pow(.5+.5*face,8.));
 vec3 gold=vec3(1,.65,.28);
 vec3 c;
 if(h>0.){
   float a=clamp(h/440.,0.,1.);
   c=mix(low,top,pow(a,.72));
   c+=light*glow*(.17+.35*dusk);
   vec2 v=vec2(x,y*2.1+80.*a);
   vec4 m=textureLod(paper,v*.00054-vec2(t*.001,0),0.);
   float wisps=noise(v*.0018-vec2(t*.0022,0));
   float f=m.r*.74+wisps*.26;
   if(night>.01){
     vec4 s=textureLod(paper,p/1024.,0.);
     c+=night*smoothstep(.04,.45,a)*(vec3(.83,.89,1)*s.b*(.7+s.g)+
        vec3(.14,.11,.2)*bell((x-520.+y*.89)/138.)*f*s.r);
     float z=x*.0028+t*.025132741;
     float base=235.+70.*sin(z)+18.*sin(z*3.2)+50.*m.g;
     float curtain=textureLod(paper,vec2(x*.0012+t*.0009,base*.0006-y*.000085),0.).g;
     c+=polar*(.8+.3*music)*mix(vec3(.18,.85,.63),vec3(.38,.24,.68),smoothstep(0.,180.,base-y))
       *(sq(curtain)+.11*curtain)*smoothstep(-8.,35.,base-y)*exp(-abs(base-y)*.007);
   }
   float radius=mix(32.,24.,night);
   float disc=1.-smoothstep(radius-1.,radius+1.,r);
   float moon=smoothstep(-.035,.035,sin(phase)*q.x/radius-cos(phase)*sqrt(max(0.,1.-sq(r/radius))));
   float lit=mix(1.,moon,night);
   c=min(c,vec3(.99,.934,.85));
   c+=light*(.21*exp(-r/65.)+.38*exp(-r/28.))*mix(1.,.5-.5*cos(phase),night);
   c=mix(c,mix(c*.92,vec3(1.45,1.29,1.02),lit),disc);
   float edge=.53+.18*exp(-r/86.)-.13*rain+.045*sin(y*.053);
   float cloud=smoothstep(edge-.09,edge+.14,f)*smoothstep(0.,.14,a);
   vec3 shade=mix(top*.68+low*.21,low,.64*(1.-a));
   vec3 rim=mix(vec3(1,.995,.93),vec3(1,.52,.32),dusk);
   rim=mix(rim,low*1.19,night);
   float lighting=clamp(.43+(m.g-.5)*1.35+(edge-f)*2.4+glow*.6,0.,1.);
   c=mix(c,mix(shade,rim,lighting)+light*glow*.15,cloud*(.92-.32*disc*day));
   // compressed streaks of sea fog
   float fog=noise(vec2(x*.00044-t*.0006,y*.006));
   c=mix(c,low+light*glow*.21,.42*fog*bell(h/91.));
   for(int i=0;i<3;i++){
     float j=float(i);
     float ridge=(16.+85.*noise(vec2(x*.00053,j*.24)) - 12.*j)*
        (1.-smoothstep(50.,550.-j*105.,x)+smoothstep(600.+80.*j,1240.,x));
     c=mix(c,mix(low,water,.45+j*.17),smoothstep(h,h+1.,ridge)*(.39+.19*j));
   }
 }else{
   float d=-h/290.;
   float scale=1./(.26+d);
   vec2 w=vec2((x-640.)*.00069*scale,1.24*scale);
   float swell=textureLod(paper,w*.35+vec2(.002,-.004)*t,0.).g;
   w.y+=swell*.056;
   float lod=max(0.,log2(1.12*scale*scale));
   float n=textureLod(paper,w+vec2(t*.003,t*.005),lod).r;
   float b=textureLod(paper,w*2.43-vec2(t*.005,t*.007),lod+.55).r;
   float slope=(n-.5)*.73+(b-.5)*.48+(swell-.5)*.52;
   float mirror=smoothstep(-.21,.34,slope);
   c=mix(water*(.84-.48*d),low+light*glow*.18,mirror*(.74-.34*d)+.14*(1.-d));
   c+=polar*vec3(.05,.19,.16)*mirror*bell((x-540.)/337.);
   float path=bell((q.x+95.*slope)/(47.+134.*d));
   float spark=smoothstep(.13,.35,slope+.11*(b-.5));
   c+=light*path*(.13+spark*1.02)*(.9+.16*music)*mix(1.,.5-.5*cos(phase),night);
   float shore=bell((y-459.-(x-725.)*.08+20.*slope)/8.)*smoothstep(610.,850.,x);
   c+=shore*(.12+.5*day)*smoothstep(.33,.67,b);
   c*=1.-.38*bell((x-982.)/135.)*exp(-d*3.);
   c+=gold*power*bell((x-960.+slope*100.)/(14.+d*61.))*(.08+spark)*(.3+night)*exp(-d*1.8);
   for(int i=0;i<count;i++){
     vec3 hit=taps[i];
     vec2 off=p-hit.xy;
     if(abs(off.y)>hit.z*9.+64. || abs(off.x)>hit.z*36.+64.)continue;
     float age=hit.z;
     float dist=length(off*vec2(1,4.4))+slope*3.;
     float wave=dist-age*(17.+.07*(hit.y-430.));
     float fade=smoothstep(0.,.24,age)*sq(1.-age*.1);
     c+=gold*fade*((bell(wave/3.)+.54*bell((wave+14.)/3.))*(.61+mirror)+
       (1.5*exp(-length(off)/10.)+2.*bell(length(off)/3.))*exp(-age*.65));
   }
 }
 if(rain>.001){
   vec2 drops=vec2(x+.19*y,y*.081-t*24.064);
   c+=rain*.18*textureLod(paper,drops/1024.,0.).b;
 }
 // Carry the caption shading in the spare half-float channel.
 float shadeFactor=1.-.18*dot(uv-.5,uv-.5)-.63*smoothstep(.77,.98,uv.y)-.38*bell(uv.y/.18)*(1.-.96*bell((uv.x-.48)/.23))-.34*bell(uv.x/.29)*bell((uv.y-.16)/.17)-.17*bell((1.-uv.x)/.32)*bell(uv.y/.13);
 frag=vec4(c,shadeFactor);
}
