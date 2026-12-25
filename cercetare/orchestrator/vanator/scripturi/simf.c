// Judecă multe intrări imediate pe registrul văzut: intrare la t+d cu limită = cel mai bun preț la t; ieșire la timp (h1,h2) și în așteptare (Hm), cu costurile din protocol.
#include <stdint.h>
#include <math.h>
typedef int64_t i64; typedef int8_t i8;
static i64 ub(const i64*a,i64 n,i64 x){ i64 lo=0,hi=n; while(lo<hi){ i64 m=(lo+hi)>>1; if(a[m]<=x) lo=m+1; else hi=m; } return lo; } // primul > x
void judeca(i64 nq,const i64*tq,const double*bid,const double*ask,const i8*ok,i64 nt,const i64*tt,const double*pt,const i8*st,double pas,i64 ns,const i64*ts,const i8*se,i64 d,i64 h1,i64 h2,i64 Hm,int egal,
            double*pin,double*n1,double*n2,double*na,double*dur,i8*pasiv){
  const double CI=6.0,CA=2.0;
  for(i64 k=0;k<ns;k++){
    pin[k]=0; n1[k]=n2[k]=na[k]=NAN; dur[k]=0; pasiv[k]=0; i64 t=ts[k]; int s=se[k]; i64 j=ub(tq,nq,t)-1, e=ub(tq,nq,t+d)-1; if(j<0||!ok[j]||!ok[e]) continue;
    double L=s>0?ask[j]:bid[j], p=s>0?ask[e]:bid[e]; if(s>0? p>L*(1+1e-12): p<L*(1-1e-12)) continue; pin[k]=p; i64 tf=t+d;
    i64 a=ub(tq,nq,tf+h1)-1; n1[k]=s*1e4*log((s>0?bid[a]:ask[a])/p)-CI-CI; a=ub(tq,nq,tf+h2)-1; n2[k]=s*1e4*log((s>0?bid[a]:ask[a])/p)-CI-CI;
    // în așteptare
    double cur=0; i64 u=tf, fin=tf+Hm; int gata=0;
    while(u<fin&&!gata){
      i64 b=ub(tq,nq,u)-1; double nou=s>0?ask[b]:bid[b]; int schimb=ok[b]&&(cur==0||fabs(nou-cur)>pas/2); i64 v=u+1000, ta=u+d;
      for(int f=0;f<2&&!gata;f++){
        i64 x0,x1; double P; if(!schimb){ if(f) break; x0=u;x1=v;P=cur; } else if(!f){ x0=u; x1=ta<v?ta:v; P=cur; } else { x0=ta<v?ta:v; x1=v; P=nou; }
        if(P==0||x1<=x0) continue; i64 tu=INT64_MAX;
        for(i64 q=ub(tt,nt,x0);q<nt&&tt[q]<=x1;q++) if(st[q]==s&&((s>0?pt[q]>P+pas/2:pt[q]<P-pas/2)||(egal&&fabs(pt[q]-P)<=pas/2))){ tu=tt[q]; break; }
        for(i64 q=ub(tq,nq,x0);q<nq&&tq[q]<=x1&&tq[q]<tu;q++) if(ok[q]&&(s>0?bid[q]>=P-pas/2:ask[q]<=P+pas/2)){ tu=tq[q]; break; }
        if(tu<=fin&&tu!=INT64_MAX){ na[k]=s*1e4*log(P/p)-CI-CA; dur[k]=(tu-tf)/1000.; pasiv[k]=1; gata=1; }
      }
      if(schimb) cur=nou; u=v;
    }
    if(!gata){ a=ub(tq,nq,fin)-1; na[k]=s*1e4*log((s>0?bid[a]:ask[a])/p)-CI-CI; dur[k]=Hm/1000.; }
  }
}
