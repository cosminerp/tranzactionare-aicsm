"""Economia valurilor: o vânzare grăbită pornește de la cel mai bun bid (primul preț) și coboară. Un ordin de 100 USD ținut mereu la d pb SUB cel mai bun bid (mutat imediat) s-ar umple dacă valul trece de el.
Net = evaluare la h − preț − 2 pb. Numai DEV. Arată plafonul teoretic al unui formator care se mută repede."""
from motor import *
D=(0.01,2,4,7,10,15,20,30,45,70,100,150); H=(5,60,300,1800,3600)
def val(pf):
    p=ia(pf); 
    if p.n<200 or not p.are_bin: return None
    V=valoare(p); t=p.e_ts; s=p.e_sg; nou=np.r_[True,(s[1:]!=s[:-1])|(t[1:]-t[:-1]>10)]; g=np.cumsum(nou)-1; i0=np.flatnonzero(nou); n=len(i0); p0=p.px[i0]; sg=s[i0].astype(float); tt=t[i0]/1000
    d=sg[g]*(p.px-p0[g])/p0[g]*1e4        # cât de departe de cel mai bun preț s-a tranzacționat, pb (>=0)
    lic=np.zeros(n); f=p.meta['fel']; tip=p.e_fel[i0]; zi=((tt-T0)//86400).astype(int); r={}
    YY={h:V_la(p,V,tt+h) for h in H}
    for dd in D:
        u=np.minimum(np.bincount(g,np.where(d>dd,p.usd,0),n),100.); k=u>0; P=p0*(1+sg*dd/1e4); R=[]
        for h in H: y=-sg*(YY[h]-P)/P*1e4-2; R.append(medie_zile(y[k],u[k],zi[k])[:2])
        y5=np.nan_to_num(-sg*(YY[300]-P)/P*1e4-2); r[dd]=dict(n=int(k.sum()),usd_zi=float(u.sum()/len(np.unique(zi))),R=R,castig_zi=float((y5*u).sum()/1e4/len(np.unique(zi))),pe_tip={f[j]:(int((k&(tip==j)).sum()),float((y5*u)[k&(tip==j)].sum()/max(u[k&(tip==j)].sum(),1e-9))) for j in range(len(f))})
    return r,len(np.unique(zi)),n
if __name__=='__main__':
    tot={d:0. for d in D}
    for pf in json.load(open(W+'pre.json')):
        x=val(pf)
        if not x: continue
        r,nz,n=x; print('%s: %d zile, %d valuri pe zi'%(pf,nz,n/nz))
        for d in D:
            q=r[d]; tot[d]+=q['castig_zi']; print('   d=%5.0f n/zi %7.1f USD/zi %8.0f net 5s %6.1f±%.1f 1m %6.1f±%.1f 5m %6.1f±%.1f 30m %6.1f±%.1f 60m %6.1f±%.1f | USD/zi %6.2f'%((d,q['n']/nz,q['usd_zi'])+tuple(z for a in q['R'] for z in a)+(q['castig_zi'],)),'|',' '.join('%s %d:%.0f'%(k[:6],a,b) for k,(a,b) in q['pe_tip'].items() if a>20))
    print('total USD/zi pe piețele de sus:',{d:round(v,2) for d,v in tot.items()})
