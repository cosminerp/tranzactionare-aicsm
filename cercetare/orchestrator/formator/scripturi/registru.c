// Reconstruiește registrul din evenimentele de ordine. Ieșire: starea la sfârșitul fiecărei milisecunde în care s-a schimbat cel mai bun preț sau adâncimea cu peste 10%.
// ev: fel 0=P (așezat), 1=U (mutat / micșorat), 2=C (anulat). parte 0=B,1=S. id = întreg pe 48 biți. Prețuri în pași față de p0; nivelurile în afara [0,NP) se ignoră.
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
typedef int64_t i64; typedef int32_t i32; typedef int8_t i8; typedef uint64_t u64;
typedef struct { u64 k; i32 p; i8 s; double q; i64 t; } Slot;
static Slot*H; static u64 MASK;
static inline u64 amesteca(u64 x){ x^=x>>31; x*=0x9E3779B97F4A7C15ULL; x^=x>>29; return x; }
static Slot* cauta(u64 k,int pune){ u64 h=amesteca(k)&MASK; for(;;){ if(H[h].k==k) return H+h; if(H[h].k==0){ if(!pune) return 0; H[h].k=k; H[h].q=0; return H+h; } h=(h+1)&MASK; } }
// întoarce numărul de rânduri scrise
i64 registru(i64 n,const i64*t,const i8*fel,const i8*pa,const i32*p,const double*q,const u64*id,const i32*pv,const double*qv,int NP,double tick,double p0,
             const double*benzi /*3 lățimi, pb*/, i64*ot,i32*obb,i32*oba,float*oqb,float*oqa,float*od /*6: B1,B2,B3,A1,A2,A3 USD*/,i64 nmax,i64*stat){
  u64 cap=1; while(cap<(u64)(n*2+16)) cap<<=1; MASK=cap-1; H=calloc(cap,sizeof(Slot)); double*L[2]={calloc(NP,8),calloc(NP,8)}; int bb=-1,ba=NP; i64 w=0; i32 ubb=-2,uba=-2; float ud[6]={0}; i64 incr=0,necunosc=0;
  for(i64 j=0;j<n;j++){
    int s=pa[j]; Slot*o=cauta(id[j]+1,fel[j]!=2);
    #define SCADE(S_,P_,Q_) { if((P_)>=0&&(P_)<NP){ L[S_][P_]-=(Q_); if(L[S_][P_]<1e-9) L[S_][P_]=0; if(L[S_][P_]==0){ if((S_)==0&&(P_)==bb){ while(bb>=0&&L[0][bb]==0) bb--; } if((S_)==1&&(P_)==ba){ while(ba<NP&&L[1][ba]==0) ba++; } } } }
    #define ADUNA(S_,P_,Q_) { if((P_)>=0&&(P_)<NP&&(Q_)>0){ L[S_][P_]+=(Q_); if((S_)==0&&(P_)>bb) bb=(P_); if((S_)==1&&(P_)<ba) ba=(P_); } }
    if(fel[j]==2){ if(o&&o->q>0){ SCADE(o->s,o->p,o->q); o->q=0; } else necunosc++; }
    else { if(o->q>0) SCADE(o->s,o->p,o->q); o->p=p[j]; o->s=s; o->q=q[j]; o->t=t[j]; ADUNA(s,p[j],q[j]); }
    if(j+1<n && t[j+1]==t[j]) continue;
    if(bb>=ba){ incr++; }
    int sch=bb!=ubb||ba!=uba; float d[6]; int cere=sch; 
    if(bb>=0&&ba<NP&&bb<ba){ double mb=p0+bb*tick,ma=p0+ba*tick; for(int b=0;b<3;b++){ double x=0; int lo=bb-(int)(mb*benzi[b]*1e-4/tick); if(lo<0) lo=0; for(int k=bb;k>=lo;k--) x+=L[0][k]*(p0+k*tick); d[b]=x; x=0; int hi=ba+(int)(ma*benzi[b]*1e-4/tick); if(hi>=NP) hi=NP-1; for(int k=ba;k<=hi;k++) x+=L[1][k]*(p0+k*tick); d[3+b]=x; }
      if(!cere) for(int b=0;b<6;b++) if(fabsf(d[b]-ud[b])>.1f*ud[b]+1) { cere=1; break; } } else memset(d,0,sizeof d);
    if(cere && w<nmax){ ot[w]=t[j]; obb[w]=bb; oba[w]=ba; oqb[w]=bb>=0?L[0][bb]:0; oqa[w]=ba<NP?L[1][ba]:0; memcpy(od+6*w,d,sizeof d); w++; ubb=bb; uba=ba; memcpy(ud,d,sizeof d); }
  }
  stat[0]=incr; stat[1]=necunosc; free(H); free(L[0]); free(L[1]); return w;
}
