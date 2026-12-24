// Același motor ca repro.py, în C, pentru mii de rulări: permutări ale finanțării și liste aleatorii de piețe.
#include <math.h>
#include <stdlib.h>
#include <string.h>
typedef struct { double v; int i; } P;
static int cr(const void*a,const void*b){ double x=((P*)a)->v,y=((P*)b)->v; if(x<y) return -1; if(x>y) return 1; return ((P*)a)->i-((P*)b)->i; }
static double mediana(double*x,int n,P*t){ for(int k=0;k<n;k++){t[k].v=x[k];t[k].i=k;} qsort(t,n,sizeof(P),cr); return n&1? t[n/2].v : .5*(t[n/2-1].v+t[n/2].v); }
// el: eligibil (uint8 T x S); vm: volum pentru rang; prio: daca nu e NULL, se iau primele nmax[d] dupa prio dintre cele eligibile; perm: permutare fixa a semnalului sau NULL
void ruleaza(int d0,int d1,int S,int btc,int topn,int iesire,const int*nmax,const double*prio,const int*perm,double plafon,double banda,double norma,double stres,int deriva,
  const unsigned char*el,const unsigned char*viu,const double*vm,const double*vz,const double*beta,const double*sem,const double*rz,const unsigned char*moare,const double*cost,const double*fin,double*out,double*Hout){
  double*pos=calloc(S,8),*W=calloc(S,8),*nou=calloc(S,8),*r=malloc(8*S),*v=malloc(8*S),*lo=malloc(8*S),*sh=malloc(8*S),*w=malloc(8*S); P*t=malloc(sizeof(P)*S),*q=malloc(sizeof(P)*S); int*u=malloc(4*S); char*in=calloc(S,1),*in2=calloc(S,1); double hp=0;
  for(int d=d0;d<d1;d++){ size_t z=(size_t)d*S; int m=0; memset(in2,0,S);
    if(prio){ for(int i=0;i<S;i++) if(el[z+i]){t[m].v=prio[i];t[m].i=i;m++;} qsort(t,m,sizeof(P),cr); int k=nmax[d]<m?nmax[d]:m; for(int j=0;j<k;j++) in2[t[j].i]=1; }
    else { for(int i=0;i<S;i++) if(el[z+i]){t[m].v=-vm[z+i];t[m].i=i;m++;} qsort(t,m,sizeof(P),cr); for(int j=0;j<m;j++){ if(j<topn) in2[t[j].i]=1; else if(j<iesire && in[t[j].i]) in2[t[j].i]=1; } }
    memcpy(in,in2,S); int n=0; for(int i=0;i<S;i++) if(in[i]) u[n++]=i; memset(W,0,8*S); if(n<10) n=0;
    if(n){ for(int j=0;j<n;j++){ int i=u[j],k=i; if(perm){ k=perm[i]; while(!in[k]) k=perm[k]; } q[j].v=sem[z+k]; q[j].i=j; } qsort(q,n,sizeof(P),cr);
      for(int a=0;a<n;){ int b=a; while(b<n&&q[b].v==q[a].v) b++; double m2=.5*(a+1+b); for(int c=a;c<b;c++) r[q[c].i]=m2-(n+1)/2.0; a=b; }
      for(int j=0;j<n;j++) v[j]=vz[z+u[j]]; double me=mediana(v,n,t); double sl=0,ss=0; for(int j=0;j<n;j++){ double x=v[j]; if(x<.5*me)x=.5*me; if(x>3*me)x=3*me; w[j]=-r[j]/x; lo[j]=w[j]>0?w[j]:0; sh[j]=w[j]<0?-w[j]:0; sl+=lo[j]; ss+=sh[j]; }
      if(sl<1e-12)sl=1e-12; if(ss<1e-12)ss=1e-12; for(int j=0;j<n;j++){lo[j]/=sl;sh[j]/=ss;}
      for(int it=0;it<50;it++){ double bl=0,bs=0; for(int j=0;j<n;j++){bl+=lo[j]*beta[z+u[j]];bs+=sh[j]*beta[z+u[j]];} double a=bs/(bl+bs),b=bl/(bl+bs); int ok=1; for(int j=0;j<n;j++){ double x=a*lo[j],y=b*sh[j]; if(x>plafon+1e-12||y>plafon+1e-12) ok=0; w[j]=(x<plafon?x:plafon)-(y<plafon?y:plafon); }
        if(ok) break; sl=ss=0; for(int j=0;j<n;j++){lo[j]=w[j]>0?w[j]:0;sh[j]=w[j]<0?-w[j]:0;sl+=lo[j];ss+=sh[j];} for(int j=0;j<n;j++){lo[j]/=sl;sh[j]/=ss;} }
      for(int j=0;j<n;j++) W[u[j]]=w[j]; }
    double g=0,co=0,f=0,rot=0,ex=0,rb=0,lung=0; for(int i=0;i<S;i++){ double x=0; if(n&&in[i]&&viu[z+i]) x=fabs(W[i]-pos[i])>banda/n?W[i]:pos[i]; nou[i]=x; if(x!=0&&isfinite(beta[z+i])) rb+=x*beta[z+i]; }
    double hn=fabs(rb)>.01?-rb:0; for(int i=0;i<S;i++){ double tr=fabs(nou[i]-pos[i]); if(i==btc) tr=fabs(nou[i]+hn-pos[i]-hp); double x=nou[i]+(i==btc?hn:0); co+=tr*cost[z+i]*stres; rot+=tr; g+=x*rz[z+i]; f-=x*fin[z+i]; if(Hout) Hout[z+i]=x; ex+=fabs(nou[i]); if(nou[i]>0)lung+=nou[i]; }
    for(int i=0;i<S;i++){ pos[i]=deriva?nou[i]*(1+rz[z+i]):nou[i]; if(moare[z+i]&&pos[i]!=0){ co+=fabs(pos[i])*cost[z+i]*stres; pos[i]=0; } } hp=deriva?hn*(1+rz[z+btc]):hn;
    double*o=out+(size_t)(d-d0)*7; o[0]=g/norma;o[1]=co/norma;o[2]=f/norma;o[3]=ex+fabs(hn);o[4]=rot;o[5]=n;o[6]=lung; }
  free(pos);free(W);free(nou);free(r);free(v);free(lo);free(sh);free(w);free(t);free(q);free(u);free(in);free(in2); }
