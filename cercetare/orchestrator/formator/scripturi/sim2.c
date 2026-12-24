// Simulatorul pe evenimente: ordinul se recalculează la începutul minutului (Binance) și, dacă ev_ref=1, după fiecare tranzacție publică (marcajul Kraken la milisecundă).
// Un singur mesaj în zbor pe fiecare parte; activ după latență; la confirmare se recalculează cu ce știm atunci. Cu ev_ref=0 e varianta „o dată pe minut”.
#include <stdint.h>
#include <math.h>
#include <string.h>
#include <stdlib.h>
typedef int64_t i64; typedef int32_t i32; typedef int8_t i8;
#define INFP 2000000000
typedef struct { int viu; i64 P; double rem; i64 tpl; } Ord;
typedef struct { int are; i64 ta; i64 P; double q; double umplut; } Zbor;           // P<0 = anulare
typedef struct {
  double Q, cap, Gmax, Nmax, fm, ft, slip, k_inc, k_net, A1, A2, prag_arb, part, Hon, cost_h, min_usd, tol, dpeg, tpeg, soc_ev;
  i32 lat_ms, strict, jumatate, arb, acoperire, ev_noi, NM, N0, N1, NZ, ev_ref, pauza_ms, doar_inchide, x1; } Par;
typedef struct { i32 m; i8 sens, fel, imb, x; i32 minut, x2; i64 t; double p, q, F, w; } Fil;
static inline double lim(double x,double a){ return x>a?a:(x<-a?-a:x); }
static const double GREUT[60]={.3,.3,.3,.3,.3,.65,.65,.65,.65,.65,.65,.65,.65,.65,.65,.85,.85,.85,.85,.85,.85,.85,.85,.85,.85,.85,.85,.85,.85,.85,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95,.95};
typedef struct { const i64*et,*epl; const i32*ep,*ep0,*ms; const float*eq,*w,*hs,*beta; const i8*ef,*on,*soc; const double*em,*F,*V,*lo,*hi,*rata,*adv; double tick; int ne; } Pia;
typedef struct { Ord o[2]; Zbor z[2]; i64 mut[2]; double pos,cash,tdes,eq0,rz,f; i64 uB,uS,tB,tS; i32 zi; int desch,plinL,plinS; double nu,ww,adv; } Sta;
// post-only: la clipa ta există un ordin al părții opuse, executat mai târziu, pe care l-am fi atins?
static int trece(const Pia*p,int e,i64 ta,int s,i64 P){ int n=0; int cere=s==0?1:0; for(;e<p->ne && p->et[e]<ta+900000 && n<200;e++){ if(p->et[e]<=ta||p->ef[e]!=cere) continue; n++; if(p->epl[e]<=ta && (s==0? p->ep[e]<=P : p->ep[e]>=P)) return 1; } return 0; }
// ținta pentru partea s (0 cumpărare, 1 vânzare) la ora t; întoarce 0 dacă nu vrem ordin
static int tinta(const Par*c,const Pia*p,Sta*S,int s,i64 t,i64*P,double*q){
  double f=S->f, ww=S->ww; if(!(f>0)||!(ww>0)) return 0; double pu=S->pos*f, u=lim(pu/c->cap,1), sh=(c->k_inc*u+c->k_net*S->nu)*ww, v=S->pos!=0?(t-S->tdes)/60000.0:0, Q; int des=S->desch && S->rz<c->part*S->adv;
  if(s==0){ double b=f*(1-(ww+sh)*1e-4); if(pu<0 && v>=c->A1 && b<f) b=f; if(pu>=0) Q=des&&!S->plinL? fmin(c->Q,c->cap-pu):0; else Q=des&&!S->plinL&&!c->doar_inchide? fmax(c->Q,-pu):-pu;
    if(c->dpeg>0 && pu>=0 && S->uS>0 && t-S->tS<=c->tpeg*1000){ double g=S->uS*p->tick*(1-c->dpeg*1e-4); if(b>g) b=g; }
    if(Q<c->min_usd && !(pu<0)) return 0; if(!(Q>0)) return 0; *P=(i64)floor(b/p->tick+1e-6); if(t-S->tB<=60000 && *P>=S->uB) return 0; }
  else { double a=f*(1+(ww-sh)*1e-4); if(pu>0 && v>=c->A1 && a>f) a=f; if(pu<=0) Q=des&&!S->plinS? fmin(c->Q,c->cap+pu):0; else Q=des&&!S->plinS&&!c->doar_inchide? fmax(c->Q,pu):pu;
    if(c->dpeg>0 && pu<=0 && S->uB<INFP && t-S->tB<=c->tpeg*1000){ double g=S->uB*p->tick*(1+c->dpeg*1e-4); if(a<g) a=g; }
    if(Q<c->min_usd && !(pu>0)) return 0; if(!(Q>0)) return 0; *P=(i64)ceil(a/p->tick-1e-6); if(t-S->tS<=60000 && *P<=S->uS) return 0; }
  *q=Q/f; return 1; }
static void decide(const Par*c,const Pia*p,Sta*S,int s,i64 t,int la_minut){
  if(S->z[s].are) return; if(!la_minut && t-S->mut[s]<c->pauza_ms) return; Ord*o=&S->o[s]; i64 P; double q; int v=tinta(c,p,S,s,t,&P,&q);
  if(!v){ if(o->viu){ S->z[s]=(Zbor){1,t+c->lat_ms,-1,0,0}; S->mut[s]=t; } return; }
  if(o->viu){ double d=fabs((double)(o->P-P))*p->tick/S->f*1e4; if((d<=(la_minut?0.0:c->tol)) && o->rem>=.5*q){ if(o->rem>q) o->rem=q; return; } }
  S->z[s]=(Zbor){1,t+c->lat_ms,P,q,0}; S->mut[s]=t; }
long long sim2(int M,const Par*c,const Pia*P_,const double*btc,double*pz,double*tax,double*fin,double*rul,double*imed,double*bz,double*expo,double*pozf,double*nmut,Fil*fil,i64 nfmax){
  Sta*SS=calloc(M,sizeof(Sta)); i64 nf=0; double hpos=0,hcash=0,heq0=0,sb=0,sn=0,mb=0,mn=0; int nz=0,NZ=c->NZ; for(int m=0;m<M;m++){ SS[m].uB=INFP; SS[m].uS=-1; SS[m].tB=SS[m].tS=-1000000000; SS[m].mut[0]=SS[m].mut[1]=-1000000000; }
  for(int i=c->N0;i<c->N1;i++){
    i64 T=(i64)i*60000,T1=T+60000; int zi=i/1440; double brut=0,net=0;
    for(int m=0;m<M;m++){ Sta*S=SS+m; if(i%1440==0) S->rz=0; if(S->pos!=0){ double f=P_[m].F[i]; if(!(f>0)) f=S->f; double u=S->pos*f; brut+=fabs(u); net+=u*P_[m].beta[zi]; } }
    if(c->acoperire && btc[i]>0){ double tot=net+hpos*btc[i]; if(fabs(tot)>c->Hon){ double dq=-tot/btc[i]; hcash-=dq*btc[i]+fabs(tot)*c->cost_h*1e-4; hpos+=dq; bz[zi*2+1]+=fabs(tot);} net+=hpos*btc[i]; }
    sb+=brut; sn+=fabs(net); if(brut>mb) mb=brut; if(fabs(net)>mn) mn=fabs(net); nz++;
    int plinG=brut>=c->Gmax; double nu=lim(net/c->Nmax,1);
    for(int m=0;m<M;m++){
      const Pia*p=P_+m; Sta*S=SS+m; double f0=p->F[i]; int iz=m*NZ+zi; S->ww=(f0>0)?p->w[i]:0; if(f0>0) S->f=f0; S->nu=nu; S->plinL=net>=c->Nmax; S->plinS=net<=-c->Nmax; S->desch=p->on[i]&&!p->soc[i]&&!plinG; S->adv=p->adv[zi];
      if(i%60==0 && S->pos!=0){ double x=S->pos*p->V[i]*p->rata[i/60]; if(x==x){ S->cash-=x; fin[iz]-=x; } }
      if(!(S->ww>0) && S->pos==0 && !S->o[0].viu && !S->o[1].viu && !S->z[0].are && !S->z[1].are) { for(i32 e=p->ms[i];e<p->ms[i+1];e++){ if(p->ef[e]==1){S->uB=p->ep[e];S->tB=p->et[e];} else if(p->ef[e]==0){S->uS=p->ep[e];S->tS=p->et[e];} } goto gata; }
      if(S->pos!=0 && (T-S->tdes)/60000.0>=c->A2){ double sg=S->pos>0?1:-1, px=p->V[i]*(1-sg*(p->hs[i]+c->slip)*1e-4), qv=fabs(S->pos), tx=qv*px*c->ft*1e-4; S->cash+=S->pos*px-tx; tax[iz]+=tx; rul[iz]+=qv*px; imed[iz]+=qv*p->V[i]*(p->hs[i]+c->slip)*1e-4+tx;
        if(nf<nfmax) fil[nf]=(Fil){m,(i8)(-sg),4,0,0,i,0,T+c->lat_ms,px,qv,S->f,S->ww}; nf++; S->pos=0; S->o[0].viu=S->o[1].viu=0; S->z[0].are=S->z[1].are=0; }
      decide(c,p,S,0,T,1); decide(c,p,S,1,T,1);
      #define UMPLE(s,cant,felul,im,tt) { Ord*O=&S->o[s]; double sg=(s)==0?1:-1, q0=cant, q_=q0; if(c->jumatate&&(im)) q_*=.5; double px=(double)O->P*p->tick, tx=q_*px*c->fm*1e-4; O->rem-=q0; if(O->rem*px<1e-6) O->viu=0; if(S->z[s].are) S->z[s].umplut+=q0; \
         double a_=fabs(S->pos); if(S->pos*sg>=0) S->tdes=(S->tdes*a_+(double)(tt)*q_)/(a_+q_); else if(q_>a_) S->tdes=(double)(tt); S->pos+=sg*q_; if(fabs(S->pos)*px<1e-6) S->pos=0; S->cash-=sg*q_*px+tx; \
         tax[iz]+=tx; rul[iz]+=q_*px; S->rz+=q_*px; if(nf<nfmax) fil[nf]=(Fil){m,(i8)sg,(i8)(felul),(i8)(im),0,i,(i32)((tt)-O->tpl>2000000000?2000000000:(tt)-O->tpl),(tt),px,q_,S->f,S->ww}; nf++; }
      #define ACTIVEAZA(limita,e_) for(;;){ int s=-1; i64 ta=limita; for(int k=0;k<2;k++) if(S->z[k].are && S->z[k].ta<ta){ ta=S->z[k].ta; s=k; } if(s<0) break; Zbor z=S->z[s]; S->z[s].are=0; Ord*O=&S->o[s]; nmut[m]+=1; \
         if(z.P<0) O->viu=0; else { double r=z.q-z.umplut; if(r<=1e-12) O->viu=0; else if(trece(p,e_,ta,s,z.P)) O->viu=0; else *O=(Ord){1,z.P,r,ta}; } if(c->ev_ref) decide(c,p,S,s,ta,0); }
      for(i32 e=p->ms[i];e<p->ms[i+1];e++){
        i64 t=p->et[e]; ACTIVEAZA(t,e)
        i64 pr=p->ep[e]; int fe=p->ef[e]; double q=p->eq[e]; Ord*B=&S->o[0],*A=&S->o[1];
        if(fe==0){ if(B->viu && t>B->tpl){ int im=p->ep0[e]<B->P, g=B->P>pr?1:(B->P==pr && !c->strict && p->epl[e]>B->tpl?2:0); if(g){ double x=fmin(B->rem,q); UMPLE(0,x,g-1,im,t) } } S->uS=pr; S->tS=t; }
        else if(fe==1){ if(A->viu && t>A->tpl){ int im=p->ep0[e]>A->P, g=A->P<pr?1:(A->P==pr && !c->strict && p->epl[e]>A->tpl?2:0); if(g){ double x=fmin(A->rem,q); UMPLE(1,x,g-1,im,t) } } S->uB=pr; S->tB=t; }
        else if(fe==2){ if(c->ev_noi && B->viu && t>B->tpl && B->P>=pr){ double x=fmin(B->rem,q); UMPLE(0,x,2,1,t) } }
        else if(c->ev_noi && A->viu && t>A->tpl && A->P<=pr){ double x=fmin(A->rem,q); UMPLE(1,x,2,1,t) }
        if(c->ev_ref && fe<2 && f0>0 && p->em[e]>0){ double g=GREUT[(t-T)/1000>59?59:(t-T)/1000]; double nf_=f0*(1+g*lim(p->em[e]/f0-1,.03)); S->f=nf_; if(c->soc_ev>0 && fabs(nf_/f0-1)*1e4>c->soc_ev*S->ww) S->desch=0; decide(c,p,S,0,t,0); decide(c,p,S,1,t,0); }
      }
      ACTIVEAZA(T1,p->ms[i+1])
      if(c->arb){ i64 t=T1-1; Ord*B=&S->o[0],*A=&S->o[1]; if(B->viu && p->lo[i]<=B->P*p->tick*(1-c->prag_arb*1e-4)) UMPLE(0,B->rem,3,0,t) if(A->viu && p->hi[i]>=A->P*p->tick*(1+c->prag_arb*1e-4)) UMPLE(1,A->rem,3,0,t) }
      gata:;
    }
    if((i+1)%1440==0 || i+1==c->N1){
      for(int m=0;m<M;m++){ Sta*S=SS+m; const Pia*p=P_+m; double v=p->V[i+1]; int iz=m*NZ+zi; if(i+1==c->N1 && S->pos!=0){ double cst=fabs(S->pos)*v*(p->hs[i]+c->slip+c->ft)*1e-4; S->cash-=cst; imed[iz]+=cst; pozf[m]=S->pos*v; }
        double e=S->cash+(S->pos!=0?S->pos*v:0); if(e==e){ pz[iz]+=e-S->eq0; S->eq0=e; } }
      double e=hcash+hpos*(btc[i+1]>0?btc[i+1]:0); bz[zi*2]+=e-heq0; heq0=e; expo[zi*4]=sb/nz; expo[zi*4+1]=sn/nz; expo[zi*4+2]=mb; expo[zi*4+3]=mn; sb=sn=mb=mn=0; nz=0; }
  }
  free(SS); return nf;
}
