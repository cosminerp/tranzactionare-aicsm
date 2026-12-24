"""P4 pe baza sintetica din test_lab_24, inmultita in timp: (1) singur, (2) in proces cu 3 fire Python ocupate (ca motorul), (3) in proces separat cu aceleasi fire."""
import sys, time, threading, sqlite3, tempfile, os, json
sys.path[:0] = ['/home/claude/orch/antrenare/copie', '/home/claude/orch/antrenare/copie/tests']
import test_lab_24 as L
from pariuai import validare_atributie as A, atributie_separata as S
mem = L.construieste(); K = int(sys.argv[1]) if len(sys.argv) > 1 else 6
for t in ('acad_decizii', 'acad_coord_x', 'lab_scenarii'):
    col = [r[1] for r in mem.execute(f'PRAGMA table_info({t})')]; r = mem.execute(f'SELECT * FROM {t}').fetchall(); i = col.index('ts'); d = max(x[i] for x in r) - min(x[i] for x in r) + 7 * 24 * A.H; d = -(-d // (7 * 24 * A.H)) * 7 * 24 * A.H
    for k in range(1, K): mem.executemany(f"INSERT OR IGNORE INTO {t} VALUES ({','.join('?' * len(col))})", [tuple(v - k * d if j == i else v for j, v in enumerate(x)) for x in r])
mem.commit(); cale = os.path.join(tempfile.mkdtemp(), 'm.db'); c = sqlite3.connect(cale); mem.backup(c); c.commit(); o = {'decizii': mem.execute('SELECT COUNT(*) FROM acad_decizii').fetchone()[0]}
def fa(sep):
    A._CACHE.clear(); t = time.time(); r = S.calculeaza(cale, L.acum_final(), 1000)[0] if sep else A.calculeaza(sqlite3.connect(cale), L.acum_final()); return time.time() - t, repr(r)
o['singur_s'], a = fa(False); stop = threading.Event()
def ocupat():
    x = 0
    while not stop.is_set(): x += 1
for _ in range(3): threading.Thread(target=ocupat, daemon=True).start()
o['in_motor_cu_3_fire_s'], b = fa(False); o['proces_separat_cu_3_fire_s'], d = fa(True); stop.set(); o['identic'] = a == b == d
print(json.dumps(o)); json.dump(o, open('/home/claude/orch/antrenare/lucru/masura_bucla.json', 'w'))
