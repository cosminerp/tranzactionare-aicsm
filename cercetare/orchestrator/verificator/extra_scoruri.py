import sys; sys.path.insert(0,'/home/claude/orch/verificator/cod')
from nucleu import *; import time
L='/home/claude/orch/verificator/lucru/'; M=incarca(); T=trasaturi(M); zi=M['zi']; n=T['nume']
volf={'v7','v30','v60','v7_30','atr','max30','ili'}; fv=[i for i,k in enumerate(n) if k not in volf]
for nume,kw in (('seminte34',dict(sem=(3,4))),('purj30',dict(purj=30)),('faravol',dict(col=fv)),('numaivol',dict(col=[n.index(k) for k in('v7','v30','v60','atr','max30')],sem=(1,))),('placebo',dict(permuta=True,sem=(1,)))):
    t=time.time(); np.save(L+f'S_{nume}.npy',scoruri(T,zi,**kw)); print(nume,time.time()-t,flush=True)
