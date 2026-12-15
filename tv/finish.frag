#version 330
uniform sampler2D base;
uniform sampler2D paper,land,letters;
uniform vec2 size,orb;
uniform vec3 top,low,water,light;
uniform float t,night,rain,phase,polar,music,drift;
out vec4 frag;
float sq(float x){return x*x;}
float bell(float x){return exp(-x*x);}
void main(){
 vec2 uv=gl_FragCoord.xy/size;
 vec2 p=uv*vec2(1280,720)+drift*vec2(3.*sin(t*.04209734),1.5*sin(t*.060946898));
 float x=p.x,y=p.y,h=430.-y;
 float day=1.-night;
 float dusk=clamp((light.r-light.b)*2.,0.,1.)*day;
 float sweep=sin(t*.309761036),face=cos(t*.309761036);
 float power=(.7+.3*music)*(.7+.6*pow(.5+.5*face,8.));
 vec3 gold=vec3(1,.65,.28);
 vec4 background=textureLod(base,uv,0.);
 vec3 c=background.rgb;
 vec4 cliff=textureLod(land,p/vec2(1280,720),0.);
 vec3 stone=cliff.rgb*(.14+.84*day-.31*dusk)+top*.085;
 if(cliff.r>.95 && cliff.b<.46)stone+=gold*.76;
 c=mix(c,stone,cliff.a);
 vec2 l=p-vec2(960,262);
 float reach=max(0.,l.x*sweep);
 float beam=bell((l.y-reach*(.11*face+.034))/(3.+reach*.105))*smoothstep(0.,15.,reach)*exp(-abs(l.x)/370.)*abs(sweep);
 c+=gold*power*((.19+.51*night)*beam+1.73*exp(-length(l)/11.)+.29*exp(-length(l)/46.));
 c=min(c,vec3(.84))+.16*(1.-exp(-max(c-.84,vec3(0))*6.25));
 c*=background.a;
 c+= (textureLod(paper,gl_FragCoord.xy/1024.,0.).a-.5)*.009;
 vec4 label=textureLod(letters,uv,0.);
 frag=vec4(mix(c,label.rgb,label.a),1.);
}
