// Ordin ținut continuu la o distanță de marcajul Kraken (fluxul public îl dă live). Marcajul de la t-latență se ia din marcajele tranzacțiilor vecine (interpolat).
// Umplere numai când o tranzacție trece STRICT prin prețul nostru (la preț egal presupunem că suntem ultimii la rând). După umplere, ordinul se reface abia după latență.
#include <stdint.h>
#include <math.h>
#include <string.h>
#include <stdlib.h>
typedef int64_t i64; typedef int32_t i32; typedef int8_t i8;
typedef struct { double Q,cap,Gmax,Nmax,fm,ft,slip,k_inc,k_net,A1,A2,part,Hon,cost_h,min_usd,wies,dbb,retr; i32 lat_ms,jumatate,acoperire,ev_noi,NM,N0,N1,NZ,fara_imb,x1; } Par;
typedef struct { i32 m; i8 sens, fel, imb, x; i32 minut, x2; i64 t; double p, q, F, w; } Fil;   // fel: 0 val de pe adâncime, 2 ordin nou, 4 imediat; x=1 închide poziție
static inline double lim(double x,double a){ return x>a?a:(x<-a?-a:x); }
typedef struct { const i64*et,*epl; const i32*ep,*ep0,*ms; const float*eq,*w,*hs,*beta; const i8*ef,*on,*soc; const double*em,*F,*V,*lo,*hi,*rata,*adv; double tick; int ne; } Pia;
typedef struct { double pos,cash,tdes,eq0,rz,f,rem[2]; i64 tr[2]; int desch,plinL,plinS; double nu,ww,adv; i64 t1,t2; double k1,k2; } Sta;
long long sim3(int M,const Par*c,const Pia*P_,const double*btc,double*pz,double*tax,double*fin,double*rul,double*imed,double*bz,double*expo,double*pozf,Fil*fil,i64 nfmax){
  Sta*SS=calloc(M,sizeof(Sta)); i64 nf=0; double hpos=0,hcash=0,heq0=0,sb=0,sn=0,mb=0,mn=0; int nz=0,NZ=c->NZ; const double tau=c->lat_ms;
  for(int m=0;m<M;m++){ SS[m].rem[0]=SS[m].rem[1]=-1; SS[m].t1=-1; }
  for(int i=c->N0;i<c->N1;i++){
    i64 T=(i64)i*60000; int zi=i/1440; double brut=0,net=0;
    for(int m=0;m<M;m++){ Sta*S=SS+m; if(i%1440==0) S->rz=0; if(S->pos!=0){ double f=P_[m].F[i]; if(!(f>0)) f=S->f; double u=S->pos*f; brut+=fabs(u); net+=u*P_[m].beta[zi]; } }
    if(c->acoperire && btc[i]>0){ double tot=net+hpos*btc[i]; if(fabs(tot)>c->Hon){ double dq=-tot/btc[i]; hcash-=dq*btc[i]+fabs(tot)*c->cost_h*1e-4; hpos+=dq; bz[zi*2+1]+=fabs(tot);} net+=hpos*btc[i]; }
    sb+=brut; sn+=fabs(net); if(brut>mb) mb=brut; if(fabs(net)>mn) mn=fabs(net); nz++;
    int plinG=brut>=c->Gmax; double nu=lim(net/c->Nmax,1);
    for(int m=0;m<M;m++){
      const Pia*p=P_+m; Sta*S=SS+m; double f0=p->F[i]; int iz=m*NZ+zi; S->ww=(f0>0)?p->w[i]:0; if(f0>0) S->f=f0; S->nu=nu; S->plinL=net>=c->Nmax; S->plinS=net<=-c->Nmax; S->desch=p->on[i]&&!p->soc[i]&&!plinG; S->adv=p->adv[zi];
      if(i%60==0 && S->pos!=0){ double x=S->pos*p->V[i]*p->rata[i/60]; if(x==x){ S->cash-=x; fin[iz]-=x; } }
      if(S->pos!=0 && (T-S->tdes)/60000.0>=c->A2){ double sg=S->pos>0?1:-1, px=p->V[i]*(1-sg*(p->hs[i]+c->slip)*1e-4), qv=fabs(S->pos), tx=qv*px*c->ft*1e-4; S->cash+=S->pos*px-tx; tax[iz]+=tx; rul[iz]+=qv*px; imed[iz]+=qv*p->V[i]*(p->hs[i]+c->slip)*1e-4+tx;
        if(nf<nfmax) fil[nf]=(Fil){m,(i8)(-sg),4,0,1,i,0,T+c->lat_ms,px,qv,S->f,S->ww}; nf++; S->pos=0; S->rem[0]=S->rem[1]=-1; S->tr[0]=S->tr[1]=T+c->lat_ms; }
      for(i32 e=p->ms[i];e<p->ms[i+1];e++){
        i64 t=p->et[e]; int fe=p->ef[e]; double mk=p->em[e];
        if(fe<2 && mk>0){ if(t>S->t2){ S->t1=S->t2; S->k1=S->k2; S->t2=t; S->k2=mk; } else S->k2=mk; }
        else if(fe>=2 && !c->ev_noi) continue;
        if(!(S->ww>0) && S->pos==0) continue;
        // marcajul la t - latență: din tranzacțiile de dinainte; dacă ultima cunoscută e mai veche decât latența, linear spre marcajul de acum
        double ms_; if(c->x1&2){ ms_=mk; if(!(ms_>0)) continue; } else if(!(S->k2>0)) continue; else if(fe>=2) ms_=S->k2; else { int e1=e-1; double kp=0; i64 tp=0; while(e1>=0 && e-e1<400){ if(p->ef[e1]<2 && p->em[e1]>0 && p->et[e1]<=t-c->lat_ms){ kp=p->em[e1]; tp=p->et[e1]; break; } e1--; }
          if(!(kp>0)) continue; int e2=e1+1; while(e2<e && !(p->ef[e2]<2 && p->em[e2]>0)) e2++; double kn=p->em[e2]>0&&p->ef[e2]<2?p->em[e2]:mk; i64 tn=p->et[e2]; ms_=tn>tp? kp+(kn-kp)*((double)(t-c->lat_ms-tp)/(double)(tn-tp)) : kp; }
        double f=ms_, ww=S->ww>0?S->ww:p->hs[i]+5, pu=S->pos*f, v=S->pos!=0?(t-S->tdes)/60000.0:0, u=lim(pu/c->cap,1), sh=(c->k_inc*u+c->k_net*S->nu)*ww; int des=S->desch&&S->ww>0&&S->rz<c->part*S->adv; double hs=p->hs[i];
        for(int s=0;s<2;s++){                                        // s=0: cumpărarea noastră (lovită de fe 0 / 2); s=1: vânzarea noastră
          if(!(fe==s || fe==2+s)) continue; double sg=s==0?1:-1; int inch=pu*sg<0; double d=inch? (v>=c->A1? 0 : c->wies*hs) : ww+sg*sh; if(!inch && d<.5*ww) d=.5*ww;
          double P=f*(1-sg*d*1e-4); i64 iP=s==0?(i64)floor(P/p->tick+1e-6):(i64)ceil(P/p->tick-1e-6);
          if((c->dbb>=0 && !inch)||((c->x1&1) && inch)){ double g=p->ep0[e]*(1-sg*(inch?0:c->dbb)*1e-4); i64 ig=s==0?(i64)floor(g+1e-6):(i64)ceil(g-1e-6); if(s==0? iP>ig : iP<ig) iP=ig; }   // ținut și la dbb pb în spatele celui mai bun preț (varianta cu registru)
          double Qd=inch? fabs(pu) : (des&&!(s==0?S->plinL:S->plinS)? fmin(c->Q,c->cap-fabs(pu)):0); if(!inch && Qd<c->min_usd) Qd=0;
          if(S->rem[s]<0 || t>=S->tr[s]) { S->rem[s]=Qd/f; } if(S->rem[s]>Qd/f) S->rem[s]=Qd/f; if(!(S->rem[s]>0)) continue;
          i64 pr=p->ep[e]; int lov = fe<2? (s==0? iP>pr : iP<pr) : (s==0? iP>=pr : iP<=pr); if(!lov) continue;
          int im=fe>=2 || (s==0? p->ep0[e]<iP : p->ep0[e]>iP); if(im && c->fara_imb && !inch) continue;
          double q0=fmin(S->rem[s],p->eq[e]), q_=q0; if(c->jumatate&&im) q_*=.5; double px=(double)iP*p->tick, tx=q_*px*c->fm*1e-4, a_=fabs(S->pos); S->rem[s]-=q0; S->tr[s]=t+c->lat_ms; S->tr[1-s]=S->tr[1-s]>t+c->lat_ms?S->tr[1-s]:S->tr[1-s];
          if(S->pos*sg>=0) S->tdes=(S->tdes*a_+(double)t*q_)/(a_+q_); else if(q_>a_) S->tdes=t; S->pos+=sg*q_; if(fabs(S->pos)*px<1e-6) S->pos=0; S->cash-=sg*q_*px+tx; tax[iz]+=tx; rul[iz]+=q_*px; S->rz+=q_*px;
          if(nf<nfmax) fil[nf]=(Fil){m,(i8)sg,(i8)(fe<2?0:2),(i8)im,(i8)inch,i,0,t,px,q_,f,d}; nf++; pu=S->pos*f;
        }
      }
    }
    if((i+1)%1440==0 || i+1==c->N1){
      for(int m=0;m<M;m++){ Sta*S=SS+m; const Pia*p=P_+m; double v=p->V[i+1]; int iz=m*NZ+zi; if(i+1==c->N1 && S->pos!=0){ double cst=fabs(S->pos)*v*(p->hs[i]+c->slip+c->ft)*1e-4; S->cash-=cst; imed[iz]+=cst; pozf[m]=S->pos*v; }
        double e=S->cash+(S->pos!=0?S->pos*v:0); if(e==e){ pz[iz]+=e-S->eq0; S->eq0=e; } }
      double e=hcash+hpos*(btc[i+1]>0?btc[i+1]:0); bz[zi*2]+=e-heq0; heq0=e; expo[zi*4]=sb/nz; expo[zi*4+1]=sn/nz; expo[zi*4+2]=mb; expo[zi*4+3]=mn; sb=sn=mb=mn=0; nz=0; }
  }
  free(SS); return nf;
}
