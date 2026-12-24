// Simulatorul pe registrul adevărat: o piață, un interval. Reacție la fiecare schimbare (Kraken sau Binance), cu latență. gcc -O3 -march=native -shared -fPIC
// Fluxuri: registru (cel mai bun preț, adâncime la 20 pb), Binance (preț la ms), tranzacții Kraken (cu ora așezării ordinului executat).
#include <stdint.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
typedef int64_t i64; typedef int32_t i32; typedef int8_t i8;
typedef struct { double Q,cap,dbb,k,tol_dep,tol_apr,ret_pb,ret_sig,gol,fm,ft,slip,k_inc,A1,A2,min_usd,wmin,aS; i32 lat,strict,jumatate,pauza,ies,plasa_int,ret_ms,x; } Par;
typedef struct { int viu; i64 P; double rem; i64 tpl; int inch; } Ord; typedef struct { i64 ta,P; double q,umplut; int inch; } Zbor; typedef struct { Zbor z[256]; int i,n; i64 ult; } Sir; typedef struct { int viu; i64 P; double rem; int inch; } Cred;
typedef struct { i64 t; i8 sens,fel,imb,inch; i32 dt; double p,q,F,mid; } Fil;      // fel 0 trecut prin noi, 1 egal, 2 ordin real care ne-a atins, 4 imediat; dt = vârsta ordinului, ms
typedef struct { double net,brut_usd,comision,imediat,pos_final,mesaje,timp_poz_s,umpleri; } Rez;
static inline double lim(double x,double a){ return x>a?a:(x<-a?-a:x); }
int sim4(i64 t0,i64 t1,double tick,const Par*c, i64 nb,const i64*bt,const i32*bb,const i32*ba,const float*dB,const float*dA,const float*mB,const float*mA, i64 nn,const i64*nt,const double*np, i64 ne,const i64*et,const i32*ep,const i32*ep0,const float*eq,const i8*ef,const i64*epl,
         i64 T0ms,int NM,const float*bz /*diferența, pb, pe minut*/,const float*S,const float*sig, double cota /*USD pe zi permisi*/, Rez*R,Fil*fil,int nfmax){
  Ord o[2]={{0}}; static Sir Z[2]; memset(Z,0,sizeof Z); Z[0].ult=Z[1].ult=-1000000000; Cred cr[2]={{0}}; double pos=0,cash=0,tdes=0,rul=0; int nf=0; i64 ib=0,in=0,ie=0,i3=0; i64 gata[2]={0,0}; memset(R,0,sizeof*R);
  while(ib<nb&&bt[ib]<t0) ib++; while(in<nn&&nt[in]<t0) in++; while(ie<ne&&et[ie]<t0) ie++; i3=in; int cb=ib>0?ib-1:0; double pn=in>0?np[in-1]:0; i64 t=t0, tpoz=0; double timp=0; i64 tprec=t0;
  for(;;){
    i64 t_b=ib<nb?bt[ib]:INT64_MAX,t_n=in<nn?nt[in]:INT64_MAX,t_e=ie<ne?et[ie]:INT64_MAX,t_z=INT64_MAX; int sz=-1; for(int s=0;s<2;s++) if(Z[s].n>0&&Z[s].z[Z[s].i].ta<t_z){ t_z=Z[s].z[Z[s].i].ta; sz=s; }
    i64 tn=t_z; int fel=0; if(t_e<tn){ tn=t_e; fel=1; } if(t_b<tn){ tn=t_b; fel=2; } if(t_n<tn){ tn=t_n; fel=3; } if(tn>=t1||tn==INT64_MAX) break; if(pos!=0) timp+=(tn-tprec)/1000.0; tprec=tn; t=tn;
    int mi=(int)((t-T0ms)/60000); if(mi<0) mi=0; if(mi>=NM) mi=NM-1; double F=pn>0?pn*exp(bz[mi]*1e-4):0, sg_=sig[mi], S_=S[mi]; i64 Pbb=bb[cb],Pba=ba[cb]; int bun=Pbb>0&&Pba>Pbb&&F>0&&sg_>0&&S_>0; double mid=.5*(Pbb+Pba)*tick;
    int dec=0;
    #define UMPLE(s,cant,felul,im) { Ord*O=&o[s]; double sg=(s)==0?1:-1,q0=cant,q_=q0; if(c->jumatate&&!O->inch) q_*=.5; double px=(double)O->P*tick,tx=q_*px*c->fm*1e-4,a_=fabs(pos); int inch=O->inch; i64 vechi=O->tpl; O->rem-=q0; if(O->rem*px<1e-6) O->viu=0; for(int y=0;y<Z[s].n;y++) Z[s].z[(Z[s].i+y)&255].umplut+=q0; cr[s].rem-=q0; if(cr[s].rem*px<1e-6) cr[s].viu=0; \
       if(pos*sg>=0) tdes=(tdes*a_+(double)t*q_)/(a_+q_); else if(q_>a_) tdes=t; pos+=sg*q_; if(fabs(pos)*px<1e-6) pos=0; cash-=sg*q_*px+tx; R->comision+=tx; R->brut_usd+=q_*px; rul+=q_*px; R->umpleri+=1; if(nf<nfmax) fil[nf++]=(Fil){t,(i8)sg,(i8)(felul),(i8)(im),(i8)inch,(i32)(t-vechi>2000000000?2000000000:t-vechi),px,q_,F,mid}; dec=1; }
    if(fel==0){ Zbor y=Z[sz].z[Z[sz].i]; Z[sz].i=(Z[sz].i+1)&255; Z[sz].n--; Ord*O=&o[sz]; R->mesaje+=1; if(y.P<0) O->viu=0; else { double r=y.q-y.umplut; int trec=sz==0? y.P>=Pba : y.P<=Pbb; if(r<=1e-12||trec){ O->viu=0; if(Z[sz].n==0) cr[sz].viu=0; } else *O=(Ord){1,y.P,r,t,y.inch}; } dec=1; }
    else if(fel==1){ i64 pr=ep[ie]; int fe=ef[ie]; double q=eq[ie]; if(fe==0&&o[0].viu&&t>o[0].tpl){ int im=ep0[ie]<o[0].P,g=o[0].P>pr?1:(o[0].P==pr&&!c->strict&&epl[ie]>o[0].tpl?2:0); if(g) UMPLE(0,fmin(o[0].rem,q),g-1,im) } else if(fe==1&&o[1].viu&&t>o[1].tpl){ int im=ep0[ie]>o[1].P,g=o[1].P<pr?1:(o[1].P==pr&&!c->strict&&epl[ie]>o[1].tpl?2:0); if(g) UMPLE(1,fmin(o[1].rem,q),g-1,im) } ie++; }
    else if(fel==2){ cb=ib; ib++; Pbb=bb[cb]; Pba=ba[cb]; if(Pbb>0&&Pba>Pbb){ if(o[0].viu&&Pba<=o[0].P&&t>o[0].tpl) UMPLE(0,o[0].rem,2,1) if(o[1].viu&&Pbb>=o[1].P&&t>o[1].tpl) UMPLE(1,o[1].rem,2,1) } dec=1; }
    else { pn=np[in]; in++; dec=1; }
    if(!dec) continue;
    F=pn>0?pn*exp(bz[mi]*1e-4):0; bun=Pbb>0&&Pba>Pbb&&F>0&&sg_>0&&S_>0; mid=.5*(Pbb+Pba)*tick;
    while(i3<nn && nt[i3]<=t-c->ret_ms) i3++; double r3=i3>0&&pn>0? (pn/np[i3-1]-1)*1e4 : 0; double pr_=fmax(c->ret_pb,c->ret_sig*sg_);
    if(c->ret_pb>0){ if(r3<-pr_) gata[0]=t+c->ret_ms; if(r3>pr_) gata[1]=t+c->ret_ms; }
    double pu=pos*(F>0?F:mid),u=lim(pu/c->cap,1),v=pos!=0?(t-tdes)/60000.0:0;
    if(pos!=0&&v>=c->A2&&bun){ double sg=pos>0?1:-1,px=(pos>0?Pbb:Pba)*tick*(1-sg*c->slip*1e-4),qv=fabs(pos),tx=qv*px*c->ft*1e-4; cash+=pos*px-tx; R->comision+=tx; R->brut_usd+=qv*px; R->imediat+=tx+qv*fabs(px-mid); if(nf<nfmax) fil[nf++]=(Fil){t,(i8)-sg,4,0,1,0,px,qv,F,mid}; pos=0; pu=0; u=0; o[0].viu=o[1].viu=0; Z[0].n=Z[1].n=0; cr[0].viu=cr[1].viu=0; }
    for(int s=0;s<2;s++){
      if(c->x==1&&Z[s].n>0) continue; if(Z[s].n>=250) continue; double sg=s==0?1:-1; int inch=pos*sg<0, vrea=0; i64 P=0; double q=0;
      if(bun){
        if(inch){ double x; if(v>=c->A1||c->ies==2) x=F; else x=s==0?fmin((double)Pbb*tick,F):fmax((double)Pba*tick,F); if(c->ies==1&&Pba-Pbb>1&&v<c->A1) x=s==0?fmin((Pbb+1)*tick,F):fmax((Pba-1)*tick,F); P=s==0?(i64)floor(x/tick+1e-6):(i64)ceil(x/tick-1e-6); if(s==0&&P>=Pba) P=Pba-1; if(s==1&&P<=Pbb) P=Pbb+1; q=fabs(pos); vrea=1; }
        else { double w=fmax(c->wmin,c->aS*S_/2+c->k*sg_), sh=c->k_inc*fabs(u)*w; double a=(s==0?Pbb:Pba)*tick*(1-sg*c->dbb*1e-4), b=F*(1-sg*(w+sh)*1e-4), x=s==0?fmin(a,b):fmax(a,b); P=s==0?(i64)floor(x/tick+1e-6):(i64)ceil(x/tick-1e-6); double Qd=fmin(c->Q,c->cap-fabs(pu)); vrea=Qd>=c->min_usd&&rul<cota; q=Qd/F;
          if(t<gata[s]) vrea=0; if(c->gol>0&&(s==0? dB[cb]<c->gol*mB[cb] : dA[cb]<c->gol*mA[cb])) vrea=0; }
      }
      Cred*O=&cr[s];
      #define TRIMITE(P_,q_,i_) { Sir*W_=&Z[s]; W_->z[(W_->i+W_->n)&255]=(Zbor){t+c->lat,P_,q_,0,i_}; W_->n++; W_->ult=t; }
      if(!vrea){ if(O->viu){ TRIMITE(-1,0,0) O->viu=0; } continue; }
      if(O->viu&&O->inch==inch){ double d=(double)(O->P-P)*tick/F*1e4*sg; /* >0: suntem prea aproape de piață */ if((d>=0? d<=c->tol_dep : -d<=(inch?c->tol_dep:c->tol_apr)) && O->rem>=.5*q) continue;
        if(d<0 && O->rem>=.5*q && t-Z[s].ult<c->pauza) continue; }                                      // apropierea se face cel mult o dată la pauza ms; depărtarea imediat
      else if(!O->viu && t-Z[s].ult<c->pauza) continue;
      TRIMITE(P,q,inch) *O=(Cred){1,P,q,inch};
    }
  }
  int mi=(int)((t1-1-T0ms)/60000); if(mi>=NM) mi=NM-1; double F=pn*exp(bz[mi]*1e-4),mid=.5*(double)(bb[cb]+ba[cb])*tick; if(!(bb[cb]>0&&ba[cb]>bb[cb])) mid=F; R->net=cash+pos*mid; R->pos_final=pos*mid; R->timp_poz_s=timp; return nf;
}
