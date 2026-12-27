"""Contul prudent cu pozitii de cel putin 200 USD. Regula de hotarare, scrisa inainte de cifre (27.12.2026): pragul de 200 USD e al proprietarului, nu se alege dupa rezultate;
marimea = cea mai mare la care sansa de a atinge oprirea de la -20% intr-un an, cu frana, ramane cel mult 10% daca viitorul aduce jumatate din castigul mediu din trecut."""
import sys, json; sys.path[:0]=['/home/claude/orch/s_convingere/lucru','/home/claude/orch/comun','/home/claude/orch/pk4']
import numpy as np, proba_directie as B
from importlib.machinery import SourceFileLoader
import importlib.util
def modul(nume, cale):
    s=importlib.util.spec_from_file_location(nume,cale); m=importlib.util.module_from_spec(s); sys.modules[nume]=m; s.loader.exec_module(m); return m
# ponderi.py livrat, cu parametrii lui
P=json.loads(open('/home/claude/orch/pk4/pariuai/cont_ai/protocol.py',encoding='utf-8').read().split('r"""')[1].split('"""')[0])['parametri']
src=open('/home/claude/orch/pk4/pariuai/cont_ai/ponderi.py',encoding='utf-8').read().replace('from .regula import P',''); W_={'P':P}; exec(compile(src,'ponderi','exec'),W_)
ids=['trend_btc_eth','trend_saptamanal','model2']; fam=['trend','trend','model']; parti=[1.,1.,1.]; RED=np.array([1.,1.,.5])
z0=min(B.IST[s]['de_la'] for s in ids); zi0=int(B.E0[B.d0]); zf=int(B.E0[B.d0+B.n-1])
nz=zf-z0+2; R=np.full((nz,3),np.nan); E=np.full((nz,3),np.nan)
for j,s in enumerate(ids):
    x=B.IST[s]; i=x['de_la']-z0; L=min(len(x['net']),nz-i); R[i:i+L,j]=x['net'][:L]; E[i:i+L,j]=x['expunere'][:L]
M=np.zeros((B.n,3)); m=np.zeros(3)
for d in range(1,nz):
    zi=z0+d
    if zi%7==0:
        e=np.nan_to_num(E[max(0,d-60):d]).mean(0); m=W_['muta'](m,W_['tinta'](R[:d],fam,parti,P['tinta_vol']),e,P['levier'])
    if 0<=zi-zi0<B.n: M[zi-zi0]=m
T=sum(M[:,[j]]*RED[j]*B.W[s][B.d0:B.d0+B.n] for j,s in enumerate(ids))                      # tinta neta pe 1 USD de cont
r=np.nan_to_num(np.clip(B.r[B.d0:B.d0+B.n],-.9,3.)); c=np.nan_to_num(B.cst[B.d0:B.d0+B.n],nan=.003); f=np.nan_to_num(B.fin[B.d0:B.d0+B.n]); viu=np.isfinite(B.r[B.d0:B.d0+B.n]); med=np.nan_to_num(B.med[B.d0:B.d0+B.n]); AN=365**.5
rl=np.nan_to_num(np.clip(B.r,-.5,.5))
def ruleaza(g=1.,prag=200.,rescal=True,E0=1e4,cmax=3.,ordin=100.,hist=.5,Tt=T,volum=.01):
    h=np.zeros(B.N); net=np.zeros(B.n); ct=np.zeros(B.n); br=np.zeros(B.n); nr=np.zeros(B.n); rul=np.zeros(B.n); sub=np.zeros(B.n); inch=[]; C=np.ones(B.n); pn=np.zeros(B.N); mari=np.zeros(B.N)
    for d in range(B.n):
        t=Tt[d]*g*E0; t=np.where(viu[d],t,0.)
        if volum: L=np.maximum(med[d]*volum,0); t=np.clip(t,-L,L)
        if prag:
            cc=1.; ist=rl[B.d0+d-60:B.d0+d]; v0=(ist@t).std()
            for _ in range(6 if rescal else 1):
                tine=(np.abs(t*cc)>=prag)|((h!=0)&(np.sign(h)==np.sign(t))&(np.abs(t*cc)>=prag*hist))
                if not tine.any(): break
                if rescal: v=(ist@np.where(tine,t,0)).std(); cn=min(cmax,v0/v) if v>0 else 1.; 
                else: cn=1.
                if abs(cn-cc)<.01: cc=cn; break
                cc=cn
            tine=(np.abs(t*cc)>=prag)|((h!=0)&(np.sign(h)==np.sign(t))&(np.abs(t*cc)>=prag*hist)); w=np.where(tine,t*cc,0.); C[d]=cc
            la=np.where((w==0)|(np.sign(w)!=np.sign(h))|(h==0),w,np.where(np.abs(w-h)>=np.maximum(ordin,.25*np.abs(h)),w,h))
        else:
            la=np.where(np.abs(t-h)>=10,t,np.where(t==0,0,h))
        dl=np.abs(la-h); cost=(dl*c[d]).sum()
        gata=(h!=0)&((la==0)|(np.sign(la)!=np.sign(h)))
        for j in np.flatnonzero(gata): inch.append((pn[j]-dl[j]*c[d][j],mari[j]))
        pn[gata]=0; mari[gata]=0; pn-=np.where(gata,0,dl*c[d]); mari=np.maximum(mari,np.abs(la)); 
        g1=la*(r[d]-f[d]); net[d]=(g1.sum()-cost)/E0; pn+=g1; ct[d]=cost/E0; br[d]=np.abs(la).sum()/E0; rul[d]=dl.sum()/E0; nr[d]=(la!=0).sum(); sub[d]=((la!=0)&(np.abs(la)<prag*.5 if prag else np.abs(la)<200)).sum(); h=la*(1+r[d]); 
    return dict(net=net,cost=ct,brut=br,nr=nr,rul=rul,sub=sub,inch=np.array(inch),C=C)
TR=((.20,0.),(.13,.5),(.08,.75))
def boot(x,medie=.5,nr=4000,bloc=20):
    x=x-x.mean()*(1-medie); i=np.random.default_rng(5).integers(0,len(x)-bloc,(nr,19)); y=x[(i[:,:,None]+np.arange(bloc)).reshape(nr,-1)[:,:365]]; e=np.zeros(nr); v=np.zeros(nr); op=np.zeros(nr,bool); mx=np.zeros(nr)
    for d in range(365):
        dd=v-e; q=np.ones(nr)
        for l,k in sorted(TR): q=np.where(dd>=l,k,q)
        e=e+np.where(op,0,y[:,d]*q); v=np.maximum(v,e); mx=np.maximum(mx,v-e); op|=(v-e)>=.20
    return round(100*op.mean(),1),round(100*e.mean(),1),round(100*(e<0).mean(),1),round(100*np.median(mx),1)
def arata(nume,S):
    x=S['net']; o={}
    for et,q in (('tot',slice(None)),('pana 2024',slice(0,903)),('2025-26',slice(903,None))):
        y=x[q]; cv=np.cumsum(y); o[et]=(round(y.mean()/y.std()*AN,2),round(y.mean()*36500,1),round(100*(np.maximum.accumulate(cv)-cv).max(),1))
    I=S['inch']; b=boot(x)
    print(f"{nume:34s} Sharpe/an%/scadere tot {o['tot']} | <=2024 {o['pana 2024']} | 25-26 {o['2025-26']} | osc/an {x.std()*AN*100:.1f}% zi {x.std()*1e4:.0f} USD | cost/an {S['cost'].mean()*36500:.1f}% | brut {S['brut'].mean():.2f} | poz {S['nr'].mean():.0f} | poz mijl {np.median(I[:,1]) if len(I) else 0:.0f} USD, castig mijl +{np.median(I[I[:,0]>0,0]):.1f} / {np.median(I[I[:,0]<=0,0]):.1f} | -20% in 1 an (jumatate din castig): {b[0]}%, an pe minus {b[2]}%",flush=True); return o
if __name__=='__main__':
    print('M azi',M[-1],'exp bruta tinta',np.abs(T).sum(1).mean(),np.abs(T[-1]).sum(), 'poz >=200:',(np.abs(T[-1])*1e4>=200).sum(),'din',(T[-1]!=0).sum())
    arata('ca azi, la marime intreaga',ruleaza(1.,0))
    for g in (1.,1.5,2.,2.5,3.,4.):
        arata(f'x{g}, fara prag',ruleaza(g,0)); arata(f'x{g}, min 200, risc pastrat',ruleaza(g,200.)); arata(f'x{g}, min 200, fara intindere',ruleaza(g,200.,False))
