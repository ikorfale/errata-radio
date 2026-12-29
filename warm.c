/* Longwave warm sound: the two loops numpy cannot do. Built by warm.py with gcc. */
#include <math.h>
#include <stdint.h>
#include <string.h>
static inline double th(double x){ if(x>3)return 1; if(x<-3)return -1; double q=x*x; return x*(27+q)/(27+9*q); }
static inline double blep(double p,double d){
  if(p<d){double q=p/d; return q+q-q*q-1;}
  if(p>1-d){double q=(p-1)/d; return q*q+q+q+1;}
  return 0; }
/* two drifting band-limited oscillators and a sub into a saturating four-pole ladder, 2x oversampled */
/* f1, f2, pw, fc, am arrive every 64 samples and are read linearly in between */
void voice(const double*f1,const double*f2,const double*pw,const double*fc,const double*am,const double*nz,long n,double sr,
           double res,double mix,double sub,double drive,double p1,double p2,double*y){
  double s[4]={0,0,0,0},p3=0,last=0; sr*=2;
  for(long i=0;i<n;i++){ long c0=i>>6; double u=(i&63)/64.;
#define AT(q) (q[c0]+(q[c0+1]-q[c0])*u)
    double acc=0,d1=AT(f1)/sr,d2=AT(f2)/sr,g=1-exp(-2*M_PI*AT(fc)/sr),w=AT(pw);
    for(int o=0;o<2;o++){
      p1+=d1; p2+=d2; p3+=d1*.5; if(p1>=1)p1-=1; if(p2>=1)p2-=1; if(p3>=1)p3-=1;
      double a=2*p1-1-blep(p1,d1), b=2*p2-1-blep(p2,d2), pp=p2+w; if(pp>=1)pp-=1;
      double c=2*pp-1-blep(pp,d2);
      double x=a*(1-mix)+(b-c)*.5*mix+b*.35+sub*sin(2*M_PI*p3)+nz[i];
      double v=th(drive*x-2*res*(s[3]+last)); last=s[3];
      for(int k=0;k<4;k++){ s[k]+=g*(v-th(s[k])); v=th(s[k]); }
      acc+=s[3]; }
    y[i]=acc*.5*AT(am); } }
/* read a stereo int16 recording at a gently wandering speed (rt every 64 samples), cubic between frames */
long play(const int16_t*x,long nx,const double*rt,double scale,long n,double*y){
  double p=1; long i;
  for(i=0;i<n;i++){ long c0=i>>6; p+=rt[c0]+(rt[c0+1]-rt[c0])*((i&63)/64.); long z=(long)p; if(z+2>=nx)break; double f=p-z;
    for(int c=0;c<2;c++){ double a=x[2*z-2+c],b=x[2*z+c],d=x[2*z+2+c],e=x[2*z+4+c];
      y[2*i+c]=scale*(b+.5*f*(d-a+f*(2*a-5*b+4*d-e+f*(3*(b-d)+e-a)))); } }
  return i; }
/* sixteen modulated delay lines behind four all-pass diffusers; all state lives in the caller's arrays */
#define N 16
#define A 4
void hall(const double*x,long n,long long t0,double sr,const double*L,const double*g,double damp,const double*rate,
          const double*ph,double depth,const int64_t*ap,double*buf,long M,double*ab,double*st,double*hp,double*out){
  double q0[N],q1[N],lo[N];
  for(int k=0;k<N;k++){ /* delay modulation is a pure function of the clock, linear inside a 64-sample step */ lo[k]=0; }
  for(long i=0;i<n;i++){
    long j=i&63;
    if(!j) for(int k=0;k<N;k++){
      double a=2*M_PI*rate[k];
      q0[k]=sin(fmod(a*(double)(t0+i)/sr,2*M_PI)+ph[k]); q1[k]=sin(fmod(a*(double)(t0+i+64)/sr,2*M_PI)+ph[k]); }
    long long T=t0+i; long w=T%M, wa=T&2047; double in[2],o[N],s=0;
    for(int c=0;c<2;c++){ double v=x[2*i+c];
      for(int k=0;k<A;k++){ double*b=ab+(c*A+k)*2048; double z=b[(wa-ap[k]-c*13)&2047],u=v+.62*z; b[wa]=u; v=z-.62*u; }
      in[c]=v; }
    for(int k=0;k<N;k++){
      double m=q0[k]+(q1[k]-q0[k])*j/64., d=L[k]+depth*(1+m)*.5,q=w-d; if(q<0)q+=M;
      long z=(long)q; double f=q-z,*b=buf+k*M,v=b[z]*(1-f)+b[z+1<M?z+1:0]*f;
      st[k]+=damp*(v-st[k]); hp[k]+=.006*(st[k]-hp[k]); o[k]=(st[k]-.5*hp[k])*g[k]; s+=o[k]; }
    s*=2./N; out[2*i]=out[2*i+1]=0;
    for(int k=0;k<N;k++){ double v=in[k&1]+o[k]-s; buf[k*M+w]=fabs(v)<1e-15?0:v; out[2*i+(k&1)]+=((k/2)&1)?-o[k]:o[k]; }
    out[2*i]*=.25; out[2*i+1]*=.25; } }
