import numpy as np
from statistics import NormalDist
from pariuai.geometrie import invata as I
from pariuai.atelier import dovada as D
n=120
days=np.arange(n)
net=np.repeat(np.array([1.2,-.8]*6),10)
print(I.pe_zile(net,days),I.pe_zile(net,days//10),D.t_pe_zile(net,days,240))
print("N=12 pragma",D.prag(12),"P(FP entry if all independent)",1-NormalDist().cdf(D.prag(12))**12)
