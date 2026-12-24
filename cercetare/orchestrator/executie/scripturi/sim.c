// Simulator de execuție pasivă, secundă cu secundă. Totul e scris pentru CUMPĂRARE; la VÂNZARE se dau prețurile cu semn schimbat
// (B = -ask, A = -bid, U = -ultim). Prețurile sunt în pași întregi. gcc -O3 -march=native -shared -fPIC
#include <stdint.h>
#include <math.h>
typedef int64_t i64;
#define VECHI 15
// întoarce: tip 1 = umplut pasiv, 0 = imediat (la limită sau din start), -1 = a renunțat
static inline double imediat(const i64*A,const float*qa,int e,double Q,double salt){
  double rest = 1.0 - (double)qa[e]/Q; if(!(rest>0)) rest=0; return (double)A[e] + rest*salt; }
void sim(int n,const i64*B,const i64*A,const i64*U,const float*qa,const double*ttr,const double*tsrv,const int32_t*varsta,
         int nd,const int32_t*t0,int T,int N,int treapta,int renunta,int optim,int stres,int regula,int lat,int strict,double Q,double salt,
         double*pret,int32_t*texec,int8_t*tip,int16_t*mutari,double*pret0){
  for(int k=0;k<nd;k++){
    int t=t0[k]; mutari[k]=0;
    if(T<=0){ pret[k]=imediat(A,qa,t+lat,Q,salt); texec[k]=t+lat; tip[k]=0; pret0[k]=pret[k]; continue; }
    #define TINTA(s) (B[s] + ((treapta && A[s]-B[s]>=2)?1:0))
    i64 P=TINTA(t); int inb=(P>B[t]); int act=t+lat, verif=t, viu=0, a=0; i64 ua=0; pret0[k]=(double)P;
    int gata=0, fin=t;
    for(int s=t+1;;s++){
      if(!viu && s>=act && varsta[s]<=VECHI){
        if(A[s]<=P){ if(s-t<T){ P=TINTA(s); inb=(P>B[s]); act=s+lat; verif=s; } }      // post-only respins: reașezat
        else { viu=1; a=s; ua=U[s]; }
      } else if(viu && varsta[s]<=VECHI){
        int proaspat = regula==0 ? (tsrv[s]>=ttr[s]) : (U[s]!=ua || s-ttr[s]>=2.0);
        i64 prag = P - ((stres&&inb)?1:0);
        int trecut = ttr[s]>=(double)(a+1) && proaspat && (optim ? U[s]<=P : U[s]<prag);
        int atins = strict ? (s>=a+2 && (A[s]<P || (A[s]==P && qa[s]>=Q))) : A[s]<=P;
        if(trecut || atins){ pret[k]=(double)P; texec[k]=s; tip[k]=1; gata=1; break; }
        if(N>0 && s-verif>=N && s-t<T){ verif=s; if(B[s]>P){ P=TINTA(s); inb=(P>B[s]); act=s+lat; viu=0; mutari[k]++; } }
      }
      if(s>=n-2) { fin=n-2; break; }
      if(s-t>=T && varsta[s]<=VECHI) { fin=s; break; }
    }
    if(!gata){
      if(renunta){ pret[k]=NAN; texec[k]=fin; tip[k]=-1; }
      else { int e=fin+lat; if(e>n-1) e=n-1; while(e<n-1 && varsta[e]>VECHI) e++; pret[k]=imediat(A,qa,e,Q,salt); texec[k]=e; tip[k]=0; }
    }
  }
}
