from analiza import *
R=incarca(); v=R['vol'].astype(float); b=R['bloc']; s=R['spr'].astype(float); tr=np.digitize(s,[2,5,10]); et=['<2','2-5','5-10','>10','toate']
c=R['3_asteapta_15m|c|cost'].astype(float); ci=R['1_imediat|c|cost'].astype(float); o={}
def cinci(x,nume,k0=None):
    print('\n==',nume,'(cincimi, x = in unitati de volatilitate pe orizont; 1 = impotriva sensului ordinului, 5 = in sensul lui)'); o[nume]={}
    for i in range(5):
        k=np.isfinite(x)&((tr==i) if i<4 else True); q=np.quantile(x[k],[.2,.4,.6,.8]); g=np.digitize(x,q); l='%-6s'%et[i]; L=[]
        for j in range(5):
            z=k&(g==j); a,e=med(c,b,z); a2,_=med(ci,b,z); l+=' | %+.1f: %.2f±%.2f / %.2f'%(x[z].mean(),a,e,a2); L.append([round(float(x[z].mean()),2),round(a,2),round(float(e),2),round(a2,2)])
        o[nume][et[i]]=L; print(l)
print('format: x mediu: pasiv15±se / imediat')
cinci(R['m300']/(v*np.sqrt(300/3600)),'miscarea VIITOARE 5 min'); cinci(R['m3600']/v,'miscarea VIITOARE 60 min')
cinci(R['r60']/(v*np.sqrt(1/60)),'miscarea DE DINAINTE 1 min'); cinci(R['r300']/(v*np.sqrt(300/3600)),'miscarea DE DINAINTE 5 min'); cinci(R['r1800']/(v*np.sqrt(.5)),'miscarea DE DINAINTE 30 min'); cinci(R['dez'].astype(float),'dezechilibrul primului nivel')
json.dump(o,open(W+'conditionat.json','w'),indent=1,ensure_ascii=False)
