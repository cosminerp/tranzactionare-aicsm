// Portofoliul MODEL2 in C (acelasi ca portofoliul_meu.py), pentru multe rulari. Toate matricele sunt n x N, randul d = ziua deciziei; r, cost, fk = ziua executiei (d+1).
#include <math.h>
#include <stdlib.h>
#include <string.h>
#define K 5
static void zs(double*x,int n,double t){ double m=0,s=0; for(int i=0;i<n;i++)m+=x[i]; m/=n; for(int i=0;i<n;i++)s+=(x[i]-m)*(x[i]-m); s=sqrt(s/n)+1e-12; double q=0; for(int i=0;i<n;i++){ x[i]=(x[i]-m)/s; if(x[i]>t)x[i]=t; if(x[i]<-t)x[i]=-t; q+=x[i]; } q/=n; for(int i=0;i<n;i++)x[i]-=q; }
static void rezolva(double A[K][K],double*b){ double M[K][K+1]; for(int i=0;i<K;i++){for(int j=0;j<K;j++)M[i][j]=A[i][j]; M[i][K]=b[i];} for(int c=0;c<K;c++){ int p=c; for(int i=c+1;i<K;i++) if(fabs(M[i][c])>fabs(M[p][c]))p=i; if(p!=c) for(int j=0;j<=K;j++){double t=M[c][j];M[c][j]=M[p][j];M[p][j]=t;} if(fabs(M[c][c])<1e-300)M[c][c]=1e-300; for(int i=0;i<K;i++) if(i!=c){ double f=M[i][c]/M[c][c]; if(f!=0) for(int j=c;j<=K;j++)M[i][j]-=f*M[c][j]; } } for(int i=0;i<K;i++) b[i]=M[i][K]/M[i][i]; }
static void proi(double*w,const double*G,const double*D,int n){ double A[K][K]={{0}},b[K]={0},tr=0; for(int i=0;i<n;i++) for(int a=0;a<K;a++){ b[a]+=G[i*K+a]*w[i]; for(int c=0;c<K;c++) A[a][c]+=G[i*K+a]*G[i*K+c]*D[i]; } for(int a=0;a<K;a++)tr+=A[a][a]; for(int a=0;a<K;a++)A[a][a]+=1e-9*tr; rezolva(A,b); for(int i=0;i<n;i++){ double s=0; for(int a=0;a<K;a++)s+=G[i*K+a]*b[a]; w[i]-=D[i]*s; } }
void m2(int d0,int d1,int N,int top,int lag,double plafon,const int*rg,const double*sA,const double*sL,const int*perm,const double*vol,const double*b1,const double*bm,const double*b2,const double*inc,const double*r,const unsigned char*are,const unsigned char*moare,const double*cost,double stres,const double*fk,double*out,float*Hout){
  double*w=calloc(N,8),*nou=calloc(N,8),*za=malloc(8*N),*zb=malloc(8*N),*z=malloc(8*N),*G=malloc(8*N*K),*D=malloc(8*N),*x=malloc(8*N),*zz=malloc(8*N); int*j=malloc(4*N),*u=malloc(4*N); char*in=malloc(N); int lim=(int)(1.3*top+1e-9);
  int L=lag+1; double*TX=calloc((size_t)L*N,8),*TV=calloc((size_t)L*N,8),*TK=calloc(L,8); int*TU=malloc(4*(size_t)L*N),*TN=calloc(L,4); for(int q=0;q<L;q++)TN[q]=-1;
  for(int d=d0;d<=d1;d++){ size_t o=(size_t)d*N; int m=0; memset(in,0,N); for(int i=0;i<N;i++) if(rg[o+i]<=lim) in[i]=1;
    // candidatele: scor finit (dupa permutare, daca exista)
    char*fi=malloc(N); for(int i=0;i<N;i++) fi[i]=in[i]&&isfinite(sA[o+i]+sL[o+i]); for(int i=0;i<N;i++) if(fi[i]){ int k=i; if(perm){ k=perm[i]; while(!fi[k])k=perm[k]; } za[m]=sA[o+k]; zb[m]=sL[o+k]; j[m++]=i; }
    int slot=(d-d0)%L; TN[slot]=-1; for(int i=0;i<N;i++) z[i]=NAN;
    if(m>=5){ zs(za,m,2.5); zs(zb,m,2.5); for(int i=0;i<m;i++)za[i]+=zb[i]; zs(za,m,2.5); for(int i=0;i<m;i++)z[j[i]]=za[i]; int n=0; for(int i=0;i<N;i++) if(isfinite(z[i])&&(rg[o+i]<=top||w[i]!=0)) u[n++]=i;
      if(n>=20){ for(int i=0;i<n;i++){ int a=u[i]; zz[i]=z[a]; D[i]=1/vol[o+a]; G[i*K]=1; G[i*K+1]=b1[o+a]; G[i*K+2]=bm[o+a]; G[i*K+3]=b2[o+a]; G[i*K+4]=inc[o+a]; } zs(zz,n,2.5); for(int i=0;i<n;i++)x[i]=D[i]*zz[i]; proi(x,G,D,n); double g=0; for(int i=0;i<n;i++)g+=fabs(x[i]); double k=1/g; for(int i=0;i<n;i++)x[i]/=g; double pl=plafon/n;
        for(int it=0;it<4;it++){ for(int i=0;i<n;i++){ if(x[i]>pl)x[i]=pl; if(x[i]<-pl)x[i]=-pl; } proi(x,G,D,n); g=0; for(int i=0;i<n;i++)g+=fabs(x[i]); for(int i=0;i<n;i++)x[i]/=g; k/=g; } for(int i=0;i<n;i++){ if(x[i]>1.05*pl)x[i]=1.05*pl; if(x[i]<-1.05*pl)x[i]=-1.05*pl; }
        TN[slot]=n; TK[slot]=k; for(int i=0;i<n;i++){ TU[slot*N+i]=u[i]; TX[slot*N+i]=x[i]; TV[slot*N+i]=vol[o+u[i]]; } } }
    free(fi); memset(nou,0,8*N); int s2=d-lag>=d0?(d-lag-d0)%L:-1; int n=s2>=0?TN[s2]:-1; if(n>0){ double k=TK[s2]; for(int i=0;i<n;i++){ int a=TU[s2*N+i]; double v=TV[s2*N+i],c=cost[o+a]*stres,b=cbrt(1.5*c*.016/(v*.05/sqrt(7.)))*k/v,df=TX[s2*N+i]-w[a]; nou[a]=fabs(df)>b? TX[s2*N+i]-(df>0?b:-b) : w[a]; } }
    double g=0,co=0,f=0,ex=0,ro=0; int nr=0; for(int i=0;i<N;i++){ if(!are[o+i]) nou[i]=0; double t=fabs(nou[i]-w[i]); if(t>0){ co+=t*cost[o+i]*stres; ro+=t; } if(nou[i]!=0){ g+=nou[i]*r[o+i]; f-=nou[i]*fk[o+i]; ex+=fabs(nou[i]); nr++; } if(Hout)Hout[o+N+i]=(float)nou[i]; w[i]=nou[i]*(1+r[o+i]); if(moare[o+i]&&w[i]!=0){ co+=fabs(w[i])*cost[o+i]*stres; w[i]=0; } }
    double*q=out+(size_t)(d-d0)*6; q[0]=g;q[1]=co;q[2]=f;q[3]=ex;q[4]=ro;q[5]=nr; }
  free(w);free(nou);free(za);free(zb);free(z);free(G);free(D);free(x);free(zz);free(j);free(u);free(in);free(TX);free(TV);free(TK);free(TU);free(TN); }
