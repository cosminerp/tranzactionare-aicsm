"""Simulatorul C față de modulul Python, decizie cu decizie, pe rândurile reale din baze."""
import sys,time; sys.path.insert(0,'/home/claude/orch/s_executie/livrare'); from baza import *; from executie import *
g=np.random.default_rng(7); t0=time.time(); tot=dif=0; mx=0; ut={}
CFG=dict(POL); 
for s in ('BTC','NEAR','RIVER','STRK','PEPE','XAU','XMR','DOGE'):
    p=Piata(s); x=np.load(W+'brut/%s.npy'%s); sec=(x[:,0]-SEC0).astype(int); t=decizii(p,7205); t=np.sort(g.choice(t,60,replace=False)).astype('i4')
    for nume in ('1_imediat','2_asteapta_5m','4_asteapta_30m','7_asteapta_30m_la60s','8_fix_30m','10_treapta_30m','12_renunta_30m'):
        kw=CFG[nume]
        for opt in (0,1):
            for reg in (0,1):
                for sens in (1,-1):
                    r=simuleaza(p,t,sens,optim=opt,regula=reg,**kw)
                    for i,t1 in enumerate(t):
                        P=Politica(limita_s=kw['T'],verifica_s=kw.get('N',10),treapta=bool(kw.get('treapta',0)),renunta=bool(kw.get('renunta',0)),optimist=bool(opt)); o=ExecutorPasiv(sens,p.tick,300.0,P,p.salt)
                        j=np.searchsorted(sec,t1,'right')-1; q=x[j]; f=lambda q,se: (se,q[1],q[2],q[5],q[8],q[6] if reg==0 else None,q[3]*q[1],q[4]*q[2])
                        o.cotatie(*f(q,int(t1)+SEC0)); 
                        # prima cotație are vârsta ei: decizia cere sub 15 s; după ea vin rândurile reale
                        o.st=(int(sec[j])+SEC0,)+o.st[1:]
                        k=j+1
                        while not o.r.gata: o.cotatie(*f(x[k],int(sec[k])+SEC0)); k+=1
                        z=o.r; tot+=1; c=r['cost'][i]; ok=({'umplut':1,'trecut_pe_imediat':0,'renuntat':-1}[z.stare]==r['tip'][i]) and z.secunde==r['texec'][i]-t1 and z.mutari==r['mutari'][i] and (z.cost_pb is None or abs(z.cost_pb-c)<1e-6)
                        if not ok:
                            dif+=1; ut.setdefault((s,nume,opt,reg),[]).append((sens,int(t1),z.stare,z.secunde,z.mutari,z.cost_pb,int(r['tip'][i]),int(r['texec'][i]-t1),int(r['mutari'][i]),float(c)))
    print(s,tot,dif,round(time.time()-t0,1),flush=True)
for k,v in list(ut.items())[:8]: print(k,len(v),v[:2])
