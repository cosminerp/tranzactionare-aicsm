import json, pickle, numpy as np
from collections import defaultdict
R = json.load(open('<lucru>/s_vanator/lucru/proba_test.json')); O = pickle.load(open('<lucru>/s_vanator/lucru/ocazii_dev.pkl', 'rb')); G = defaultdict(list)
for o in O: G["%s|%s|%s" % (o['v'], o['ies'], o['R'])].append(o['net'])
rau = [(k, len(v), round(np.mean(v), 2), R['variante'].get(k, {}).get('n'), R['variante'].get(k, {}).get('net_pb')) for k, v in G.items() if k not in R['variante'] or R['variante'][k]['n'] != len(v) or abs(R['variante'][k]['net_pb'] - np.mean(v)) > .011]
print("chei comparate:", len(G), "nepotriviri:", rau[:5]); print("viata:", json.dumps(R['viata'])); print("E, A4, A5:", {k: v for k, v in R['variante'].items() if k[:2] in ("E1", "E2", "A4", "A5")}); print("istorie (12-22.11, numai proba):"); 
for k, v in R['istorie'].items():
    if k != 'M': print("  ", k, v)
