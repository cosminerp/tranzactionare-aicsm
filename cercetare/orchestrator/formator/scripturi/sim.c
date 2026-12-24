// Simulatorul de formare a pieței: toate piețele împreună, minut cu minut. gcc -O3 -march=native -shared -fPIC -o libsim.so sim.c -lm
// Evenimente pe piață, în ordinea timpului: fel 0 = tranzacție cu vânzător grăbit (lovește bid), 1 = cumpărător grăbit (lovește ask),
// 2 = ordin nou de vânzare așezat la p (se lovește de bidul nostru dacă bid >= p), 3 = ordin nou de cumpărare așezat la p.
#include <stdint.h>
#include <math.h>
#include <string.h>
#include <stdlib.h>
typedef int64_t i64; typedef int32_t i32; typedef int8_t i8;
#define INFP 2000000000
typedef struct { int viu; i64 P; double rem; i64 tpl; } Ord;                       // ordin viu: preț în pași, rest în unități, ora așezării (ms)
typedef struct {                                                                    // parametri
  double Q, cap, Gmax, Nmax, fm, ft, slip, k_inc, k_net, A1, A2, prag_arb, part, Hon, cost_h, min_usd;   // USD, USD, USD, USD, pb, pb, pb, -, -, minute, minute, pb, fracție, USD, pb, USD
  i32 lat_ms, strict, jumatate, arb, acoperire, ev_noi, NM, N0, N1, zile0, mut_min; } Par;
typedef struct { i32 m; i8 sens, fel, imb; i32 minut; i64 t; double p, q, F, w; } Fil; // fel: 0 strict, 1 egal, 2 ordin nou, 3 arbitrajist, 4 imediat; imb = eram mai buni decât cel mai bun preț
static inline double lim(double x,double a){ return x>a?a:(x<-a?-a:x); }
long long sim(int M,const Par*c,const double*tick,const i64**et,const i32**ep,const float**eq,const i8**ef,const i64**epl,const i32**ep0,const i32**ms,
    const double**F,const float**w,const int8_t**on,const double**V,const float**hs,const int8_t**soc,const i32**uB,const i32**uS,const i32**aK,const i32**bK,
    const double**lo,const double**hi,const double**rata,const float**beta,const double**adv,const double*btc,
    double*pz /*M*NZ net*/,double*tax /*M*NZ comisioane*/,double*fin,double*rul /*M*NZ USD rulați*/,double*imed /*cost ieșiri imediate*/,double*bz /*NZ acoperire*/,double*expo /*NZ*4: brut mediu, net mediu, brut max, |net| max*/,double*pozf /*M: pozitia finala*/,
    Fil*fil,i64 nfmax){
  Ord*B=calloc(M,sizeof(Ord)),*A=calloc(M,sizeof(Ord)); double*pos=calloc(M,8),*cash=calloc(M,8),*tdes=calloc(M,8),*eq0=calloc(M,8),*rz=calloc(M,8),*fF=calloc(M,8); i64 nf=0; double hpos=0,hcash=0,heq0=0; int zi0=-1; double netb=0;
  double sb=0,sn=0,mb=0,mn=0; int nz=0;
  for(int i=c->N0;i<c->N1;i++){
    i64 T=(i64)i*60000; int zi=i/1440; double brut=0,net=0;
    if(i%1440==0||zi0<0){ zi0=zi; memset(rz,0,M*8); }
    for(int m=0;m<M;m++) if(pos[m]!=0){ double f=F[m][i]; if(!(f>0)) f=fF[m]; double u=pos[m]*f; brut+=fabs(u); net+=u*beta[m][zi]; }
    if(c->acoperire && btc[i]>0){ double tot=net+hpos*btc[i]; if(fabs(tot)>c->Hon){ double dq=-tot/btc[i]; hcash-=dq*btc[i]+fabs(tot)*c->cost_h*1e-4; hpos+=dq; bz[zi*2+1]+=fabs(tot);} net+=hpos*btc[i]; }
    sb+=brut; sn+=fabs(net); if(brut>mb) mb=brut; if(fabs(net)>mn) mn=fabs(net); nz++;
    int plinG=brut>=c->Gmax, plinL=net>=c->Nmax, plinS=net<=-c->Nmax; double nu=lim(net/c->Nmax,1);
    for(int m=0;m<M;m++){
      double f=F[m][i],ww=w[m][i]; if(f>0) fF[m]=f;
      if(i%60==0 && pos[m]!=0){ double x=pos[m]*V[m][i]*rata[m][i/60]; if(x==x){ cash[m]-=x; fin[m*c->zile0+zi]-=x; } }
      int are_ev = ms[m][i+1]>ms[m][i];
      Ord nb={0},na={0}; int pb=0,pa=0,cb=0,ca=0;      // pb = urmează ordin nou; cb = se anulează
      if(f>0 && ww>0){
        double pu=pos[m]*f, u=lim(pu/c->cap,1), sh=(c->k_inc*u+c->k_net*nu)*ww, varsta=pos[m]!=0?(T-tdes[m])/60000.0:0;
        if(pos[m]!=0 && varsta>=c->A2){                 // iese imediat
          double px=V[m][i]*(1-(pos[m]>0?1:-1)*(hs[m][i]+c->slip)*1e-4), qv=fabs(pos[m]); double tx=qv*px*c->ft*1e-4; cash[m]+=pos[m]*px-tx; tax[m*c->zile0+zi]+=tx; rul[m*c->zile0+zi]+=qv*px; imed[m*c->zile0+zi]+=qv*V[m][i]*(hs[m][i]+c->slip)*1e-4+tx;
          if(nf<nfmax){ Fil z={m,(i8)(pos[m]>0?-1:1),4,0,i,T+c->lat_ms,px,qv,f,ww}; fil[nf]=z; } nf++; pos[m]=0; pu=0; u=0; B[m].viu=A[m].viu=0; sh=c->k_net*nu*ww; }
        double db=ww+sh, da=ww-sh; int desch=on[m][i] && !soc[m][i] && !plinG && rz[m]<c->part*adv[m][zi];
        double pB=f*(1-db*1e-4), pA=f*(1+da*1e-4);
        if(pos[m]>0 && varsta>=c->A1 && pA>f) pA=f; if(pos[m]<0 && varsta>=c->A1 && pB<f) pB=f;
        double qB,qA; 
        if(pu>=0){ qB=desch&&!plinL? fmin(c->Q,c->cap-pu):0; qA=desch&&!plinS? fmax(c->Q,pu):pu; }
        else { qA=desch&&!plinS? fmin(c->Q,c->cap+pu):0; qB=desch&&!plinL? fmax(c->Q,-pu):-pu; }
        if(qB<c->min_usd && !(pu<0)) qB=0; if(qA<c->min_usd && !(pu>0)) qA=0;
        i64 iB=(i64)floor(pB/tick[m]+1e-6), iA=(i64)ceil(pA/tick[m]-1e-6);
        if(iB>=uB[m][i]) qB=0; if(iA<=uS[m][i]) qA=0;                                   // (a) ar atinge ultima tranzacție a părții opuse
        double uq=qB/f; if(qB>0){ if(B[m].viu && B[m].P==iB && B[m].rem>=.5*uq){ if(B[m].rem>uq) B[m].rem=uq; } else { pb=1; nb.viu=1; nb.P=iB; nb.rem=uq; nb.tpl=T+c->lat_ms; } } else cb=B[m].viu;
        uq=qA/f; if(qA>0){ if(A[m].viu && A[m].P==iA && A[m].rem>=.5*uq){ if(A[m].rem>uq) A[m].rem=uq; } else { pa=1; na.viu=1; na.P=iA; na.rem=uq; na.tpl=T+c->lat_ms; } } else ca=A[m].viu;
        if(pb && iB>=aK[m][i]) { pb=0; cb=1; }                                          // (b) post-only respins: știm din executări ulterioare că am fi trecut peste piață
        if(pa && iA<=bK[m][i]) { pa=0; ca=1; }
      } else { cb=B[m].viu; ca=A[m].viu; }
      int activ=0; double fb=0,fa=0;                                                     // cât s-a umplut din ordinul vechi până la activare
      #define ACTIVEAZA { activ=1; if(pb){ nb.rem-=fb; B[m]=nb; if(nb.rem<=0) B[m].viu=0; } else if(cb) B[m].viu=0; if(pa){ na.rem-=fa; A[m]=na; if(na.rem<=0) A[m].viu=0; } else if(ca) A[m].viu=0; }
      #define UMPLE(sens,O,cant,felul,im,tt) { double q_=cant; if(c->jumatate&&im) q_*=.5; double px=(double)(O).P*tick[m], tx=q_*px*c->fm*1e-4; if(c->jumatate&&im) (O).rem-=q_; (O).rem-=q_; if((O).rem<=1e-12) (O).viu=0; \
         double a_=fabs(pos[m]); int acel=pos[m]*(sens)>=0; if(acel) tdes[m]=(tdes[m]*a_+(double)(tt)*q_)/(a_+q_); else if(q_>a_) tdes[m]=(double)(tt); pos[m]+=(sens)*q_; if(fabs(pos[m])*px<1e-6) pos[m]=0; cash[m]-=(sens)*q_*px+tx; \
         tax[m*c->zile0+zi]+=tx; rul[m*c->zile0+zi]+=q_*px; rz[m]+=q_*px; if(nf<nfmax){ Fil z={m,(sens),(i8)(felul),(i8)(im),i,(tt),px,q_,f,ww}; fil[nf]=z; } nf++; }
      if(are_ev || c->arb){
        for(i32 e=ms[m][i];e<ms[m][i+1];e++){
          i64 t=et[m][e]; if(!activ && t>T+c->lat_ms) ACTIVEAZA
          i64 p=ep[m][e]; int fe=ef[m][e]; double q=eq[m][e];
          if(fe==0 && B[m].viu && t>B[m].tpl){ int im=ep0[m][e]<B[m].P; int g=B[m].P>p?1:(B[m].P==p && !c->strict && epl[m][e]>B[m].tpl?2:0); if(g){ double x=fmin(B[m].rem,q); if(!activ) fb+=x; UMPLE(1,B[m],x,g-1,im,t) } }
          else if(fe==1 && A[m].viu && t>A[m].tpl){ int im=ep0[m][e]>A[m].P; int g=A[m].P<p?1:(A[m].P==p && !c->strict && epl[m][e]>A[m].tpl?2:0); if(g){ double x=fmin(A[m].rem,q); if(!activ) fa+=x; UMPLE(-1,A[m],x,g-1,im,t) } }
          else if(fe==2 && c->ev_noi && B[m].viu && t>B[m].tpl && B[m].P>=p){ double x=fmin(B[m].rem,q); if(!activ) fb+=x; UMPLE(1,B[m],x,2,1,t) }
          else if(fe==3 && c->ev_noi && A[m].viu && t>A[m].tpl && A[m].P<=p){ double x=fmin(A[m].rem,q); if(!activ) fa+=x; UMPLE(-1,A[m],x,2,1,t) }
        }
        if(!activ) ACTIVEAZA
        if(c->arb){ i64 t=T+59999; if(B[m].viu && lo[m][i]<=B[m].P*tick[m]*(1-c->prag_arb*1e-4)) UMPLE(1,B[m],B[m].rem,3,0,t) if(A[m].viu && hi[m][i]>=A[m].P*tick[m]*(1+c->prag_arb*1e-4)) UMPLE(-1,A[m],A[m].rem,3,0,t) }
      } else ACTIVEAZA
    }
    if((i+1)%1440==0 || i+1==c->N1){
      for(int m=0;m<M;m++){ double v=V[m][i+1]; if(i+1==c->N1 && pos[m]!=0){ double cst=fabs(pos[m])*v*(hs[m][i]+c->slip+c->ft)*1e-4; cash[m]-=cst; imed[m*c->zile0+zi]+=cst; pozf[m]=pos[m]*v; }
        double e=cash[m]+(pos[m]!=0?pos[m]*v:0); if(e==e){ pz[m*c->zile0+zi]+=e-eq0[m]; eq0[m]=e; } }
      double e=hcash+hpos*(btc[i+1]>0?btc[i+1]:0); bz[zi*2]+=e-heq0; heq0=e; expo[zi*4]=sb/nz; expo[zi*4+1]=sn/nz; expo[zi*4+2]=mb; expo[zi*4+3]=mn; sb=sn=mb=mn=0; nz=0; }
  }
  free(B);free(A);free(pos);free(cash);free(tdes);free(eq0);free(rz);free(fF); return nf;
}
// cel mai mic ask / cel mai mare bid despre care știm (din executări ulterioare) că stătea în registru la T_i+lat. Numai pentru respingerea post-only.
void odihna(int n,const i64*t,const i64*pl,const i32*p,const i8*sg,int NM,int lat,i32*aK,i32*bK){
  for(int i=0;i<=NM;i++){ aK[i]=INFP; bK[i]=-1; }
  for(int j=0;j<n;j++){ i64 a=(pl[j]-lat+59999)/60000, b=(t[j]-lat-1)/60000; if(pl[j]-lat<0) a=0; if(b>=NM) b=NM-1; if(b-a>14400) a=b-14400;
    if(sg[j]>0){ for(i64 i=a;i<=b;i++) if(p[j]<aK[i]) aK[i]=p[j]; } else { for(i64 i=a;i<=b;i++) if(p[j]>bK[i]) bK[i]=p[j]; } }
}
