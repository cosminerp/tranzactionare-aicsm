from analiza import *
R=incarca(); D=R['zi']<2; V=~D; s=R['spr'].astype(float); v=R['vol'].astype(float); b=R['bloc']; tr=np.digitize(s,[2,5,10]); et=['<2','2-5','5-10','>10']
q=np.quantile(v[D],[1/3,2/3]); tv=np.digitize(v,q); print('praguri volatilitate (treimi pe 20-21):',q.round(1))
def ols(X,y,b,L=3):
    A=np.linalg.inv(X.T@X); be=A@X.T@y; e=y-X@be; u=b-b.min(); S=np.stack([np.bincount(u,X[:,j]*e) for j in range(X.shape[1])],1); M=S.T@S
    for l in range(1,L+1): g=S[l:].T@S[:-l]; M+=(1-l/(L+1))*(g+g.T)
    return be,A@M@A
for nume in ('3_asteapta_15m','10_treapta_30m','1_imediat'):
    c=R[nume+'|c|cost'].astype(float); 
    for et2,X,k in (('1,s',lambda k:np.c_[np.ones(k.sum()),s[k]],D),('1,s,vol',lambda k:np.c_[np.ones(k.sum()),s[k],v[k]],D),('1,vol',lambda k:np.c_[np.ones(k.sum()),v[k]],D)):
        be,C=ols(X(k),c[k],b[k]); print(nume,et2,'coef',be.round(4),'se',np.sqrt(np.diag(C)).round(4))
print('\ncelule 20-21: cost pasiv 15m / imediat, pe spread x volatilitate')
c=R['3_asteapta_15m|c|cost']; ci=R['1_imediat|c|cost']
for i in range(4):
    for j in range(3):
        k=D&(tr==i)&(tv==j)
        if k.sum()<200: continue
        m,e=med(c,b,k); mi,ei=med(ci,b,k); d,ed=med(ci-c,b,k); print('%-5s vol%d n=%6d s=%.2f vol=%.0f pasiv %.2f±%.2f imediat %.2f economie %.2f±%.2f'%(et[i],j,k.sum(),s[k].mean(),v[k].mean(),m,e,mi,d,ed))
