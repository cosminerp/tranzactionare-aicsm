"""sim3 (C) față de o implementare naivă în Python, pe piețe mici, toate zilele DEV."""
from alegere import *
import bisect
def naiv(P,m,k,lat=1000,Q=100.,cap=300.,dbb=7.):
    d=P.d[m]; tick=float(d['tick']); w=latime(P,1,k)[m]; E=len(d['et']); et,ep,ep0,eq,ef,em=[d[c].tolist() for c in ('et','ep','ep0','eq','ef','em')]; F,V,hs,soc,rata,adv=[d[c] for c in ('F','V','hs','soc','rata','adv')]
    it=[i for i in range(E) if ef[i]<2 and em[i]>0]; tt=[et[i] for i in it]; pos=cash=0.; tdes=0.; rem=[-1.,-1.]; gata=[0,0]; zi=np.zeros(P.NZ); eq0=0.; rz=0.; ie=0; nf=0; f_=0.
    for i in range(P.NM):
        T=i*60000; z=i//1440
        if i%1440==0: rz=0.
        f0=F[i]; ww=float(w[i]) if f0>0 else 0.
        if f0>0: f_=f0
        if i%60==0 and pos: cash-=pos*V[i]*rata[i//60]
        if pos and (T-tdes)/60000>=1440: sg=1 if pos>0 else -1; px=V[i]*(1-sg*(hs[i]+1)*1e-4); cash+=pos*px-abs(pos)*px*5e-4; pos=0.; rem=[-1.,-1.]; gata=[T+lat]*2; nf+=1
        while ie<E and et[ie]<T+60000:
            t=et[ie]; fe=ef[ie]; e=ie; ie+=1
            if not(ww>0) and pos==0: continue
            j=bisect.bisect_right(tt,t-lat)-1                                  # ultima tranzacție cunoscută la t-latență
            if fe>=2:
                j2=bisect.bisect_right(it,e)-1
                if j2<0: continue
                f=em[it[j2]]
            else:
                # aceeași ordine ca în C: caut înapoi din e
                e1=e-1; n=0
                while e1>=0 and not(ef[e1]<2 and em[e1]>0 and et[e1]<=t-lat):
                    e1-=1; n+=1
                    if n>=399: e1=-1; break
                if e1<0: continue
                e2=e1+1
                while e2<e and not(ef[e2]<2 and em[e2]>0): e2+=1
                kp,tp,kn,tn=em[e1],et[e1],em[e2],et[e2]; f=kp+(kn-kp)*((t-lat-tp)/(tn-tp)) if tn>tp else kp
            W=ww if ww>0 else hs[i]+5
            for s in (0,1):
                if fe not in (s,2+s): continue
                sg=1 if s==0 else -1; pu=pos*f; inch=pu*sg<0; v=(t-tdes)/60000 if pos else 0.; u=max(-1,min(1,pu/cap)); dd=0. if inch else max(W+sg*u*W,.5*W); pr=f*(1-sg*dd*1e-4)
                iP=np.floor(pr/tick+1e-6) if s==0 else np.ceil(pr/tick-1e-6); g=ep0[e]*(1-sg*(0 if inch else dbb)*1e-4); ig=np.floor(g+1e-6) if s==0 else np.ceil(g-1e-6); iP=min(iP,ig) if s==0 else max(iP,ig)
                des=not soc[i] and ww>0 and rz<.05*adv[z]; q=abs(pu) if inch else (min(Q,cap-abs(pu)) if des else 0.)
                if not inch and q<10: q=0.
                if rem[s]<0 or t>=gata[s]: rem[s]=q/f
                rem[s]=min(rem[s],q/f)
                if rem[s]<=0: continue
                lov=(iP>ep[e] if s==0 else iP<ep[e]) if fe<2 else (iP>=ep[e] if s==0 else iP<=ep[e])
                if not lov: continue
                x=min(rem[s],eq[e]); px=iP*tick; rem[s]-=x; gata[s]=t+lat; a=abs(pos)
                if pos*sg>=0: tdes=(tdes*a+t*x)/(a+x)
                elif x>a: tdes=t
                pos+=sg*x; cash-=sg*x*px+x*px*2e-4; rz+=x*px; nf+=1
                if abs(pos)*px<1e-6: pos=0.
        if (i+1)%1440==0: e_=cash+pos*V[i+1]; zi[z]=e_-eq0; eq0=e_
    return zi,nf
P=Piete(['PF_RIVERUSD','PF_SOXSUSD','PF_PORTALUSD'])
for m,pf in enumerate(P.pf):
    for k in (1.,2.):
        P1=Piete([pf]); r=ruleaza3(P1,latime(P1,1,k),dbb=7.,x1=1,wies=0.,Gmax=1e12,Nmax=1e12,k_net=0.,umpleri=True); t=time.time(); z,n=naiv(P1,0,k); a=r['net'][0].copy(); print(pf,k,'C %.3f USD, %d umpleri | naiv %.3f, %d | diferența maximă pe zi (fără ultima) %.4f'%(a.sum(),len(r['fil']),z.sum(),n,np.abs(a[:-1]-z[:-1]).max()),round(time.time()-t,1),'s')
