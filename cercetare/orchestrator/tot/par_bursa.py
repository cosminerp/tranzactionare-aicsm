import json, sys, time, numpy as np, pandas as pd
sys.path[:0]=['../../..', '.']
from pariuai.bursa import fonduri as Fo, calcul as C
def panoul(zile=None):
    z=np.load('date/tot/pret.npz',allow_pickle=True); P0=[str(x) for x in z['piete']]; P=list(np.load('lucru/piata.npz')['P'].astype(str)); j=[P0.index(p) for p in P]; t=slice(-zile,None) if zile else slice(None)
    a,c,o,h,l,v=(z[k].astype(float)[t] for k in 'acohlv'); a[a<=0]=np.nan; ac=C.curata(a); k=ac/c; return P,z['zile'][t],ac[:,j],(o*k)[:,j],(h*k)[:,j],(l*k)[:,j],(c*v)[:,j],{s:ac[:,P0.index(s)] for s in Fo.CONTEXT}
if __name__=='__main__':
    P,T,a,o,h,l,dv,cx=panoul(); m=C.masa(P,a,o,h,l,dv,cx); S=C.scala(m); sys.argv=['retea.py','2008','0']; exec(open('retea.py').read().split("if __name__")[0]); dd=date(); print('scala la fel',float(np.abs(S-dd['SC']).max()))
    P,T9,a,o,h,l,dv,cx=panoul(C.ISTORIC); m9=C.masa(P,a,o,h,l,dv,cx); S9=C.scala(m9); print('din ultimele',C.ISTORIC,'zile: trăsături',float(np.nanmax(np.abs(m9['X'][-150:]-m['X'][-150:]))),[ (m['nume'][i],round(float(x),4)) for i,x in enumerate(np.nanmax(np.abs(m9['X'][-150:]-m['X'][-150:]),(0,1))) if x>1e-3][:12],'context',float(np.nanmax(np.abs(m9['C'][-150:]-m['C'][-150:]))),'scala',float(np.abs(S9[-150:]-S[-150:]).max()/np.abs(S[-150:]).max()),'are',int((m9['are'][-150:]!=m['are'][-150:]).sum()))
