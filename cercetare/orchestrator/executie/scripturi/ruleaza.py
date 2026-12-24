"""Rulează toate politicile pe toate piețele (eșantionul comun: 120 min) și salvează deciziile. python3 ruleaza.py [Q]"""
import sys,time; from baza import *
Q=float(sys.argv[1]) if len(sys.argv)>1 else 300.0; out=W+('dec_%d/'%Q); os.makedirs(out,exist_ok=True); t00=time.time(); H=(60,300,1800,3600)
def marcaj(p,te,ti,pt,sens):
    o={}; f=ti==1
    for h in H:
        e=te+h; ok=f&(e<NS); e2=np.where(ok,e,0); ok&=(p.varsta[e2]<=VAL); m=p.mid[e2]; mf=p.mid[np.minimum(te,NS-1)]
        o['fp%d'%h]=np.where(ok,-sens*(m-pt)/pt*1e4,np.nan).astype('f4')      # pozitiv = împotriva noastră, față de prețul de umplere
        o['fm%d'%h]=np.where(ok,-sens*(m-mf)/mf*1e4,np.nan).astype('f4')      # față de mijlocul din clipa umplerii
    o['fm0']=np.where(f,-sens*(p.mid[np.minimum(te,NS-1)]-pt)/pt*1e4,np.nan).astype('f4'); return o
info={}
for s in (sys.argv[2:] or simboluri()):
    p=Piata(s); t=decizii(p,7205); 
    if len(t)==0: info[s]=dict(n=0,salt_pasi=p.salt); continue
    spr,vol=p.trasaturi(t); k=np.isfinite(spr)&np.isfinite(vol); t,spr,vol=t[k],spr[k],vol[k]
    if len(t)==0: info[s]=dict(n=0,salt_pasi=p.salt); continue
    R={'t':np.concatenate([t,t]),'sens':np.repeat([1,-1],len(t)).astype('i1'),'spr':np.tile(spr,2).astype('f4'),'vol':np.tile(vol,2).astype('f4'),'spr0':np.tile(p.spr[t],2).astype('f4')}
    for h in (300,900,1800,3600,7200):
        m=(p.mid[t+h]-p.mid[t])/p.mid[t]*1e4; R['m%d'%h]=np.concatenate([m,-m]).astype('f4')
    for h in (60,300,1800):      # mișcarea de dinainte, în sensul ordinului (cunoscută la decizie)
        z=np.maximum(t-h,0); ok=(t>=h)&(p.varsta[z]<=VAL); m=np.where(ok,(p.mid[t]-p.mid[z])/p.mid[z]*1e4,np.nan); R['r%d'%h]=np.concatenate([m,-m]).astype('f4')
    q=(p.qb[t]-p.qa[t])/np.maximum(p.qb[t]+p.qa[t],1e-9); R['dez']=np.concatenate([q,-q]).astype('f4')   # dezechilibrul primului nivel, + = de partea noastră
    for nume,kw in POL:
        for rg,opt in (('c',0),('o',1)):
            if nume=='1_imediat' and opt: continue
            L=[]
            for sens in (1,-1):
                r=simuleaza(p,t,sens,optim=opt,Q=Q,**kw); d={'cost':r['cost'].astype('f4'),'tip':r['tip'],'dt':(r['texec']-t).astype('i4'),'mut':r['mutari'],'pret':r['pret'].astype('f4')}
                if opt==0: d|=marcaj(p,r['texec'],r['tip'],r['pret_ticks'],sens)
                L.append(d)
            for c in L[0]: R['%s|%s|%s'%(nume,rg,c)]=np.concatenate([L[0][c],L[1][c]])
    np.savez(out+s+'.npz',**R); info[s]=dict(n=len(t),spr=float(np.median(spr)),vol=float(np.median(vol)),salt_pasi=p.salt,salt_pb=p.salt/np.median(p.mid[t])*1e4,salt_medie=p.salt_medie)
    print(s,info[s],round(time.time()-t00,1),flush=True)
json.dump(info,open(W+'info_%d.json'%Q,'w'),indent=1)
