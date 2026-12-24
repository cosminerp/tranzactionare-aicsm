// Observație: cât timp ordinul pasiv așteaptă, când fuge prețul de noi? Prima secundă s (t < s < texec) în care best-ul nostru s-a depărtat cu
// cel puțin prag[k] (pași) față de cel de la decizie (fel=0), sau cu prag[k] față de acum W secunde (fel=1). Întoarce s sau -1.
#include <stdint.h>
void declansare(const int64_t*B,const int64_t*A,const int32_t*varsta,int nd,const int32_t*t0,const int32_t*texec,const double*prag,int fel,int W,int32_t*out){
  for(int k=0;k<nd;k++){ int t=t0[k]; out[k]=-1; double m0=(B[t]+A[t])*0.5;
    for(int s=t+1;s<texec[k];s++){ if(varsta[s]>15) continue; double m=(B[s]+A[s])*0.5; int r=s-W<t?t:s-W; double ref=fel?(B[r]+A[r])*0.5:m0;
      if(m-ref>=prag[k]){ out[k]=s; break; } } } }
