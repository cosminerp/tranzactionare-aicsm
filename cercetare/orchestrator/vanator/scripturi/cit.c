// Citește un fișier flux (text dezarhivat) -> tablouri. Nu calculează nimic: numai transcrie valorile absolute.
// ieșire: fel (0=A,1=Q,2=T,3=M,4=B,5=N), idx, t, a, b, c, d   (vezi flux.py)
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef int64_t i64; typedef int32_t i32; typedef int8_t i8;
static inline i64 intreg(const char**p){ const char*s=*p; int neg=0; if(*s=='-'){neg=1;s++;} i64 v=0; while(*s>='0'&&*s<='9'){ v=v*10+(*s-'0'); s++; } if(*s==',') s++; *p=s; return neg?-v:v; }
i64 citeste(const char*txt,i64 n,i64 t0,i64 nmax,i8*fel,i32*idx,i64*T,i64*a,i64*b,double*c,i32*d,i8*e,i64*stare /*[idx*5] bid ask marcaj binance*/){
  const char*p=txt,*end=txt+n; i64 w=0,t=t0;
  while(p<end&&w<nmax){
    if(*p=='#'){ while(p<end&&*p!='\n') p++; p++; continue; }
    char k=*p; p+=2; i64 dt=intreg(&p); i32 i=(i32)intreg(&p); t+=dt; i64*u=stare+5*i; fel[w]=-1; idx[w]=i; T[w]=t; a[w]=b[w]=0; c[w]=0; d[w]=0; e[w]=0;
    if(k=='A'){ for(int j=0;j<4;j++) u[j]=intreg(&p); i64 r=intreg(&p); i64 bune=intreg(&p); (void)r; fel[w]=0; a[w]=u[0]; b[w]=u[1]; d[w]=(i32)bune; w++; fel[w]=3; idx[w]=i; T[w]=t; a[w]=u[2]; b[w]=0; c[w]=0; d[w]=0; e[w]=1; w++; fel[w]=4; idx[w]=i; T[w]=t; a[w]=u[3]; b[w]=0; c[w]=0; d[w]=0; e[w]=1; w++; }
    else if(k=='Q'){ u[0]+=intreg(&p); u[1]+=intreg(&p); fel[w]=1; a[w]=u[0]; b[w]=u[1]; w++; }
    else if(k=='T'){ d[w]=(i32)intreg(&p); a[w]=intreg(&p); char*q; c[w]=strtod(p,&q); p=q; if(*p==',') p++; b[w]=intreg(&p); e[w]=*p; fel[w]=2; w++; }
    else if(k=='M'){ u[2]+=intreg(&p); a[w]=u[2]; b[w]=intreg(&p); fel[w]=3; w++; }
    else if(k=='B'){ u[3]+=intreg(&p); a[w]=u[3]; fel[w]=4; w++; }
    else if(k=='N'){ d[w]=(i32)intreg(&p); fel[w]=5; w++; }
    while(p<end&&*p!='\n') p++; p++;
  }
  return w;
}
