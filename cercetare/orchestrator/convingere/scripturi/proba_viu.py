"""Jucatorul pe copia registrului adevarat al Contului AI (25.12.2026, 03:37), la preturile din registru."""
import sys, json, shutil, tempfile, hashlib, time; from pathlib import Path
A = Path('<lucru>/s_convingere/lucru/unire/app'); sys.path.insert(0, str(A)); from pariuai.curajos import directie as D, convingere as C
V = Path('<lucru>/s_manager/registru_viu'); d = Path(tempfile.mkdtemp()); (d / 'cont_ai').mkdir(); (d / 'curajos').mkdir()
for f in ('cont_ai.db', 'piete.db', 'contracte.json'): shutil.copy(V / f, d / 'cont_ai' / f); (d / 'cont_ai' / f).chmod(0o444)
h = lambda: [hashlib.sha256((d / 'cont_ai' / f).read_bytes()).hexdigest()[:12] for f in ('cont_ai.db', 'piete.db')]; h0 = h(); import sqlite3; dec = json.loads(sqlite3.connect(f'file:{d}/cont_ai/cont_ai.db?mode=ro', uri=True).execute("select date from evenimente where tip='decizie'").fetchone()[0])
class P:
    def __init__(s, m): s.marcaj, s.spread_pb = m, 5.
    mijloc = property(lambda s: s.marcaj)
    def marja(s, usd, general=False): return (.1, .05)
pj = json.loads((A / 'pariuai/curajos/piete.json').read_text())['piete']; piete = {p: P(x) for p, x in dec['pret'].items() if p in pj}; print('piete in registru', len(dec['pret']), 'la gazda', len(piete), 'lipsa la gazda', sorted(set(dec['pret']) - set(pj)))
class Cont: valoare, poz = 10000., {}; net_jucator = lambda s, j: 0.
class G: cont, indrazneala, loc = Cont(), 3, {}
j = D.Directia(piete, d / 'curajos', {'date': d}); j.gazda = G(); t = 1798161900000 + 3600_000; t0 = time.time(); q = j.la_minut(t); print('timp', round(time.time() - t0, 2), 's; ordine', len(q)); X = j.detalii; print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in X.items() if k in ('risc_zi', 'brut', 'taiat_de', 'lichiditate', 'levier', 'oprite', 'brut_dorit')}, 'm', {k: round(v, 3) for k, v in j.m.items()})
L = sum(c.usd for c in q if c.usd > 0); S = sum(c.usd for c in q if c.usd < 0); print('LONG', round(L), 'SHORT', round(S))
for c in sorted(q, key=lambda c: -abs(c.usd))[:12]: print(f'{c.piata:14s} {c.usd:+8.0f} USD, siguranta {c.siguranta_pct}%, risc {c.risc_pct}%, levier {c.levier} | {c.de_ce[:190]}')
import collections; print('siguranta: min/med/max', min(c.siguranta_pct for c in q), sorted(c.siguranta_pct for c in q)[len(q) // 2], max(c.siguranta_pct for c in q)); print(j.ecran()['text']); print(j.cerere()); assert h() == h0; print('registrul neatins', sorted(x.name for x in (d / 'cont_ai').iterdir())); print(len(json.dumps(j.stare())))
