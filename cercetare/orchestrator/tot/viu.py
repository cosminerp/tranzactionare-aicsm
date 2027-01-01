"""Rețelele contului viu: aceleași, antrenate pe toate zilele de până acum. python3 viu.py <semințe>; apoi python3 viu.py impacheteaza"""
import sys; A = sys.argv[1]; sys.argv = ['retea.py', '2008', '0']
exec(open('retea.py').read().split("if __name__")[0])
if A == 'impacheteaza':
    o = {}
    for k in range(8):
        z = np.load(f'{L}viu_{k}.npz'); o.update({f'W{k}_{j}': z[f'W{j}'] for j in range(6)}); assert k == 0 or np.array_equal(o['mu'], z['mu']); o['mu'], o['sd'] = z['mu'], z['sd']
    np.savez_compressed(L + 'retele.npz', cate=np.int64(8), **o); print(os.path.getsize(L + 'retele.npz'), 'octeți')
else:
    d = date()
    for sam in [int(x) for x in A.split(',')]: t0 = time.time(); o, mu, sd = invata(d, d['n'] - 3, 2027000 + sam, (400,)); W, s = o[400]; np.savez(f'{L}viu_{sam}.npz', mu=mu.astype(F), sd=sd.astype(F), **{f'W{j}': w for j, w in enumerate(W)}); print(sam, 'pe antrenare', s, round(time.time() - t0), 's', flush=True)
