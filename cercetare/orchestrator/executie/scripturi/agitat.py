from analiza import *
R=incarca(); s=R['spr'].astype(float); v=R['vol'].astype(float); b=R['bloc']; c=R['3_asteapta_15m|c|cost'].astype(float); ci=R['1_imediat|c|cost'].astype(float); d=ci-c; tr=np.digitize(s,[2,5,10]); et=['<2','2-5','5-10','>10','toate']; o={'agitatie':{},'ore':{},'piete':{}}
print('economia dupa volatilitatea pe ora (toate zilele)')
for lo,hi in ((0,50),(50,100),(100,200),(200,300),(300,500),(500,1e9)):
    k=(v>=lo)&(v<hi); m,e=med(d,b,k); a,_=med(c,b,k); i,_=med(ci,b,k); u=len(np.unique(b[k])); print('  vol %4.0f-%-4.0f n=%6d ore=%3d piete=%2d economie %.2f±%.2f pasiv %.2f imediat %.2f'%(lo,min(hi,9999),k.sum(),u,len(set(R['sim'][k])),m,e,a,i)); o['agitatie']['%d-%d'%(lo,min(hi,9999))]=[int(k.sum()),u,round(float(m),2),round(float(e),2),round(float(a),2),round(float(i),2)]
print('ore in care asteptarea e mai ieftina')
for i in range(5):
    k=(tr==i) if i<4 else np.ones(len(s),bool); g=b[k]-b[k].min(); n=np.bincount(g); x=np.bincount(g,d[k])[n>=20]/n[n>=20]; o['ore'][et[i]]=[len(x),round(100*float((x>0).mean()),1),round(float(np.percentile(x,5)),2),round(float(x.min()),2)]; print('  ',et[i],o['ore'][et[i]])
print('pe piete: n, spread, vol, imediat, pasiv, optimist, economie±se, umplut 5m/15m, asteptare med/medie s, ore mai ieftine')
for a in np.unique(R['sim']):
    k=R['sim']==a; n=k.sum(); 
    if n<300: continue
    m,e=med(d,b,k); dt=R['3_asteapta_15m|c|dt'][k]; g=b[k]-b[k].min(); nn=np.bincount(g); x=np.bincount(g,d[k])[nn>=20]/nn[nn>=20]
    r=dict(decizii=int(n),spread_pb=round(float(np.median(s[k])),2),vol_ora_pb=round(float(np.median(v[k])),0),imediat_pb=round(float(ci[k].mean()),2),pasiv_pb=round(float(c[k].mean()),2),pasiv_optimist_pb=round(float(R['3_asteapta_15m|o|cost'][k].mean()),2),economie_pb=round(float(m),2),eroare_pb=round(float(e),2),umplut_5min_pct=round(100*float((R['2_asteapta_5m|c|tip'][k]==1).mean()),1),umplut_15min_pct=round(100*float((R['3_asteapta_15m|c|tip'][k]==1).mean()),1),asteptare_mediana_s=int(np.median(dt)),asteptare_medie_s=int(dt.mean()),ore_mai_ieftin_pct=round(100*float((x>0).mean())))
    o['piete'][str(a)]=r; print('  %-6s'%a,*r.values())
json.dump(o,open(W+'pe_piete.json','w'),indent=1,ensure_ascii=False)
