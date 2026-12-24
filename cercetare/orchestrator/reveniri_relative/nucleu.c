// Nucleul rapid: praguri cu memorie, acoperire cu banda, castig pe unitati, perechi. gcc -O3 -march=native -shared -fPIC nucleu.c -o nucleu.so -lm
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
// dir=-1: impotriva abaterii; +1: in sensul ei. poz[t]=pozitia hotarata la inchiderea barei t (executata la deschiderea t+1).
void prag(int T,int N,const double*z,const uint8_t*cond,const uint8_t*elig,double zin,double zout,int maxh,int maxpos,int cross,int dir,int8_t*poz){
  int*age=calloc(N,sizeof(int)); int8_t*p=calloc(N,1); int*c=malloc(N*sizeof(int));
  for(int t=0;t<T;t++){ const double*a=z+(long)t*N; const double*b=t?a-N:NULL; const uint8_t*k=cond+(long)t*N,*e=elig+(long)t*N; int n=0,m=0;
    for(int i=0;i<N;i++) if(p[i]){ age[i]++; int o=0; if(!e[i])o=1; else if(maxh>0&&age[i]>=maxh)o=1; else if(zout>-90&&isfinite(a[i])&&dir*p[i]*a[i]<=zout)o=1; if(o){p[i]=0;age[i]=0;} else n++; }
    for(int i=0;i<N;i++) if(!p[i]&&k[i]&&e[i]&&isfinite(a[i])&&fabs(a[i])>=zin&&(!cross||(b&&isfinite(b[i])&&fabs(b[i])<zin))) c[m++]=i;
    while(m>0&&n<maxpos){ int j=0; for(int q=1;q<m;q++) if(fabs(a[c[q]])>fabs(a[c[j]])) j=q; int i=c[j]; p[i]=(int8_t)((a[i]>0?1:-1)*dir); age[i]=0; n++; c[j]=c[--m]; }
    memcpy(poz+(long)t*N,p,N); }
  free(age);free(p);free(c);}
// h[t,2] = acoperirea pe BTC si ETH; se schimba numai cand abaterea fata de tinta trece de banda, sau cand nu mai e nicio pozitie
void acop(int T,int N,const double*w,const double*beta,double banda,double*h){ double cur[2]={0,0};
  for(int t=0;t<T;t++){ const double*a=w+(long)t*N,*b=beta+(long)t*N*2; double x[2]={0,0}; int act=0;
    for(int i=0;i<N;i++) if(a[i]!=0){ act=1; for(int k=0;k<2;k++) if(isfinite(b[2*i+k])) x[k]+=a[i]*b[2*i+k]; }
    for(int k=0;k<2;k++){ double g=-x[k]; if(!act) cur[k]=0; else if(fabs(g-cur[k])>banda) cur[k]=g; h[(long)t*2+k]=cur[k]; } } }
// castig pe unitati: ponderea hotarata la inchiderea t se executa la deschiderea t+1+d. Bara t = de la O[t] la O[t+1]; ultima se inchide la C.
// ci, ca [T*M] = costul imediat si al ordinului care asteapta, la ora deciziei; fr[T*M] = finantarea reala platita la ora t (NULL sau NaN: se ia presupunerea fin, numai pe LONG)
// out[t*7]: brut, cost imediat, cost asteptare, finantare(<0), rotatie, expunere bruta, expunere neta ; pm[M*4]: brut LONG, brut SHORT, rotatie, intrari
void castig(int T,int M,const double*W,const double*O,const double*C,const double*ci,const double*ca,const double*fr,int d,double fin,double*out,double*pm){
  double*u=calloc(M,8),*m=calloc(M,8),*wc=calloc(M,8); memset(out,0,sizeof(double)*T*7); memset(pm,0,sizeof(double)*M*4);
  for(int t=0;t<T;t++){ const double*o=O+(long)t*M; double*r=out+(long)t*7,*rp=t?r-7:r; const double*w=t-1-d>=0?W+(long)(t-1-d)*M:NULL; const double*cat=ca+(long)(t-1-d>=0?t-1-d:0)*M,*cit=ci+(long)(t-1-d>=0?t-1-d:0)*M,*ft=fr?fr+(long)t*M:NULL;
    for(int i=0;i<M;i++){ double P=o[i]; if(!isfinite(P)||P<=0) { if(u[i]!=0) {r[5]+=fabs(u[i]*m[i]); r[6]+=u[i]*m[i]; if(u[i]>0&&!(ft&&isfinite(ft[i]))) r[3]-=u[i]*m[i]*fin;} continue; }
      if(u[i]!=0){ double g=u[i]*(P-m[i]); rp[0]+=g; pm[i*4+(u[i]>0?0:1)]+=g; } m[i]=P;
      if(u[i]!=0&&ft&&isfinite(ft[i])) rp[3]-=u[i]*P*ft[i];                       // finantarea reala: plateste cine tine pozitia in clipa decontarii (rata>0: LONG plateste, SHORT incaseaza)
      double x=w?w[i]:0; if(x!=wc[i]){ double un=x/P,tr=fabs(un-u[i])*P; r[1]+=tr*cit[i]; r[2]+=tr*cat[i]; r[4]+=tr; pm[i*4+2]+=tr; if(x!=0&&(wc[i]==0||x*wc[i]<0)) pm[i*4+3]+=1; u[i]=un; wc[i]=x; }
      if(u[i]!=0){ double v=u[i]*P; r[5]+=fabs(v); r[6]+=v; if(v>0&&!(ft&&isfinite(ft[i]))) r[3]-=v*fin; } } }
  for(int i=0;i<M;i++) if(u[i]!=0){ double P=C[(long)(T-1)*M+i]; if(isfinite(P)&&P>0){ double g=u[i]*(P-m[i]); out[(long)(T-1)*7]+=g; pm[i*4+(u[i]>0?0:1)]+=g; } }
  free(u);free(m);free(wc);}
// o pereche: z = (x - media)/abaterea pe L ore; intrare la trecerea pragului, iesire, abandon; cond = voie de intrare. poz>0: LONG a, SHORT b
void pereche(int T,const double*x,int L,double zin,double zout,double zab,int maxh,const uint8_t*cond,int8_t*poz,double*zz){
  double s=0,q=0; int n=0,age=0,p=0; double zp=NAN; int start=0; double x0=0; 
  for(int t=0;t<T;t++){ poz[t]=0; if(zz)zz[t]=NAN; if(!isfinite(x[t])){ s=q=0;n=0;start=t+1;p=0;zp=NAN; continue; } if(n==0) x0=x[t]; double v=x[t]-x0; s+=v;q+=v*v;n++; if(n>L){ double y=x[t-L]-x0; s-=y;q-=y*y;n=L; }
    double z=NAN; if(n==L){ double md=s/L,var=q/L-md*md; if(var>1e-12) z=(v-md)/sqrt(var); }
    if(p){ age++; if(!isfinite(z)||age>=maxh||fabs(z)>=zab||-p*z<=zout) p=0; }
    if(!p&&cond[t]&&isfinite(z)&&isfinite(zp)&&fabs(z)>=zin&&fabs(z)<zab&&fabs(zp)<zin){ p=z>0?-1:1; age=0; }
    poz[t]=p; zp=z; if(zz)zz[t]=z; } (void)start; }
