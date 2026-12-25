// Intrare în așteptare la prețul P0 (dat), activă în (t+d, t+d+Te]; umplere strictă (tranzacție care trece prin preț, sau partea opusă ajunge la el); apoi ieșire în așteptare la cel mai bun preț al părții opuse, mutată la 1 s, cel mult Hm; altfel imediat.
#include <stdint.h>
#include <math.h>
typedef int64_t i64; typedef int8_t i8;
static i64 ub(const i64*a,i64 n,i64 x){ i64 lo=0,hi=n; while(lo<hi){ i64 m=(lo+hi)>>1; if(a[m]<=x) lo=m+1; else hi=m; } return lo; }
static i64 atinge(i64 nq,const i64*tq,const double*bid,const double*ask,const i8*ok,i64 nt,const i64*tt,const double*pt,const i8*st,double pas,i64 x0,i64 x1,int parte,double P,int egal){
  // parte: +1 = ordin de vânzare al nostru (îl ia cineva care cumpără), -1 = ordin de cumpărare al nostru
  i64 tu=INT64_MAX; for(i64 q=ub(tt,nt,x0);q<nt&&tt[q]<=x1;q++) if(st[q]==parte&&((parte>0?pt[q]>P+pas/2:pt[q]<P-pas/2)||(egal&&fabs(pt[q]-P)<=pas/2))){ tu=tt[q]; break; }
  for(i64 q=ub(tq,nq,x0);q<nq&&tq[q]<=x1&&tq[q]<tu;q++) if(ok[q]&&(parte>0?bid[q]>=P-pas/2:ask[q]<=P+pas/2)){ tu=tq[q]; break; }
  return tu; }
void pasiv(i64 nq,const i64*tq,const double*bid,const double*ask,const i8*ok,i64 nt,const i64*tt,const double*pt,const i8*st,double pas,i64 ns,const i64*ts,const i8*se,const double*P0,i64 d,i64 Te,i64 Hm,int egal,double*net,double*dur,i8*um,i64*tf_){
  for(i64 k=0;k<ns;k++){
    net[k]=0; dur[k]=0; um[k]=0; tf_[k]=0; i64 t=ts[k]; int s=se[k]; double P=P0[k]; i64 e=ub(tq,nq,t+d)-1; if(e<0||!ok[e]) continue; if(s>0? P>=ask[e]-pas/2: P<=bid[e]+pas/2){ um[k]=-1; continue; }
    i64 tf=atinge(nq,tq,bid,ask,ok,nt,tt,pt,st,pas,t+d,t+d+Te,-s,P,egal); if(tf>t+d+Te) continue; um[k]=1; tf_[k]=tf;
    double cur=0; i64 u=tf, fin=tf+Hm; int gata=0;
    while(u<fin&&!gata){ i64 b=ub(tq,nq,u)-1; double nou=s>0?ask[b]:bid[b]; int schimb=ok[b]&&(cur==0||fabs(nou-cur)>pas/2); i64 v=u+1000, ta=u+d;
      for(int f=0;f<2&&!gata;f++){ i64 x0,x1; double Q; if(!schimb){ if(f) break; x0=u;x1=v;Q=cur; } else if(!f){ x0=u; x1=ta<v?ta:v; Q=cur; } else { x0=ta<v?ta:v; x1=v; Q=nou; }
        if(Q==0||x1<=x0) continue; i64 tu=atinge(nq,tq,bid,ask,ok,nt,tt,pt,st,pas,x0,x1,s,Q,egal); if(tu<=fin){ net[k]=s*1e4*log(Q/P)-4; dur[k]=(tu-tf)/1000.; um[k]=2; gata=1; } }
      if(schimb) cur=nou; u=v; }
    if(!gata){ i64 a=ub(tq,nq,fin)-1; net[k]=s*1e4*log((s>0?bid[a]:ask[a])/P)-2-6; dur[k]=Hm/1000.; }
  }
}
