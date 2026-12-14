"""[M26] Raportul ciclului 60 → 60 din partiții: calitatea probabilităților (pe cohorta 00 fără suprapunere și pe cohortele
decalate, ca robustețe), cele trei obiective separate (anticipare, reacție, captare), execuția virtuală cu martorii (numerar,
impuls, inversare, refuz aleator cu aceeași activitate, selecție aleatorie cu același număr pe sens), mișcările mari ratate și
lecțiile (fișele). Martorii aleatori se dau ca așteptare exactă (medie pe oportunitățile eligibile × numărul de alegeri), nu
ca o singură extragere norocoasă. Referința economică cere ≥ 90 de zile prospective și ≥ 620 de poziții mature: altfel
verdictul rămâne „nedovedit”.
"""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

ZILE_REFERINTA = 90
POZITII_REFERINTA = 620


def _zile(dosar, n):
    return sorted((Path(dosar) / "zi").glob("*.db"))[-n:]


def calitate(dosar, zile=14) -> dict:
    pe_zi = {}
    for f in _zile(dosar, zile):
        with closing(sqlite3.connect(str(f), timeout=10)) as c:
            for coh, n, br, ll, bu, bb, sal, af, rat, pr in c.execute(
                    "SELECT cohorta, SUM(n), SUM(brier), SUM(ll), SUM(bu), SUM(bu_baza), SUM(saltur), SUM(alarme_false), SUM(ratate), SUM(prinse) "
                    "FROM scor_minut GROUP BY cohorta"):
                if not n:
                    continue
                pe_zi.setdefault(f.stem, {})["00" if coh else "decalate"] = dict(
                    n=n, brier3=round(br / n, 5), logloss3=round(ll / n, 5), brier_crestere=round(bu / n, 5), brier_martor=round(bb / n, 5),
                    salturi=sal, alarme_false=af, salturi_ratate=rat, salturi_prinse=pr)
    return pe_zi


def economic(dosar, zile=30) -> dict:
    """Ultima revizie a fiecărei execuții virtuale (cohorta 00); martorii pe aceleași ore și piețe."""
    rows = []
    for f in _zile(dosar, zile):
        with closing(sqlite3.connect(str(f), timeout=10)) as c:
            rows += c.execute("SELECT e.forecast_id, e.emitted_at, e.alegere, e.net_long, e.net_short, e.net_ales, e.r60, e.finantare, e.costs, "
                              "e.data_quality FROM economic e WHERE e.revizie = (SELECT MAX(revizie) FROM economic x WHERE x.forecast_id = e.forecast_id)").fetchall()
    ok = [r for r in rows if r[3] is not None and r[4] is not None]
    if not ok:
        return dict(stare="nicio execuție virtuală maturizată", incerte=len(rows))
    ore = defaultdict(list)
    for r in ok:
        ore[r[1]].append(r)
    ales = imp = inv = sel_aleator = ref_aleator = 0.0
    nl = ns = 0
    zile_set = set()
    for E, L in ore.items():
        zile_set.add(E // 86400)
        kl = sum(1 for r in L if r[2] == 1)
        ks = sum(1 for r in L if r[2] == -1)
        nl += kl
        ns += ks
        ales += sum(r[5] for r in L)
        imp += sum((r[3] if r[6] > 0 else r[4]) for r in L if r[6])
        inv += sum((r[4] if r[6] > 0 else r[3]) for r in L if r[6])
        ml = sum(r[3] for r in L) / len(L)
        ms = sum(r[4] for r in L) / len(L)
        sel_aleator += kl * ml + ks * ms
        sm = [json.loads(r[8] or "{}").get("sens_model", 0) for r in L]
        mm = sum((r[3] if s > 0 else r[4]) for r, s in zip(L, sm) if s) / max(sum(1 for s in sm if s), 1)
        ref_aleator += (kl + ks) * mm
    prov = sum(1 for r in ok if not str(r[7]).startswith("orară"))
    n_poz = nl + ns
    verdict = "nedovedit"
    motiv = f"{len(zile_set)} zile și {n_poz} poziții mature (referința cere ≥ {ZILE_REFERINTA} zile și ≥ {POZITII_REFERINTA} poziții)"
    if len(zile_set) >= ZILE_REFERINTA and n_poz >= POZITII_REFERINTA:
        verdict = "de evaluat la termenul fix (Holm, cost +50%, fără cele mai bune 5 zile)"
    pb = lambda x: round(x, 1)
    return dict(ore=len(ore), oportunitati=len(ok), pozitii_long=nl, pozitii_short=ns,
                net_pb=dict(model=pb(ales), numerar=0.0, impuls_toate=pb(imp), inversare_toate=pb(inv),
                            selectie_aleatoare_acelasi_numar_pe_sens=pb(sel_aleator), refuz_aleator_aceeasi_activitate=pb(ref_aleator)),
                usd_la_1000=dict(model=round(ales / 10, 2), selectie_aleatoare=round(sel_aleator / 10, 2)),
                finantare_provizorie=prov, incerte=len(rows) - len(ok), verdict=verdict, motiv=motiv,
                nota="pb însumate pe poziții (1.000 USD/poziție ⇒ 1 pb = 0,10 USD); intrare la prima cotație după emitere + 2 s, "
                     "ieșire la prima cotație după sfârșitul orei; comision 8 pb/latură, spread real, finanțare anunțată → decontată.")


def episoade(dosar, zile=14) -> dict:
    tipuri, cauze, ipot = defaultdict(int), defaultdict(int), defaultdict(int)
    ratate = []
    for f in _zile(dosar, zile):
        with closing(sqlite3.connect(str(f), timeout=10)) as c:
            for minut, s, tip, cauza, ip, corp in c.execute("SELECT minut, simbol, tip, cauza, ipoteze, corp FROM episod ORDER BY minut"):
                tipuri[tip] += 1
                if cauza:
                    cauze[cauza.split(":")[0]] += 1
                for h in json.loads(ip or "[]"):
                    ipot[h.split(":")[0]] += 1
                if tip in ("salt_ratat", "sens_invers", "semnal_tardiv"):
                    x = json.loads(corp)
                    ratate.append(dict(minut=minut, simbol=s, tip=tip, miscare_pb=x["miscare_pb"], prag_pb=x["prag_pb"], p_salt=x["p_salt"],
                                       prima_alerta=x["prima_informatie"].get("prima_alerta"), prima_atingere=x["prima_informatie"].get("prima_atingere"),
                                       cauza=cauza, ipoteze=json.loads(ip or "[]")))
    return dict(tipuri=dict(tipuri), cauze_verificabile=dict(cauze), ipoteze=dict(sorted(ipot.items(), key=lambda kv: -kv[1])),
                ratate=ratate[-25:][::-1])


def reactie(dosar, zile=14) -> dict:
    n = k = 0
    s = 0.0
    for f in _zile(dosar, zile):
        with closing(sqlite3.connect(str(f), timeout=10)) as c:
            for mv, cont in c.execute("SELECT miscare_pb, continua FROM alerta_eval WHERE miscare_pb IS NOT NULL"):
                n += 1
                k += cont or 0
                s += mv
    return dict(alerte_evaluate=n, continua=k, rata=round(k / n, 4) if n else None, medie_ramasa_pb=round(s / n, 2) if n else None,
                nota="Reacția: numai porțiunea rămasă după alertă (de la mijlocul alertei la +60 min, în sensul alertei).")


def complet(dosar) -> dict:
    return dict(calitate=calitate(dosar), economic=economic(dosar), episoade=episoade(dosar), reactie=reactie(dosar))
