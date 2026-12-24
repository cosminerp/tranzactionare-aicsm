import sys; sys.path.insert(0,'/home/claude/orch/verificator/cod')
from nucleu import *; import pickle,time
t=time.time(); M=incarca(); T=trasaturi(M); zi=M['zi']
print(T['X'].shape,T['el'].sum(),time.time()-t,flush=True)
S=scoruri(T,zi); np.save('/home/claude/orch/verificator/lucru/S.npy',S); print(time.time()-t,flush=True)
W,U=ponderi(S,T)
print('R0',rezumat(conturi(W,T).net,zi)); print('brut',rezumat(conturi(W,T).brut,zi)['an'])
print(conturi(W,T).loc[500:].mean()*365)
i=np.where(U[-9])[0]; print([M['a'][x] for x in i])
