from pariuai import alocare_m32 as a
from unittest.mock import patch
now = 200*a.ZI
hist = [(now-k*a.ZI,1.,2.) for k in range(1,16) for _ in range(8)]
assert a.dovada(hist, now, True)["validat"]
assert not a.dovada(hist,now,False)["validat"]
assert not a.dovada([(now,1.,2.)]*400+hist[:20],now,True)["validat"]
assert not a.dovada([(now-a.ZI,1.,2.)]*400,now,True)["validat"]
assert not a.dovada([(now-a.ZI,-200.,1.)]+hist,now,True)["validat"]
assert a.factor(150,20,1,True)==3 and a.factor(150,20,100,True)==1
assert a.factor(150,20,1,False)==1
assert a.marja(.7,.00058,0)<0 and a.marja(50,.00058,48)<0
assert a.marja(50,.00058,0)>0 and a.marja(float("nan"),.00058,0) is None
print("OK M32 test zilnic, finanțare, costuri stresate și concentrare")
