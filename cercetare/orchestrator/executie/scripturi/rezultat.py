"""Adună totul în livrare/rezultat.json: toate cele 12 politici, pe zilele de alegere, de verificare și împreună, pe trepte de spread și de volatilitate."""
from analiza import *
R=incarca(); s=R['spr'].astype(float); v=R['vol'].astype(float); b=R['bloc']; zi=R['zi']; tr=np.digitize(s,[2,5,10]); tv=np.digitize(v,[51.8,80.5]); rr=lambda x,n=2:None if x is None or not np.isfinite(x) else round(float(x),n)
def fisa(nume,k):
    o={'decizii':int(k.sum())}; ci=R['1_imediat|c|cost']
    for rg,et in (('c','conservator'),('o','optimist')):
        if '%s|%s|cost'%(nume,rg) not in R: continue
        c=R['%s|%s|cost'%(nume,rg)]; ti=R['%s|%s|tip'%(nume,rg)]; dt=R['%s|%s|dt'%(nume,rg)]; m,e=med(c,b,k); f=k&(ti==1); q={'medie':rr(m),'eroare':rr(e)}
        if rg=='c':
            q|={'mediana':rr(np.nanmedian(c[k])),'p90':rr(np.nanpercentile(c[k],90)),'umplut_pasiv_pct':rr(100*f.sum()/k.sum(),1),'timp_umplere_median_s':rr(np.median(dt[f]),0) if f.any() else None,'timp_umplere_mediu_s':rr(dt[f].mean(),0) if f.any() else None,'mutari_medii':rr(R[nume+'|c|mut'][k].mean())}
            if nume!='1_imediat':
                z=k&np.isfinite(c); d,ed=med(ci-c,b,z); q|={'economie_fata_de_imediat':rr(d),'eroare_economie':rr(ed),'t':rr(d/ed,1)}
                q['selectie_adversa_fata_de_pretul_de_umplere']={x:[rr(y) for y in med(R['%s|c|%s'%(nume,c2)],b,k)] for x,c2 in (('la umplere','fm0'),('1 min','fp60'),('5 min','fp300'),('30 min','fp1800'),('60 min','fp3600'))}
                q['selectie_adversa_fata_de_mijlocul_de_la_umplere']={x:[rr(y) for y in med(R['%s|c|%s'%(nume,c2)],b,k)] for x,c2 in (('1 min','fm60'),('5 min','fm300'),('30 min','fm1800'),('60 min','fm3600'))}
            if nume.startswith('12'):
                u=k&(ti==-1); q|={'neumplut_pct':rr(100*u.sum()/k.sum(),2),'miscarea_pierduta_pb_la_cele_neumplute':rr(R['m1800'][u].mean()) if u.any() else None}
        o[et]=q
    return o
Z={'20-21.12 (alegere)':zi<2,'22-23.12 (verificare)':zi>=2,'toate 4 zilele':zi>=0}; TS=['sub 2','2-5','5-10','peste 10']; TV=['linistit (sub 52 pb/ora)','mediu (52-80)','agitat (peste 80)']; P={}
for nume,_ in POL:
    P[nume]={}
    for z,k in Z.items(): P[nume][z]={'toate':fisa(nume,k),'spread':{TS[i]:fisa(nume,k&(tr==i)) for i in range(4)},'volatilitate':{TV[j]:fisa(nume,k&(tv==j)) for j in range(3)}}
def F(s,v): x=s/v; tau=.2+3.5*x+85*x*x; p=1-np.exp(-15/tau); im=5.2+.5*s; um=np.maximum(2.85+.40*s+.0065*v,im-3); return im-p*(im-um),tau*p
f,ta=F(s,v); c=R['3_asteapta_15m|c|cost'].astype(float); dt=R['3_asteapta_15m|c|dt']/60.; ver={}
for z,k0 in list(Z.items())[:2]:
    ver[z]={}
    for i in range(4):
        k=k0&(tr==i); m,e=med(c,b,k); ver[z][TS[i]]={'real':rr(m),'eroare':rr(e),'formula':rr(f[k].mean()),'trece':bool(m<=f[k].mean()+e),'asteptare_reala_min':rr(dt[k].mean()),'asteptare_formula_min':rr(ta[k].mean())}
J=lambda n:json.load(open(W+n)); O=dict(tema='executie',date='Kraken Futures la secundă, 20–23.12.2026 (4 zile), 183.712 decizii (jumătate cumpărare, jumătate vânzare), 30 de piețe; ordin de 300 USD; latență 1 s',unitati='puncte de bază pe o latură, cu comision, față de mijlocul de la decizie; erori pe blocuri de o oră',ales='3_asteapta_15m',politici=P,verificarea_formulei=ver,pe_piete=J('pe_piete.json')['piete'],ore_in_care_asteptarea_e_mai_ieftina=dict(zip(['trepte: [ore, % ore, percentila 5 a economiei, cea mai proasta ora]'],[J('pe_piete.json')['ore']])),agitatie=J('pe_piete.json')['agitatie'],conditionat=J('conditionat.json'),observatii_cerute=J('inteligent.json'),robustete=J('robust.json'),aplicare={k:x for k,x in json.load(open('/home/claude/orch/s_executie/livrare/cost_kraken_executie.json')).items() if k!='piete'})
json.dump(O,open('/home/claude/orch/s_executie/livrare/rezultat.json','w'),ensure_ascii=False,indent=1); print('scris'); print(json.dumps(ver,ensure_ascii=False,indent=0)[:1500])
for n in ('1_imediat','3_asteapta_15m','12_renunta_30m'):
    q=P[n]['toate 4 zilele']; print(n,[(t,q['spread'][t]['conservator']) for t in TS][:1], q['toate'])
